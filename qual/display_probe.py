"""
Display smoke check, run two ways by display_check.sh (both need an X display, e.g. xvfb-run):

  display_probe.py imshow      plain OpenCV: cv.imshow opens a window that the window system
                               reports as visible
  display_probe.py racecar -s  a RACECAR program against the simulator double (run_lab.py),
                               with the display ENABLED (run_lab's -h is dropped): rc.display
                               shows the camera, depth and LIDAR every frame like the labs do,
                               and the library's window is visible after 30 frames
Writes PASS/FAIL lines; exit 0 only on PASS.
"""
import os
import sys

import cv2 as cv
import numpy as np

print("OpenCV", cv.__version__, "| DISPLAY =", os.environ.get("DISPLAY"))
gui = [l.strip() for l in cv.getBuildInformation().splitlines() if l.strip().startswith(("GUI", "QT", "GTK"))]
print("OpenCV GUI build:", "; ".join(gui))

if sys.argv[1] == "imshow":
    img = np.zeros((240, 320, 3), np.uint8)
    cv.putText(img, "RACECAR", (40, 130), cv.FONT_HERSHEY_SIMPLEX, 1.5, (0, 255, 0), 3)
    cv.imshow("qual imshow", img)
    for _ in range(10):
        cv.waitKey(50)
    vis = cv.getWindowProperty("qual imshow", cv.WND_PROP_VISIBLE)
    print("window visible property:", vis)
    cv.destroyAllWindows()
    print("PASS imshow" if vis >= 1 else "FAIL imshow: window not visible")
    sys.exit(0 if vis >= 1 else 1)

# racecar mode: run_lab.py starts us as `python3 display_probe.py -s -h`; keep the display on.
sys.argv = [a for a in sys.argv if a != "-h"]
import racecar_core  # noqa: E402

rc = racecar_core.create_racecar()
WINDOW = "RacecarSim display window"
frame = 0
seen = []


def start():
    rc.display.create_window()


def update():
    global frame
    frame += 1
    rc.display.show_color_image(rc.camera.get_color_image())
    rc.display.show_depth_image(rc.camera.get_depth_image())
    rc.display.show_lidar(rc.lidar.get_samples())
    rc.drive.set_speed_angle(0.1, 0)
    if frame in (30, 120):
        v = cv.getWindowProperty(WINDOW, cv.WND_PROP_VISIBLE)
        seen.append(v)
        print(f"frame {frame}: '{WINDOW}' visible property = {v}", flush=True)


rc.set_start_update(start, update)
rc.go()
ok = len(seen) == 2 and all(v >= 1 for v in seen)
print("PASS rc.display" if ok else f"FAIL rc.display: visibility {seen}", flush=True)
with open(os.environ.get("QUAL_DISPLAY_RESULT", "/tmp/qual_display_result"), "w") as f:
    f.write("PASS" if ok else "FAIL")
