"""
macOS player check: start the rc1 macOS RacecarSim headless on this runner and drive it from the
installed library with mac_probe.py, once with -batchmode (cameras render) and once with
-batchmode -nographics (no rendering: cameras are expected to be black).

Usage: python3 mac_player.py <RacecarSim.app> <racecar-venv python> <installed library dir> <log dir>

Pass (each mode): the probe connects, runs at least 30 updates, LIDAR has samples and they are
finite, the IMU is finite, and driving forward for 2 s changes the LIDAR. With -batchmode the colour
camera must also show an image (not one flat value). The result table goes to stdout and, on
GitHub, to the job summary.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

app, lib, logdir = (Path(a).resolve() for a in (sys.argv[1], sys.argv[3], sys.argv[4]))
py = Path(sys.argv[2]).absolute()  # not resolve(): the venv's python3 is a symlink to the base interpreter
logdir.mkdir(parents=True, exist_ok=True)


def sh(*cmd):
    cp = subprocess.run(list(cmd), capture_output=True, text=True)
    return ("$ " + " ".join(cmd) + "\n" + cp.stdout + cp.stderr).rstrip()


def prepare(a):
    b = a / "Contents" / "MacOS" / "RacecarSim"
    os.chmod(b, 0o755)
    for line in (sh("file", str(b)), sh("codesign", "-dv", str(a)), sh("xattr", "-cr", str(a))):
        print(line)
    return b


probe = Path(__file__).resolve().parent / "mac_probe.py"
LEVEL = "lab-i-wall-follower"
binary = prepare(app)

# Variants. The two "rc1" modes are the verdict. The others only explain a failure: MIT's current
# macOS build (cloned from its "mac" branch as setup.sh does), and rc1 again after raising macOS's
# UDP datagram limit (net.inet.udp.maxdgram, 9216 bytes by default) to the 64 KB Windows and
# Linux allow, because the simulator sends each camera image in 32 packets of 28,800 bytes.
MODES = [("batchmode", binary, ["-batchmode"], True), ("nographics", binary, ["-batchmode", "-nographics"], True)]
if os.environ.get("MIT_APP"):
    MODES.append(("mit-mac-build", prepare(Path(os.environ["MIT_APP"]).resolve()), ["-batchmode"], False))
MODES.append(("rc1-maxdgram-65535", binary, ["-batchmode"], False))
rows, ok_all = [], True

for name, binary, flags, verdict in MODES:
    if name == "rc1-maxdgram-65535":
        print(sh("sysctl", "net.inet.udp.maxdgram"))
        print(sh("sudo", "sysctl", "-w", "net.inet.udp.maxdgram=65535"), flush=True)
    plog = logdir / f"player-{name}.log"
    cmd = [str(binary), *flags, "-racecarsim-autostart", "-racecarsim-level", LEVEL,
           "-racecarsim-mode", "exploration", "-logFile", str(plog)]
    print(f"\n=== {name}: {' '.join(cmd)}", flush=True)
    t0 = time.time()
    pout = open(logdir / f"player-{name}.stdout", "w")
    player = subprocess.Popen(cmd, stdout=pout, stderr=subprocess.STDOUT)
    time.sleep(20)  # let Unity load the level before the program connects
    alive = player.poll() is None
    out, res = "", None
    if alive:
        try:
            cp = subprocess.run([str(py), str(probe), str(lib), "-s"], capture_output=True, text=True, timeout=240,
                                env={**os.environ, "PYTHONUNBUFFERED": "1"})
            out = cp.stdout + cp.stderr
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
            out += "\n[probe timed out after 240 s]"
    player.terminate()
    try:
        player.wait(10)
    except subprocess.TimeoutExpired:
        player.kill()
    (logdir / f"probe-{name}.log").write_text(out)
    for line in out.splitlines():
        if line.startswith("MACPROBE "):
            res = json.loads(line[len("MACPROBE "):])
    checks = {"player started": alive, "program connected": res is not None}
    if res:
        checks.update({
            "30+ updates": res["updates"] >= 30,
            "LIDAR samples finite": res["lidar_samples"] > 0 and res["lidar_finite"],
            "IMU finite": res["imu_finite"],
            "driving changes LIDAR": res["drive_changed_lidar"],
        })
        camera = res["color_std"] is not None and res["color_std"] > 1.0
        if "nographics" in name:
            checks["camera black (expected)"] = not camera
        else:
            checks["camera shows an image"] = camera
    passed = all(checks.values())
    if verdict:
        ok_all &= passed
    rows.append((name if verdict else name + " (diagnostic)", passed, checks, res, round(time.time() - t0)))
    print(json.dumps({"mode": name, "passed": passed, "checks": checks, "probe": res}, indent=1), flush=True)
    print("--- probe output tail ---\n" + "\n".join(out.splitlines()[-10:]))
    pout.close()
    for f in (plog, logdir / f"player-{name}.stdout"):
        if f.exists():
            print(f"--- {f.name} tail ---\n" + "\n".join(f.read_text(errors="replace").splitlines()[-25:]))
        else:
            print(f"--- {f.name}: not written ---")
    if not res:
        logs = Path.home() / "Library" / "Logs"
        found = sorted(list(logs.rglob("Player.log")) + list((logs / "DiagnosticReports").glob("RacecarSim*")))
        for f in found[-3:]:
            print(f"--- {f} tail ---\n" + "\n".join(f.read_text(errors="replace").splitlines()[-40:]))
    sys.stdout.flush()

md = ["### macOS player (rc1), driven by the installed library", "",
      "| Mode | Result | Checks | Camera mean / std | LIDAR min (cm) | Updates | Wall s |", "|---|---|---|---|---|---|---|"]
for name, passed, checks, res, wall in rows:
    failed = [k for k, v in checks.items() if not v]
    cam = f"{res['color_mean']:.1f} / {res['color_std']:.1f}" if res and res.get("color_mean") is not None else "-"
    md.append(f"| {name} | {'pass' if passed else 'FAIL'} | {'all' if not failed else 'failed: ' + ', '.join(failed)} | "
              f"{cam} | {res['lidar_min']:.0f} | {res['updates']} | {wall} |" if res else
              f"| {name} | FAIL | failed: {', '.join(failed)} | - | - | - | {wall} |")
text = "\n".join(md) + "\n"
print("\n" + text)
if os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
        f.write(text)
sys.exit(0 if ok_all else 1)
