import test from "node:test";
import assert from "node:assert/strict";
import { stat, rm } from "node:fs/promises";
import { randomUUID } from "node:crypto";
import path from "node:path";
import { sandboxFlags, resolveImage } from "../../src/runner.js";
import { atomicJson, command, ROOT } from "../../src/core.js";
import { recipePath } from "../../src/recipes.js";
import { createFixtureDirectory } from "../../scripts/fixture-control.js";
test(
  "sandbox runs non-root with read-only root and blocked egress",
  { timeout: 30000 },
  async () => {
    const image = await resolveImage();
    const script = `const assert=require('node:assert/strict'),fs=require('node:fs'),net=require('node:net');assert.equal(process.getuid(),1000);assert.equal(fs.existsSync('/var/run/docker.sock'),false);assert.throws(()=>fs.writeFileSync('/escape','bad'));assert.equal(process.env.AZURE_OPENAI_API_KEY,undefined);const socket=net.connect({host:'1.1.1.1',port:80});socket.on('connect',()=>{console.error('Unexpected egress');process.exit(1)});socket.on('error',()=>process.exit(0));setTimeout(()=>{socket.destroy();process.exit(0)},1000);`;
    const result = await command(
      "docker",
      [
        "run",
        "--rm",
        ...sandboxFlags,
        "--entrypoint",
        "node",
        image,
        "-e",
        script,
      ],
      { timeout: 15000 },
    );
    assert.equal(result.code, 0, result.output);
  },
);

test(
  "Linux UID mismatch rejects private fixture roots and accepts the prepared public root",
  { timeout: 30000 },
  async () => {
    const root = await createFixtureDirectory();
    const image = await resolveImage();
    const identifier = randomUUID();
    const results = [];
    try {
      const preparedMode = (await stat(root)).mode & 0o777;
      assert.equal(preparedMode, 0o755);
      for (const mode of [0o700, preparedMode]) {
        // Trusted setup constructs a real Linux ownership mismatch inside tmpfs.
        // It drops UID/GID/groups before running the unchanged compiler. Extra
        // setup capabilities are confined to this diagnostic, never check().
        const script = `const fs=require('node:fs');fs.cpSync('/source','/input',{recursive:true});fs.chmodSync('/input',${mode});fs.chownSync('/input',1001,1001);process.setgroups([]);process.setgid(1000);process.setuid(1000);console.log(JSON.stringify({uid:process.getuid(),inputUid:fs.statSync('/input').uid,mode:fs.statSync('/input').mode&511}));process.argv=[process.execPath,'/opt/reposhift/check.cjs','build'];require('/opt/reposhift/check.cjs');`;
        const flags = [...sandboxFlags];
        flags[flags.indexOf("1000:1000")] = "0:0";
        const result = await command(
          "docker",
          [
            "run",
            "--rm",
            ...flags,
            "--cap-add",
            "CHOWN",
            "--cap-add",
            "SETUID",
            "--cap-add",
            "SETGID",
            "--tmpfs",
            "/input:rw,noexec,nosuid,size=16m",
            "--mount",
            `type=bind,source=${path.join(recipePath("sdk-options"), "base")},target=/source,readonly`,
            "--entrypoint",
            "node",
            image,
            "-e",
            script,
          ],
          { timeout: 15000 },
        );
        results.push({ mode, ...result });
        await atomicJson(
          path.join(
            ROOT,
            "reports/local",
            `linux-fixture-ownership-${identifier}.json`,
          ),
          { image, results },
        );
        assert.match(result.output, /"uid":1000,"inputUid":1001/);
        if (mode === 0o700) {
          assert.equal(result.code, 1, result.output);
          assert.match(result.output, /EACCES.*scandir '\/input'/s);
        } else {
          assert.equal(result.code, 0, result.output);
        }
      }
    } finally {
      await rm(root, { recursive: true, force: true });
    }
  },
);
