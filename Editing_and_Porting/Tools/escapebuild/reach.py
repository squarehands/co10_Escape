"""Reachability and integrity analysis for the Escape SQF codebase.

Answers "can this function ever run?" -- which is not the same question as
"does anything grep for it". Four things make the naive answer wrong, and every
one of them was found the hard way by nearly deleting live code:

1. Functions are dispatched by *string name*. Chronos takes a name
   (["A3E_FNC_MilitaryTraffic"] call A3E_FNC_Chronos_Register), and per-mod
   UnitClasses.sqf selects base templates the same way (A3E_ComCenterTemplates
   = ["a3e_fnc_BuildComCenter_vn_us1", ...]). Scanning only Code/ reports every
   Vietnam and SPE template as dead when they are what Cam Lao Nam builds.
2. The tag prefix is load-bearing. fn_MilitaryTraffic.sqf exists under both
   Spawning/ (A3E_fnc_, live) and DRN/ (drn_fnc_, legacy).
3. functions/ace/ uses the ACE_fnc_ prefix and is entered through CBA event
   handlers and remoteExec string names.
4. functions.hpp declares the category "Searchleader" while the directory is
   "SearchLeader". Comparing paths literally drops every edge out of those
   functions and reports the whole live SearchLeader system as dead.

Usage:
    python3 -m escapebuild.reach --repo /repo            # full report
    python3 -m escapebuild.reach --repo /repo --check    # CI: fail on real bugs

--check fails only on unambiguous defects (a declaration whose file is missing,
a duplicate declaration that silently shadows another). "Unreachable" is
advisory: a declared function is still callable from the debug console, and
some are deliberate tooling.
"""

import argparse
import os
import re
import sys

SCAN_ROOTS = ["Code", "Mods", "Islands", "Factions", "Configs"]
SKIP_DIRS = (os.path.join("Code", "Revive"),)   # submodule, upstream's code

# Tooling that is unreferenced by design: invoked from the Eden editor or the
# debug console, never from mission code. Reported separately so it does not
# read as a deletion candidate.
INTENTIONALLY_UNREFERENCED = {
    "a3e_fnc_isotemplatestore": "exports a template from Eden",
}
# Same idea for files that are not declared at all. Their invocation is a
# comment in their own header, which comment-stripping removes, so they would
# otherwise be reported as safe to delete.
TOOLING_FILES = {
    "fn_checkunitclasses.sqf": "classname validation, run from the console",
}


