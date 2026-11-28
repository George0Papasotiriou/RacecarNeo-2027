"""
SimDouble: a protocol-faithful stand-in for RacecarSim, used to run RACECAR Neo lab templates
headlessly and deterministically.

It implements the Unity side of the UDP protocol exactly as RacecarSim does
(RacecarNeo-Simulator@7607fd2, Assets/Scripts/NonMonoBehavior/PythonInterface.cs) and as
racecar_core_sim.py (racecar-neo-library@822f59f) expects:

  * Python sends  [connect, version] to the ASYNC port (5064); the sim replies [connect, car_index]
    or [error, python_outdated | racecarsim_outdated].
  * The sim drives the SYNC port (5065): it sends [unity_start] once, then [unity_update] each frame.
    For every call Python issues requests (headers 10..35) and ends with [python_finished].
  * Colour images are sent RGBA in 32 fragments; Python acknowledges each with [python_send_next].
  * Depth is one datagram of 80x60 float32 (the library infers the size).
  * LIDAR is lidar_samples float32 (1080 for protocol 2; configurable to model the legacy
    behaviour that silently truncated / resampled for protocol-1 clients).

Inputs (buttons/triggers/joysticks) follow a per-frame script so that queue-based labs
(C, D, E) actually execute their code paths. The camera shows a synthetic scene with coloured
lines, cones and an AR-free floor so that contour code runs both with and without detections.

Run:  python3 simdouble.py --frames 900 --script default --out result.json
Then (in another shell) run the lab with:  RACECAR_SIM_IP=127.0.0.1 python3 lab_x.py -s -h
"""
from __future__ import annotations

import argparse
import json
import math
import socket
import struct
import sys
import time
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple

try:
    import numpy as np
except ImportError:  # the harness venv always has numpy; keep import errors explicit
    np = None


class H:  # headers (racecar_core_sim.Header)
    error = 0; connect = 1; unity_start = 2; unity_update = 3; unity_exit = 4
    python_finished = 5; python_send_next = 6; python_exit = 7
    racecar_go = 8; racecar_set_start_update = 9; racecar_get_delta_time = 10
    racecar_set_update_slow_time = 11
    camera_get_color_image = 12; camera_get_depth_image = 13
    camera_get_width = 14; camera_get_height = 15
    controller_is_down = 16; controller_was_pressed = 17; controller_was_released = 18
    controller_get_trigger = 19; controller_get_joystick = 20
    display_show_image = 21
    drive_set_speed_angle = 22; drive_stop = 23; drive_set_max_speed = 24
    lidar_get_num_samples = 25; lidar_get_samples = 26
    physics_get_linear_acceleration = 27; physics_get_angular_velocity = 28
    physics_get_magnetic_field = 29; physics_get_encoder_speed = 30
    physics_get_battery_voltage = 31; physics_get_battery_current = 32
    display_set_matrix = 33; display_show_text = 34; led_set_pixels = 35


class E:  # errors (racecar_core_sim.Error)
    generic = 0; timeout = 1; python_exception = 2; no_free_car = 3
    python_outdated = 4; racecarsim_outdated = 5; fragment_mismatch = 6


BUTTONS = {"A": 0, "B": 1, "X": 2, "Y": 3, "LB": 4, "RB": 5, "LJOY": 6, "RJOY": 7}
WIDTH, HEIGHT = 640, 480
DT = 1.0 / 60.0


# --------------------------------------------------------------------------- inputs
@dataclass
class InputScript:
    """Frame-indexed controller input. press(frame, btn, hold) => is_down for `hold` frames."""
    presses: List[Tuple[int, str, int]] = field(default_factory=list)
    triggers: List[Tuple[int, int, int, float]] = field(default_factory=list)   # (start, end, idx, value)
    joysticks: List[Tuple[int, int, int, float, float]] = field(default_factory=list)  # (start,end,idx,x,y)

    def is_down(self, frame: int, b: int) -> bool:
        return any(BUTTONS[n] == b and f <= frame < f + hold for f, n, hold in self.presses)

    def was_pressed(self, frame: int, b: int) -> bool:
        return any(BUTTONS[n] == b and frame == f for f, n, _ in self.presses)

    def was_released(self, frame: int, b: int) -> bool:
        return any(BUTTONS[n] == b and frame == f + hold for f, n, hold in self.presses)

    def trigger(self, frame: int, idx: int) -> float:
        for s, e, i, v in self.triggers:
            if i == idx and s <= frame < e:
                return v
        return 0.0

    def joystick(self, frame: int, idx: int) -> Tuple[float, float]:
        for s, e, i, x, y in self.joysticks:
            if i == idx and s <= frame < e:
                return (x, y)
        return (0.0, 0.0)


