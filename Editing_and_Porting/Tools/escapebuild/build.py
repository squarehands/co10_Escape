"""Headless Escape mission builder.

Mirrors what EscapeCompiler.exe produces, without the Windows dependency, so the
build can run in CI and so refactors can be checked against byte-for-byte
baselines. The GUI compiler remains the supported path for contributors.

Usage:
    python3 -m escapebuild.build --list
    python3 -m escapebuild.build --filter Cam_Lao_Nam --out ./Build
"""

import argparse
import json
import os
import shutil
import subprocess
import sys

from . import pbo


def load_config(repo_root: str) -> dict:
    with open(os.path.join(repo_root, "Configs", "config.json")) as handle:
        data = json.load(handle)
    for sub in data["Subconfigs"]:
        with open(os.path.join(repo_root, sub)) as handle:
            extra = json.load(handle)
        for key in ("Mods", "Islands", "Missions", "Addons"):
            data[key] = data.get(key, []) + extra.get(key, [])
    return data


def git_commit(repo_root: str) -> str:
    """EscapeCompiler.exe injects this via LibGit2Sharp; compile.py never did.

    ESCAPE_COMMIT takes precedence so containerised and CI builds do not need a
    working .git (git worktrees point outside the mount, and CI checkouts may be
    shallow). Falling back silently to "unknown" would change build output and
    break baseline comparisons, so the override matters.
    """
    env = os.environ.get("ESCAPE_COMMIT")
    if env:
        return env.strip()
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=repo_root, capture_output=True, text=True, check=True,
        )
        return out.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


# Never ship VCS metadata. Beyond being junk in a PBO, a submodule's .git file
# holds an absolute path to the superproject, which differs between a host
# checkout and a CI runner -- that alone would make builds unreproducible.
_VCS_NOISE = shutil.ignore_patterns(".git", ".gitignore", ".gitmodules",
                                    ".gitattributes")


def resolve(data: dict, mission: dict) -> tuple:
    mod = next((m for m in data["Mods"] if m["name"] == mission["mod"]), None)
    island = next((i for i in data["Islands"] if i["name"] == mission["island"]), None)
    if mod is None:
        raise KeyError("Mod not found: %s" % mission["mod"])
    if island is None:
        raise KeyError("Island not found: %s" % mission["island"])
    return mod, island


def stage(repo_root: str, data: dict, mission: dict, build_dir: str,
          version: str, commit: str) -> str:
    mod, island = resolve(data, mission)
    name = mission.get("name") or "%s_%s" % (data["Missionname"], mod["name"])
    target = os.path.join(build_dir, "%s.%s" % (name, island["class"]))

    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(os.path.join(repo_root, data["Code"]), target,
                    ignore=_VCS_NOISE)
    shutil.copytree(os.path.join(repo_root, island["path"]),
                    os.path.join(target, "Island"), ignore=_VCS_NOISE)
    shutil.copytree(os.path.join(repo_root, mod["path"]),
                    os.path.join(target, "Units"), ignore=_VCS_NOISE)
    shutil.copy(os.path.join(repo_root, "Missions", mission["sqm"], "mission.sqm"),
                os.path.join(target, "mission.sqm"))

    replace = dict(data["replace"])
    replace.update(mod.get("replace", {}))
    replace.update(island.get("replace", {}))
    replace.update(mission.get("replace", {}))
    replace["VERSION"] = version
    replace["RELEASE"] = "Mission"
    replace["COMMIT"] = commit
    replace["REQUIRE"] = "".join('"%s",' % r for r in mod.get("require", []))

    for root, _dirs, files in os.walk(target):
        for parsed in data["ParsedFiles"]:
            if parsed not in files:
                continue
            path = os.path.join(root, parsed)
            with open(path, encoding="utf-8", errors="surrogateescape") as handle:
                text = handle.read()
            for key, value in replace.items():
                text = text.replace("{* %s *}" % key, value)
            with open(path, "w", encoding="utf-8", errors="surrogateescape") as handle:
                handle.write(text)
    return target


def unreplaced_tokens(staged_dir: str) -> list:
    import re
    pattern = re.compile(r"\{\*\s*([A-Z_][A-Z0-9_]*)\s*\*\}")
    found = set()
    for root, _dirs, files in os.walk(staged_dir):
        for name in files:
            if not name.lower().endswith((".sqf", ".hpp", ".ext", ".sqm", ".html")):
                continue
            path = os.path.join(root, name)
            with open(path, encoding="utf-8", errors="ignore") as handle:
                for match in pattern.finditer(handle.read()):
                    found.add(match.group(1))
    return sorted(found)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Headless Escape builder")
    parser.add_argument("--repo", default=os.getcwd())
    parser.add_argument("--out", default="./Build")
    parser.add_argument("--filter", default=None,
                        help="Substring match on island class, mod, or mission name")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--keep-staged", action="store_true")
    args = parser.parse_args(argv)

    repo = os.path.abspath(args.repo)
    data = load_config(repo)
    missions = data["Missions"]

    if args.filter:
        needle = args.filter.lower()
        missions = [
            m for m in missions
            if needle in m.get("island", "").lower()
            or needle in m.get("mod", "").lower()
            or needle in (m.get("name") or "").lower()
            or needle in m.get("sqm", "").lower()
        ]

    if args.list:
        for m in missions:
            print("%-52s %s" % (m.get("name", "?"), m.get("island", "?")))
        print("total: %d" % len(missions))
        return 0

    version = data["replace"]["VERSION"]
    commit = git_commit(repo)
    staged_root = os.path.join(args.out, "missionfiles")
    os.makedirs(staged_root, exist_ok=True)

    failures = 0
    for mission in missions:
        try:
            staged = stage(repo, data, mission, staged_root, version, commit)
        except (KeyError, FileNotFoundError) as exc:
            print("FAIL  %s: %s" % (mission.get("name", "?"), exc))
            failures += 1
            continue

        leftover = unreplaced_tokens(staged)
        out_pbo = staged + ".pbo"
        size = pbo.pack(staged, out_pbo, prefix=os.path.basename(staged))
        status = "ok" if not leftover else "unreplaced=%s" % ",".join(leftover)
        print("%-58s %9d bytes  %s" % (os.path.basename(out_pbo), size, status))
        if leftover:
            failures += 1
        if not args.keep_staged:
            shutil.rmtree(staged, ignore_errors=True)

    print("\n%d mission(s), %d problem(s)" % (len(missions), failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
