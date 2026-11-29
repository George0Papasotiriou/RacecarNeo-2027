"""
Sensor and drive probe for the macOS player job. It is a plain student-style program (no lab
solution): it connects with `-s`, waits a moment, reads the colour and depth cameras, LIDAR and IMU,
drives forward for two seconds, and prints one MACPROBE line with what it saw.

Run from the job with the installed racecar-venv:
    racecar-venv/bin/python3 mac_probe.py <installed library dir> -s
"""
import json
import os
import sys

sys.path.insert(1, sys.argv[1])
import numpy as np  # noqa: E402
import racecar_core  # noqa: E402

rc = racecar_core.create_racecar()
S = {"t": 0.0, "n": 0, "phase": "settle", "lidar_before": None, "out": {}}


def start():
    rc.drive.stop()


def finish(ok_drive):
    out = S["out"]
    out["updates"] = S["n"]
    out["drive_changed_lidar"] = bool(ok_drive)
    print("MACPROBE " + json.dumps(out), flush=True)
    os._exit(0)


def update():
    S["n"] += 1
    S["t"] += rc.get_delta_time()
    if S["phase"] == "settle":
        rc.drive.stop()
        if S["t"] > 2.0:
            color = rc.camera.get_color_image()
            depth = rc.camera.get_depth_image()
            lidar = np.asarray(rc.lidar.get_samples(), dtype=np.float64)
            acc = np.asarray(rc.physics.get_linear_acceleration(), dtype=np.float64)
            gyro = np.asarray(rc.physics.get_angular_velocity(), dtype=np.float64)
            S["out"].update({
                "color_shape": list(color.shape) if color is not None else None,
                "color_mean": float(color.mean()) if color is not None else None,
                "color_std": float(color.std()) if color is not None else None,
                "depth_shape": list(depth.shape) if depth is not None else None,
                "depth_nonzero": float(np.count_nonzero(depth) / depth.size) if depth is not None else None,
                "lidar_samples": int(lidar.size),
                "lidar_finite": bool(np.all(np.isfinite(lidar))),
                "lidar_min": float(lidar[lidar > 0].min()) if np.any(lidar > 0) else 0.0,
                "imu_finite": bool(np.all(np.isfinite(acc)) and np.all(np.isfinite(gyro))),
            })
            S["lidar_before"] = lidar
            S["phase"] = "drive"
            S["t_drive"] = S["t"]
    elif S["phase"] == "drive":
        rc.drive.set_speed_angle(0.5, 0.0)
        if S["t"] - S["t_drive"] > 2.0:
            rc.drive.stop()
            after = np.asarray(rc.lidar.get_samples(), dtype=np.float64)
            before = S["lidar_before"]
            changed = before.shape == after.shape and float(np.mean(np.abs(after - before))) > 1.0
            S["out"]["lidar_mean_change_cm"] = float(np.mean(np.abs(after - before))) if before.shape == after.shape else None
            finish(changed)


rc.set_start_update(start, update)
rc.go()
