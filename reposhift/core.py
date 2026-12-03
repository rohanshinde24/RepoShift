import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = {".git", "node_modules", "dist", ".venv", "__pycache__"}
LEGACY_RECIPES = {"sdk-options", "fs-promises", "sdk-wrapper", "fs-settings"}
V2_ROOT = ROOT / "benchmarks" / "v2"
V3_ROOT = ROOT / "benchmarks" / "v3"
V4_ROOT = ROOT / "benchmarks" / "v4"
V5_ROOT = ROOT / "benchmarks" / "v5"
PROBE_ROOT = ROOT / "benchmarks" / "probes"
PROFILE_IDS = {"fdir-fs-promises", "itsdangerous-pep517", "json-java-release"}
OPAQUE_PREFIX = "__REPOSHIFT_OPAQUE_SHA256__:"


def digest(value: bytes | str) -> str:
    if isinstance(value, str):
        value = value.encode()
    return hashlib.sha256(value).hexdigest()


def tree(root: Path) -> dict[str, str]:
    result = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if any(part in SKIP for part in relative.parts):
            continue
        if path.is_symlink():
            raise ValueError("Symlinks are forbidden")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError("Unsupported file")
        raw = path.read_bytes()
        if len(raw) > 256000:
            result[relative.as_posix()] = OPAQUE_PREFIX + digest(raw)
            continue
        try:
            content = raw.decode("utf-8")
            if "\0" in content:
                raise UnicodeError("Binary file")
        except UnicodeError:
            # Binary assets remain in the checkout and snapshot, never in editable source.
            content = OPAQUE_PREFIX + digest(raw)
        else:
            if content.startswith(OPAQUE_PREFIX):
                raise ValueError("Reserved snapshot marker in text file")
        result[relative.as_posix()] = content
    return result


def snapshot(files: dict[str, str]) -> str:
    return digest(json.dumps(sorted(files.items()), ensure_ascii=False, separators=(",", ":")))


def atomic_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{uuid.uuid4().hex}.tmp")
    temporary.write_text(json.dumps(data, indent=2, default=str))
    temporary.replace(path)


