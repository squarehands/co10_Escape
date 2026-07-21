# co10 Escape — working notes

## The build toolchain runs in Docker, not on the host

Never invoke `escapebuild`, `compile.py`, or `pack_addons.py` directly. Use the
Makefile, which runs everything in a container:

    make check-configs                 # seconds; validates configs, no build
    make list FILTER=Cam_Lao_Nam       # what would be built
    make build FILTER=Cam_Lao_Nam      # build those missions
    make baseline-record               # record golden-master hashes
    make baseline-check FILTER=SOGPF   # verify nothing changed
    make shell                         # interactive container

`FILTER` substring-matches island class, mod, or mission name; omit it for all
2268 mission/mod/terrain combinations (~3 minutes).

This is enforced by a PreToolUse hook (`.claude/hooks/no-host-toolchain.sh`).
The reason is not neatness: baselines are byte-comparisons, so a build from a
different Python version can silently invalidate a comparison rather than
failing loudly. Host builds and container builds have been verified identical,
and that only stays true if everyone uses the container.

## Golden-master baselines

Behaviour-preserving work — dead-code removal, config deduplication — must
reproduce byte-identical build output. Record a baseline before starting, then
`make baseline-check` to prove nothing moved. A failure names the exact mission
and file, so an intentional change shows up as a reviewable diff rather than a
silent regression.

Baselines live in `.baselines/all.json` and are committed. They store shared
files once plus per-mission deltas; storing each mission whole is ~23x larger.
`--filter` narrows a check to a subset; the run reports how many baseline
missions it skipped so a narrowed check never reads as full coverage.

CI runs three jobs on every push and PR (`.github/workflows/build.yml`): config
sanity (seconds), a full build of all combinations, and the baseline check.

## What cannot be verified here

The toolchain can prove a PBO is well-formed and its contents correct. It cannot
prove a mission *runs* — that needs Arma 3 plus the relevant mods (SOG Prairie
Fire is a paid CDLC). Classname validation against real mod configs has the same
constraint. In-game smoke-testing stays a human step.

## Build details worth knowing

- `{* COMMIT *}` is injected by the build, not stored in configs. Pass
  `ESCAPE_COMMIT` to override; the Makefile resolves it on the host because a
  git worktree's `.git` points outside the container mount.
- `Code/Revive` is a submodule and ships inside every PBO. Run
  `git submodule update --init --recursive` or it builds as an empty directory
  and every baseline check fails.
- Staging strips `.git`, `.gitignore`, `.gitmodules`, and `.gitattributes`. A
  submodule's `.git` file holds an absolute path to the superproject, so
  shipping it would make builds differ between a laptop and a CI runner.
- Mission PBOs are uncompressed archives packed by `escapebuild/pbo.py`. No
  `cpbo.exe`, and no Windows requirement.
- `EscapeCompiler.exe` remains the supported path for Windows contributors. The
  Python toolchain is the headless/CI path, not a replacement.

## Codebase context

The mission is mid-migration between two generations of code. `Code/functions/DRN/`
is Arma 2-era; `Zones`, `Chronos`, and `IsoTemplates` are the modern systems.
The `if(false)` block of disabled legacy calls in `fn_initServer.sqf` and the
17 functions only it reached have been removed; `DRN/` is now down to four
files that `Scripts/Escape/` still calls.

Two traps when judging whether something is dead:

- **Functions are dispatched by string name.** Chronos takes a name
  (`["A3E_FNC_MilitaryTraffic"] call A3E_FNC_Chronos_Register`), and per-mod
  `UnitClasses.sqf` selects base templates the same way
  (`A3E_ComCenterTemplates = ["a3e_fnc_BuildComCenter_vn_us1", ...]`). Grepping
  only `Code/` reports every Vietnam and SPE template as unused when they are
  what Cam Lao Nam actually builds.
- **The tag prefix matters.** `fn_MilitaryTraffic.sqf` exists under both
  `Spawning/` (`A3E_fnc_`, live, Chronos-registered) and `DRN/` (`drn_fnc_`,
  legacy). A tag-agnostic search keeps dead code alive forever, or worse,
  reports the live one as dead.
- **`functions/ace/` looks unreferenced and is not.** Those four functions use
  the `ACE_fnc_` prefix, not `A3E_fnc_`. `HandleUnconscious` is a CBA event
  handler registered in `fn_initServer.sqf`, and it reaches `CaptiveHandle`,
  `GroundHandler`, and `ATCam` through `remoteExec` with string names. A search
  that only knows the `a3e`/`drn` tags reports all four as dead.

- **Category name vs directory name.** `functions.hpp` declares the category
  `Searchleader` while the directory is `SearchLeader`. The engine does not
  care, but analysis on a case-sensitive filesystem silently loses every edge
  out of those functions and reports the whole live SearchLeader system as dead.

Note that the mission declares its own `ace` tag in `functions.hpp`, so these
compile to `ace_fnc_*` and share a namespace with the ACE3 mod. The current
names do not collide, but new functions added there could.

A useful dividing line when removing code: a function that is **not declared in
`functions.hpp` and not loaded by path cannot execute at all**, because
`a3e_fnc_<name>` is never defined — deleting it is safe. A function that *is*
declared but has no callers can still be invoked from the debug console, and
several such functions are deliberate tooling (`isoTemplateStore` exports
templates from Eden, `checkUnitClasses` validates classnames, the `Debug/`
functions drive the in-game debug view). Those want a maintainer's judgement,
not a reachability scan.
