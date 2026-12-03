import psycopg
import pytest

from reposhift.store import Store, _read_with_retry


@pytest.mark.parametrize("error", [psycopg.errors.ConnectionTimeout, psycopg.errors.QueryCanceled])
def test_transient_reads_recover_with_a_fixed_attempt_bound(monkeypatch, caplog, error):
    monkeypatch.setattr("reposhift.store.time.sleep", lambda _: None)
    calls = []

    def read():
        calls.append(True)
        if len(calls) < 4:
            raise error("private connection details")
        return {"state": "SUCCEEDED"}

    assert _read_with_retry(read) == {"state": "SUCCEEDED"}
    assert len(calls) == 4
    assert "private connection details" not in caplog.text


def test_persistent_read_outage_stops_after_four_attempts(monkeypatch):
    monkeypatch.setattr("reposhift.store.time.sleep", lambda _: None)
    calls = []

    def read():
        calls.append(True)
        raise psycopg.errors.ConnectionTimeout("unavailable")

    with pytest.raises(psycopg.errors.ConnectionTimeout):
        _read_with_retry(read)
    assert len(calls) == 4


@pytest.mark.parametrize(
    "error", [psycopg.errors.InvalidPassword, psycopg.errors.UniqueViolation, ValueError]
)
def test_nontransient_or_programming_errors_are_not_retried(error):
    calls = []

    def read():
        calls.append(True)
        raise error("not transient")

    with pytest.raises(error):
        _read_with_retry(read)
    assert len(calls) == 1


@pytest.mark.parametrize("error", [RuntimeError("Cancelled"), TimeoutError("Run deadline exceeded")])
def test_guard_aborts_retries_before_another_read(error):
    calls = []

    def read():
        calls.append(True)
        raise psycopg.errors.ConnectionTimeout("unavailable")

    def guard():
        if calls:
            raise error

    with pytest.raises(type(error), match=str(error)):
        _read_with_retry(read, guard)
    assert len(calls) == 1


def test_generic_query_execution_does_not_retry_mutations(monkeypatch):
    store = Store()
    calls = []

    def unavailable():
        calls.append(True)
        raise psycopg.errors.ConnectionTimeout("ambiguous write")

    monkeypatch.setattr(store, "connect", unavailable)
    with pytest.raises(psycopg.errors.ConnectionTimeout):
        store.one("UPDATE runs SET state='FAILED' WHERE id=%s", ("unused",))
    assert len(calls) == 1
