# co10 Escape — working notes

## The build toolchain runs in Docker, not on the host

Never invoke `escapebuild`, `compile.py`, or `pack_addons.py` directly. Use the
Makefile, which runs everything in a container:

    make check-configs                 # seconds; validates configs, no build
    make reach                         # SQF reachability + declaration defects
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

CI runs three jobs on every push and PR (`.github/workflows/build.yml`): a fast
sanity job (config resolution plus `functions.hpp` declaration defects), a full
build of all combinations, and the baseline check.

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
functions only it reached have been removed; `DRN/` is now down to four files
that `Scripts/Escape/` still calls.

Judging whether SQF is dead here is genuinely tricky: functions are dispatched
by string name (Chronos, and per-mod template selection), the `a3e_`/`drn_`/`ACE_`
tag prefix distinguishes same-named functions, and one category is spelled
differently from its directory. A naive grep gets all three wrong and reports
live systems as dead.

Use `make reach` rather than re-deriving this, and see the `sqf-deadcode` skill
in `.claude/skills/` for the removal procedure. The short version: a function
that is **not declared in `functions.hpp` and not loaded by path cannot execute**,
so removing it is safe; a *declared* function with no callers is still callable
from the debug console and may be deliberate tooling.

Note that the mission declares its own `ace` tag in `functions.hpp`, so those
functions compile to `ace_fnc_*` and share a namespace with the ACE3 mod. The
current names do not collide, but new ones added there could.
