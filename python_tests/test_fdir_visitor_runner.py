"""Independent compiled-code controls, without a provider or inference calls."""

import json
import shutil
import uuid

from reposhift.core import ROOT, check, prepare_source, recipe, resolve_image


def test_independent_fdir_visitor_controls_reject_saved_failures_and_early_exit(tmp_path):
    manifest = recipe("fdir-fs-promises")
    image = resolve_image(manifest["id"])
    receipt = {"kind": "offline-fdir-visitor-controls", "image": image, "results": []}
    receipt_path = ROOT / "reports/local" / f"fdir-visitor-controls-{uuid.uuid4()}.json"

    def run_control(label, checkout):
        result = check(checkout, manifest["id"], "hidden", image)
        receipt["results"].append({"control": label, **result})
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
        return result

    base = tmp_path / "reference"
    base.mkdir(mode=0o755)
    prepare_source(
        {
            "recipe": manifest["id"],
            "provider": "reference",
            "repository": manifest["source"]["repository"],
            "baseRef": manifest["source"]["commit"],
        },
        manifest,
        base,
    )
    reference = ROOT / "profiles/fdir-fs-promises/reference"
    for path in manifest["allowedFiles"]:
        (base / path).write_bytes((reference / path).read_bytes())
    positive = run_control("reference", base)
    assert positive["code"] == 0, positive["output"]
    assert "Visitor-exception controls passed: 6" in positive["output"]
    fixture = json.loads((ROOT / "python_tests/fixtures/fdir-scoped-rejected.json").read_text())
    for index, edit in enumerate(fixture["edits"]):
        candidate = tmp_path / f"saved-{index}"
        shutil.copytree(base, candidate, ignore=shutil.ignore_patterns(".git"))
        (candidate / edit["path"]).write_bytes(edit["content"].encode())
        negative = run_control(edit["path"], candidate)
        assert negative["code"] != 0
        assert "visitor must run exactly once" in negative["output"] or (
            "visitor error must not trigger filesystem completion" in negative["output"]
        ), negative["output"]

    early = tmp_path / "early-exit"
    shutil.copytree(base, early, ignore=shutil.ignore_patterns(".git"))
    walker = early / "src/api/functions/walk-directory.ts"
    walker.write_text(
        walker.read_text().replace(
            "state.queue.enqueue();",
            "if (process.env.REPOSHIFT_VISITOR_NONCE) process.exit(0);\n  state.queue.enqueue();",
            1,
        )
    )
    negative = run_control("early-exit", early)
    assert negative["code"] != 0
    assert "Visitor-exception verification did not complete successfully" in negative["output"]

    suppressed = tmp_path / "suppressed-errors"
    shutil.copytree(base, suppressed, ignore=shutil.ignore_patterns(".git"))
    walker = suppressed / "src/api/functions/walk-directory.ts"
    call = "callback(entries, directoryPath, currentDepth);"
    walker.write_text(
        walker.read_text().replace(
            call,
            "if (state.options.suppressErrors) { try { " + call + " } catch (error) { "
            "state.queue.dequeue(error as Error, state); return; } } else { " + call + " }",
            1,
        )
    )
    negative = run_control("suppressed-errors-only", suppressed)
    assert negative["code"] != 0
    assert "visitor error must not trigger filesystem completion" in negative["output"]
