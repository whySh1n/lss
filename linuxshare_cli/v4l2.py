"""Discovery of v4l2loopback virtual camera devices.

Loading or unloading the kernel module is left to the administrator; this
module only builds the suggested ``modprobe`` command line.
"""

from __future__ import annotations

import glob
import os
import shutil
import stat
import re
import fcntl
import struct
import subprocess
from dataclasses import dataclass

DEFAULT_CARD_LABEL = "LinuxShare Virtual Camera"


@dataclass
class LoopbackDevice:
    """Represents a /dev/videoN device."""

    path: str
    name: str


def _read(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def is_module_loaded(module: str = "v4l2loopback") -> bool:
    """Return True if the given kernel module is currently loaded."""
    proc_modules = _read("/proc/modules")
    if proc_modules:
        for line in proc_modules.splitlines():
            if line.split(" ", 1)[0] == module:
                return True
        return False
    # Fallback to lsmod if /proc/modules is unreadable.
    if shutil.which("lsmod"):
        try:
            out = subprocess.run(
                ["lsmod"], capture_output=True, text=True, check=False
            ).stdout
            return any(line.split(" ", 1)[0] == module for line in out.splitlines())
        except (OSError, subprocess.SubprocessError):
            return False
    return False


def is_loopback_device(path: str) -> bool:
    """Verify the kernel driver through VIDIOC_QUERYCAP, not a card label."""
    if not re.fullmatch(r"/dev/video[0-9]+", path):
        return False
    fd = None
    try:
        if not stat.S_ISCHR(os.lstat(path).st_mode):
            return False
        fd = os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_NOFOLLOW)
        if not stat.S_ISCHR(os.fstat(fd).st_mode):
            return False
        capability = bytearray(104)
        # _IOR('V', 0, struct v4l2_capability), size 104 on Linux.
        fcntl.ioctl(fd, 0x80685600, capability, True)
        driver = bytes(capability[:16]).split(b"\0", 1)[0]
        caps, device_caps = struct.unpack_from("=II", capability, 84)
        effective = device_caps if caps & 0x80000000 else caps
        return driver == b"v4l2 loopback" and bool(effective & 0x00000002)
    except OSError:
        return False
    finally:
        if fd is not None:
            os.close(fd)


def list_loopback_devices() -> list[LoopbackDevice]:
    """List writable video-output devices using the v4l2loopback driver."""
    devices = []
    for dev in sorted(glob.glob("/dev/video*")):
        if is_loopback_device(dev):
            name = _read(f"/sys/class/video4linux/{os.path.basename(dev)}/name")
            devices.append(LoopbackDevice(dev, name or "v4l2loopback"))
    return devices


def modprobe_command(
    exclusive_caps: int = 1,
    label: str = DEFAULT_CARD_LABEL,
    video_nr: int | None = None,
) -> list[str]:
    """Build the ``modprobe`` command used to load v4l2loopback."""
    args = [
        "modprobe",
        "v4l2loopback",
        f"exclusive_caps={exclusive_caps}",
        f"card_label={label}",
    ]
    if video_nr is not None:
        args.append(f"video_nr={video_nr}")
    return args


def pick_device(preferred: str | None = None) -> str | None:
    """Never substitute another device for an explicitly requested target."""
    if preferred:
        return preferred if is_loopback_device(preferred) else None
    devices = list_loopback_devices()
    return devices[0].path if devices else None
