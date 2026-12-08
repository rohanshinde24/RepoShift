import pytest

from reposhift import python_retry, retry_upgrade
from reposhift.core import snapshot

FLOOR = "urllib3>=1.26.7,<3"


@pytest.mark.parametrize(
    "old,new",
    [
        ("urllib3==1.25.11", FLOOR),
        ("urllib3>=1.21.1,<1.27", FLOOR),
        ("urllib3", FLOOR),
        ("Urllib3 (>=1.21.1, <2, != 1.26.12, !=2.0.*)", "Urllib3 >=1.26.7,<3,!= 1.26.12,!=2.0.*"),
    ],
)
def test_upgrades_one_declaration_and_applies_only_once(old, new):
    original = f"\ufeff# café 🍃\r\nrequests>=2.31.0\r\n\t{old}  # pin policy\r\nidna==3.6"
    expected = original.replace(old, new)
    files = {"requirements.txt": original, "untouched.py": "# unrelated"}
    edits = retry_upgrade.dependency_patch(files, ["requirements.txt"])
    assert edits == {
        "base_hash": snapshot(files),
        "edits": [{"path": "requirements.txt", "content": expected}],
    }
    candidate = {**files, "requirements.txt": expected}
    assert retry_upgrade.dependency_patch(candidate, ["requirements.txt"]) == {
        "base_hash": snapshot(candidate),
        "edits": [],
    }


def test_preserves_literal_quote_prefix_comment_and_utf8_bytes_in_setup():
    source = (
        "\ufefffrom setuptools import setup as configure\r\n"
        'configure(name="café 🌿", install_requires=[\r\n'
        "\t'requests>=2.31.0',\r\n"
        '\tR" Urllib3 <2, !=1.26.9 ",  # preserve this comment\r\n'
        '\t"charset-normalizer==3.3.2",\r\n'
        "])\r\n"
    )
    expected = source.replace("Urllib3 <2, !=1.26.9", "Urllib3 >=1.26.7,<3,!=1.26.9")
    files = {"setup.py": source}
    assert retry_upgrade.dependency_patch(files, files)["edits"] == [
        {"path": "setup.py", "content": expected}
    ]


def test_inserts_missing_dependency_with_the_existing_adapter_byte_behavior():
    files = {
        "requirements.txt": "# dependencies\r\nrequests\r\n",
        "setup.py": "import setuptools\nsetuptools.setup(install_requires=['requests'])\n",
    }
    assert retry_upgrade.dependency_patch(files, files) == python_retry.dependency_patch(files, files)


def test_compiles_both_root_authorities_atomically_without_changing_unowned_files():
    files = {
        "setup.py": "from setuptools import setup\nsetup(install_requires=['urllib3>=1.22,!=2.0.*'])\n",
        "requirements.txt": "urllib3==1.25.11\n",
        "fixtures/requirements.txt": "urllib3==1.1\n",
    }
    patch = retry_upgrade.dependency_patch(files, ["setup.py", "requirements.txt"])
    assert patch == {
        "base_hash": snapshot(files),
        "edits": [
            {"path": "requirements.txt", "content": FLOOR + "\n"},
            {"path": "setup.py", "content": files["setup.py"].replace("urllib3>=1.22", FLOOR)},
        ],
    }
    assert (
        retry_upgrade.dependency_patch(
            {**files, "requirements.txt": "Urllib3 <3.0, >=1.26.7.0"}, ["requirements.txt"]
        )["edits"]
        == []
    )


@pytest.mark.parametrize(
    "declaration,diagnostic",
    [
        ("urllib3[secure]<2", "extras, markers and direct references"),
        ('urllib3<2; python_version < "3.12"', "extras, markers and direct references"),
        ("urllib3 @ https://example.invalid/package.whl", "extras, markers and direct references"),
        ("urllib3~=1.26", "ordinary stable"),
        ("urllib3===1.26.0", "ordinary stable"),
        ("urllib3==2.0rc1", "ordinary stable"),
        ("urllib3>1.26.dev1", "ordinary stable"),
        ("urllib3==1.26.*", "one pin or one bound"),
        ("urllib3==1.26.18,!=1.26.18", "contradictory exact"),
        ("urllib3>=1.21.1,<2,!=2.2.3", "blocks the frozen"),
        ("urllib3>=1.21.1,<2,!=1.26.*", "blocks the frozen"),
        ("urllib3<2\nUrllib3>=1.2", "Duplicate urllib3"),
        ("urllib3<2\n-r other.txt", "flat PEP 508"),
    ],
)
def test_rejects_unsupported_or_excluded_policy(declaration, diagnostic):
    files = {"requirements.txt": declaration}
    with pytest.raises(ValueError, match=diagnostic):
        retry_upgrade.dependency_patch(files, files)


@pytest.mark.parametrize(
    "values,diagnostic",
    [
        ("['urllib3<2', 'urllib3>=1']", "Duplicate urllib3"),
        ("['urllib3\\x3c2']", "Escaped or multiline"),
        ("computed", "literal install_requires"),
    ],
)
def test_rejects_ambiguous_or_nonliteral_setup_edits(values, diagnostic):
    files = {"setup.py": f"from setuptools import setup\nsetup(install_requires={values})\n"}
    with pytest.raises(ValueError, match=diagnostic):
        retry_upgrade.dependency_patch(files, files)


def test_v2_identity_is_distinct_and_v1_remains_unchanged():
    assert retry_upgrade.CAPABILITY["id"] == "urllib3-retry-upgrade-v2"
    assert retry_upgrade.CAPABILITY["version"] == 2
    assert retry_upgrade.capability_hash() != python_retry.capability_hash()
    assert (
        python_retry.capability_hash() == "86ce423088cba303573252121abea2921b322b106a112a55cf1ac0962ba3f3c9"
    )
    with pytest.raises(ValueError, match="root dependency metadata"):
        retry_upgrade.dependency_patch({"nested/requirements.txt": "urllib3<2"}, ["nested/requirements.txt"])
