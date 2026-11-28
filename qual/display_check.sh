#!/usr/bin/env bash
# Display windows under a virtual X server (xvfb): cv.imshow, and rc.display in a RACECAR program
# run against the simulator double. P1 has OpenCV 4.8, P2 OpenCV 5 (from the installer's pins).
. "$(dirname "$0")/common.sh"
QUAL_STEP=display
[ "$OS_KIND" = linux ] || { echo "Linux only (xvfb)"; exit 0; }
PY=$(venv_py)
if ! command -v xvfb-run >/dev/null 2>&1; then
    sudo apt-get update -qq && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq xvfb >/dev/null || fail "could not install xvfb"
fi
st=0
say "cv.imshow"
xvfb-run -a -s "-screen 0 1280x1024x24" "$PY" "$QUAL/display_probe.py" imshow || st=1
say "rc.display against the simulator double (display enabled)"
export QUAL_DISPLAY_RESULT="$WS/display_result.txt"
rm -f "$QUAL_DISPLAY_RESULT"
xvfb-run -a -s "-screen 0 1280x1024x24" "$PY" "$QUAL/run_lab.py" "$QUAL/display_probe.py" --frames 300 --python "$PY" || st=1
if [ "$(cat "$QUAL_DISPLAY_RESULT" 2>/dev/null)" = PASS ]; then echo "[ok] rc.display window visible"; else echo "[FAIL] rc.display window not visible"; echo "::error title=check::rc.display window not visible"; st=1; fi
[ $st -eq 0 ] && note "OpenCV $("$PY" -c "import cv2; print(cv2.__version__)"): cv.imshow and rc.display windows visible under xvfb"
exit $st
