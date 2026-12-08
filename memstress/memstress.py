#!/usr/bin/env python3
"""Memory stress test (stdlib only, Windows / Linux / macOS).

Allocates RAM in chunks, writes a pattern to every page so the OS really
commits it, verifies the pattern, holds for a while, then frees it.
Reports how much was allocated, throughput, and any verification errors.

Examples:
  python memstress.py                      # 70% of available RAM, 30 s
  python memstress.py --percent 85 --seconds 120
  python memstress.py --gb 4 --seconds 60  # fixed amount
  python memstress.py --passes 3           # repeat fill/verify 3 times

Stop early with Ctrl+C; memory is released automatically.
"""

import argparse
import ctypes
import os
import platform
import subprocess
import sys
import time

PAGE = 4096
CHUNK_MB_DEFAULT = 256


def available_ram_bytes():
    """Return (total, available) in bytes, or (None, None) if unknown."""
    system = platform.system()
    try:
        if system == "Windows":
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(stat)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return stat.ullTotalPhys, stat.ullAvailPhys

        if system == "Linux":
            info = {}
            with open("/proc/meminfo") as f:
                for line in f:
                    key, _, rest = line.partition(":")
                    info[key] = int(rest.split()[0]) * 1024
            return info["MemTotal"], info.get("MemAvailable", info["MemFree"])

        if system == "Darwin":
            total = int(subprocess.check_output(["sysctl", "-n", "hw.memsize"]))
            out = subprocess.check_output(["vm_stat"]).decode()
            page = int(out.split("page size of ")[1].split(" ")[0])
            free_pages = 0
            for key in ("Pages free", "Pages inactive", "Pages speculative"):
                for line in out.splitlines():
                    if line.startswith(key):
                        free_pages += int(line.split(":")[1].strip().rstrip("."))
            return total, free_pages * page
    except Exception:
        pass
    return None, None


def fmt_gb(n):
    return f"{n / (1024 ** 3):.2f} GB"


def main():
    ap = argparse.ArgumentParser(description="Memory stress test")
    ap.add_argument("--percent", type=float, default=70,
                    help="percent of AVAILABLE RAM to use (default 70)")
    ap.add_argument("--gb", type=float, default=None,
                    help="fixed amount in GB (overrides --percent)")
    ap.add_argument("--seconds", type=float, default=30,
                    help="how long to hold the memory (default 30)")
    ap.add_argument("--chunk-mb", type=int, default=CHUNK_MB_DEFAULT,
                    help="allocation chunk size in MB (default 256)")
    ap.add_argument("--passes", type=int, default=1,
                    help="number of fill+verify passes (default 1)")
    args = ap.parse_args()

    total, avail = available_ram_bytes()
    if args.gb is not None:
        target = int(args.gb * 1024 ** 3)
    else:
        if avail is None:
            print("Could not read available RAM on this OS. Use --gb instead.")
            return 2
        target = int(avail * args.percent / 100)

    if total:
        print(f"Total RAM     : {fmt_gb(total)}")
    if avail is not None:
        print(f"Available RAM : {fmt_gb(avail)}")
    print(f"Target        : {fmt_gb(target)}")
    print(f"Hold          : {args.seconds:.0f} s, passes: {args.passes}")
    print("Press Ctrl+C to stop early.\n")

    chunk_bytes = args.chunk_mb * 1024 * 1024
    errors = 0
    try:
        for p in range(1, args.passes + 1):
            blocks = []
            allocated = 0
            pattern = bytes([(p * 37 + i) % 256 for i in range(PAGE)])
            t0 = time.time()
            while allocated < target:
                size = min(chunk_bytes, target - allocated)
                buf = bytearray(size)
                # Touch every page so the OS actually commits the memory.
                for off in range(0, size, PAGE):
                    buf[off:off + PAGE] = pattern
                blocks.append(buf)
                allocated += size
                print(f"\r  pass {p}: allocated {fmt_gb(allocated)} / {fmt_gb(target)}",
                      end="", flush=True)
            fill_s = time.time() - t0
            print(f"\n  pass {p}: filled in {fill_s:.1f} s "
                  f"({allocated / (1024 ** 2) / max(fill_s, 1e-9):.0f} MB/s)")

            # Hold, then verify.
            end = time.time() + args.seconds
            while time.time() < end:
                time.sleep(min(1.0, max(0.0, end - time.time())))

            bad = 0
            for buf in blocks:
                for off in range(0, len(buf), PAGE):
                    if buf[off:off + PAGE] != pattern:
                        bad += 1
            errors += bad
            print(f"  pass {p}: verify {'OK' if bad == 0 else f'FAILED ({bad} bad pages)'}\n")
            del blocks
    except KeyboardInterrupt:
        print("\nStopped by user.")
    except MemoryError:
        print("\nMemoryError: the system refused more memory. "
              "Try a lower --percent.")
        errors += 1

    print("RESULT:", "PASS" if errors == 0 else f"FAIL ({errors} errors)")
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
