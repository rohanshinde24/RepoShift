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
    planning = actions.add_parser(
        "plan", help="Submit read-only repository reasoning; never executes migration"
    )
    planning.add_argument("--repo", required=True, type=Path)
    planning.add_argument("--goal", required=True)
    planning.add_argument(
        "--dependency-policy",
        choices=["unspecified", "preserve", "allow-range-change"],
        default="unspecified",
        help="User permission for dependency changes; never supplied by the model",
    )
    preparation = actions.add_parser(
        "prepare-plan", help="Preview a completed canonical source plan and its blocked execution gates"
    )
    preparation.add_argument("id")
    execution = actions.add_parser(
        "execute-plan", help="Submit offline verification of a saved runtime plan; never publishes"
    )
    execution.add_argument("id")
    execution.add_argument(
        "--acquire-wheels",
        action="store_true",
        help="Allow isolated data-only PyPI acquisition; target execution remains offline",
    )
    execution.add_argument(
        "--repair-limit",
        type=int,
        choices=range(3),
        default=0,
        help="Allow up to two typed repair rounds",
    )
    execution.add_argument(
        "--repair-provider",
        choices=["deterministic", "ollama", "azure"],
        default="deterministic",
        help="Select typed actions automatically, with Ollama, or with authorized Azure",
    )
    delivery = actions.add_parser("publish-execution", help="Queue reviewed exact-tree draft delivery")
    delivery.add_argument("id")
    delivery.add_argument("--repository", required=True)
    delivery.add_argument("--upstream", required=True)
    delivery.add_argument("--base-commit", required=True)
    review = actions.add_parser("review-execution", help="Record exact-tree manual review; never publishes")
    review.add_argument("id")
    review.add_argument("--candidate-tree", required=True)
    review.add_argument("--reviewer", required=True)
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
    if args.action == "plan":
        from .investigation import RepositorySession

        source = RepositorySession(args.repo)
        store = Store()
        store.init()
        run = store.submit(
            {
                "mode": "planning",
                "path": str(args.repo.resolve()),
                "sourceSnapshot": source.source_snapshot,
                "goal": args.goal,
                **(
                    {"dependencyPolicy": args.dependency_policy}
                    if args.dependency_policy != "unspecified"
                    else {}
                ),
                "provider": "azure",
                "publish": False,
            },
            str(uuid.uuid4()),
        )
        print(
            json.dumps(
                {
                    "id": str(run["id"]),
                    "state": run["state"],
                    "note": "Bind an experiment and Azure budget to this run before worker dispatch",
                }
            )
        )
        return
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
    if args.action == "prepare-plan":
        from .execution_preparation import prepare_saved_plan
        from .workflow import implementation_identity

        print(json.dumps(prepare_saved_plan(store, args.id, implementation_identity()), indent=2))
    elif args.action == "execute-plan":
        from .planned_execution import submit_execution
        from .workflow import implementation_identity

        run = submit_execution(
            store,
            args.id,
            implementation_identity(),
            acquire_wheels=args.acquire_wheels,
            repair_limit=args.repair_limit,
            repair_provider=args.repair_provider,
        )
        print(json.dumps({"id": str(run["id"]), "state": run["state"], "publish": False}))
    elif args.action == "publish-execution":
        from .planned_delivery import submit_delivery
        from .workflow import implementation_identity

        run = submit_delivery(
            store, args.id, args.repository, args.upstream, args.base_commit, implementation_identity()
        )
        print(json.dumps({"id": str(run["id"]), "state": run["state"]}))
    elif args.action == "review-execution":
        from .planned_execution import record_execution_review

        print(
            json.dumps(record_execution_review(store, args.id, args.candidate_tree, args.reviewer), indent=2)
        )
    elif args.action == "submit":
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