def command(argv: list[str], cwd: Path | None = None, timeout: int = 120, guard=None) -> dict:
    # A file avoids pipe deadlocks while the coordinator polls cancellation.
    with tempfile.TemporaryFile() as output:
        if guard:
            guard()
        process = subprocess.Popen(argv, cwd=cwd, stdout=output, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + timeout
        try:
            while process.poll() is None:
                if guard:
                    guard()
                if time.monotonic() >= deadline:
                    raise subprocess.TimeoutExpired(argv, timeout)
                time.sleep(0.1)
            if guard:
                guard()
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
        output.seek(0, 2)
        output.seek(max(0, output.tell() - 64000))
        return {"code": process.returncode, "output": output.read().decode(errors="replace")}


def git(cwd: Path, *args: str) -> str:
    env = dict(os.environ)
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if result.returncode:
        raise RuntimeError((result.stdout + result.stderr)[-64000:])
    return result.stdout.strip()


def recipe_root(recipe_id: str) -> Path:
    if recipe_id in PROFILE_IDS:
        return ROOT / "profiles" / recipe_id
    if recipe_id in LEGACY_RECIPES:
        return ROOT / "fixtures" / recipe_id
    if re.fullmatch(r"[a-z][a-z0-9-]{0,63}", recipe_id):
        for suite_root in (V2_ROOT, V3_ROOT, V4_ROOT, V5_ROOT):
            catalog_path = suite_root / "manifest.json"
            if catalog_path.exists():
                catalog = json.loads(catalog_path.read_text())
                if recipe_id in catalog.get("tasks", {}):
                    return suite_root / "tasks" / recipe_id
    raise ValueError("Unsupported recipe")


def recipe(recipe_id: str) -> dict:
    root = recipe_root(recipe_id)
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest["id"] != recipe_id:
        raise ValueError("Recipe ID does not match its directory")
    if recipe_id in PROFILE_IDS:
        if manifest.get("kind") != "repository-profile":
            raise ValueError("Invalid repository profile")
    elif recipe_id in {"sdk-wrapper", "fs-settings"}:
        expected = json.loads((ROOT / "benchmarks/v1/manifest.json").read_text())["tasks"][recipe_id]
        found = {}
        for folder in ("base", "reference"):
            for name in tree(root / folder):
                found[f"{folder}/{name}"] = digest((root / folder / name).read_bytes())
        for name in ("manifest.json", "visible.cjs", "hidden.cjs"):
            found[name] = digest((root / name).read_bytes())
        if found != expected:
            raise ValueError("Frozen fixture changed")
    elif recipe_id not in LEGACY_RECIPES:
        catalog = json.loads((root.parent.parent / "manifest.json").read_text())
        expected = catalog["tasks"][recipe_id]
        found = {
            path.relative_to(root).as_posix(): digest(path.read_bytes())
            for path in root.rglob("*")
            if path.is_file()
        }
        if found != expected["files"] or manifest["split"] != expected["split"]:
            raise ValueError("Frozen benchmark task changed")
    return manifest


def probe_path(recipe_id: str) -> Path | None:
    manifest = recipe(recipe_id)
    if recipe_id in PROFILE_IDS:
        return None
    suite_root = recipe_root(recipe_id).parent.parent
    probe_root = suite_root / "probes" if suite_root in {V4_ROOT, V5_ROOT} else PROBE_ROOT
    probe_manifest_path = probe_root / "manifest.json"
    if not probe_manifest_path.exists():
        if recipe_id not in LEGACY_RECIPES:
            raise ValueError("Regression probe catalog is missing")
        return None
    catalog = json.loads(probe_manifest_path.read_text())
    archetype = manifest.get("archetype")
    expected = catalog.get("probes", {}).get(archetype)
    if expected is None:
        if recipe_id not in LEGACY_RECIPES:
            raise ValueError("Regression probe is missing")
        return None
    path = probe_root / f"{archetype}.cjs"
    if not path.is_file() or digest(path.read_bytes()) != expected:
        raise ValueError("Frozen regression probe changed")
    return path


def validate_source(source: dict) -> None:
    repository, base_ref = source.get("repository"), source.get("baseRef")
    if source.get("provider") == "deterministic" and not recipe(source["recipe"]).get("transformer"):
        raise ValueError("This recipe has no reviewed deterministic transformation")
    if source.get("publish"):
        if source.get("recipe") not in PROFILE_IDS:
            raise ValueError("Repository publication requires a trusted repository profile")
        if not repository or not base_ref:
            raise ValueError("Publication requires an explicit repository and pinned source commit")
        if not re.fullmatch(
            r"[-\w.]+/[-\w.]+", os.getenv("REPOSHIFT_GITHUB_REPOSITORY", "")
        ) or not os.getenv("GITHUB_TOKEN"):
            raise ValueError("Configure an authorized publication repository and token before submitting")
    if source.get("recipe") in PROFILE_IDS:
        manifest = recipe(source["recipe"])
        if manifest.get("transformer") and source.get("goal"):
            raise ValueError("Deterministic profiles use a fixed reviewed objective")
        if source.get("provider") and source["provider"] not in manifest.get(
            "providers", ["reference", "ollama", "azure"]
        ):
            raise ValueError("Provider is not supported by this repository profile")
        expected = manifest["source"]
        if repository != expected["repository"] or base_ref != expected["commit"]:
            raise ValueError("Repository profile requires its pinned source repository and commit")
        return
    if not repository and not base_ref:
        return
    allowed = os.getenv("REPOSHIFT_ALLOWED_REPOSITORIES", "").split(",")
    if (
        not isinstance(repository, str)
        or not re.fullmatch(r"[-\w.]+/[-\w.]+", repository)
        or repository not in allowed
        or not isinstance(base_ref, str)
        or not re.fullmatch(r"[0-9a-f]{40}", base_ref)
    ):
        raise ValueError("Source requires an allowlisted owner/repo and immutable SHA")


def prepare_source(source: dict, manifest: dict, checkout: Path) -> None:
    validate_source(source)
    repository, base_ref = source.get("repository"), source.get("baseRef")
    if not repository:
        shutil.copytree(recipe_root(manifest["id"]) / "base", checkout, dirs_exist_ok=True)
        return
    git(checkout, "init", "-b", "main")
    git(
        checkout,
        "-c",
        "protocol.file.allow=never",
        "fetch",
        "--depth=1",
        "--no-tags",
        "--no-recurse-submodules",
        f"https://github.com/{repository}.git",
        base_ref,
    )
    git(checkout, "checkout", "--detach", "FETCH_HEAD")
    if git(checkout, "rev-parse", "HEAD") != base_ref:
        raise ValueError("Fetched commit differs from requested source")
    if manifest.get("kind") == "repository-profile":
        if git(checkout, "rev-parse", "HEAD^{tree}") != manifest["source"]["tree"]:
            raise ValueError("Repository profile source tree differs")
    files = tree(checkout)
    if any(
        name not in files and name not in manifest.get("allowedNewFiles", [])
        for name in manifest["allowedFiles"]
    ):
        raise ValueError("Recipe source files are missing")
    validate_reference_source(source, manifest, files)


def validate_reference_source(source: dict, manifest: dict, files: dict[str, str]) -> None:
    if source.get("repository") and source.get("provider") == "reference":
        if manifest.get("kind") == "repository-profile":
            if source.get("baseRef") != manifest["source"]["commit"]:
                raise ValueError("Reference provider requires the pinned profile source")
            return
        if files != tree(recipe_root(manifest["id"]) / "base"):
            raise ValueError("Reference provider requires an exact frozen base repository")


def apply_patch(root: Path, patch: dict, allowed: list[str], allowed_new=()) -> None:
    if not isinstance(patch, dict) or set(patch) != {"base_hash", "edits"}:
        raise ValueError("Invalid patch schema")
    if root.is_symlink():
        raise ValueError("Forbidden symlink root")
    before = tree(root)
    if patch["base_hash"] != snapshot(before):
        raise ValueError("Stale patch")
    edits = patch["edits"]
    if not isinstance(edits, list) or len(edits) > 20:
        raise ValueError("Invalid edits")
    seen = set()
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) != {"path", "content"}:
            raise ValueError("Invalid edit")
        name, content = edit["path"], edit["content"]
        if (
            not isinstance(name, str)
            or not isinstance(content, str)
            or "\0" in content
            or content.startswith(OPAQUE_PREFIX)
            or (name in before and before[name].startswith(OPAQUE_PREFIX))
            or len(content) > 64000
            or name not in allowed
            or (name not in before and name not in allowed_new)
            or name in seen
            or Path(name).is_absolute()
            or Path(name).as_posix() != name
            or "\\" in name
            or any(part in SKIP or part == ".." for part in Path(name).parts)
            or (name in before and not (root / name).is_file())
            or (name not in before and (root / name).exists())
            or (root / name).is_symlink()
            or any(
                parent.is_symlink() or not parent.is_dir()
                for parent in (root / name).parents
                if parent != root and root in parent.parents
            )
            or not (root / name).parent.is_dir()
        ):
            raise ValueError(f"Forbidden file: {name}")
        seen.add(name)
    for edit in edits:
        target = root / edit["path"]
        if edit["path"] in before:
            target.write_text(edit["content"])
        else:
            descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(edit["content"])


