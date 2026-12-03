"""Prepare a pinned repository image without running repository code on the host."""

import argparse
import shutil
import tempfile
from pathlib import Path

from reposhift.core import PROFILE_IDS, command, git, recipe, recipe_root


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
        for name in inputs:
            if Path(name).name != name:
                raise ValueError("Build inputs must be trusted profile files")
            shutil.copyfile(recipe_root(args.profile) / name, context / name)
        for tag, dockerfile in images.items():
            result = command(
                ["docker", "build", "-f", str(context / dockerfile), "-t", tag, str(context)], timeout=600
            )
            print(result["output"])
            if result["code"]:
                raise SystemExit(result["code"])
            print(command(["docker", "image", "inspect", tag, "--format", "{{.Id}}"])["output"])


if __name__ == "__main__":
    main()
