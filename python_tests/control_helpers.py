"""Load the repository validation script without depending on PYTHONPATH."""

import importlib.util
from pathlib import Path


def load_control_module():
    path = Path(__file__).resolve().parents[1] / "scripts/validate_planned_repair.py"
    spec = importlib.util.spec_from_file_location("typed_repair_validation_control", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load the typed repair validation harness")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