def script_named(name: str, frames: int) -> InputScript:
    if name == "none":
        return InputScript()
    if name == "default":
        # Each face button once, held a few frames; then hold/release patterns; triggers and sticks.
        s = InputScript(
            presses=[(20, "A", 6), (40, "B", 6), (60, "X", 6), (80, "Y", 6),
                     (100, "X", 40), (160, "A", 1), (170, "B", 1),
                     (200, "RB", 30), (240, "LB", 30)],
            triggers=[(300, 360, 1, 1.0), (370, 420, 0, 1.0)],          # RIGHT=1 then LEFT=0
            joysticks=[(430, 470, 0, 1.0, 0.0), (480, 520, 0, -1.0, 0.0), (520, 540, 1, 0.0, 1.0)],
        )
        # Repeat A/B/X/Y every 400 frames so long queues are re-entered (Lab D/E) and
        # speed/angle up/down presses are exercised past the clamp boundary (Lab C).
        for base in range(600, frames, 400):
            for k, b in enumerate("AXXXXXXXXXXXXBYYYYYYYYYYYY"):
                s.presses.append((base + 4 * k, b, 2))
        return s
    raise ValueError(name)


# --------------------------------------------------------------------------- scene
def make_color_frame(frame: int) -> bytes:
    """RGBA bytes, top row first. A grey floor with three coloured lines that drift sideways,
    an orange cone and a red/blue cone pair; every 5th second the frame is empty (no contours)."""
    if np is None:
        return bytes(WIDTH * HEIGHT * 4)
    img = np.full((HEIGHT, WIDTH, 4), (90, 90, 90, 255), np.uint8)
    img[: HEIGHT // 3] = (135, 190, 235, 255)  # sky (blue-ish, like the real sim)
    if (frame // 60) % 5 != 4:
        shift = int(80 * math.sin(frame / 45.0))
        for col0, rgb in ((260, (255, 0, 0)), (320, (0, 0, 255)), (380, (0, 255, 0))):
            c = max(0, min(WIDTH - 20, col0 + shift))
            img[HEIGHT // 2:, c:c + 18] = (*rgb, 255)
        # orange cone, growing as the car "approaches"
        r = 10 + (frame % 300) // 6
        cy, cx = HEIGHT // 2 + 40, WIDTH // 2 + int(60 * math.sin(frame / 70.0))
        yy, xx = np.ogrid[:HEIGHT, :WIDTH]
        img[(yy - cy) ** 2 + (xx - cx) ** 2 <= r * r] = (255, 128, 0, 255)
    # the library flips the image vertically? No: racecar_core_sim reshapes C-order then RGB2BGR.
    return img.tobytes()


def make_depth_frame(frame: int) -> bytes:
    if np is None:
        return bytes(80 * 60 * 4)
    d = np.full((60, 80), 400.0, np.float32)
    d[30:, :] = np.linspace(150, 600, 30, dtype=np.float32)[::-1, None]
    d[25:40, 35:45] = 30.0 + (frame % 300) / 3.0  # cone in front, distance varies
    d[0:5, 0:5] = 0.0                               # invalid pixels (0 = no data), like the real sim
    return d.tobytes()


def make_lidar(frame: int, n: int) -> bytes:
    """A corridor: wall 60 cm to the right, 90 cm to the left, open ahead; a few 0 (no data) gaps."""
    if np is None:
        return bytes(n * 4)
    ang = np.arange(n) * (360.0 / n)
    rad = np.radians(ang)
    with np.errstate(divide="ignore", invalid="ignore"):
        right = np.where(np.sin(rad) > 0.05, 60.0 / np.sin(rad), np.inf)
        left = np.where(np.sin(rad) < -0.05, 90.0 / -np.sin(rad), np.inf)
    d = np.minimum(np.minimum(right, left), 1000.0).astype(np.float32)
    d[::97] = 0.0
    d *= 1.0 + 0.02 * math.sin(frame / 30.0)
    return d.astype(np.float32).tobytes()


# --------------------------------------------------------------------------- server
@dataclass
class Result:
    connected: bool = False
    protocol_version: int = -1
    frames_completed: int = 0
    python_exception: bool = False
    python_exit: bool = False
    timeout: bool = False
    errors: List[str] = field(default_factory=list)
    unknown_headers: List[int] = field(default_factory=list)
    drive_commands: int = 0
    nonzero_drive_frames: int = 0
    speed_range: Tuple[float, float] = (0.0, 0.0)
    angle_range: Tuple[float, float] = (0.0, 0.0)
    out_of_range_commands: int = 0
    lidar_requests: int = 0
    color_requests: int = 0
    depth_requests: int = 0
    max_speed_set: Optional[float] = None
    wall_seconds: float = 0.0


class SimDouble:
    def __init__(self, ip: str, frames: int, script: InputScript, lidar_samples: int,
                 max_version: int, min_version: int, timeout_s: float, stall_frames: int):
        self.frames = frames
        self.script = script
        self.lidar_samples = lidar_samples
        self.max_version, self.min_version = max_version, min_version
        self.timeout_s = timeout_s
        self.stall_frames = stall_frames
        self.sync = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.asyn = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        for s in (self.sync, self.asyn):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1 << 22)
            except OSError:
                pass
        self.sync.bind((ip, 5065))
        self.asyn.bind((ip, 5064))
        self.client = None
        self.res = Result()
        self.frame = 0
        self._spd = []
        self._ang = []

    # -- helpers
    def send(self, data: bytes) -> None:
        self.sync.sendto(data, self.client)

    def recv(self, n: int = 65536) -> bytes:
        self.sync.settimeout(self.timeout_s)
        data, addr = self.sync.recvfrom(n)
        return data

    def handshake(self, wait_s: float) -> bool:
        self.asyn.settimeout(wait_s)
        try:
            data, addr = self.asyn.recvfrom(64)
        except socket.timeout:
            self.res.errors.append("no connect request from Python")
            return False
        if data[0] != H.connect:
            self.res.errors.append(f"first async packet was header {data[0]}, not connect")
            return False
        ver = data[1] if len(data) > 1 else 0
        self.res.protocol_version = ver
        self.client = addr
        if ver < self.min_version:
            self.asyn.sendto(bytes([H.error, E.python_outdated]), addr)
            self.res.errors.append(f"python_outdated (client protocol {ver})")
            return False
        if ver > self.max_version:
            self.asyn.sendto(bytes([H.error, E.racecarsim_outdated]), addr)
            self.res.errors.append(f"racecarsim_outdated (client protocol {ver})")
            return False
        self.asyn.sendto(bytes([H.connect, 0]), addr)
        self.res.connected = True
        return True

    def serve_call(self, kind: int) -> bool:
        """Send unity_start/unity_update, answer requests until python_finished. False on stop."""
        self.send(bytes([kind]))
        while True:
            try:
                data = self.recv()
            except socket.timeout:
                self.res.timeout = True
                self.res.errors.append(f"frame {self.frame}: Python did not finish within {self.timeout_s}s (blocking loop?)")
                return False
            h = data[0]
            if h == H.python_finished:
                return True
            if h == H.error:
                code = data[1] if len(data) > 1 else 0
                if code == E.python_exception:
                    self.res.python_exception = True
                self.res.errors.append(f"frame {self.frame}: Python sent error {code}")
                return False
            if h == H.python_exit:
                self.res.python_exit = True
                return False
            self.handle(h, data)

    def handle(self, h: int, data: bytes) -> None:
        f, sc = self.frame, self.script
        if h == H.racecar_get_delta_time:
            self.send(struct.pack("f", DT))
        elif h == H.camera_get_color_image:
            self.res.color_requests += 1
            raw = make_color_frame(f)
            n = 32
            size = len(raw) // n
            for i in range(n):
                self.send(raw[i * size:(i + 1) * size])
                ack = self.recv(64)
                if ack[0] != H.python_send_next:
                    self.res.errors.append(f"frame {f}: fragment ack was header {ack[0]}")
                    return
        elif h == H.camera_get_depth_image:
            self.res.depth_requests += 1
            self.send(make_depth_frame(f))
        elif h in (H.camera_get_width, H.camera_get_height):
            self.send(struct.pack("i", WIDTH if h == H.camera_get_width else HEIGHT))
        elif h == H.controller_is_down:
            self.send(bytes([1 if sc.is_down(f, data[1]) else 0]))
        elif h == H.controller_was_pressed:
            self.send(bytes([1 if sc.was_pressed(f, data[1]) else 0]))
        elif h == H.controller_was_released:
            self.send(bytes([1 if sc.was_released(f, data[1]) else 0]))
        elif h == H.controller_get_trigger:
            self.send(struct.pack("f", sc.trigger(f, data[1])))
        elif h == H.controller_get_joystick:
            self.send(struct.pack("ff", *sc.joystick(f, data[1])))
        elif h == H.drive_set_speed_angle:
            # struct.pack("Bff") uses native alignment: 1 header byte + 3 pad bytes, floats at offset 4
            off = 4 if len(data) >= 12 else 1
            s, a = struct.unpack("ff", data[off:off + 8])
            self.res.drive_commands += 1
            self._spd.append(s); self._ang.append(a)
            if not (-1 <= s <= 1 and -1 <= a <= 1):
                self.res.out_of_range_commands += 1
        elif h == H.drive_stop:
            self.res.drive_commands += 1
            self._spd.append(0.0); self._ang.append(0.0)
        elif h == H.drive_set_max_speed:
            off = 4 if len(data) >= 8 else 1
            self.res.max_speed_set = struct.unpack("f", data[off:off + 4])[0]
        elif h == H.lidar_get_num_samples:
            self.send(struct.pack("i", self.lidar_samples))
        elif h == H.lidar_get_samples:
            self.res.lidar_requests += 1
            self.send(make_lidar(f, self.lidar_samples))
        elif h in (H.physics_get_linear_acceleration, H.physics_get_angular_velocity,
                   H.physics_get_magnetic_field):
            vals = {H.physics_get_linear_acceleration: (0.0, 0.0, 9.81),
                    H.physics_get_angular_velocity: (0.0, 0.0, 0.1),
                    H.physics_get_magnetic_field: (20.0, 0.0, -40.0)}[h]
            self.send(struct.pack("fff", *vals))
        elif h in (H.physics_get_encoder_speed, H.physics_get_battery_voltage,
                   H.physics_get_battery_current):
            self.send(struct.pack("f", {H.physics_get_encoder_speed: 0.5,
                                        H.physics_get_battery_voltage: 7.8,
                                        H.physics_get_battery_current: 1.2}[h]))
        elif h in (H.display_show_image, H.display_set_matrix, H.display_show_text,
                   H.led_set_pixels, H.racecar_set_update_slow_time):
            pass  # fire-and-forget
        else:
            if h not in self.res.unknown_headers:
                self.res.unknown_headers.append(h)

    def run(self, connect_wait: float) -> Result:
        t0 = time.time()
        try:
            if not self.handshake(connect_wait):
                return self.res
            self.frame = 0
            if not self.serve_call(H.unity_start):
                return self.res
            for self.frame in range(1, self.frames + 1):
                n_before = len(self._spd)
                if not self.serve_call(H.unity_update):
                    break
                self.res.frames_completed = self.frame
                if any(abs(s) > 1e-6 for s in self._spd[n_before:]):
                    self.res.nonzero_drive_frames += 1
            else:
                self.send(bytes([H.unity_exit]))
        finally:
            if self._spd:
                self.res.speed_range = (min(self._spd), max(self._spd))
                self.res.angle_range = (min(self._ang), max(self._ang))
            self.res.wall_seconds = round(time.time() - t0, 2)
            self.sync.close(); self.asyn.close()
        return self.res


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--ip", default="127.0.0.1")
    p.add_argument("--frames", type=int, default=900)
    p.add_argument("--script", default="default")
    p.add_argument("--lidar-samples", type=int, default=1080)
    p.add_argument("--max-version", type=int, default=2)
    p.add_argument("--min-version", type=int, default=1)
    p.add_argument("--timeout", type=float, default=5.0, help="seconds Python may take per call")
    p.add_argument("--connect-wait", type=float, default=20.0)
    p.add_argument("--out", default="-")
    a = p.parse_args()
    sim = SimDouble(a.ip, a.frames, script_named(a.script, a.frames), a.lidar_samples,
                    a.max_version, a.min_version, a.timeout, 0)
    res = sim.run(a.connect_wait)
    js = json.dumps(asdict(res), indent=1)
    if a.out == "-":
        print(js)
    else:
        open(a.out, "w").write(js)
    ok = res.connected and not res.python_exception and not res.timeout and res.frames_completed == a.frames
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
