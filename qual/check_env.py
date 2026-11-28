"""Check the Python a student's new shell gives them (run as `python3 check_env.py X.Y PINS`).

PASS when python3 is racecar-venv on Python X.Y, racecar_core / racecar_utils / numpy / cv2
import from outside the labs folder, and numpy and opencv-python are exactly the versions pinned
in PINS (the installer's requirements.txt for Proposal 1, constraints/pyX.Y.txt for Proposal 2).
"""
import importlib.metadata as md
import os
import re
import sys

want_py, pins_path = sys.argv[1], sys.argv[2]
problems = []


def pins(path):
    out = {}
    for line in open(path, encoding="utf-8"):
        line = line.split("#", 1)[0].strip()
        m = re.match(r"^([A-Za-z0-9_.-]+)\s*==\s*([^\s;]+)\s*(;.*)?$", line)
        if not m:
            continue
        marker = (m.group(3) or "").lstrip(";").strip()
        if marker:
            # Only the simple python_version markers the installer files use
            mm = re.match(r'python_version\s*(<|>=)\s*"(\d+)\.(\d+)"', marker)
            if mm:
                bound = (int(mm.group(2)), int(mm.group(3)))
                ok = sys.version_info[:2] < bound if mm.group(1) == "<" else sys.version_info[:2] >= bound
                if not ok:
                    continue
        out[m.group(1).lower()] = m.group(2)
    return out


print("python:", sys.version.split()[0], "prefix:", sys.prefix)
if os.path.basename(sys.prefix.rstrip("/")) != "racecar-venv":
    problems.append(f"python3 is not racecar-venv ({sys.prefix})")
if "%d.%d" % sys.version_info[:2] != want_py:
    problems.append(f"Python {sys.version_info[0]}.{sys.version_info[1]}, expected {want_py}")

try:
    import cv2
    import numpy
    import racecar_core  # noqa: F401
    import racecar_utils  # noqa: F401
    print("racecar_core:", racecar_core.__file__)
    print("numpy", numpy.__version__, "| cv2", cv2.__version__)
except Exception as e:  # report, do not hide
    problems.append(f"import failed: {type(e).__name__}: {e}")
    cv2 = numpy = None

want = pins(pins_path)
for dist in ("numpy", "opencv-python"):
    if dist not in want:
        problems.append(f"{dist} is not pinned in {pins_path}")
        continue
    have = md.version(dist)
    print(f"{dist}: installed {have}, pinned {want[dist]}")
    if have != want[dist]:
        problems.append(f"{dist} {have} != pinned {want[dist]}")
if numpy is not None and "numpy" in want and numpy.__version__ != want["numpy"]:
    problems.append(f"numpy.__version__ {numpy.__version__} != {want['numpy']}")
if cv2 is not None and "opencv-python" in want:
    short = ".".join(want["opencv-python"].split(".")[:3])
    if cv2.__version__ != short:
        problems.append(f"cv2.__version__ {cv2.__version__} != {short}")

for p in problems:
    print("[FAIL]", p)
    print(f"::error title=environment ({want_py})::{p}")
if problems:
    print(f"{len(problems)} problem(s)")
else:
    print("[ok] environment")
    print(f"::notice title=environment::Python {sys.version.split()[0]} in racecar-venv, "
          f"numpy {md.version('numpy')}, opencv-python {md.version('opencv-python')}")
sys.exit(1 if problems else 0)
