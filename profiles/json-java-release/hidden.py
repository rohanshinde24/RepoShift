"""Independent installed-JAR behavior and real Maven API-boundary controls."""

import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, "/opt/reposhift")
from runner import JAVA, maven, run  # noqa: E402


def main():
    root = Path(sys.argv[1])
    jar = root / "target/json-20240303.jar"
    client = Path("/tmp/jar-client")
    client.mkdir()
    (client / "MigrationSmoke.java").write_text("""
import org.json.*;
public class MigrationSmoke {
  public static void main(String[] args) {
    JSONObject source = new JSONObject().put("message", "héllo").put("number", 42)
        .put("nested", new JSONArray().put(true).put(JSONObject.NULL));
    JSONObject parsed = new JSONObject(source.toString());
    if (!parsed.getString("message").equals("héllo") || parsed.getInt("number") != 42
        || !parsed.getJSONArray("nested").getBoolean(0)
        || !parsed.getJSONArray("nested").isNull(1)) throw new AssertionError("roundtrip");
    try { new JSONObject("not JSON"); throw new AssertionError("malformed accepted"); }
    catch (JSONException expected) { }
    String location = JSONObject.class.getProtectionDomain().getCodeSource().getLocation().getPath();
    if (!location.endsWith("/target/json-20240303.jar")) throw new AssertionError(location);
    System.out.print("artifact-smoke-complete");
  }
}
""")
    for java in JAVA:
        result = run(
            [
                "javac",
                "-encoding",
                "UTF-8",
                "-source",
                "8",
                "-target",
                "8",
                "-cp",
                str(jar),
                "MigrationSmoke.java",
            ],
            root=client,
            java=java,
            capture=True,
        )
        assert result.returncode == 0
        result = run(
            ["java", "-cp", str(client) + ":" + str(jar), "MigrationSmoke"],
            root=client,
            java=java,
            capture=True,
        )
        assert result.returncode == 0 and result.stdout == "artifact-smoke-complete"
    # All control sources live in disposable scratch copies; none enter the delivered tree.
    controls = Path("/tmp/api-controls")
    controls.mkdir()
    probe = "src/main/java/org/json/ReleaseBoundaryProbe.java"
    for name, original in (("original", True), ("migrated", False)):
        scratch = controls / name
        shutil.copytree(root, scratch, ignore=shutil.ignore_patterns("target", ".git"))
        if original:
            shutil.copyfile("/opt/reposhift/original-pom.xml", scratch / "pom.xml")
        (scratch / probe).write_text("""package org.json;
public class ReleaseBoundaryProbe { public static boolean check(String input) { return input.isBlank(); } }
""")
        result = maven(root=scratch, java="17", goals=("clean", "compile"), capture=True)
        if original:
            assert result.returncode == 0, "Original build did not demonstrate the API leak"
        else:
            assert result.returncode != 0
            assert "cannot find symbol" in result.stdout and "isBlank" in result.stdout
            (scratch / probe).write_text("""package org.json;
public class ReleaseBoundaryProbe { public static String check() { return String.join(",", "a", "b"); } }
""")
            for java in JAVA:
                result = maven(root=scratch, java=java, goals=("clean", "compile"), capture=True)
                assert result.returncode == 0, "A valid Java 8 API was rejected"
    print(json.dumps({"kind": "java-check-complete", "nonce": os.environ["REPOSHIFT_CHECK_NONCE"]}))


if __name__ == "__main__":
    main()
