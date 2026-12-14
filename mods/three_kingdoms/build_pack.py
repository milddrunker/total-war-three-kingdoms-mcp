"""Build a deterministic PFH5 mod containing only our uncompressed campaign script."""

import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENTRY = "script/campaign/mod/strategy_3k.lua"
TARGET = ROOT / "strategy_3k.pack"


def build() -> bytes:
    script = (ROOT / ENTRY).read_bytes().replace(b"\r\n", b"\n")
    # Little-endian length, no compression, NUL-terminated path.
    index = struct.pack("<IB", len(script), 0) + ENTRY.replace("/", "\\").encode("ascii") + b"\0"
    # Mod type 3, no dependencies, one file, fixed timestamp for reproducibility.
    return struct.pack("<4s6I", b"PFH5", 3, 0, 0, 1, len(index), 0) + index + script


if __name__ == "__main__":
    data = build()
    TARGET.write_bytes(data)
    print(f"{TARGET.name} ({len(data)} bytes)")
