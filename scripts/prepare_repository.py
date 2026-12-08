"""Prepare a pinned repository image without running repository code on the host."""

import argparse
import shutil
import tempfile
from pathlib import Path

from reposhift.core import (
    OPAQUE_PREFIX,
    PROFILE_IDS,
    RETRY_PROFILE_IDS,
    command,
    git,
    profile_materials,
    recipe,
    recipe_root,
    snapshot,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=sorted(PROFILE_IDS))
    args = parser.parse_args()
    manifest = recipe(args.profile)
    with tempfile.TemporaryDirectory(prefix="reposhift-profile-") as temporary:
        context = Path(temporary)
        source = context / "source"
        source.mkdir()
        git(source, "init")
        git(
            source,
            "fetch",
            "--depth=1",
            "--no-tags",
            "--no-recurse-submodules",
            f"https://github.com/{manifest['source']['repository']}.git",
            manifest["source"]["commit"],
        )
        git(source, "checkout", "--detach", "FETCH_HEAD")
        if git(source, "rev-parse", "HEAD^{tree}") != manifest["source"]["tree"]:
            raise ValueError("Profile source tree differs")
        shutil.rmtree(source / ".git")
        images = manifest.get("imageBuilds", {manifest.get("runnerImage", ""): "Dockerfile"})
        inputs = set(images.values()) | set(manifest.get("buildInputs", ["runner.cjs"]))
        shared = set(manifest["sharedFiles"]) if args.profile in RETRY_PROFILE_IDS else set()
        materials = None
        build_args = []
        if shared:
            materials = profile_materials(args.profile)
            if shared & materials.keys():
                raise ValueError("Profile files may not shadow the shared Retry API runner")
            build_args = ["--build-arg", f"REPOSHIFT_PROFILE_HASH={snapshot(materials)}"]
            for name in shared:
                (context / name).write_bytes(materials[f"shared/{name}"].encode("utf-8"))
        for name in inputs - shared:
            if Path(name).name != name:
                raise ValueError("Build inputs must be trusted profile files")
            if materials is None:
                shutil.copyfile(recipe_root(args.profile) / name, context / name)
            else:
                content = materials.get(name)
                if content is None or content.startswith(OPAQUE_PREFIX):
                    raise ValueError("Retry API build inputs must be readable profile text")
                (context / name).write_bytes(content.encode("utf-8"))
        for tag, dockerfile in images.items():
            result = command(
                ["docker", "build", "-f", str(context / dockerfile), "-t", tag, *build_args, str(context)],
                timeout=600,
            )
            print(result["output"])
            if result["code"]:
                raise SystemExit(result["code"])
            print(command(["docker", "image", "inspect", tag, "--format", "{{.Id}}"])["output"])


if __name__ == "__main__":
    main()
