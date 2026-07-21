"""Fast structural validation of the mission configs.

Runs in seconds without building anything, so a broken config entry fails long
before the full build. This exists because Configs/config.json referenced
Missions/NamalsR for years while the directory was named Missions/NamalskR --
three missions silently never built, and nothing reported it.

    python3 -m escapebuild.checkconfigs [--repo PATH]
"""

import argparse
import os
import sys

from . import build as buildmod

ISLAND_FILES = (
    "WorldConfig.sqf",
    "VillageMarkers.sqf",
    "CommunicationCenterMarkers.sqf",
)


def check(repo: str) -> list:
    problems = []

    def fail(category, detail):
        problems.append((category, detail))

    data = buildmod.load_config(repo)

    islands = {i["name"]: i for i in data["Islands"]}
    mods = {m["name"]: m for m in data["Mods"]}

    for name, island in islands.items():
        path = os.path.join(repo, island["path"])
        if not os.path.isdir(path):
            fail("island-path-missing", "%s -> %s" % (name, island["path"]))
            continue
        for required in ISLAND_FILES:
            if not os.path.isfile(os.path.join(path, required)):
                fail("island-file-missing", "%s -> %s" % (name, required))

    for name, mod in mods.items():
        path = os.path.join(repo, mod["path"])
        if not os.path.isdir(path):
            fail("mod-path-missing", "%s -> %s" % (name, mod["path"]))
            continue
        # Case varies across mod folders (UnitClasses.sqf / Unitclasses.sqf).
        listing = {entry.lower() for entry in os.listdir(path)}
        if "unitclasses.sqf" not in listing:
            fail("mod-unitclasses-missing", name)

    seen = {}
    for mission in data["Missions"]:
        label = mission.get("name") or "<unnamed>"

        island = islands.get(mission.get("island"))
        if island is None:
            fail("mission-island-unknown",
                 "%s -> island %r" % (label, mission.get("island")))
        if mission.get("mod") not in mods:
            fail("mission-mod-unknown",
                 "%s -> mod %r" % (label, mission.get("mod")))

        sqm = mission.get("sqm")
        if not sqm:
            fail("mission-sqm-absent", label)
        elif not os.path.isfile(os.path.join(repo, "Missions", sqm, "mission.sqm")):
            fail("mission-sqm-missing", "%s -> Missions/%s/mission.sqm"
                 % (label, sqm))

        if island is not None:
            # Two missions writing the same pbo name on the same terrain means
            # one silently overwrites the other.
            key = (label.lower(), island.get("class", "").lower())
            if key in seen:
                fail("duplicate-output",
                     "%s.%s defined twice" % (label, island.get("class")))
            seen[key] = True

    return problems


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Validate Escape configs")
    parser.add_argument("--repo", default=os.getcwd())
    args = parser.parse_args(argv)

    repo = os.path.abspath(args.repo)
    problems = check(repo)

    if not problems:
        print("PASS  configs resolve to files on disk")
        return 0

    print("FAIL  %d config problem(s)\n" % len(problems))
    width = max(len(c) for c, _ in problems)
    for category, detail in problems:
        print("  %-*s  %s" % (width, category, detail))
    return 1


if __name__ == "__main__":
    sys.exit(main())
