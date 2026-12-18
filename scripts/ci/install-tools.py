#!/usr/bin/env python3
"""Install reviewed release binaries after SHA-256 verification; no curl-to-shell."""

import hashlib
import io
import json
import platform
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    system = platform.system().lower()
    machine = platform.machine().lower()
    if (system, machine) not in [("darwin", "arm64"), ("linux", "x86_64")]:
        raise SystemExit("No reviewed binary manifest for this platform. Use Linux x86_64/WSL or extend the reviewed manifest.")
    entries = json.loads(Path(__file__).with_name("tools.json").read_text())
    target = ROOT / ".local/bin"
    target.mkdir(parents=True, exist_ok=True)
    for entry in entries:
        if not entry["platform"].startswith(system):
            continue
        data = urllib.request.urlopen(entry["url"], timeout=60).read()
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise SystemExit("Release archive integrity check failed")
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as archive:
            members = [m for m in archive.getmembers() if m.isfile() and Path(m.name).name == entry["name"]]
            if len(members) != 1:
                raise SystemExit("Unexpected release archive contents")
            binary = archive.extractfile(members[0]).read()
        path = target / entry["name"]
        path.write_bytes(binary)
        path.chmod(0o755)
        print(f"Installed {entry['name']} {entry['version']} (archive SHA-256 verified)")


if __name__ == "__main__":
    main()
