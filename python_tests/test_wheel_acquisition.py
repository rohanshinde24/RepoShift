import ast
import json
import types
import zipfile
from urllib.parse import urlsplit

import pytest

from reposhift.wheel_acquisition import ACQUIRE, freeze_wheels


def boundary():
    syntax = ast.parse(ACQUIRE)
    functions = ast.Module(
        body=[node for node in syntax.body if isinstance(node, ast.FunctionDef)], type_ignores=[]
    )
    observed = []
    namespace = {
        "urlsplit": urlsplit,
        "requests": 0,
        "received": 0,
        "send": lambda owner, request, **kw: observed.append(kw) or "response",
        "iterate": lambda owner, *args, **kw: iter([b"data"]),
    }
    exec(compile(functions, "trusted-acquisition-functions", "exec"), namespace)
    return namespace, observed


@pytest.mark.parametrize(
    "url",
    [
        "http://pypi.org/simple",
        "https://example.invalid/a.whl",
        "file:///tmp/a.whl",
        "https://pypi.org:444/simple",
        "https://user:password@pypi.org/simple",
        "https://pypi.org.example.invalid/a.whl",
    ],
)
def test_transitive_urls_redirects_and_credentials_cannot_extend_registry_boundary(url):
    scope, observed = boundary()
    with pytest.raises(ValueError, match="origin/request budget"):
        scope["restricted"](None, types.SimpleNamespace(url=url))
    assert not observed


def test_acquisition_pins_tls_verification_and_bounds_requests_and_streamed_bytes():
    scope, observed = boundary()
    assert (
        scope["restricted"](None, types.SimpleNamespace(url="https://pypi.org/simple/pytest"), verify=False)
        == "response"
    )
    assert observed == [{"verify": True}]
    scope["requests"] = 160
    with pytest.raises(ValueError):
        scope["restricted"](None, types.SimpleNamespace(url="https://files.pythonhosted.org/a.whl"))
    scope["received"] = 256_000_000
    with pytest.raises(ValueError, match="byte budget"):
        list(scope["bounded"](None))


def wheel(tmp_path, *, dependency=None, filename="example_pkg-1.0-py3-none-any.whl"):
    root = tmp_path / "baseline"
    root.mkdir(exist_ok=True)
    with zipfile.ZipFile(root / filename, "w") as archive:
        metadata = "Metadata-Version: 2.1\nName: example-pkg\nVersion: 1.0\n"
        if dependency:
            metadata += "Requires-Dist: " + dependency + "\n"
        archive.writestr("example_pkg-1.0.dist-info/METADATA", metadata)
    return root


def test_acquired_closure_is_hash_frozen_without_installing_or_importing_packages(tmp_path):
    root = wheel(tmp_path, dependency="requests>=2")
    frozen = freeze_wheels(root)
    assert frozen[0]["name"] == "example-pkg"
    assert len(frozen[0]["sha256"]) == 64
    lock = (tmp_path / "baseline.lock").read_text()
    assert lock == f"example-pkg==1.0 --hash=sha256:{frozen[0]['sha256']}\n"
    json.dumps(frozen)


def test_transitive_direct_urls_and_source_archives_are_not_offline_install_inputs(tmp_path):
    root = wheel(tmp_path, dependency="requests @ https://example.invalid/requests.whl")
    with pytest.raises(ValueError, match="Transitive direct URL"):
        freeze_wheels(root)
    for path in root.iterdir():
        path.unlink()
    (root / "setup.tar.gz").write_bytes(b"never execute me")
    with pytest.raises(ValueError, match="non-wheel"):
        freeze_wheels(root)
