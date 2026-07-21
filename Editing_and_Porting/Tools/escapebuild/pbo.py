"""Cross-platform PBO reader/writer for Escape mission PBOs.

Mission PBOs are stored uncompressed, which keeps this simple enough to avoid a
dependency on cpbo.exe and lets the build run on CI Linux runners.

Layout:
    product entry   : \0 "Vers" + 16 zero bytes, then null-terminated extension
                      strings, terminated by an empty string
    file entries    : name\0 + packing, original_size, reserved, timestamp, size
    terminator      : empty name + 20 zero bytes
    file data       : concatenated, in header order
    trailer         : \0 + SHA1 of everything above
"""

import hashlib
import os
import struct

PRODUCT_MAGIC = b"Vers"


def _header_entry(name: bytes, size: int, timestamp: int = 0) -> bytes:
    return name + b"\0" + struct.pack("<5I", 0, size, 0, timestamp, size)


def _collect(src_dir: str) -> list:
    found = []
    for root, _dirs, names in os.walk(src_dir):
        for name in names:
            full = os.path.join(root, name)
            rel = os.path.relpath(full, src_dir).replace(os.sep, "\\")
            found.append((rel, full))
    # Deterministic ordering keeps byte-comparison baselines stable.
    found.sort(key=lambda pair: pair[0].lower())
    return found


def pack(src_dir: str, out_path: str, prefix: str = None) -> int:
    """Write src_dir as a PBO. Returns the byte size written."""
    if prefix is None:
        prefix = os.path.basename(os.path.normpath(src_dir))

    body = bytearray()
    body += b"\0" + PRODUCT_MAGIC + struct.pack("<4I", 0, 0, 0, 0)
    body += b"prefix\0" + prefix.encode("utf-8") + b"\0"
    body += b"\0"

    entries = _collect(src_dir)
    payloads = []
    for rel, full in entries:
        with open(full, "rb") as handle:
            data = handle.read()
        payloads.append(data)
        body += _header_entry(rel.encode("utf-8"), len(data))
    body += _header_entry(b"", 0)

    for data in payloads:
        body += data

    blob = bytes(body)
    with open(out_path, "wb") as handle:
        handle.write(blob)
        handle.write(b"\0")
        handle.write(hashlib.sha1(blob).digest())
    return os.path.getsize(out_path)


def _read_cstring(handle) -> bytes:
    out = bytearray()
    while True:
        char = handle.read(1)
        if char in (b"", b"\0"):
            return bytes(out)
        out += char


def unpack(pbo_path: str, dest_dir: str) -> list:
    """Extract a PBO. Returns [(name, size), ...] in header order."""
    with open(pbo_path, "rb") as handle:
        entries = []
        while True:
            name = _read_cstring(handle)
            raw = handle.read(20)
            packing = raw[:4]
            size = struct.unpack("<I", raw[16:20])[0]

            if name == b"" and packing == PRODUCT_MAGIC:
                while _read_cstring(handle) != b"":
                    pass
                continue
            if name == b"" and size == 0:
                break
            entries.append((name.decode("utf-8"), size))

        for name, size in entries:
            data = handle.read(size)
            target = os.path.join(dest_dir, name.replace("\\", os.sep))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as out:
                out.write(data)
    return entries


def verify(pbo_path: str) -> bool:
    """Check the trailing SHA1 matches the body."""
    with open(pbo_path, "rb") as handle:
        blob = handle.read()
    if len(blob) < 21 or blob[-21] != 0:
        return False
    return hashlib.sha1(blob[:-21]).digest() == blob[-20:]
