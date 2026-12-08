import pytest

from reposhift.core import digest, snapshot
from reposhift.python_retry import (
    CAPABILITY,
    DEPENDENCY_FLOOR,
    analyze,
    assertions,
    capability_hash,
    dependency_assertions,
    dependency_patch,
    transform,
)


@pytest.mark.parametrize(
    "import_line,retry",
    [
        ("from urllib3.util.retry import Retry", "Retry"),
        ("from urllib3.util import Retry as HTTPRetry", "HTTPRetry"),
        ("import urllib3.util.retry as retry", "retry.Retry"),
        ("import urllib3.util.retry", "urllib3.util.retry.Retry"),
        ("from requests.packages.urllib3.util.retry import Retry", "Retry"),
        ("from requests.packages.urllib3.util import Retry as HTTPRetry", "HTTPRetry"),
        ("import requests as req", "req.packages.urllib3.util.retry.Retry"),
    ],
)
def test_migrates_only_statically_attributed_retry_identifiers(import_line, retry):
    original = (
        f"{import_line}\n"
        "# method_whitelist and DEFAULT_METHOD_WHITELIST in a comment\n"
        'diagnostic = "method_whitelist DEFAULT_METHOD_WHITELIST"\n'
        f'policy = {retry}(total=6, method_whitelist={retry}.DEFAULT_METHOD_WHITELIST | {{"POST"}})\n'
    )
    path = "src/http.py"
    files = {path: original, "outside.py": "def broken(:  # unowned source is not parsed"}
    description = analyze(files, (path,))
    assert description["evidence"] == [{"path": path, "sha256": digest(original)}]
    assert description["legacyCount"] == 2 and description["modernCount"] == 0
    locations = [(item["kind"], item["name"], item["line"]) for item in description["occurrences"]]
    assert locations == [
        ("retry-keyword", "method_whitelist", 4),
        ("retry-default-methods", "DEFAULT_METHOD_WHITELIST", 4),
    ]
    for occurrence in description["occurrences"]:
        assert original.encode()[occurrence["start"] : occurrence["end"]].decode() == occurrence["name"]
    assert not assertions(files, [path])
    result = transform(files, [path])
    target = original[: original.index("policy ")] + (
        f'policy = {retry}(total=6, allowed_methods={retry}.DEFAULT_ALLOWED_METHODS | {{"POST"}})\n'
    )
    assert result == {"base_hash": snapshot(files), "edits": [{"path": path, "content": target}]}
    candidate = {**files, path: target}
    assert assertions(candidate, [path])
    assert transform(candidate, [path]) == {"base_hash": snapshot(candidate), "edits": []}


def test_preserves_utf8_bom_crlf_tabs_and_unicode_before_both_byte_ranges():
    source = (
        "\ufefffrom urllib3.util.retry import Retry\r\n"
        "def make_retry():\r\n"
        '\tcomment = "🌿 café\u2028"; return Retry(method_whitelist = Retry.DEFAULT_METHOD_WHITELIST)\r\n'
    )
    candidate = source.replace("method_whitelist", "allowed_methods").replace(
        "DEFAULT_METHOD_WHITELIST", "DEFAULT_ALLOWED_METHODS"
    )
    files = {"retry.py": source}
    result = transform(files, ["retry.py"])
    assert result["edits"] == [{"path": "retry.py", "content": candidate}]
    assert assertions({"retry.py": candidate}, ["retry.py"])


def test_migrates_a_proven_equivalent_importerror_fallback_without_changing_imports():
    source = (
        "try:\n"
        "    from requests.packages.urllib3.poolmanager import PoolManager\n"
        "    from requests.packages.urllib3.util.retry import Retry as Policy\n"
        "except ImportError:\n"
        "    from urllib3.poolmanager import PoolManager\n"
        "    from urllib3.util.retry import Retry as Policy\n"
        "policy = Policy(method_whitelist=Policy.DEFAULT_METHOD_WHITELIST)\n"
    )
    files = {"retry.py": source}
    target = source.replace("method_whitelist", "allowed_methods").replace(
        "DEFAULT_METHOD_WHITELIST", "DEFAULT_ALLOWED_METHODS"
    )
    assert transform(files, files)["edits"] == [{"path": "retry.py", "content": target}]
    assert assertions({"retry.py": target}, files)


