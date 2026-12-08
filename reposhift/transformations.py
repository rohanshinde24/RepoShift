"""Reviewed deterministic transformations return the same constrained patch format as models."""

import ast
import configparser
import json
import tomllib
from xml.etree import ElementTree

import libcst as cst
from libcst.metadata import MetadataWrapper, QualifiedNameProvider

from . import python_retry, retry_upgrade
from .core import RETRY_FAMILY, digest, snapshot

RETRY_ADAPTERS = {adapter.CAPABILITY["id"]: adapter for adapter in (python_retry, retry_upgrade)}


def requires_requests_alias_probe(source: str) -> bool:
    class Uses(cst.CSTVisitor):
        METADATA_DEPENDENCIES = (QualifiedNameProvider,)
        required = False

        def check(self, node):
            self.required |= any(
                name.name == "requests.packages.urllib3" or name.name.startswith("requests.packages.urllib3.")
                for name in self.get_metadata(QualifiedNameProvider, node, set())
            )

        visit_Name = check
        visit_Attribute = check

    uses = Uses()
    MetadataWrapper(cst.parse_module(source)).visit(uses)
    return uses.required


def maven_java8_release(files: dict, manifest: dict) -> dict:
    """A reviewed single-POM rule; unsupported layouts fail instead of broad XML rewriting."""
    if manifest.get("transformer") != "maven-java8-release":
        raise ValueError("Unsupported deterministic transformation")
    content = files["pom.xml"]
    if digest(content) == manifest["resultPomSha256"]:
        return {"base_hash": snapshot(files), "edits": []}
    if digest(content) != manifest["sourcePomSha256"]:
        raise ValueError("Maven POM differs from the reviewed input")
    if "<!DOCTYPE" in content.upper() or "<!ENTITY" in content.upper():
        raise ValueError("XML declarations are unsupported")
    namespace = {"m": "http://maven.apache.org/POM/4.0.0"}
    root = ElementTree.fromstring(content)
    plugins = [
        plugin
        for plugin in root.findall("m:build/m:plugins/m:plugin", namespace)
        if plugin.findtext("m:artifactId", namespaces=namespace) == "maven-compiler-plugin"
    ]
    if len(plugins) != 1 or plugins[0].findtext("m:version", namespaces=namespace) != "3.11.0":
        raise ValueError("Unsupported Maven compiler configuration")
    old = (
        "                <version>3.11.0</version>\n"
        "                <configuration>\n"
        "                    <source>1.8</source>\n"
        "                    <target>1.8</target>"
    )
    new = (
        "                <version>3.13.0</version>\n"
        "                <configuration>\n"
        "                    <release>8</release>"
    )
    if content.count(old) != 1 or digest(content.replace(old, new)) != manifest["resultPomSha256"]:
        raise ValueError("Unsupported Maven compiler layout")
    return {
        "base_hash": snapshot(files),
        "edits": [{"path": "pom.xml", "content": content.replace(old, new)}],
    }


def deterministic_patch(files: dict, manifest: dict) -> dict:
    if manifest.get("family") == RETRY_FAMILY:
        adapter = RETRY_ADAPTERS.get(manifest.get("transformer"))
        if adapter is None or manifest.get("capabilityHash") != adapter.capability_hash():
            raise ValueError("Unexpected Retry API capability identity")
        source_paths = manifest["sourcePaths"]
        if adapter is retry_upgrade and not isinstance(source_paths, (list, tuple)):
            raise ValueError("Retry upgrade requires explicit owned source paths")
        source = python_retry.transform(files, source_paths)
        if adapter is retry_upgrade and any(
            requires_requests_alias_probe(files[path]) for path in source_paths
        ):
            raise ValueError("Retry upgrade requires direct urllib3 imports")
        metadata = adapter.dependency_patch(files, manifest["dependencyFiles"])
        edits = sorted(source["edits"] + metadata["edits"], key=lambda edit: edit["path"])
        return {"base_hash": source["base_hash"], "edits": edits}
    if manifest.get("transformer") == "maven-java8-release":
        return maven_java8_release(files, manifest)
    return explicit_setuptools(files, manifest)


def build_system(manifest: dict) -> dict:
    return {"build-system": manifest["buildSystem"]}


def explicit_setuptools(files: dict, manifest: dict) -> dict:
    if manifest.get("transformer") != "explicit-setuptools-build":
        raise ValueError("Unsupported deterministic transformation")
    configuration = configparser.ConfigParser(interpolation=None)
    configuration.read_string(files["setup.cfg"])
    if configuration.get("metadata", "name") != manifest["packageName"]:
        raise ValueError("Package metadata precondition failed")
    module = ast.parse(files["setup.py"])
    if len(module.body) != 2:
        raise ValueError("Only the reviewed setuptools setup shim is supported")
    imported, statement = module.body
    if not (
        isinstance(imported, ast.ImportFrom)
        and imported.module == "setuptools"
        and imported.level == 0
        and len(imported.names) == 1
        and imported.names[0].name == "setup"
        and imported.names[0].asname is None
        and isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Call)
        and isinstance(statement.value.func, ast.Name)
        and statement.value.func.id == "setup"
        and not statement.value.args
        and len(statement.value.keywords) == 1
        and statement.value.keywords[0].arg == "name"
        and isinstance(statement.value.keywords[0].value, ast.Constant)
        and statement.value.keywords[0].value.value == manifest["packageName"]
    ):
        raise ValueError("Setuptools shim contains unsupported behavior")
    expected = build_system(manifest)
    if "pyproject.toml" in files:
        if tomllib.loads(files["pyproject.toml"]) == expected:
            return {"base_hash": snapshot(files), "edits": []}
        raise ValueError("Existing pyproject.toml must not be overwritten")
    section = expected["build-system"]
    content = (
        "[build-system]\n"
        f"requires = {json.dumps(section['requires'])}\n"
        f"build-backend = {json.dumps(section['build-backend'])}\n"
    )
    return {"base_hash": snapshot(files), "edits": [{"path": "pyproject.toml", "content": content}]}
