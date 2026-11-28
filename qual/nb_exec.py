"""
Execute a course notebook with nbclient in racecar-venv's own kernel, from the notebook's folder
(as JupyterLab runs it after `racecar jupyter`).

Cells run in order. A notebook that drives a car needs one: from the first cell that creates a
car or talks to ROS 2 on, the rest is not run here, and the report says why:
  physical car  create_racecar(isSimulation=False), rclpy, go_async(): the real car and its ROS 2
                driver; cannot run in CI (recorded as local-only)
  simulator     create_racecar() in simulation (or -s): would run against the simulator double;
                no notebook in rc1 needs this today, so it is reported, not silently skipped

Usage: nb_exec.py NOTEBOOK --report PSV --repo NAME --root LABS_DIR
"""
import argparse
import re
import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbclient.exceptions import CellExecutionError

REAL = re.compile(r"isSimulation\s*=\s*False|\bimport\s+rclpy|\bfrom\s+rclpy|go_async\s*\(")
SIM = re.compile(r"create_racecar\s*\(")

a = argparse.ArgumentParser()
a.add_argument("notebook")
a.add_argument("--report", required=True)
a.add_argument("--repo", required=True)
a.add_argument("--root", required=True)
args = a.parse_args()

path = Path(args.notebook)
rel = str(path.relative_to(args.root))
nb = nbformat.read(str(path), as_version=4)
code = [c for c in nb.cells if c.cell_type == "code"]
stop, reason = len(nb.cells), ""
for i, c in enumerate(nb.cells):
    if c.cell_type != "code":
        continue
    if REAL.search(c.source):
        stop, reason = i, "physical car (ROS 2 driver): local-only"
        break
    if SIM.search(c.source):
        stop, reason = i, "needs a simulator: not handled by this harness"
        break
runnable = nb.cells[:stop]
n_run = sum(1 for c in runnable if c.cell_type == "code")
part = nbformat.v4.new_notebook(cells=runnable, metadata=nb.metadata)
result, detail = "PASS", ""
try:
    NotebookClient(part, timeout=300, kernel_name="python3",
                   resources={"metadata": {"path": str(path.parent)}}).execute()
except CellExecutionError as e:
    result, detail = "FAIL", str(e).strip().splitlines()[-1][:200]
for c in part.cells:
    if c.cell_type == "code":
        for o in c.get("outputs", []):
            text = o.get("text") or "".join(o.get("traceback", []))
            if text:
                print(text[-800:])
if n_run == 0 and stop < len(nb.cells):
    detail = detail or "nothing runnable before the car is needed"
line = "|".join([args.repo, rel, str(len(code)), str(n_run), str(len(code) - n_run),
                 reason or "-", result, detail or "-"])
print(line)
new = not Path(args.report).exists()
with open(args.report, "a") as f:
    if new:
        f.write("repo|notebook|code cells|executed|not run|why not run|result|detail\n")
    f.write(line + "\n")
sys.exit(0 if result == "PASS" else 1)
