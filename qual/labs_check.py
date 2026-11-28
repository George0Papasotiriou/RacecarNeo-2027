"""
Check every lab template of one lab repository (prereq or outreach) in a real install.

For each template three things are observed and compared with lab_expectations.psv:
  import  the file imports as a module (python3 lab.py -s -h's module-level code runs)
  start   `python3 lab.py -s -h` with NO simulator: it must start and wait for RacecarSim
          ("awaiting connection from RacecarSim") instead of crashing
  run     run_lab.py: the template against the simulator double (simdouble.py), 900 frames

Outcomes:
  ok / waiting / pass   as above
  blank                 the run stops at one of the template's fill-in blanks (`_____`): the last
                        traceback frame in the lab file is a line holding a blank, and the error
                        is the NameError / AttributeError that blank causes. This is how an
                        unfilled template is documented to fail: the student has not filled it in.
  error:<Exception>     anything else (a real defect, or a harness problem)

Usage: labs_check.py --python PY --repo prereq|outreach --labs LABS_DIR --expect PSV --out PSV
"""
from __future__ import annotations

import argparse
import os
import re
import signal
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_lab  # noqa: E402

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


def templates(labs: Path):
    names = ["template.py", "demo.py", "grand_prix/grand_prix.py"]
    names += sorted(str(p.relative_to(labs)).replace(os.sep, "/") for p in labs.glob("lab_*/lab_*.py"))
    names += ["test_core.py" if (labs / "test_core.py").exists() else "tests/test_core.py"]
    return [n for n in names if (labs / n).exists()]


def classify(output: str, lab: Path, ok_marker: str, ok_word: str) -> str:
    if ok_marker and ok_marker in output and "Traceback (most recent call last)" not in output:
        return ok_word
    if "Traceback (most recent call last)" not in output:
        return "error:no-traceback"
    tb = output[output.rfind("Traceback (most recent call last)"):]
    last_exc = [l for l in tb.splitlines() if re.match(r"^[A-Za-z_][\w.]*(Error|Exception|Exit|Interrupt)\b", l)]
    exc = last_exc[-1] if last_exc else "unknown"
    frames = re.findall(r'File "([^"]+)", line (\d+)', tb)
    in_lab = [int(n) for f, n in frames if Path(f).name == lab.name]
    if BLANK_ERR.search(exc) and in_lab:
        line = lab.read_text(encoding="utf-8").splitlines()[in_lab[-1] - 1]
        if re.search(r"_{2,}", line):
            return "blank"
    return "error:" + exc.split(":")[0]


def check_import(py: str, lab: Path) -> tuple[str, str]:
    p = subprocess.run([py, "-c", IMPORT_SNIPPET, str(lab)], cwd=str(lab.parent), capture_output=True,
                       text=True, timeout=120, env=dict(os.environ, PYTHONUNBUFFERED="1", MPLBACKEND="Agg"))
    out = p.stdout + p.stderr
    return classify(out, lab, "QUAL-IMPORT-OK", "ok"), out


def check_start(py: str, lab: Path) -> tuple[str, str]:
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


def check_run(py: str, lab: Path, ip: str) -> tuple[str, str, dict]:
    r = run_lab.run(lab, 900, "default", 1080, 5.0, 1, 2, py, {}, ip)
    if r["passed"]:
        return "pass", r["output_tail"], r
    return classify(r["output_tail"], lab, "", ""), r["output_tail"], r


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

    expect = {}
    for line in Path(args.expect).read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            repo, rel, imp, start, run = [x.strip() for x in line.split("|")]
            if repo == args.repo:
                expect[rel] = (imp, start, run)

    found = templates(labs)
    rows, bad = [], 0
    for rel in sorted(set(found) | set(expect)):
        lab = labs / rel
        if rel not in found:
            print(f"[FAIL] {args.repo}/{rel}: expected template is missing")
            bad += 1
            continue
        if rel not in expect:
            print(f"[FAIL] {args.repo}/{rel}: template has no expectation in lab_expectations.psv")
            bad += 1
            continue
        imp, imp_out = check_import(args.python, lab)
        start, start_out = check_start(args.python, lab)
        run, run_out, r = check_run(args.python, lab, args.ip)
        got = (imp, start, run)
        ok = got == expect[rel]
        bad += 0 if ok else 1
        rows.append("|".join([args.repo, rel, imp, start, run, "/".join(expect[rel]), "PASS" if ok else "FAIL"]))
        print(f"[{'PASS' if ok else 'FAIL'}] {args.repo}/{rel}: import={imp} start={start} run={run}"
              f" (expected {'/'.join(expect[rel])}) frames={r['frames_completed']}/900 drive_cmds={r['drive_commands']}")
        if not ok:
            tails = [o.strip().splitlines()[-1][:160] if o.strip() else "-" for o in (imp_out, start_out, run_out)]
            print(f"::error title=lab template {args.repo}/{rel}::import={imp} start={start} run={run}, expected "
                  f"{'/'.join(expect[rel])}. Last lines: {' || '.join(tails)}")
            for name, out in (("import", imp_out), ("start", start_out), ("run", run_out)):
                print(f"---- {name} output (tail) ----")
                print(out[-2500:])
    Path(args.out).write_text("repo|file|import|start|run|expected|verdict\n" + "\n".join(rows) + "\n")
    print(f"{args.repo}: all {len(rows)} templates as expected" if not bad
          else f"{args.repo}: {bad} template(s) NOT as expected")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
