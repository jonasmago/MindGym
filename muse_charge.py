"""Keep the connection-time OpenMuse reading until telemetry arrives."""
import re
import subprocess
import time
from pathlib import Path

CACHE = Path.home() / ".cache" / "mindgym" / "charge"


def stream(cmd, address):
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, errors="replace") as child:
        for line in child.stdout:
            print(line, end="", flush=True)
            match = re.search(r"Connected to device .*battery ([\d.]+)%", line)
            if match:
                try:
                    CACHE.mkdir(parents=True, exist_ok=True)
                    (CACHE / address).write_text(match[1])
                except OSError as exc:
                    print("Battery cache unavailable", exc)


def initial_charge(name):
    match = re.fullmatch(r"Muse-EEG \(([A-Fa-f0-9:-]+)\)", name)
    if match:
        path = CACHE / match[1]
        try:
            percent = float(path.read_text())
            age = time.time() - path.stat().st_mtime
            if 0 <= percent <= 100 and 0 <= age < 86400:
                return round(percent), time.monotonic() - age
        except (OSError, ValueError):
            pass
