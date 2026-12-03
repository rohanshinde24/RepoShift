"""Networked image preparation only; unchanged baseline precedes the reviewed edit."""

import hashlib
import json
import shutil
from pathlib import Path

from runner import completed_tests, jar_receipt, maven

root = Path("/source")
original = (root / "pom.xml").read_text()
Path("/opt/reposhift/original-pom.xml").write_text(original)
expected = {}
artifacts = {}
# The completed immutable inventory is written after all preparation commands.
Path("/opt/reposhift/dependencies.json").write_text("{}")
for java in ("8", "17"):
    result = maven(root=root, java=java, offline=False)
    if result.returncode:
        raise RuntimeError("Unchanged Maven baseline failed on JDK " + java)
    expected[java] = completed_tests(root)
    artifacts[java] = jar_receipt(root)
Path("/opt/reposhift/original-tests.json").write_text(json.dumps(expected, sort_keys=True))
Path("/opt/reposhift/original-artifacts.json").write_text(json.dumps(artifacts, sort_keys=True))
old = """                <version>3.11.0</version>
                <configuration>
                    <source>1.8</source>
                    <target>1.8</target>"""
new = """                <version>3.13.0</version>
                <configuration>
                    <release>8</release>"""
assert original.count(old) == 1
(root / "pom.xml").write_text(original.replace(old, new))
for java in ("8", "17"):
    result = maven(root=root, java=java, offline=False)
    if result.returncode or completed_tests(root) != expected[java]:
        raise RuntimeError("Migration dependency preparation failed on JDK " + java)
inventory = {
    path.relative_to("/opt/m2").as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
    for path in sorted(Path("/opt/m2").rglob("*"))
    if path.is_file()
}
immutable = {name: value for name, value in inventory.items() if name.endswith((".jar", ".pom"))}
locked = json.loads(Path("/opt/reposhift/maven-artifacts.lock.json").read_text())
if immutable != locked:
    changed = sorted(name for name in set(immutable) | set(locked) if immutable.get(name) != locked.get(name))
    raise ValueError("Resolved Maven artifacts drifted from the reviewed lock: " + repr(changed))
Path("/opt/reposhift/dependencies.json").write_text(json.dumps(inventory, sort_keys=True))
shutil.rmtree(root)
