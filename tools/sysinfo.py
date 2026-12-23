# /// script
# requires-python = ">=3.11"
# dependencies = ["psutil"]
# ///
"""Show this computer's uptime, CPU, memory, disk and battery status."""

import argparse
import platform
import time

import psutil

GIB = 1024**3


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()

    hours, rest = divmod(int(time.time() - psutil.boot_time()), 3600)
    print(f"Host:    {platform.node()} ({platform.platform()})")
    print(f"Uptime:  {hours}h {rest // 60}m")
    print(f"CPU:     {psutil.cpu_percent(interval=1):.0f}%")
    mem = psutil.virtual_memory()
    print(f"Memory:  {mem.used / GIB:.1f} / {mem.total / GIB:.1f} GiB ({mem.percent:.0f}%)")
    for part in psutil.disk_partitions():
        if part.fstype == "squashfs":  # Linux snap packages, always 100% full
            continue
        try:
            disk = psutil.disk_usage(part.mountpoint)
        except OSError:  # e.g. an empty card reader
            continue
        print(f"Disk {part.mountpoint} {disk.free / GIB:.0f} GiB free of {disk.total / GIB:.0f}")
    if battery := psutil.sensors_battery():
        state = "plugged in" if battery.power_plugged else "on battery"
        print(f"Battery: {battery.percent:.0f}% ({state})")


if __name__ == "__main__":
    main()
