"""Flash an East Beast .dfu over USB HID, following the vendor updater's protocol.

usage: flash.py info                     read-only query of the connected device
       flash.py dry <file.dfu>           build and check every packet, touch nothing
       flash.py flash <file.dfu> --sha256 <hash>

Feature reports: 0x60 (63 bytes, commands) and 0x70 (1087 bytes, data). Byte 62 is
a checksum. The reply to a command is report 0x60; byte 2 is the status:
1 busy, 2 ok, 3 error.
"""
import hashlib
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pke

VID, PID_DFU, PID_APP = 0x1ACC, 0x1A59, 0x1A70
CMD, DATA = 0x60, 0x70
BUSY, OK, FAIL = 1, 2, 3


def command(kind, b4=0, block=None, total=None, checksum=None):
    p = bytearray(63)
    p[0:5] = bytes([kind, 0x0F, 0x40, 0x00, b4])
    for i in range(16, 62):
        p[i] = 10
    if block is not None:
        p[9], p[10] = block & 0xFF, block >> 8
    if total is not None:
        p[11], p[12] = total & 0xFF, total >> 8
    if checksum is not None:
        p[13], p[14] = checksum & 0xFF, checksum >> 8
    p[62] = (sum(p[:62]) + CMD) & 0xFF
    return bytes(p)


def data_packet(block, total, chunk):
    assert len(chunk) == 1024
    p = bytearray(1087)
    p[0:5] = bytes([3, 0x0F, 0x40, 0x04, 0x00])
    for i in range(16, 62):
        p[i] = 10
    p[9], p[10] = block & 0xFF, block >> 8
    p[11], p[12] = total & 0xFF, total >> 8
    p[63:] = chunk
    s = 0
    for x in p:  # byte 62 is still 0 here; the updater subtracts 255, not 256
        s += x
        if s > 255:
            s -= 255
    p[62] = (s + DATA) & 0xFF
    return bytes(p)


def prepare(path):
    header, image, junk = pke.load(path)  # raises if the header checksum is wrong
    for want in ("VID:1acc", "DFU_PID:1a59", "APP_PID:1a70", "Count Sum:1"):
        if want not in header:
            raise ValueError(f"header lacks {want}")
    if not header.startswith("Name:PKE_"):
        raise ValueError("not an East Beast (PKE) file")
    payload = image[:pke.JUNK_OFF] + junk + image[pke.JUNK_OFF:]
    if len(payload) % 1024:
        raise ValueError("payload is not a whole number of 1 KB blocks")
    chunks = [payload[i:i + 1024] for i in range(0, len(payload), 1024)]
    total = len(chunks)
    checksum = sum(image) & 0xFFFF
    return {"start": command(2, total=total),
            "data": [data_packet(i, total, c) for i, c in enumerate(chunks)],
            "verify": [command(4, block=i, total=total) for i in range(total)],
            "end": command(5, block=total - 1, total=total, checksum=checksum),
            "total": total, "checksum": checksum}


def devices(pid=None):
    import hid
    return [d for d in hid.enumerate(VID) if pid is None or d["product_id"] == pid]


def open_dev(pid):
    import hid
    found = devices(pid)
    if len(found) != 1:
        raise RuntimeError(f"expected exactly one {VID:04x}:{pid:04x}, found {len(found)}")
    h = hid.device()
    h.open_path(found[0]["path"])
    return h


def send(h, report, payload):
    n = h.send_feature_report(bytes([report]) + payload)
    if n < 0:
        raise RuntimeError(f"send failed: {h.error()}")


def get(h):
    return bytes(h.get_feature_report(CMD, 1088))


def status(h, tries=1000):
    for _ in range(tries):
        try:
            r = get(h)
        except OSError:  # the bootloader can stall a read while it erases
            time.sleep(0.05)
            continue
        if len(r) > 2 and r[0] == CMD and r[2] != BUSY:
            return r[2]
        time.sleep(0.01)
    raise RuntimeError("device stayed busy or stopped answering")


def info():
    for d in devices():
        print(f"{d['vendor_id']:04x}:{d['product_id']:04x} usage {d['usage_page']:04x}/{d['usage']:04x}",
              d["manufacturer_string"], "|", d["product_string"])
    for pid, name in ((PID_APP, "app"), (PID_DFU, "bootloader")):
        if devices(pid):
            h = open_dev(pid)
            print(name, "report 0x60:", get(h)[:16].hex(" "))
            h.close()


def wait_for(pid, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if devices(pid):
            time.sleep(0.5)
            return True
        time.sleep(0.2)
    return False


def flash(path):
    plan = prepare(path)
    if devices(PID_APP):
        h = open_dev(PID_APP)
        print("asking the app to enter update mode")
        send(h, CMD, command(1, b4=0))
        h.close()
        if not wait_for(PID_DFU, 15):
            raise RuntimeError("bootloader did not appear; nothing was written")
    h = open_dev(PID_DFU)
    print("bootloader connected")
    send(h, CMD, plan["start"])
    time.sleep(0.05)
    s = status(h)
    if s != OK:
        raise RuntimeError(f"start refused, status {s}; no blocks sent")
    for i in range(plan["total"]):
        time.sleep(0.02)
        for attempt in range(3):
            send(h, DATA, plan["data"][i])
            send(h, CMD, plan["verify"][i])
            time.sleep(0.01)
            s = status(h)
            if s == OK:
                break
            print(f"block {i}: status {s}, retry {attempt + 1}")
        else:
            raise RuntimeError(f"block {i} rejected; device should still be in update mode")
        print(f"block {i + 1}/{plan['total']} ok", flush=True)
    send(h, CMD, plan["end"])
    time.sleep(0.03)
    s = status(h, 200)
    if s != OK:
        raise RuntimeError(f"final checksum refused, status {s}; not restarting the device")
    print("final checksum accepted, restarting")
    send(h, CMD, command(1, b4=1))
    h.close()
    if not wait_for(PID_APP, 20):
        raise RuntimeError("app did not come back on USB within 20 s")
    print("app is back on USB")


def main():
    a = sys.argv[1:]
    if a == ["info"]:
        return info()
    if len(a) == 2 and a[0] == "dry":
        p = prepare(a[1])
        print(f"blocks {p['total']} checksum {p['checksum']:04x}")
        print("start ", p["start"].hex())
        print("data0 ", p["data"][0][:80].hex())
        print("end   ", p["end"].hex())
        return None
    if len(a) == 4 and a[0] == "flash" and a[2] == "--sha256":
        with open(a[1], "rb") as f:
            got = hashlib.sha256(f.read()).hexdigest()
        if got != a[3].lower():
            sys.exit(f"hash mismatch: file is {got}")
        return flash(a[1])
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
