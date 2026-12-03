"""Trusted offline Maven profile; original test identities are frozen during preparation."""

import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

WORK = Path("/tmp/repository")
JAVA = {"8": "/opt/java8", "17": "/opt/java/openjdk"}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def run(arguments, root=WORK, java="17", capture=False):
    home = JAVA[java]
    environment = {
        **os.environ,
        "JAVA_HOME": home,
        "PATH": home + "/bin:" + os.environ["PATH"],
        "MAVEN_OPTS": "-Xmx384m -XX:ActiveProcessorCount=1",
        "MAVEN_CONFIG": "/tmp/maven",
    }
    return subprocess.run(
        arguments, cwd=root, env=environment, timeout=95, check=False, text=True, capture_output=capture
    )


def maven(root=WORK, java="17", goals=("clean", "package"), capture=False, offline=True):
    return run(
        ["mvn", "-B", "-ntp", *(["-o"] if offline else []), "-Dmaven.repo.local=/opt/m2", *goals],
        root=root,
        java=java,
        capture=capture,
    )


def completed_tests(root):
    reports = sorted((root / "target/surefire-reports").glob("TEST-*.xml"))
    if not reports:
        raise ValueError("Original upstream test reports are missing")
    entries = []
    totals = dict(tests=0, failures=0, errors=0, skipped=0)
    for path in reports:
        suite = ElementTree.parse(path).getroot()
        for key in totals:
            totals[key] += int(suite.get(key, 0))
        for case in suite.findall("testcase"):
            status = "skipped" if case.find("skipped") is not None else "passed"
            if case.find("failure") is not None or case.find("error") is not None:
                status = "failed"
            entries.append([case.attrib["classname"], case.attrib["name"], status])
    entries.sort()
    if totals != dict(tests=623, failures=0, errors=0, skipped=2) or len(entries) != 623:
        raise ValueError(f"Original upstream tests did not complete: {totals}")
    if len({tuple(entry[:2]) for entry in entries}) != len(entries):
        raise ValueError("Duplicate upstream test identities")
    return {"totals": totals, "cases": entries}


def jar_receipt(root):
    jar = root / "target/json-20240303.jar"
    classes, versions, resources = {}, {}, {}
    with zipfile.ZipFile(jar) as archive:
        names = [name for name in archive.namelist() if not name.endswith("/")]
        if len(names) != len(set(names)):
            raise ValueError("Duplicate JAR entries")
        embedded_pom = "META-INF/maven/org.json/json/pom.xml"
        if archive.read(embedded_pom) != (root / "pom.xml").read_bytes():
            raise ValueError("JAR does not contain the reviewed POM")
        for name in names:
            raw = archive.read(name)
            if name.endswith(".class"):
                if raw[:4] != b"\xca\xfe\xba\xbe":
                    raise ValueError("Invalid Java class")
                versions[name] = int.from_bytes(raw[6:8], "big")
                required = 53 if name == "META-INF/versions/9/module-info.class" else 52
                if versions[name] != required:
                    raise ValueError("Unexpected Java target version: " + name)
                classes[name] = sha(raw)
            elif name != embedded_pom:
                if name == "META-INF/MANIFEST.MF":
                    # Bnd's timestamp is packaging bookkeeping, not runtime metadata.
                    raw = "\n".join(
                        line
                        for line in raw.decode().splitlines()
                        if not line.startswith("Bnd-LastModified: ")
                    ).encode()
                resources[name] = sha(raw)
        api_names = [
            name[:-6].replace("/", ".") for name in sorted(classes) if not name.startswith("META-INF/")
        ]
    api = run(
        ["javap", "-protected", "-s", "-constants", "-classpath", str(jar), *api_names],
        root=root,
        capture=True,
    )
    if api.returncode or not api.stdout.strip():
        raise ValueError("JAR API inspection did not complete")
    return {
        "kind": "java-build-v1",
        "apiSha256": sha(api.stdout.encode()),
        "classes": classes,
        "classVersions": versions,
        "resources": resources,
        "jarEntries": sorted(names),
        "embeddedPomSha256": sha((root / "pom.xml").read_bytes()),
        "dependencyInventorySha256": sha(Path("/opt/reposhift/dependencies.json").read_bytes()),
    }


def main():
    phase = sys.argv[1]
    if phase not in {"build", "visible", "hidden"}:
        raise ValueError("Unknown Java profile phase")
    shutil.copytree("/input", WORK, ignore=shutil.ignore_patterns(".git", "target"))
    if phase == "visible":
        expected = json.loads(Path("/opt/reposhift/original-tests.json").read_text())
        artifacts = json.loads(Path("/opt/reposhift/original-artifacts.json").read_text())
        for java in JAVA:
            result = maven(java=java)
            if result.returncode:
                raise RuntimeError("Original Maven build/tests failed on JDK " + java)
            actual = completed_tests(WORK)
            if actual != expected[java]:
                raise ValueError("Original test identities/outcomes changed on JDK " + java)
            built = jar_receipt(WORK)
            for key in ("apiSha256", "classVersions", "resources", "jarEntries"):
                if built[key] != artifacts[java][key]:
                    raise ValueError("Original JAR API/resources changed on JDK " + java)
            print("REPOSHIFT_JAVA_TESTS:" + json.dumps({"jdk": java, **actual["totals"]}))
        return
    result = maven(goals=("clean", "package", "-DskipTests"))
    if result.returncode:
        raise RuntimeError("Maven packaging failed")
    receipt = jar_receipt(WORK)
    if phase == "build":
        print("REPOSHIFT_JAVA_RESULT:" + json.dumps(receipt))
        return
    nonce = secrets.token_hex(32)
    result = subprocess.run(
        [sys.executable, "/checks/check.py", str(WORK)],
        env={**os.environ, "REPOSHIFT_CHECK_NONCE": nonce},
        capture_output=True,
        text=True,
        timeout=95,
        check=False,
    )
    if result.returncode:
        raise RuntimeError("Independent Java artifact/API boundary verification failed")
    lines = result.stdout.splitlines()
    if len(lines) != 1 or json.loads(lines[0]) != {"kind": "java-check-complete", "nonce": nonce}:
        raise RuntimeError("Independent Java verification did not complete")


if __name__ == "__main__":
    main()
