"""Prepare, run and judge a mission on a real Arma 3 dedicated server.

prepare  builds one mission and its server config (runs in the tools image)
run      starts the server, watches its log and decides pass or fail
selftest checks the log judging without needing Arma

MODE=full swaps in a stand-in player and a zone test, because the mission waits
for a player before it spawns anything. MODE=init runs the mission unmodified
and therefore only covers startup.
"""
import argparse
import glob
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time

from . import build, pbo

OVERLAY = os.path.join(os.path.dirname(__file__), "..", "servertest", "overlay")
BOOT = "Escape: Bootstrapping mission..."
RESULT = re.compile(r"\[A3ETEST\] RESULT (PASS|FAIL)")
ERRORS = re.compile(
    r"Error in expression|Error Undefined variable|Error position:|Error Generic error"
    r"|\bError (Type|Missing|Zero divisor|\d+ elements provided)|Script .* not found"
    r"|Unhandled exception|Bad vehicle type|\[A3ETEST\] FAIL"
    r"|missing addons|dependent on downloadable content|Mission .* not found", re.I)


def prepare(repo, out, needle, mode):
    data = build.load_config(repo)
    hits = [m for m in data["Missions"] if needle.lower() in " ".join(
        str(m.get(k, "")) for k in ("name", "island", "mod", "sqm")).lower()]
    if not hits:
        raise SystemExit("No mission matches %r" % needle)
    mission = hits[0]
    print("mission: %s on %s (%d matched, using the first)"
          % (mission["name"], mission["island"], len(hits)))
    shutil.rmtree(out, ignore_errors=True)
    staged = build.stage(repo, data, mission, os.path.join(out, "stage"),
                         data["replace"]["VERSION"], build.git_commit(repo))
    if mode == "full":
        common = os.path.join(staged, "functions", "Common")
        names = {n.lower(): n for n in os.listdir(common)}
        for name in ("fn_GetPlayers.sqf", "fn_getPlayerGroup.sqf"):
            shutil.copy(os.path.join(OVERLAY, name),
                        os.path.join(common, names[name.lower()]))
        shutil.copy(os.path.join(OVERLAY, "a3e_servertest.sqf"), staged)
        boot = os.path.join(common, names["fn_bootstrapescape.sqf"])
        with open(boot, "a", encoding="utf-8") as fh:
            fh.write('\nif(isServer) then {[] execVM "a3e_servertest.sqf";};\n')
    # The Linux server expects lower-case file names.
    template = os.path.basename(staged).lower()
    os.makedirs(os.path.join(out, "mpmissions"))
    pbo.pack(staged, os.path.join(out, "mpmissions", template + ".pbo"), prefix=template)
    shutil.rmtree(os.path.join(out, "stage"))
    with open(os.path.join(out, "server.cfg"), "w") as fh:
        # persistent plus -autoInit starts the mission with nobody connected.
        fh.write('hostname = "a3e-test";\npassword = "a3e-test";\nmaxPlayers = 10;\n'
                 'persistent = 1;\nloopback = true;\nBattlEye = 0;\nverifySignatures = 0;\n'
                 'class Missions { class Test { template = "%s"; difficulty = "Regular"; }; };\n'
                 % template)


def judge(lines, mode):
    """Return (passed, reasons) for a finished log."""
    reasons, seen = [], set()
    for i, line in enumerate(lines):
        if ERRORS.search(line):
            key = re.sub(r"^\W*[\d:]+\s*", "", line).strip()
            if key not in seen:
                seen.add(key)
                reasons.append(" | ".join(x.strip() for x in lines[i:i + 4]))
    if not any(BOOT in line for line in lines):
        reasons.insert(0, "the mission never started")
    if mode == "full":
        results = [m.group(1) for m in map(RESULT.search, lines) if m]
        if not results:
            reasons.insert(0, "the zone test did not finish")
        elif results[-1] != "PASS":
            reasons.insert(0, "the zone test failed")
    return not reasons, reasons


