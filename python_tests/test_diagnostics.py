import pytest

from reposhift.diagnostics import record_build_progress, typescript_build_diagnostics

ERROR = "src/reader.ts(10,3): error TS2339: Property does not exist.\n"


def test_locations_are_evidence_but_not_progress():
    first = typescript_build_diagnostics(ERROR)
    shifted = typescript_build_diagnostics(ERROR.replace("(10,3)", "(20,8)"))
    assert first["fingerprint"] == shifted["fingerprint"]
    assert shifted["records"][0]["line"] == 20
    checkpoint = {"repairs": 0}
    record_build_progress(checkpoint, first, True)
    checkpoint["repairs"] = 1
    with pytest.raises(RuntimeError, match="no compiler diagnostic progress"):
        record_build_progress(checkpoint, shifted, True)


def test_error_multiplicity_and_identity_changes_count_as_progress():
    first = typescript_build_diagnostics(ERROR + ERROR.replace("(10,3)", "(12,3)"))
    remaining = typescript_build_diagnostics(ERROR)
    changed = typescript_build_diagnostics(ERROR.replace("TS2339", "TS2345"))
    assert len({first["fingerprint"], remaining["fingerprint"], changed["fingerprint"]}) == 3
    checkpoint = {"repairs": 0}
    record_build_progress(checkpoint, first, True)
    checkpoint["repairs"] = 1
    record_build_progress(checkpoint, remaining, True)


@pytest.mark.parametrize("output", ["connection timeout expired", "Killed", "", "SyntaxError: unknown"])
def test_unrecognized_or_environment_failures_are_not_guessed(output):
    assert typescript_build_diagnostics(output) is None


def test_same_round_recovery_is_not_a_failed_repair_and_success_resets_history():
    checkpoint = {"repairs": 0}
    diagnostics = typescript_build_diagnostics(ERROR)
    record_build_progress(checkpoint, diagnostics, True)
    record_build_progress(checkpoint, diagnostics, True)
    record_build_progress(checkpoint, None, False)
    assert "lastCompilerFailure" not in checkpoint
    checkpoint["repairs"] = 1
    record_build_progress(checkpoint, diagnostics, True)


def test_ansi_output_preserves_error_identity_and_marks_unknown_symbols_explicitly():
    result = typescript_build_diagnostics("\x1b[31m" + ERROR + "\x1b[0m")
    record = result["records"][0]
    assert record["errorIdentity"] == "TS2339"
    assert record["retryable"] is False and record["repairEligible"] is True
    assert record["symbols"] == [] and record["causes"] == []
