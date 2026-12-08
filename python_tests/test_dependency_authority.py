"""Generic metadata policy tests, not target-specific acceptance changes."""

import pytest

from reposhift.capabilities import unsupported_dependency_authorities


def test_build_and_test_configuration_alone_is_not_a_dependency_authority():
    files = {
        "pyproject.toml": '[build-system]\nrequires=["setuptools"]\n[tool.black]\nline-length=90\n',
        "setup.cfg": "[tool:pytest]\naddopts=-q\n[flake8]\nmax-line-length=90\n",
    }
    assert unsupported_dependency_authorities(files) == []


@pytest.mark.parametrize(
    "config",
    [
        '[project]\ndependencies=["urllib3"]',
        '[project]\noptional-dependencies={http=["urllib3"]}',
        '[project]\ndynamic=["dependencies"]',
        '[tool.poetry.dependencies]\npython=">=3.10"',
        '[dependency-groups]\ntest=["pytest"]',
    ],
)
def test_unimplemented_dependency_authorities_remain_unsupported(config):
    assert unsupported_dependency_authorities({"pyproject.toml": config}) == ["pyproject.toml"]


@pytest.mark.parametrize(
    "config",
    [
        "[options]\ninstall_requires=urllib3\n",
        "[options.extras_require]\nhttp=urllib3\n",
    ],
)
def test_setup_configuration_dependencies_are_not_ignored(config):
    assert unsupported_dependency_authorities({"setup.cfg": config}) == ["setup.cfg"]


def test_malformed_metadata_fails_closed():
    with pytest.raises(ValueError):
        unsupported_dependency_authorities({"pyproject.toml": "[invalid"})
