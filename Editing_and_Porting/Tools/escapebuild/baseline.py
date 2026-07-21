"""Golden-master baselines for built missions.

Refactors that are meant to be behaviour-preserving (dead-code removal, config
deduplication) must reproduce byte-identical build output. This records a
per-file hash manifest for each mission so a later run can prove that, and can
show exactly which files moved when it doesn't.

    python3 -m escapebuild.baseline record --filter SOGPF --out baselines/sogpf.json
    python3 -m escapebuild.baseline check  --filter SOGPF --in  baselines/sogpf.json

The manifest hashes staged files rather than the .pbo so that a diff points at
the offending file instead of just reporting "the archive changed". The COMMIT
token is excluded because it legitimately changes every commit.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys

from . import build as buildmod

COMMIT_RE = re.compile(rb"[0-9a-f]{7,40}")


def _hash_tree(root: str, commit: str) -> dict:
    """Hash every staged file, neutralising the injected commit hash."""
    manifest = {}
    needle = commit.encode() if commit and commit != "unknown" else None
    for dirpath, _dirs, names in os.walk(root):
        for name in names:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            with open(full, "rb") as handle:
                data = handle.read()
            if needle:
                data = data.replace(needle, b"{COMMIT}")
            manifest[rel] = hashlib.sha256(data).hexdigest()
    return manifest


def _collect(repo: str, missions: list, data: dict, workdir: str) -> dict:
    version = data["replace"]["VERSION"]
    commit = buildmod.git_commit(repo)
    result = {}
    for mission in missions:
        try:
            staged = buildmod.stage(repo, data, mission, workdir, version, commit)
        except (KeyError, FileNotFoundError) as exc:
            result[mission.get("name", "?")] = {"__error__": str(exc)}
            continue
        key = os.path.basename(staged)
        result[key] = _hash_tree(staged, commit)
        shutil.rmtree(staged, ignore_errors=True)
    return result


def _compress(manifests: dict) -> dict:
    """Split into files shared by every mission plus per-mission deltas.

    Every mission embeds the same Code/ tree, so storing each one whole makes
    the baseline ~35x larger than it needs to be.
    """
    real = {k: v for k, v in manifests.items() if "__error__" not in v}
    common = {}
    if real:
        first = next(iter(real.values()))
        common = {
            rel: digest for rel, digest in first.items()
            if all(other.get(rel) == digest for other in real.values())
        }
    deltas = {}
    for name, manifest in manifests.items():
        if "__error__" in manifest:
            deltas[name] = manifest
            continue
        deltas[name] = {
            rel: digest for rel, digest in manifest.items()
            if common.get(rel) != digest
        }
    return {"common": common, "missions": deltas}


def _expand(stored: dict) -> dict:
    """Inverse of _compress."""
    if "missions" not in stored:
        return stored  # legacy flat format
    common = stored.get("common", {})
    out = {}
    for name, delta in stored["missions"].items():
        if "__error__" in delta:
            out[name] = delta
            continue
        merged = dict(common)
        merged.update(delta)
        out[name] = merged
    return out


def _select(data: dict, needle: str) -> list:
    if not needle:
        return data["Missions"]
    needle = needle.lower()
    return [
        m for m in data["Missions"]
        if needle in m.get("island", "").lower()
        or needle in m.get("mod", "").lower()
        or needle in (m.get("name") or "").lower()
        or needle in m.get("sqm", "").lower()
    ]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Golden-master build baselines")
    parser.add_argument("mode", choices=["record", "check"])
    parser.add_argument("--repo", default=os.getcwd())
    parser.add_argument("--filter", default=None)
    parser.add_argument("--out", dest="out_path", default=None)
    parser.add_argument("--in", dest="in_path", default=None)
    parser.add_argument("--work", default=None)
    parser.add_argument("--max-report", type=int, default=25)
    args = parser.parse_args(argv)

    repo = os.path.abspath(args.repo)
    data = buildmod.load_config(repo)
    missions = _select(data, args.filter)
    if not missions:
        print("no missions matched filter %r" % args.filter)
        return 1

    workdir = args.work or os.path.join(repo, ".baseline-tmp")
    os.makedirs(workdir, exist_ok=True)
    try:
        current = _collect(repo, missions, data, workdir)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    if args.mode == "record":
        path = args.out_path or "baseline.json"
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        stored = _compress(current)
        with open(path, "w") as handle:
            json.dump(stored, handle, indent=1, sort_keys=True)
        files = sum(len(v) for v in current.values())
        size = os.path.getsize(path)
        print("recorded %d mission(s), %d file hashes "
              "(%d shared + %d unique) -> %s [%.1f KB]"
              % (len(current), files, len(stored["common"]),
                 sum(len(v) for v in stored["missions"].values()),
                 path, size / 1024.0))
        return 0

    path = args.in_path or "baseline.json"
    with open(path) as handle:
        old = _expand(json.load(handle))

    problems = []
    skipped = 0
    for name in sorted(set(old) | set(current)):
        if name not in current:
            # A narrower --filter than the baseline was recorded with is a normal
            # workflow ("just check Cam Lao Nam"). Treating unselected missions as
            # deletions would make every filtered run fail and train people to
            # ignore failures. Only an unfiltered run can prove a mission is gone.
            if args.filter:
                skipped += 1
            else:
                problems.append(("MISSION REMOVED", name, ""))
            continue
        if name not in old:
            problems.append(("MISSION ADDED", name, ""))
            continue
        before, after = old[name], current[name]
        for rel in sorted(set(before) | set(after)):
            if rel not in after:
                problems.append(("removed", name, rel))
            elif rel not in before:
                problems.append(("added", name, rel))
            elif before[rel] != after[rel]:
                problems.append(("changed", name, rel))

    note = ("  (%d baseline mission(s) outside --filter not checked)" % skipped
            if skipped else "")
    if not problems:
        print("PASS  %d mission(s) byte-identical to baseline%s"
              % (len(current), note))
        return 0

    print("FAIL  %d difference(s) vs baseline%s\n" % (len(problems), note))
    for kind, name, rel in problems[:args.max_report]:
        print("  %-16s %s%s" % (kind, name, ("  ::  " + rel) if rel else ""))
    if len(problems) > args.max_report:
        print("  ... and %d more" % (len(problems) - args.max_report))
    return 1


if __name__ == "__main__":
    sys.exit(main())
