import subprocess
import sys
import time

import pytest

from reposhift import core


def test_running_command_is_killed_and_reaped_when_cancelled(monkeypatch):
    processes = []
    real_popen = subprocess.Popen

    def track(*args, **kwargs):
        process = real_popen(*args, **kwargs)
        processes.append(process)
        return process

    monkeypatch.setattr(core.subprocess, "Popen", track)
    started = time.monotonic()

    def guard():
        if time.monotonic() - started >= 0.2:
            raise RuntimeError("Cancelled")

    with pytest.raises(RuntimeError, match="Cancelled"):
        core.command([sys.executable, "-c", "import time; time.sleep(30)"], guard=guard)
    assert time.monotonic() - started < 3
    assert len(processes) == 1
    assert processes[0].poll() is not None


def test_command_timeout_and_large_output_are_bounded():
    with pytest.raises(subprocess.TimeoutExpired):
        core.command([sys.executable, "-c", "import time; time.sleep(30)"], timeout=0.2)
    result = core.command([sys.executable, "-c", "print('x' * 100000); raise SystemExit(7)"])
    assert result["code"] == 7
    assert len(result["output"]) == 64000