def resolve_image(recipe_id: str | None = None) -> str | dict:
    if recipe_id in PROFILE_IDS and (images := recipe(recipe_id).get("runnerImages")):
        resolved = {}
        for name in set(images.values()):
            result = command(["docker", "image", "inspect", name, "--format", "{{.Id}}"])
            if result["code"] or not re.fullmatch(r"sha256:[0-9a-f]{64}", result["output"].strip()):
                raise RuntimeError("Prepare all repository-profile runner images first")
            resolved[name] = result["output"].strip()
        return {phase: resolved[name] for phase, name in images.items()}
    name = (
        recipe(recipe_id)["runnerImage"]
        if recipe_id in PROFILE_IDS
        else os.getenv("REPOSHIFT_RUNNER_IMAGE", "reposhift-runner:dev")
    )
    result = command(["docker", "image", "inspect", name, "--format", "{{.Id}}"])
    if result["code"] or not result["output"].strip().startswith("sha256:"):
        raise RuntimeError("Build the RepoShift runner image first")
    return result["output"].strip()


def check(root: Path, recipe_id: str, phase: str, image: str | dict, guard=None) -> dict:
    if isinstance(image, dict):
        image = image[phase]
    name = f"reposhift-{uuid.uuid4()}"
    args = [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--pids-limit",
        "64",
        "--memory",
        "512m",
        "--cpus",
        "1",
        "--user",
        "1000:1000",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=128m",
        "--mount",
        f"type=bind,source={root.resolve()},target=/input,readonly",
    ]
    if recipe_id in PROFILE_IDS:
        args[args.index("512m")] = "1g"
        args[args.index("64")] = "128"
        # npm executes locked build tools from its disposable dependency copy.
        executable = recipe(recipe_id)["family"] == "fs-repository-promises"
        args[args.index("/tmp:rw,noexec,nosuid,size=128m")] = (
            f"/tmp:rw,{'exec' if executable else 'noexec'},nosuid,size=512m"
        )
        if phase == "hidden":
            hidden = recipe(recipe_id).get("hiddenFile", "hidden.cjs")
            args += [
                "--mount",
                f"type=bind,source={recipe_root(recipe_id) / hidden},"
                f"target=/checks/check{Path(hidden).suffix},readonly",
            ]
    if phase != "build" and recipe_id not in PROFILE_IDS:
        fixture = probe_path(recipe_id) if phase == "probe" else recipe_root(recipe_id) / f"{phase}.cjs"
        if fixture is None:
            raise ValueError("Recipe has no regression probe")
        args += ["--mount", f"type=bind,source={fixture},target=/checks/check.cjs,readonly"]
    started = time.monotonic_ns()
    try:
        result = command(args + [image, phase], **({"guard": guard} if guard else {}))
    finally:
        command(["docker", "rm", "-f", name], timeout=15)
    result["durationMs"] = (time.monotonic_ns() - started) // 1_000_000
    return result
