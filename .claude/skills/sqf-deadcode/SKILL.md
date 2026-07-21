---
name: sqf-deadcode
description: Analyse and safely remove dead SQF code in co10 Escape. Use when asked to find unused functions, delete dead or legacy code, clean up functions.hpp, judge whether a function or file is still reachable, or continue the DRN-to-Zones/Chronos migration. Encodes the dispatch traps that make naive grep-based reachability wrong here.
---

# Finding and removing dead SQF safely

Grep-based reachability is wrong in this codebase, in four specific ways that
have each nearly caused a live system to be deleted. Use `make reach`, which
accounts for all four, and follow the removal procedure below.

## Run the analysis

    make reach              # full report
    make reach CHECK=1      # CI mode: exit non-zero on declaration defects

The report has five sections, and the distinction between them is the whole
point:

| Section | Meaning | Safe to delete? |
|---|---|---|
| `DEFECT: declared but file missing` | `functions.hpp` names a function with no file; it silently never exists | Fix, don't delete |
| `DEFECT: duplicate declaration` | Two declarations, same tag and name; one shadows the other | Remove the shadowed one |
| `CANNOT EXECUTE` | Not declared, not loaded by path — `a3e_fnc_<name>` is never defined | **Yes** |
| `NO STATIC CALLERS` | Declared but nothing references it | **Advisory only** |
| `unreferenced by design` | Known tooling | No |

The load-bearing line: **a function that is not declared and not loaded by path
cannot execute**, so deleting it cannot change behaviour. A *declared* function
with no callers is still callable from the debug console, and several are
deliberate tooling. Treat that section as a list of questions for a maintainer,
not findings.

## Why naive analysis fails here

Do not re-derive these. Each one was found by nearly deleting working code.

1. **Dispatch by string name.** Chronos takes a name
   (`["A3E_FNC_MilitaryTraffic"] call A3E_FNC_Chronos_Register`), and per-mod
   `UnitClasses.sqf` selects base templates the same way
   (`A3E_ComCenterTemplates = ["a3e_fnc_BuildComCenter_vn_us1", ...]`).
   Scanning only `Code/` reports every Vietnam and SPE template as dead — they
   are exactly what Cam Lao Nam builds. Always scan `Mods/` and `Islands/`.
2. **The tag prefix is load-bearing.** `fn_MilitaryTraffic.sqf` exists under
   both `Spawning/` (`A3E_fnc_`, live, Chronos-registered) and `DRN/`
   (`drn_fnc_`, legacy). A tag-agnostic search cannot tell them apart.
3. **`functions/ace/` uses `ACE_fnc_`**, not `A3E_fnc_`, and is entered through
   a CBA event handler in `fn_initServer.sqf` plus `remoteExec` with string
   names. A search that only knows `a3e`/`drn` reports all four as dead.
4. **Category name vs directory name.** `functions.hpp` declares `Searchleader`
   while the directory is `SearchLeader`. Comparing paths literally drops every
   edge out of those functions and reports the whole live SearchLeader system as
   dead. Resolve paths case-insensitively.

Two more distinctions worth holding on to:

- Template variables are not uniform. `A3E_RoadblockTemplates` names
  *IsoTemplates* (`"rb_bis_rb1"` → `Code/templates/rb_bis_rb1.sqf`), while
  `A3E_PrisonTemplates` and `A3E_MotorPoolTemplates` name *functions*. Check
  which before concluding anything.
- `Code/Revive` is a submodule. Never modify or delete inside it.

## Removal procedure

1. **Record a baseline first** if one is stale: `make baseline-record`.
2. Delete files, and remove their `functions.hpp` declarations in the same
   change — a declaration pointing at a missing file breaks that function
   silently, and the build will not catch it.
3. Confirm no dangling references or declarations: `make reach CHECK=1`.
4. **Inspect the baseline diff before re-recording.** This is the actual safety
   net. The diff must list exactly the files you intended and nothing else:

       docker run --rm -v "$(pwd)":/repo -e ESCAPE_COMMIT="$(git rev-parse --short HEAD)" \
         -w /repo/Editing_and_Porting/Tools co10-escape-tools \
         -m escapebuild.baseline check --repo /repo --in /repo/.baselines/all.json \
         --max-report 100000 | awk '/^  /{print $1" "$NF}' | sort | uniq -c

   Every intended file should appear with a count of 2268 (all missions). An
   unexpected entry means the change reached further than intended.
5. Re-record the baseline and commit it with the change, so the tree and its
   baseline stay consistent.

## What the tooling cannot tell you

None of this proves the mission runs. Arma plus the relevant mods are needed for
that, and SOG Prairie Fire is a paid CDLC. A clean build and a clean baseline
diff prove the PBO is well-formed and that the change touched only what you
meant — not that the mission still works. In-game smoke-testing stays a human
step, and it is the only thing that would have caught deleting the ACE
integration.
