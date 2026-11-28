"""
Check every lab template of one lab repository (prereq or outreach) in a real install.

For each template three things are observed and compared with lab_expectations.psv:
  import  the file imports as a module (python3 lab.py -s -h's module-level code runs)
  start   `python3 lab.py -s -h` with NO simulator: it must start and wait for RacecarSim
          ("awaiting connection from RacecarSim") instead of crashing
  run     run_lab.py: the template against the simulator double (simdouble.py), 900 frames

Outcomes:
  ok / waiting / pass   as above
  blank                 it stops at one of the template's own fill-in blanks (`_____`): the last
                        traceback frame in the lab file is a line holding a blank, and the error
                        is the NameError / AttributeError that blank causes; or, for an empty TODO
                        block under a blank (`if x == "_____":` with only comments), the
                        IndentationError right after it. This is how an unfilled template is
                        documented to fail: the student has not filled it in yet.
  error:no-display      OpenCV's Qt backend aborted the process: no display to open a window on
  error:<Exception>     anything else (a real defect, or a harness problem)

Expectations may differ per OS: `pass;linux=error:no-display`.

Usage: labs_check.py --python PY --repo prereq|outreach --labs LABS_DIR --expect PSV --out PSV
"""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

IMPORT_SNIPPET = r"""
import importlib.util, os, sys
f = sys.argv[1]
sys.argv = [f, "-s", "-h"]
spec = importlib.util.spec_from_file_location("qual_lab_module", f)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
print("QUAL-IMPORT-OK")
"""

BLANK_ERR = re.compile(r"^(NameError|AttributeError):.*(?<![A-Za-z0-9])_{2,}(?![A-Za-z0-9])")
EXC_LINE = re.compile(r"^([A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt))\b.*$", re.M)
NO_DISPLAY = ("could not connect to display", "Could not load the Qt platform plugin")


def templates(labs: Path):
    names = ["template.py", "demo.py", "grand_prix/grand_prix.py"]
    names += sorted(str(p.relative_to(labs)).replace(os.sep, "/") for p in labs.glob("lab_*/lab_*.py"))
    names += ["test_core.py" if (labs / "test_core.py").exists() else "tests/test_core.py"]
    return [n for n in names if (labs / n).exists()]


def code_line_at_or_before(lines, n):
    """Line n (1-based), or if it is blank or a comment, the nearest code line before it."""
    for i in range(min(n, len(lines)) - 1, -1, -1):
        s = lines[i].strip()
        if s and not s.startswith("#"):
            return lines[i]
    return ""


def classify(output: str, lab: Path, ok_marker: str, ok_word: str) -> str:
    has_tb = "Traceback (most recent call last)" in output
    if ok_marker and ok_marker in output and not has_tb:
        return ok_word
    if any(m in output for m in NO_DISPLAY):
        return "error:no-display"
    exc_lines = [l for l in output.splitlines() if EXC_LINE.match(l)]
    if not exc_lines:
        return "error:no-traceback"
    exc_line = exc_lines[-1]
    exc = EXC_LINE.match(exc_line).group(1)
    tail = output[output.rfind("Traceback (most recent call last)"):] if has_tb else output
    frames = re.findall(r'File "([^"]+)", line (\d+)', tail)
    in_lab = [int(n) for f, n in frames if Path(f).name == lab.name]
    if in_lab:
        lines = lab.read_text(encoding="utf-8").splitlines()
        n = in_lab[-1]
        if BLANK_ERR.match(exc_line) and re.search(r"_{2,}", lines[n - 1]):
            return "blank"
        if exc in ("IndentationError", "SyntaxError") and (
                re.search(r"_{2,}", lines[n - 1]) or re.search(r"_{2,}", code_line_at_or_before(lines, n - 1))):
            return "blank"
    return "error:" + exc


def check_import(py: str, lab: Path) -> tuple:
    p = subprocess.run([py, "-c", IMPORT_SNIPPET, str(lab)], cwd=str(lab.parent), capture_output=True,
                       text=True, timeout=120, env=dict(os.environ, PYTHONUNBUFFERED="1", MPLBACKEND="Agg"))
    out = p.stdout + p.stderr
    return classify(out, lab, "QUAL-IMPORT-OK", "ok"), out


