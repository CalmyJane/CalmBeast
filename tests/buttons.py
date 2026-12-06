"""Press every button combination, twice, in every mode, on stock and patched images
and compare RAM and hardware-facing calls.  usage: buttons.py stock.dfu"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import build
import pke
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
from unicorn.arm_const import *

S, PAT, BT, RET = 0x20000018, 0x2000139C, 0x20001EB8, 0x08003222
KEYS = dict(zip("C C# D D# E F F# G G# A A# B C2".split(), (9, 2, 10, 3, 11, 12, 4, 13, 5, 14, 6, 15, 16)))
MODS = {"none": [], "Green": [7], "Blue": [0], "Green+Blue": [7, 0], "Oct+": [1], "Oct-": [8],
        "Oct+Oct-": [1, 8], "Green+Oct+": [7, 1], "Green+Oct-": [7, 8], "Blue+Oct+": [0, 1], "Blue+Oct-": [0, 8]}
STUBS = (0x08006FD4, 0x08009B2C, 0x080046A4, 0x0800AEA4, 0x0800A9A8, 0x08006A98, 0x080067D8, 0x08009A50,
         0x0800B358, 0x08009D20, 0x08009AC0, 0x080072BC, 0x0800A746, 0x08004B14)
IGNORE = range(0x2970, 0x2D70)  # stack


def run(img, mods, key, mode, flip, script=None):
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for a, n in ((0x08000000, 0x10000), (0x20000000, 0x5000), (0x40000000, 0x30000), (0xE0000000, 0x10000)):
        u.mem_map(a, n)
    u.mem_write(pke.BASE, img)
    for src, dst, ln, fn in struct.iter_unpack("<4I", img[0x971C:0x973C]):  # the firmware's own RAM init
        for r, v in ((UC_ARM_REG_R0, src), (UC_ARM_REG_R1, dst), (UC_ARM_REG_R2, ln),
                     (UC_ARM_REG_SP, 0x20004FF0), (UC_ARM_REG_LR, RET | 1)):
            u.reg_write(r, v)
        u.emu_start(fn | 1, RET, count=500000)
    for o, v in ((9, mode), (7, 0x77), (0x10, 2), (0x30, 0xFF), (0x54, 0xFF), (0x55, 0xFF), (5, 3), (0x2C, flip)):
        u.mem_write(S + o, bytes([v]))
    u.mem_write(PAT, struct.pack("<32I", *([60, 62, 64, 65] + [0xFF] * 28)))
    u.mem_write(0x200000D4, struct.pack("<I", 500))
    u.mem_write(0x200000C4, struct.pack("<I", 100000))
    log, seed = [], [1]

    def ret():
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR) | 1)

    def code(u, a, n, _):
        if a in STUBS:
            log.append((a, u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1) if a == 0x08006FD4 else 0))
            ret()
        elif a == 0x080031D4:
            seed[0] = (seed[0] * 1103515245 + 12345) & 0x7FFFFFFF
            u.reg_write(UC_ARM_REG_R0, seed[0] >> 8)
            ret()
    u.hook_add(UC_HOOK_CODE, code)
    u.hook_add(UC_HOOK_MEM_WRITE, lambda u, t, a, n, v, _: log.append((a, v, n)), begin=0x40000000, end=0x4002FFFF)

    def loop():
        for f in (0x080073A8, 0x080095D0, 0x08003510):
            u.reg_write(UC_ARM_REG_SP, 0x20002D70)
            u.reg_write(UC_ARM_REG_LR, RET | 1)
            u.emu_start(f | 1, RET, count=200000)
            assert u.reg_read(UC_ARM_REG_PC) & ~1 == RET and u.reg_read(UC_ARM_REG_SP) == 0x20002D70
    if script is not None:
        shots = []
        for buttons in script:
            u.mem_write(BT, bytes(1 if b in buttons else 0 for b in range(20)))
            loop()
            p = list(struct.unpack("<32I", u.mem_read(PAT, 128)))
            while p and p[-1] == 0xFF:
                p.pop()
            shots.append(p)
        return shots
    for m in mods:
        u.mem_write(BT + m, b"\1")
    loop()
    for _ in range(2):
        u.mem_write(BT + key, b"\1")
        loop()
        u.mem_write(BT + key, b"\0")
        loop()
    ram = bytearray(u.mem_read(0x20000000, 0x2D70))
    for i in IGNORE:
        ram[i] = 0
    return bytes(ram), log


image = pke.load(sys.argv[1])[1]
new = build.patch(image)[0]
gone = new[:len(image)]  # the extra block was not written
for label, img in (("extra block present", new), ("extra block missing", gone)):
    same, diff = 0, []
    for mode in (0, 1, 2):
        for flip in (0, 1):
            for mn, mods in MODS.items():
                for kn, key in KEYS.items():
                    a, b = run(image, mods, key, mode, flip), run(img, mods, key, mode, flip)
                    if a == b:
                        same += 1
                    else:
                        diff.append((("off", "seq", "arp")[mode], mn, kn))
    print(label, "- identical:", same, "different:", len(diff), sorted({d[:2] for d in diff}))
    # In arp mode the first Blue+E press switches to the sequencer, so the second is ours.
    assert all(d[:2] == ("seq", "Green+Blue") or d == ("arp", "Green+Blue", "E") for d in diff)
    assert img is new or not diff

# Third layer through real key presses: hold Green, hold Blue, tap keys.
N = [60, 62, 64, 65]


def play(*script, img=new, mode=1):
    return run(img, [], None, mode, 0, script)


def tap(*names):
    out = [{7}, {7, 0}]
    for k in names:
        out += [{7, 0, KEYS[k]}, {7, 0}]
    return out + [{7}, set()]


assert play(*tap("C#"))[-1] == N + [254] * 4
assert play(*tap("C#"), *tap("C"))[-1] == N
assert play(*tap("C#"), *tap("C"), *tap("D"))[-1] == N + [254] * 4
assert play(*tap("C#", "C#", "C#"))[-1] == N + [254] * 28
assert play(*tap("C#", "C#", "C#", "C", "C"))[-1] == N + [254] * 4
assert play({9}, set(), {9}, set(), *tap("C"))[-1] == N + [36]
for name, press in (("clear", [{7}, {7, 16}, {7}, set()]), ("random", [{0}, {0, 12}, {0}, set()]),
                    ("note", [{9}, set()]), ("rest", [{7}, {7, 15}, {7}, set()]), ("E", tap("E"))):
    shots = play(*press, *tap("C"), *tap("D"))
    changed = shots[len(press) - 1]
    assert changed != N and shots[len(press) + len(tap("C")) - 1] == N and shots[-1] == changed, name
q = play(*tap("E"))[-1]
assert len(q) == 4 and all(x in N + [254] for x in q)
for k in ("D#", "F#", "C2"):  # unassigned
    assert all(p == N for p in play(*tap(k)))
for k in ("F", "G", "A", "A#", "B"):  # variation never touches the pattern
    assert all(p == N for p in play(*tap(k, k, k)))
# Letting go in any order must not play or add a note.
for k in KEYS:
    for order in ([{0, KEYS[k]}, {KEYS[k]}, set()], [{7, KEYS[k]}, {KEYS[k]}, set()], [{KEYS[k]}, set()]):
        a = play({7}, {7, 0}, {7, 0, KEYS[k]}, *order)
        assert all(p == a[2] for p in a[2:]), (k, order)
# Holding a key does not repeat it; a key held before the modifiers does nothing.
assert play({7}, {7, 0}, *[{7, 0, KEYS["C#"]}] * 5)[-1] == N + [254] * 4
assert play({KEYS["C#"]}, {KEYS["C#"], 7}, {KEYS["C#"], 7, 0}, set())[-1] == N + [37]
# Off and arp modes, or no extra block: stock.
for mode in (0, 2):
    for k in KEYS:
        assert play(*tap(k), mode=mode) == play(*tap(k), mode=mode, img=image)
for k in KEYS:
    assert play(*tap(k), img=gone) == play(*tap(k), img=image)
print("third layer by key presses: ok")
print("ALL PASS")
