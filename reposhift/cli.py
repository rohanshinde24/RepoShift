import argparse
import json
import signal
import time
import uuid
from pathlib import Path

import uvicorn

from .api import create_app
from .core import PROFILE_IDS, recipe, validate_source
from .store import Store
from .workflow import execute, work_once


def main():
    parser = argparse.ArgumentParser(prog="reposhift")
    actions = parser.add_subparsers(dest="action", required=True)
    assessment = actions.add_parser("assess", help="Inspect local project metadata without executing code")
    assessment.add_argument("path", type=Path)
    assessment.add_argument("--json", action="store_true")
    submit = actions.add_parser("submit")
    submit.add_argument("recipe")
    submit.add_argument(
        "provider", choices=["reference", "ollama", "azure", "deterministic"], nargs="?", default="reference"
    )
    submit.add_argument("--configuration", choices=["A", "B", "C"], default="C")
    worker = actions.add_parser("worker")
    worker.add_argument("--once", action="store_true")
    for action in ("status", "cancel"):
        actions.add_parser(action).add_argument("id")
    demo = actions.add_parser("demo")
    demo.add_argument("recipe", nargs="?", default="sdk-options")
    demo.add_argument(
        "provider", choices=["reference", "ollama", "azure", "deterministic"], nargs="?", default="reference"
    )
    demo.add_argument("--configuration", choices=["A", "B", "C"], default="C")
    for command_parser in (submit, demo):
        command_parser.add_argument("--repository")
        command_parser.add_argument("--base-ref")
        command_parser.add_argument("--goal")
        command_parser.add_argument("--publish", action="store_true")
    actions.add_parser("serve")
    benchmark = actions.add_parser("benchmark")
    benchmark.add_argument("--split", choices=["development", "held-out"], required=True)
    benchmark.add_argument("--provider", choices=["reference", "ollama", "azure"], default="reference")
    benchmark.add_argument("--quick", action="store_true")
    benchmark.add_argument("--suite", choices=["v1", "v2", "v3", "v4", "v5"], default="v1")
    benchmark.add_argument("--task", action="append")
    benchmark.add_argument("--trials", type=int, default=3)
    benchmark.add_argument("--compare-only", action="store_true")
    args = parser.parse_args()
    if args.action == "assess":
        from .assessment import assess, human_report

        try:
            report = assess(args.path)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        print(json.dumps(report, indent=2) if args.json else human_report(report))
        return
    data = None
    if args.action in {"submit", "demo"}:
        manifest = recipe(args.recipe)
        data = {"recipe": args.recipe, "provider": args.provider, "configuration": args.configuration}
        if args.recipe in PROFILE_IDS:
            data.update(repository=manifest["source"]["repository"], baseRef=manifest["source"]["commit"])
        for key, value in (("repository", args.repository), ("baseRef", args.base_ref), ("goal", args.goal)):
            if value is not None:
                data[key] = value
        if args.publish:
            data["publish"] = True
        validate_source(data)
    store = Store()
    store.init()
    if args.action == "submit":
        run = store.submit(
            data,
            str(uuid.uuid4()),
        )
        print(json.dumps({"id": str(run["id"]), "state": run["state"]}))
    elif args.action == "status":
        print(
            json.dumps(
                {"run": store.get(args.id), "artifacts": store.artifacts(args.id)}, default=str, indent=2
            )
        )
    elif args.action == "cancel":
        store.cancel(args.id)
        print("Cancellation requested")
    elif args.action == "worker":
        running = True

        def stop(*_):
            nonlocal running
            running = False

        signal.signal(signal.SIGINT, stop)
        signal.signal(signal.SIGTERM, stop)
        while running:
            result = work_once(store)
            if args.once:
                print(json.dumps(result, default=str))
                break
            time.sleep(1)
    elif args.action == "demo":
        run = store.submit(
            data,
            str(uuid.uuid4()),
        )
        while True:
            latest = store.get(run["id"])
            if latest["state"] in {"COMPLETE", "FAILED", "CANCELLED"}:
                print(json.dumps(latest, default=str, indent=2))
                if latest["state"] != "COMPLETE":
                    raise SystemExit(1)
                break
            claimed = store.claim(str(uuid.uuid4()), run["id"])
            if claimed:
                execute(store, claimed)
            else:
                time.sleep(1)
    elif args.action == "serve":
        uvicorn.run(create_app(store), host="127.0.0.1", port=3000)
    elif args.action == "benchmark":
        from .benchmark import run_benchmark

        result = run_benchmark(
            args.split,
            args.provider,
            args.quick,
            args.suite,
            args.task,
            args.trials,
            args.compare_only,
        )
        print(json.dumps({"summary": result["summary"], "paired": result["paired"]}, indent=2))


if __name__ == "__main__":
    main()
