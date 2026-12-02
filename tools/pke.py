"""East Beast .dfu container.

ASCII header, then hex lines of 16 bytes. The payload is the linked app image
(base 0x08003000) with one 1 KB random block inserted at 0x2400. The header
checksum is the 16-bit byte sum of the image without that block.
"""
import re

BASE = 0x08003000
JUNK_OFF, JUNK_LEN = 0x2400, 0x400


def load(path):
    with open(path, "rb") as f:
        raw = f.read()
    i = raw.index(b"File1:")
    j = raw.index(b"\r\n", i) + 2
    header = raw[:j].decode("ascii")
    payload = bytes.fromhex(raw[j:].replace(b"\r\n", b"").decode("ascii"))
    junk = payload[JUNK_OFF:JUNK_OFF + JUNK_LEN]
    image = payload[:JUNK_OFF] + payload[JUNK_OFF + JUNK_LEN:]
    want = int(re.search(r"File1:0/([0-9a-fA-F]{4})", header)[1], 16)
    got = sum(image) & 0xFFFF
    if got != want:
        raise ValueError(f"checksum {got:04x} != header {want:04x}")
    return header, image, junk


def dump(header, image, junk):
    header = re.sub(r"(File1:0/)[0-9a-fA-F]{4}",
                    lambda m: f"{m[1]}{sum(image) & 0xFFFF:04x}", header)
    p = image[:JUNK_OFF] + junk + image[JUNK_OFF:]
    lines = [p[k:k + 16].hex().upper() for k in range(0, len(p), 16)]
    return header.encode() + ("\r\n".join(lines) + "\r\n").encode()
