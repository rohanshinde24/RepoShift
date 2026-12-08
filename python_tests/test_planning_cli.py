"""The documented read-only submission path needs no repository-specific recipe."""

import json
import sys

import pytest

from reposhift import cli
from reposhift.investigation import InvestigationError, RepositorySession


@pytest.mark.parametrize("policy", ["unspecified", "preserve", "allow-range-change"])
def test_plan_cli_submits_only_repository_goal_and_snapshot(tmp_path, monkeypatch, capsys, policy):
    (tmp_path / "requirements.txt").write_text("requests\n")
    submitted = []

    class Store:
        def init(self):
            pass

        def submit(self, data, key):
            submitted.append((data, key))
            return {"id": "offline-cli-only", "state": "QUEUED"}

    monkeypatch.setattr(cli, "Store", Store)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "reposhift",
            "plan",
            "--repo",
            str(tmp_path),
            "--goal",
            "Assess compatibility",
            "--dependency-policy",
            policy,
        ],
    )
    cli.main()
    assert json.loads(capsys.readouterr().out)["state"] == "QUEUED"
    data, key = submitted[0]
    assert key
    assert data == {
        "mode": "planning",
        "path": str(tmp_path),
        "goal": "Assess compatibility",
        "sourceSnapshot": RepositorySession(tmp_path).source_snapshot,
        "provider": "azure",
        "publish": False,
        **({"dependencyPolicy": policy} if policy != "unspecified" else {}),
    }
    assert "recipe" not in data


def test_plan_cli_refuses_missing_source_before_database(tmp_path, monkeypatch):
    def forbidden():
        pytest.fail("Invalid source must not open the database")

    monkeypatch.setattr(cli, "Store", forbidden)
    monkeypatch.setattr(
        sys, "argv", ["reposhift", "plan", "--repo", str(tmp_path / "missing"), "--goal", "Assess"]
    )
    with pytest.raises((InvestigationError, OSError)):
        cli.main()