def strip_comments(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return "\n".join(re.sub(r"//.*", "", line) for line in text.splitlines())


def load_sources(repo):
    out = {}
    for top in SCAN_ROOTS:
        root_dir = os.path.join(repo, top)
        if not os.path.isdir(root_dir):
            continue
        for root, _dirs, files in os.walk(root_dir):
            rel_root = os.path.relpath(root, repo)
            if os.sep + ".git" in root or rel_root.startswith(SKIP_DIRS):
                continue
            for name in files:
                if name.lower().endswith((".sqf", ".hpp", ".ext", ".sqm", ".json")):
                    path = os.path.join(root, name)
                    with open(path, encoding="utf-8", errors="replace") as fh:
                        out[os.path.relpath(path, repo)] = strip_comments(fh.read())
    return out


def parse_declarations(repo):
    """Return {(tag_lower, name_lower): info}, plus autorun keys and duplicates."""
    path = os.path.join(repo, "Code", "include", "functions.hpp")
    with open(path, encoding="utf-8", errors="replace") as fh:
        raw = fh.read()
    # Drop preprocessor lines: they carry unbalanced braces inside #ifndef.
    text = strip_comments("\n".join(l for l in raw.splitlines()
                                    if not l.strip().startswith("#")))

    decls, autorun, seen, duplicates = {}, set(), {}, []
    cat_file = {}
    depth = 0
    tag = cat = None
    current = None
    for line in text.splitlines():
        s = line.strip()
        m = re.match(r"class\s+(\w+)", s)
        if m:
            name = m.group(1)
            if depth == 1:
                tag = name
            elif depth == 2:
                cat = name
            elif depth == 3:
                key = (tag.lower(), name.lower())
                if key in seen:
                    duplicates.append((key, seen[key], (tag, cat, name)))
                seen[key] = (tag, cat, name)
                decls[key] = {"tag": tag, "cat": cat, "name": name}
                current = key
        fm = re.search(r'file\s*=\s*"([^"]+)"', s)
        if fm and cat:
            cat_file[(tag, cat)] = fm.group(1)
        if current and re.search(r"(preInit|postInit)\s*=\s*1", s):
            autorun.add(current)
        depth += line.count("{") - line.count("}")
        if depth <= 3:
            current = None

    for info in decls.values():
        base = cat_file.get((info["tag"], info["cat"]))
        if base:
            rel = os.path.join(base.replace("\\", os.sep),
                               "fn_%s.sqf" % info["name"])
        else:
            rel = os.path.join("Code", "functions", info["cat"],
                               "fn_%s.sqf" % info["name"])
        info["want"] = rel.replace("\\", "/").lower()
    return decls, autorun, duplicates


def analyse(repo):
    sources = load_sources(repo)
    decls, autorun, duplicates = parse_declarations(repo)

    # Resolve declared paths case-insensitively; the engine does not care about
    # case and the configs are inconsistent about it.
    by_lower = {k.replace("\\", "/").lower(): k for k in sources}
    for info in decls.values():
        info["real"] = by_lower.get(info["want"])

    def pattern(key):
        return re.compile(r"\b%s_fnc_%s\b" % (re.escape(key[0]), re.escape(key[1])),
                          re.I)

    refs = {}
    for key, info in decls.items():
        pat = pattern(key)
        refs[key] = [src for src, text in sources.items()
                     if src != info.get("real")
                     and not src.endswith("functions.hpp")
                     and pat.search(text)]

    # Entry points: autorun, or named anywhere outside Code/functions/ --
    # mission.sqm, description.ext, Scripts/, and crucially Mods/ and Islands/,
    # where templates are selected by string name.
    entry = set(autorun)
    for key, where in refs.items():
        if any(not w.replace("\\", "/").startswith("Code/functions/") for w in where):
            entry.add(key)

    reachable, stack = set(), list(entry)
    while stack:
        key = stack.pop()
        if key in reachable:
            continue
        reachable.add(key)
        real = decls[key].get("real")
        body = sources.get(real, "") if real else ""
        if not body:
            continue
        for other in decls:
            if other not in reachable and pattern(other).search(body):
                stack.append(other)

    declared_files = {i["real"] for i in decls.values() if i.get("real")}
    undeclared = []
    for root, _dirs, files in os.walk(os.path.join(repo, "Code", "functions")):
        for name in files:
            if name.lower().startswith("fn_") and name.lower().endswith(".sqf"):
                rel = os.path.relpath(os.path.join(root, name), repo)
                if rel not in declared_files:
                    # Loaded by path anywhere? Then it can still run.
                    by_path = any(name.lower() in text.lower()
                                  for src, text in sources.items() if src != rel)
                    undeclared.append((rel, by_path))

    return {
        "decls": decls, "refs": refs, "reachable": reachable,
        "duplicates": duplicates, "undeclared": undeclared,
        "missing": [k for k, i in decls.items() if not i.get("real")],
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="SQF reachability analysis")
    ap.add_argument("--repo", default=os.getcwd())
    ap.add_argument("--check", action="store_true",
                    help="exit non-zero on defects (missing files, duplicates)")
    args = ap.parse_args(argv)
    repo = os.path.abspath(args.repo)
    r = analyse(repo)
    decls, refs = r["decls"], r["refs"]

    print("declarations : %d" % len(decls))
    print("reachable    : %d" % len(r["reachable"]))

    print("\n=== DEFECT: declared but file missing (%d) ===" % len(r["missing"]))
    for key in sorted(r["missing"]):
        info = decls[key]
        print("  %s_fnc_%s  expected %s" % (info["tag"], info["name"], info["want"]))

    print("\n=== DEFECT: duplicate declaration, one shadows the other (%d) ==="
          % len(r["duplicates"]))
    for key, first, second in r["duplicates"]:
        print("  %s_fnc_%s  %s/%s and %s/%s"
              % (first[0], first[2], first[1], first[2], second[1], second[2]))

    cannot_run = [(rel, by_path) for rel, by_path in r["undeclared"]
                  if not by_path and os.path.basename(rel).lower() not in TOOLING_FILES]
    known_tools = [rel for rel, _ in r["undeclared"]
                   if os.path.basename(rel).lower() in TOOLING_FILES]
    print("\n=== CANNOT EXECUTE: no declaration, not loaded by path (%d) ==="
          % len(cannot_run))
    for rel, _ in sorted(cannot_run):
        print("  %s" % rel)

    by_path_only = [rel for rel, by_path in r["undeclared"] if by_path]
    if by_path_only:
        print("\n=== undeclared but loaded by path -- keep (%d) ===" % len(by_path_only))
        for rel in sorted(by_path_only):
            print("  %s" % rel)

    dead = sorted(set(decls) - r["reachable"])
    tooling = [k for k in dead
               if "%s_fnc_%s" % k in INTENTIONALLY_UNREFERENCED]
    dead = [k for k in dead if k not in tooling]
    print("\n=== NO STATIC CALLERS -- advisory, still console-callable (%d) ==="
          % len(dead))
    for key in dead:
        info = decls[key]
        via = refs[key]
        note = ("  <- only from unreachable: %s" % os.path.basename(via[0])) if via else ""
        print("  %-40s %s%s" % ("%s_fnc_%s" % (info["tag"], info["name"]),
                                info.get("real") or "<missing>", note))
    if tooling or known_tools:
        print("\n=== unreferenced by design -- do not delete (%d) ==="
              % (len(tooling) + len(known_tools)))
        for key in tooling:
            print("  %-40s %s" % ("%s_fnc_%s" % (decls[key]["tag"], decls[key]["name"]),
                                  INTENTIONALLY_UNREFERENCED["%s_fnc_%s" % key]))
        for rel in sorted(known_tools):
            print("  %-40s %s" % (os.path.basename(rel),
                                  TOOLING_FILES[os.path.basename(rel).lower()]))

    if args.check:
        defects = len(r["missing"]) + len(r["duplicates"])
        if defects:
            print("\nFAIL  %d defect(s)" % defects)
            return 1
        print("\nPASS  no declaration defects")
    return 0


if __name__ == "__main__":
    sys.exit(main())