def check_start(py: str, lab: Path) -> tuple:
    env = dict(os.environ, PYTHONUNBUFFERED="1", MPLBACKEND="Agg")
    env.pop("RACECAR_SIM_IP", None)
    proc = subprocess.Popen([py, lab.name, "-s", "-h"], cwd=str(lab.parent), env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    alive = False
    try:
        out, _ = proc.communicate(timeout=8)
    except subprocess.TimeoutExpired:
        alive = True
        proc.send_signal(signal.SIGINT)
        try:
            out, _ = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, _ = proc.communicate()
    if alive and "awaiting connection from RacecarSim" in out:
        return "waiting", out
    if alive:
        return "error:alive-but-silent", out
    return classify(out, lab, "", ""), out


def check_run(py: str, lab: Path, ip: str, tmp: Path) -> tuple:
    """run_lab.py in its own process, so its simulator double (and the UDP ports it holds) is
    gone when it returns, whatever the lab did."""
    js = tmp / "run.json"
    if js.exists():
        js.unlink()
    p = subprocess.run([py, str(HERE / "run_lab.py"), str(lab), "--frames", "900", "--python", py,
                        "--ip", ip, "--json", str(js)], capture_output=True, text=True, timeout=900)
    if not js.exists():
        return "error:run_lab-crashed", p.stdout + p.stderr, {"frames_completed": 0, "drive_commands": 0}
    r = json.loads(js.read_text())
    if r["passed"]:
        return "pass", r["output_tail"], r
    return classify(r["output_tail"], lab, "", ""), r["output_tail"], r


def expected_for(value: str) -> str:
    """'pass' or 'pass;linux=error:no-display': the default, or this OS's override."""
    parts = value.split(";")
    osname = "mac" if sys.platform == "darwin" else "linux"
    for p in parts[1:]:
        k, _, v = p.partition("=")
        if k.strip() == osname:
            return v.strip()
    return parts[0].strip()


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--python", required=True)
    a.add_argument("--repo", required=True)
    a.add_argument("--labs", required=True)
    a.add_argument("--expect", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--ip", default="127.0.0.1")
    args = a.parse_args()
    labs = Path(args.labs).resolve()
    tmp = Path(tempfile.mkdtemp(prefix="qual-labs-"))

    expect = {}
    for line in Path(args.expect).read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            repo, rel, imp, start, run = [x.strip() for x in line.split("|")]
            if repo == args.repo:
                expect[rel] = tuple(expected_for(v) for v in (imp, start, run))

    found = templates(labs)
    names = sorted(set(found) | set(expect))
    bad = 0
    for rel in names:
        if rel not in found:
            print(f"::error title=lab templates::{args.repo}/{rel}: expected template is missing")
            bad += 1
        elif rel not in expect:
            print(f"::error title=lab templates::{args.repo}/{rel}: no expectation in lab_expectations.psv")
            bad += 1
    todo = [r for r in names if r in found and r in expect]
    # Imports and no-simulator starts first, then the runs against the simulator double
    imp = {rel: check_import(args.python, labs / rel) for rel in todo}
    start = {rel: check_start(args.python, labs / rel) for rel in todo}
    rows = []
    for rel in todo:
        run, run_out, r = check_run(args.python, labs / rel, args.ip, tmp)
        got = (imp[rel][0], start[rel][0], run)
        ok = got == expect[rel]
        bad += 0 if ok else 1
        rows.append("|".join([args.repo, rel, *got, "/".join(expect[rel]), "PASS" if ok else "FAIL"]))
        print(f"[{'PASS' if ok else 'FAIL'}] {args.repo}/{rel}: import={got[0]} start={got[1]} run={got[2]}"
              f" (expected {'/'.join(expect[rel])}) frames={r['frames_completed']}/900 drive_cmds={r['drive_commands']}")
        if not ok:
            outs = (imp[rel][1], start[rel][1], run_out)
            tails = [o.strip().splitlines()[-1][:160] if o.strip() else "-" for o in outs]
            print(f"::error title=lab template {args.repo}/{rel}::import={got[0]} start={got[1]} run={got[2]}, "
                  f"expected {'/'.join(expect[rel])}. Last lines: {' || '.join(tails)}")
            for name, out in zip(("import", "start", "run"), outs):
                print(f"---- {name} output (tail) ----")
                print(out[-2500:])
    Path(args.out).write_text("repo|file|import|start|run|expected|verdict\n" + "\n".join(rows) + "\n")
    print(f"{args.repo}: all {len(rows)} templates as expected" if not bad
          else f"{args.repo}: {bad} template(s) NOT as expected")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