@pytest.mark.parametrize(
    "source,error",
    [
        (
            "if choice:\n    from urllib3.util import Retry\n"
            "else:\n    from custom import Retry\nRetry(method_whitelist=methods)\n",
            "Ambiguous.*binding",
        ),
        (
            "if choice:\n    from urllib3.util import Retry\nRetry(method_whitelist=methods)\n",
            "unconditional module-level import",
        ),
        (
            "try:\n    from requests.packages.urllib3.util import Retry\n"
            "except Exception:\n    from urllib3.util import Retry\nRetry(method_whitelist=methods)\n",
            "reassigned urllib3 Retry binding",
        ),
        (
            "try:\n    from requests.packages.urllib3.util import Retry\n"
            "except ImportError:\n    from urllib3.util import Retry\n"
            "else:\n    pass\nRetry(method_whitelist=methods)\n",
            "reassigned urllib3 Retry binding",
        ),
        (
            "from urllib3.util.retry import Retry\n"
            "def build(Retry):\n    return Retry(method_whitelist=methods)\n",
            "Unresolved urllib3 Retry reference",
        ),
        (
            "from urllib3.util.retry import Retry\nRetry = custom\nRetry(method_whitelist=methods)\n",
            "[Bb]inding|Unresolved",
        ),
        (
            "from urllib3.util.retry import Retry\nRetry(method_whitelist=methods)\nRetry = custom\n",
            "reassigned urllib3 Retry binding",
        ),
        (
            "from arbitrary_module import Retry\nRetry(method_whitelist=methods)\n",
            "Unresolved urllib3 Retry reference",
        ),
        (
            "from urllib3.util.retry import Retry\nclass CustomRetry(Retry):\n    pass\n"
            "CustomRetry(method_whitelist=methods)\n",
            "Custom urllib3 Retry subclasses",
        ),
        (
            "from urllib3.util.retry import Retry\nRetry(method_whitelist=methods, **more)\n",
            "Expanded arguments",
        ),
        (
            "from urllib3.util.retry import Retry\nRetry(*args, method_whitelist=methods)\n",
            "Expanded arguments",
        ),
        (
            "from urllib3.util.retry import Retry\nRetry(**{'method_whitelist': methods})\n",
            "Expanded arguments",
        ),
        (
            "from urllib3.util.retry import Retry\nRetry(1, 2, 3, 4, 5, 6, methods)\n",
            "Positional urllib3 Retry method selection",
        ),
        (
            "from urllib3.util.retry import Retry\nRetry(method_whitelist=methods, allowed_methods=other)\n",
            "Duplicate urllib3 Retry method-selection",
        ),
        (
            "from urllib3.util.retry import Retry\ngetattr(Retry, 'DEFAULT_METHOD_WHITELIST')\n",
            "Dynamic urllib3 Retry attribute access",
        ),
        (
            "from urllib3.util.retry import Retry\n"
            "from builtins import getattr as read\nread(Retry, field)\n",
            "Dynamic urllib3 Retry attribute access",
        ),
        (
            "from urllib3.util.retry import Retry\nread = getattr\nread(Retry, 'DEFAULT_METHOD_WHITELIST')\n",
            "Dynamic urllib3 Retry attribute access",
        ),
        (
            "from urllib3.util.retry import Retry\nvars(Retry)[field]\n",
            "Dynamic urllib3 Retry attribute access",
        ),
        (
            "from urllib3.util.retry import Retry\nRetry.__dict__[field]\n",
            "Dynamic urllib3 Retry attribute access",
        ),
        (
            "from urllib3.util.retry import Retry\nAlt = Retry\ngetattr(Alt, field)\n",
            "Assigning an alias",
        ),
        (
            "from urllib3.util.retry import Retry\nRetry.DEFAULT_METHOD_WHITELIST = methods\n",
            "Only reads",
        ),
        (
            "from urllib3.util.retry import Retry\nRetry.DEFAULT_METHOD_WHITELIST[0] = 'PATCH'\n",
            "Only reads",
        ),
        (
            "from urllib3.util.retry import Retry\nRetry.DEFAULT_METHOD_WHITELIST.update(methods)\n",
            "Only reads",
        ),
        (
            "from urllib3.util import retry\nretry.Retry = custom\nretry.Retry(method_whitelist=methods)\n",
            "Writing a urllib3 Retry binding",
        ),
        (
            "from urllib3.util.retry import Retry\npolicy = Retry(allowed_methods=methods)\n"
            "configured = policy.method_whitelist\n",
            "Legacy Retry instance attributes",
        ),
    ],
)
def test_unsupported_or_unresolved_legacy_use_fails_closed(source, error):
    files = {"retry.py": source}
    with pytest.raises(ValueError, match=error):
        transform(files, ["retry.py"])
    assert not assertions(files, ["retry.py"])


