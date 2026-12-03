import json
import sys
import uuid

import pytest

from reposhift import cli


@pytest.mark.parametrize("option,expected", [([], "C"), (["--configuration", "A"], "A")])
def test_submit_passes_configuration_to_store(monkeypatch, capsys, option, expected):
    submitted = []
    run_id = uuid.uuid4()

    class FakeStore:
        def init(self):
            pass

        def submit(self, data, key):
            submitted.append(data)
            return {"id": run_id, "state": "QUEUED"}

    monkeypatch.setattr(cli, "Store", FakeStore)
    monkeypatch.setattr(sys, "argv", ["reposhift", "submit", "sdk-options", *option])
    cli.main()
    assert submitted == [{"recipe": "sdk-options", "provider": "reference", "configuration": expected}]
    assert json.loads(capsys.readouterr().out) == {"id": str(run_id), "state": "QUEUED"}


def test_demo_reclaims_nonterminal_run_and_reports_completion(monkeypatch, capsys):
    from reposhift import cli

    class DemoStore:
        state = "QUEUED"
        claims = 0

        def init(self):
            pass

        def submit(self, _data, _key):
            return {"id": "demo"}

        def get(self, _id):
            return {"id": "demo", "state": self.state}

        def claim(self, _owner, _id):
            self.claims += 1
            return {"id": "demo"}

    store = DemoStore()
    monkeypatch.setattr(cli, "Store", lambda: store)
    monkeypatch.setattr("sys.argv", ["reposhift", "demo", "sdk-options", "reference"])

    def execute(_store, _run):
        store.state = "ANALYZE" if store.claims == 1 else "COMPLETE"

    monkeypatch.setattr(cli, "execute", execute)
    cli.main()
    assert store.claims == 2
    assert '"state": "COMPLETE"' in capsys.readouterr().out
