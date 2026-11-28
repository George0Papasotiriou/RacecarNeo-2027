"""
Run one RACECAR lab script against SimDouble, the way `racecar sim lab.py` does
(python3 <script> -s, plus -h for headless), and report a pass/fail verdict.

Usage:
  python3 run_lab.py <path/to/lab_x.py> [--frames 900] [--script default] [--lidar-samples 1080]
                     [--json out.json] [--expect-fail]

Pass criteria: the script connects, runs every frame without raising, never blocks a frame
longer than --timeout seconds, and never sends speed/angle outside [-1, 1].
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import simdouble  # noqa: E402


def run(script: Path, frames: int, input_script: str, lidar_samples: int, timeout: float,
        min_version: int, max_version: int, python: str, extra_env: dict, ip: str = "127.0.0.1") -> dict:
    sim = simdouble.SimDouble(ip, frames, simdouble.script_named(input_script, frames),
                              lidar_samples, max_version, min_version, timeout, 0)
    box = {}
    th = threading.Thread(target=lambda: box.setdefault("res", sim.run(connect_wait=30)), daemon=True)
    th.start()
    env = dict(os.environ, RACECAR_SIM_IP=ip, PYTHONUNBUFFERED="1", MPLBACKEND="Agg")
    env.update(extra_env)
    t0 = time.time()
    proc = subprocess.Popen([python, script.name, "-s", "-h"], cwd=str(script.parent), env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        out, _ = proc.communicate(timeout=max(60, frames * 0.2))
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate()
        out += "\n[run_lab] killed: script did not exit"
    th.join(timeout=10)
    res = box.get("res") or simdouble.Result(errors=["sim thread did not finish"])
    r = asdict(res)
    r["script"] = str(script)
    r["returncode"] = proc.returncode
    r["output_tail"] = out[-4000:]
    r["python_traceback"] = "Traceback (most recent call last)" in out
    r["seconds"] = round(time.time() - t0, 2)
    r["passed"] = bool(res.connected and not res.python_exception and not res.timeout
                       and res.frames_completed == frames and res.out_of_range_commands == 0
                       and not r["python_traceback"])
    return r


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("script")
    p.add_argument("--frames", type=int, default=900)
    p.add_argument("--script-name", dest="input_script", default="default")
    p.add_argument("--lidar-samples", type=int, default=1080)
    p.add_argument("--timeout", type=float, default=5.0)
    p.add_argument("--min-version", type=int, default=1)
    p.add_argument("--max-version", type=int, default=2)
    p.add_argument("--python", default=sys.executable)
    p.add_argument("--ip", default=os.environ.get("SIMDOUBLE_IP", "127.0.0.1"),
                   help="loopback address for this run (use a different 127.0.0.x per parallel worker)")
    p.add_argument("--json")
    p.add_argument("--expect-fail", action="store_true",
                   help="exit 0 when the run FAILS (used for 'before fix' evidence)")
    a = p.parse_args()
    r = run(Path(a.script).resolve(), a.frames, a.input_script, a.lidar_samples, a.timeout,
            a.min_version, a.max_version, a.python, {}, a.ip)
    if a.json:
        Path(a.json).write_text(json.dumps(r, indent=1))
    verdict = "PASS" if r["passed"] else "FAIL"
    print(f"[{verdict}] {r['script']}  frames={r['frames_completed']}/{a.frames}  "
          f"exception={r['python_exception']} timeout={r['timeout']} "
          f"drive_cmds={r['drive_commands']} speed={r['speed_range']} angle={r['angle_range']} "
          f"lidar_reqs={r['lidar_requests']} color_reqs={r['color_requests']}")
    if not r["passed"]:
        print("---- script output (tail) ----")
        print(r["output_tail"])
        print("---- sim errors ----", r["errors"])
    ok = r["passed"] != a.expect_fail
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