@pytest.mark.parametrize(
    "source",
    [
        '# method_whitelist\nmarker = "allowed_methods DEFAULT_ALLOWED_METHODS"\n',
        "from my_module import Retry\npolicy = Retry(allowed_methods=methods)\n",
        "from urllib3.util.retry import Retry\npolicy = Retry(total=4)\n",
        "from urllib3.util.retry import Retry\n",
    ],
)
def test_marker_or_wrong_constructor_is_not_a_successful_migration(source):
    files = {"retry.py": source}
    assert not assertions(files, ["retry.py"])
    assert analyze(files, ["retry.py"])["occurrences"] == []
    with pytest.raises(ValueError, match="No supported urllib3 Retry"):
        transform(files, ["retry.py"])


def test_partially_migrated_source_still_requires_its_remaining_legacy_identifier():
    source = (
        "from urllib3.util.retry import Retry\npolicy = Retry(allowed_methods=Retry.DEFAULT_METHOD_WHITELIST)"
    )
    files = {"retry.py": source}
    assert analyze(files, ["retry.py"])["modernCount"] == analyze(files, ["retry.py"])["legacyCount"] == 1
    assert not assertions(files, ["retry.py"])
    assert transform(files, ["retry.py"])["edits"] == [
        {"path": "retry.py", "content": source.replace("DEFAULT_METHOD_WHITELIST", "DEFAULT_ALLOWED_METHODS")}
    ]


def test_capability_identity_and_explicit_ownership_are_independent_of_repository():
    source = "from urllib3.util.retry import Retry\npolicy = Retry(method_whitelist=methods)\n"
    identity = capability_hash()
    assert CAPABILITY["id"] == "urllib3-retry-api-v1" and len(identity) == 64
    for path in ("first.py", "other/package/client.py"):
        files = {path: source}
        assert transform(files, [path])["edits"] == [
            {"path": path, "content": source.replace("method_whitelist", "allowed_methods")}
        ]
        assert capability_hash() == identity
    for paths in ([], ["missing.py"], ["first.py", "first.py"], "first.py", ["../first.py"], None):
        with pytest.raises(ValueError):
            transform({"first.py": source, "../first.py": source}, paths)


def test_declares_same_dependency_floor_in_all_owned_metadata_and_preserves_original_lines():
    setup = (
        "from setuptools import setup, find_packages\n"
        "setup(\n"
        "    name='example',\n"
        "    packages=find_packages(),\n"
        "    install_requires=[\n"
        "        # Keep in sync with requirements.txt.\n"
        "        'requests>=2.17.3',\n"
        "        'configparser>=0.3.5; python_version < \"3.6\"',  # Preserve comment\n"
        "    ],\n"
        ")\n"
    )
    requirements = "\ufeff# café\r\nrequests>=2.17.3 # actual import\r\n"
    files = {"requirements.txt": requirements, "setup.py": setup, "protected.py": "untouched"}
    paths = ["setup.py", "requirements.txt"]
    expected = {
        "requirements.txt": requirements + DEPENDENCY_FLOOR + "\r\n",
        "setup.py": setup.replace("    ],\n", f"        '{DEPENDENCY_FLOOR}',\n    ],\n"),
    }
    assert not dependency_assertions(files, paths)
    assert dependency_patch(files, paths) == {
        "base_hash": snapshot(files),
        "edits": [{"path": name, "content": content} for name, content in expected.items()],
    }
    candidate = {**files, **expected}
    assert dependency_assertions(candidate, paths)
    assert dependency_patch(candidate, paths) == {"base_hash": snapshot(candidate), "edits": []}