def run(server, work, mods, mode, timeout, settle):
    binary = os.path.join(server, "arma3server_x64")
    if not os.path.isfile(binary):
        raise SystemExit("No server installed. Run: make server-install STEAM_USER=<name>")
    for mod in filter(None, mods.split(";")):
        if not os.path.isdir(os.path.join(server, mod)):
            raise SystemExit("Creator DLC folder %r is not installed" % mod)
    target = os.path.join(server, "mpmissions")
    os.makedirs(target, exist_ok=True)
    for path in glob.glob(os.path.join(work, "mpmissions", "*.pbo")):
        shutil.copy(path, target)
    profiles = os.path.join(work, "profiles")
    cmd = [binary, "-config=" + os.path.join(work, "server.cfg"), "-profiles=" + profiles,
           "-name=a3etest", "-world=empty", "-port=2302", "-autoInit", "-noSound"]
    if mods:
        cmd.append("-mod=" + mods)
    print("starting:", " ".join(cmd))
    proc = subprocess.Popen(cmd, cwd=server, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors="replace")
    feed = queue.Queue()

    def pump():
        for text in proc.stdout:
            feed.put(text)
    threading.Thread(target=pump, daemon=True).start()

    lines, booted, end = [], None, time.time() + timeout
    with open(os.path.join(work, "server.log"), "w") as log:
        while time.time() < end:
            try:
                text = feed.get(timeout=1)
            except queue.Empty:
                if proc.poll() is not None:
                    break
            else:
                log.write(text)
                log.flush()
                lines.append(text.rstrip())
                if BOOT in text:
                    booted = time.time()
                if "[A3ETEST]" in text or BOOT in text:
                    print(text.rstrip())
                if RESULT.search(text):
                    break
            if mode == "init" and booted and time.time() - booted > settle:
                break
    crashed = proc.poll()
    if crashed is None:
        proc.terminate()
        try:
            proc.wait(20)
        except subprocess.TimeoutExpired:
            proc.kill()
    for path in glob.glob(os.path.join(profiles, "**", "*.rpt"), recursive=True):
        with open(path, errors="replace") as fh:
            lines += [x.rstrip() for x in fh]
    passed, reasons = judge(lines, mode)
    if crashed is not None:
        passed = False
        reasons.insert(0, "the server exited by itself with code %s" % crashed)
    print("\n%s  %d problem(s), full log in server.log" % ("PASS" if passed else "FAIL", len(reasons)))
    for reason in reasons[:40]:
        print("  -", reason[:600])
    return 0 if passed else 1


def selftest():
    boot, ok = '12:00:00 "%s"' % BOOT, "12:01:00 [A3ETEST] RESULT PASS"
    cases = [
        ("clean full run", [boot, ok], "full", True),
        ("clean init run", [boot], "init", True),
        ("never started", [ok], "full", False),
        ("test never finished", [boot], "full", False),
        ("test failed", [boot, "[A3ETEST] FAIL gun manned", "[A3ETEST] RESULT FAIL"], "full", False),
        ("script error", [boot, "12:00:05 Error in expression <_a = b>", ok], "full", False),
        ("undefined variable", [boot, "Error Undefined variable in expression: _x", ok], "full", False),
        ("missing script", [boot, "Script foo\\bar.sqf not found", ok], "full", False),
    ]
    bad = 0
    for name, lines, mode, want in cases:
        good = judge(lines, mode)[0] is want
        bad += not good
        print("%s  %s" % ("ok  " if good else "FAIL", name))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=["prepare", "run", "selftest"])
    ap.add_argument("--repo", default="/repo")
    ap.add_argument("--work", default="/repo/Build/servertest")
    ap.add_argument("--server", default="/arma3")
    ap.add_argument("--filter", default="Cam_Lao_Nam")
    ap.add_argument("--mode", choices=["full", "init"], default="full")
    ap.add_argument("--mods", default="")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--settle", type=int, default=60)
    a = ap.parse_args()
    if a.action == "selftest":
        return selftest()
    if a.action == "prepare":
        return prepare(a.repo, a.work, a.filter, a.mode)
    return run(a.server, a.work, a.mods, a.mode, a.timeout, a.settle)


if __name__ == "__main__":
    sys.exit(main())