@pytest.mark.parametrize(
    "list_content,expected",
    [
        ("[]", "['{floor}']"),
        ('["requests>=2"]', '["requests>=2", "{floor}"]'),
        ('["requests>=2", ]', '["requests>=2", "{floor}", ]'),
        ("[\r\n\t'requests>=2' # comment\r\n]", "[\r\n\t'requests>=2', # comment\r\n\t'{floor}'\r\n]"),
        ("[\n  'requests'\n  # comment\n]", "[\n  'requests',\n  # comment\n  '{floor}'\n]"),
    ],
)
def test_appends_to_supported_setup_literal_list_layouts(list_content, expected):
    template = "\ufeffimport setuptools as tools\r\ntools.setup(name='x', install_requires={value})\r\n"
    # Keep each sample's newline dialect consistent. Mixed main-file newlines are out of scope here.
    if "\n" in list_content and "\r\n" not in list_content:
        template = template.replace("\r\n", "\n")
    source = template.format(value=list_content)
    candidate = template.format(value=expected.format(floor=DEPENDENCY_FLOOR))
    files = {"nested/setup.py": source}
    assert dependency_patch(files, files)["edits"] == [{"path": "nested/setup.py", "content": candidate}]
    assert dependency_assertions({"nested/setup.py": candidate}, files)


def test_preserves_existing_semantically_identical_requirements_and_final_newline_style():
    equivalent = "Urllib3 <3.0.0, >=1.26.7.0"
    files = {
        "requirements.txt": equivalent + " # verified range\n",
        "setup.py": f"from setuptools import setup as s\ns(install_requires=['{equivalent}'])\n",
    }
    assert dependency_assertions(files, files)
    assert dependency_patch(files, files)["edits"] == []
    files = {"requirements.txt": "requests>=2"}
    assert dependency_patch(files, files)["edits"] == [
        {"path": "requirements.txt", "content": "requests>=2\n" + DEPENDENCY_FLOOR}
    ]


@pytest.mark.parametrize(
    "value,error",
    [
        ("urllib3>=1.26,<3", "conflicts"),
        ("urllib3>=1.26.7,<2", "conflicts"),
        ("urllib3[secure]>=1.26.7,<3", "conflicts"),
        ("urllib3>=1.26.7,<3; python_version >= '3.6'", "conflicts"),
        ("urllib3 @ https://example.invalid/urllib3.whl", "conflicts"),
        ("urllib3>=1.26.7,<3\nURLLIB3<3.0,>=1.26.7", "Duplicate urllib3 declarations"),
        ("-r other.txt", "flat PEP 508"),
        ("--constraint constraints.txt", "flat PEP 508"),
        ("requests>=2\\\nurlib3", "flat PEP 508"),
    ],
)
def test_rejects_conflicting_duplicate_or_opaque_requirements(value, error):
    files = {"requirements.txt": value}
    with pytest.raises(ValueError, match=error):
        dependency_patch(files, files)
    assert not dependency_assertions(files, files)


@pytest.mark.parametrize(
    "source,error",
    [
        ("from setuptools import setup\nsetup(install_requires=deps)\n", "literal install_requires"),
        ("from setuptools import setup\nsetup(install_requires=[*extra])\n", "literal install_requires"),
        ("from setuptools import setup\nsetup(install_requires=['x'], **more)\n", "literal install_requires"),
        (
            "from setuptools import setup\nsetup(install_requires=['x', variable])\n",
            "literal install_requires",
        ),
        ("from setuptools import setup\nsetup(install_requires=['urllib3<3'])\n", "conflicts"),
        (
            "from setuptools import setup\n"
            "setup(install_requires=['urllib3>=1.26.7,<3', 'urllib3<3,>=1.26.7'])\n",
            "Duplicate urllib3 declarations",
        ),
        (
            "from setuptools import setup\nsetup(install_requires=[])\nsetup(install_requires=[])\n",
            "unambiguous",
        ),
        ("from setuptools import setup\nsetup = other\nsetup(install_requires=[])\n", "unambiguous"),
        (
            "import setuptools\nsetuptools.setup = other\nsetuptools.setup(install_requires=[])\n",
            "Reassigned setuptools.setup",
        ),
        ("from custom import setup\nsetup(install_requires=[])\n", "unambiguous"),
        ("from setuptools import setup\nif enabled:\n    setup(install_requires=[])\n", "unambiguous"),
        ("from setuptools import setup\nsetup(name='x')\n", "literal install_requires"),
    ],
)
def test_rejects_unsupported_setup_dependency_layouts(source, error):
    files = {"setup.py": source}
    with pytest.raises(ValueError, match=error):
        dependency_patch(files, files)
    assert not dependency_assertions(files, files)


def test_dependency_change_refuses_an_unknown_owned_metadata_format():
    files = {"pyproject.toml": '[project]\ndependencies = ["urllib3>=1.26.7,<3"]\n'}
    with pytest.raises(ValueError, match="Invalid or unreadable owned"):
        dependency_patch(files, files)
    assert not dependency_assertions(files, files)
