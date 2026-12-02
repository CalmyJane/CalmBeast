"""Run the real firmware routines in Unicorn, stock vs patched.  usage: sequencer.py stock.dfu"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import build
import pke
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
from unicorn.arm_const import *

S, PAT, SAVED_PAT, RET, SP = 0x20000018, 0x2000139C, 0x2000141C, 0x08003222, 0x20002D70
LOCK, EX = PAT + 0x1A00, 0x20002DA0
NOW, LAST, INTERVAL = 0x200000C4, 0x20000114, 0x200000D4
E, R = 0xFF, 0xFE  # empty, rest
CALLEE = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8,
          UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11)

src = sys.argv[1]
header, image, junk = pke.load(src)
with open(src, "rb") as f:
    assert pke.dump(header, image, junk) == f.read(), "round trip"
print("container round trip: identical")


class Machine:
    def __init__(self, img):
        self.u = u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        u.mem_map(0x08000000, 0x10000)
        u.mem_map(0x20000000, 0x5000)
        u.mem_write(0x08000000, bytes([255]) * 0x10000)
        u.mem_write(pke.BASE, img)
        self.notes, self.rng = [], 1
        u.hook_add(UC_HOOK_CODE, self.hook)
        self.reset()

    def hook(self, u, a, n, _):
        if a == 0x08006A98:  # note on
            self.notes.append((u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)))
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR) | 1)
        elif a == 0x080031D4:  # rand
            self.rng = (self.rng * 1103515245 + 12345) & 0x7FFFFFFF
            for r in (UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R12):
                u.reg_write(r, 0xDEAD)
            u.reg_write(UC_ARM_REG_R0, self.rng)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR) | 1)

    def reset(self, pat=(), mode=1, lock=0xA5, noise=0xA5):
        u = self.u
        u.mem_write(0x20000000, bytes(0x2D70) + bytes([noise]) * (0x5000 - 0x2D70))  # RAM above the stack: noise
        u.mem_write(S + 7, bytes([0x77]))
        for off, v in ((9, mode), (0x10, 0xFF), (0x30, 0xFF), (0x54, 0xFF), (0x55, 0xFF)):
            self.set(off, v)
        u.mem_write(INTERVAL, struct.pack("<I", 500))
        self.pattern(pat)
        u.mem_write(LOCK, bytes([lock]))
        self.notes.clear()
        self.rng = 1

    def set(self, off, v):
        self.u.mem_write(S + off, bytes([v]))

    def lock(self):
        return self.u.mem_read(LOCK, 1)[0]

    def ex(self):  # amount, on, dice
        return struct.unpack("<BBH", self.u.mem_read(EX + 4, 4))

    def pattern(self, p=None):
        if p is not None:
            self.u.mem_write(PAT, struct.pack("<32I", *(list(p) + [E] * (32 - len(p)))))
        v = list(struct.unpack("<32I", self.u.mem_read(PAT, 128)))
        while v and v[-1] == E:
            v.pop()
        return v

    def call(self, addr, r0=0, r1=0):
        u = self.u
        u.reg_write(UC_ARM_REG_SP, SP)
        u.reg_write(UC_ARM_REG_LR, RET | 1)
        u.reg_write(UC_ARM_REG_R0, r0)
        u.reg_write(UC_ARM_REG_R1, r1)
        want = [0x1111 * (i + 1) for i in range(len(CALLEE))]
        for r, v in zip(CALLEE, want):
            u.reg_write(r, v)
        u.emu_start(addr | 1, RET, count=100000)
        assert u.reg_read(UC_ARM_REG_PC) & ~1 == RET, hex(u.reg_read(UC_ARM_REG_PC))
        assert u.reg_read(UC_ARM_REG_SP) == SP
        assert [u.reg_read(r) for r in CALLEE] == want, "callee-saved registers"

    def add(self, note):
        self.call(0x08003300, note)

    def step(self):
        self.notes.clear()
        self.call(0x0800A29C)
        return self.notes[0][0] if self.notes else None

    def loop(self, count=None):
        self.set(0x10, 0xFF)
        return [self.step() for _ in range(count or len(self.pattern()))]


new, sym, _ = build.patch(image)
stock, pat = Machine(image), Machine(new)
gone = Machine(new[:len(image)])  # the extra block was not written
n = list(range(40, 72))


def do(name, m=pat):
    m.call(sym[name])


def heard(p):
    return [x if x < R else None for x in p]


# 1. Unchanged behaviour when not locked and spice off, with and without the extra block.
cases = 0
for m in (pat, gone):
    for mode in (0, 1, 2):
        for transpose in (0, 1):
            for p in ([], [60], [60, R, 64], n[:8], n):
                for note in (50, R):
                    res = []
                    for k in (stock, m):
                        k.reset(p, mode)
                        k.set(0x16, transpose)
                        k.set(0x54, 62)
                        k.set(0x55, 60)
                        if mode == 2:
                            k.set(0x13, 1)
                        k.add(note)
                        res.append((bytes(k.u.mem_read(0x20000000, 0x2900)), list(k.notes)))
                    assert res[0] == res[1], (mode, transpose, p, note)
                    cases += 1
    for direction in (0, 1):
        for octaves in range(4):
            for p in (n[:4], [60], [60, R, 64], n):
                for noise in (0, 0xA5, 0xFF):
                    res = []
                    for k in (stock, m):
                        k.reset(p, noise=noise)
                        k.set(0x1A, direction)
                        k.set(0x18, octaves)
                        res.append(k.loop(40))
                    assert res[0] == res[1]
                    cases += 1
print(f"note entry and playback identical to stock, extra block present or missing: {cases} cases")
for transpose, mode in ((1, 1), (0, 2), (0, 0)):
    res = []
    for m in (stock, pat):
        m.reset(n[:8], mode, lock=8)
        m.set(0x16, transpose)
        m.set(0x54, 62)
        m.set(0x55, 60)
        m.add(50)
        res.append(m.pattern())
    assert res[0] == res[1]
print("locked + transpose/arp/off: identical to stock")


# 2. Length.
def length(p, presses, lock=0xA5):
    pat.reset(p, lock=lock)
    out = []
    for _ in range(presses):
        do("length")
        out.append(len(pat.pattern()))
        assert pat.lock() == out[-1]
    return out


for count in range(33):
    want = 8 if count < 12 else 16 if count < 24 else 32
    for lock in (0, 0xA5, 0xFF):
        assert length(n[:count], 1, lock) == [want], count
    keep = n[:min(count, want)]
    assert pat.pattern() == keep + [R] * (want - len(keep)), count
assert length(n[:9], 5) == [8, 16, 32, 8, 16]
assert length([], 4) == [8, 16, 32, 8] and length([], 1) == [8] and pat.pattern() == [R] * 8
assert length(n[:8], 2) == [8, 16]
length(n[:9], 1)
assert pat.loop(17) == n[:8] * 2 + n[:1]
print("length: snaps 0..32, cycles 8 -> 16 -> 32 -> 8, player loops it")


# 3. Tap recording.
def tap(note, step, elapsed, p=(), direction=0):
    length(list(p), 1)
    pat.notes.clear()
    pat.set(0x10, step)
    pat.set(0x1A, direction)
    pat.u.mem_write(NOW, struct.pack("<I", 100000))
    pat.u.mem_write(LAST, struct.pack("<I", 100000 - elapsed))
    pat.add(note)
    assert len(pat.pattern()) == 8
    return [i for i, v in enumerate(pat.pattern()) if v == note], list(pat.notes)


for step in range(8):
    assert tap(60, step, 250) == ([step], [(60, 3)])
    assert tap(60, step, 251) == ([(step + 1) % 8], [])
    assert tap(60, step, 400, direction=1)[0] == [step]
assert tap(60, 0xFF, 400) == ([0], [(60, 3)])
tap(R, 3, 10, p=n[:8])
assert pat.pattern() == n[:3] + [R] + n[4:8] and not pat.notes
pat.reset([], lock=0xA5)
for x in n[:9]:
    pat.add(x)
assert pat.pattern() == n[:9] and pat.lock() == 0
length(n[:8], 1)
pat.u.mem_write(SAVED_PAT, struct.pack("<32I", *([70] * 8 + [E] * 24)))
pat.set(0x30, 0)
pat.call(0x08007040)
pat.add(99)
assert pat.pattern() == [70] * 8 + [99], "load returns to step entry"
print("tap recording and unlocking")


# 4. Undo / redo, five levels.
def both():
    return pat.pattern(), pat.lock()


pat.reset([], lock=0)
states = [both()]
for x in n[:9]:
    pat.add(x)
    states.append(both())
for i in range(1, 6):
    do("undo")
    assert both() == states[-1 - i], i
do("undo")
assert both() == states[-6], "sixth undo does nothing"
for i in range(5, 0, -1):
    do("redo")
    assert both() == states[-i], i
do("redo")
assert both() == states[-1], "sixth redo does nothing"
do("undo")
do("undo")
pat.add(99)
assert pat.pattern() == n[:7] + [99]
do("redo")
assert pat.pattern() == n[:7] + [99], "a new change forgets redo"
do("undo")
assert pat.pattern() == n[:7]


def check_undo(change, label):
    before = both()
    change()
    after = both()
    assert before != after, label
    do("undo")
    assert both() == before, (label, "undo")
    do("redo")
    assert both() == after, (label, "redo")


for count in (0, 9, 14, 32):
    pat.reset(n[:count], lock=0)
    check_undo(lambda: do("length"), "length")
pat.reset(n, lock=32)
check_undo(lambda: do("length"), "cut 32 to 8")
pat.reset(n, lock=32)
check_undo(lambda: pat.add(99), "tap into locked 32")
pat.reset(n[:8], lock=0)
check_undo(lambda: do("randomize"), "randomize")
pat.reset(n[:8], lock=0)
pat.u.mem_write(SAVED_PAT, struct.pack("<32I", *([70] * 4 + [E] * 28)))
pat.set(0x30, 0)
check_undo(lambda: pat.call(0x08007040), "load")
pat.reset(n[:31], lock=0)
pat.add(99)
pat.add(98)  # ignored, pattern full
do("undo")
assert pat.pattern() == n[:31], "an ignored note is not an undo step"
for noise in (0, 0xFF, 0xA5, 0x5A):
    pat.reset(n[:8], lock=0, noise=noise)
    do("undo")
    do("redo")
    assert both() == (n[:8], 0), "nothing to undo after power-up"
print("undo/redo: five levels each way, oldest dropped, new change clears redo, safe after power-up")

# 5. Randomize: one-note groove.
hits, steps, counts = [0] * 16, [0] * 16, []
same = half = 0
for seed in range(1, 400):
    for p, last in (([], 0xFF), ([], 33), ([45], 0xFF), ([45, 48, R, 50], 48), (n[:8], 0xFF), (n[:16], 60), (n, 36), (n, 0)):
        pat.reset(p, lock=0)
        pat.set(5, 3)
        pat.set(0x54, last)
        pat.rng = seed * 7919
        do("randomize")
        q = pat.pattern()
        root = last if 1 <= last <= 0x77 else (p[0] if p else 36)
        assert len(q) == (len(p) or 16) and q[0] == root and set(q) <= {root, R}, (p, last, q)
        if len(q) == 16:
            counts.append(q.count(root))
            for i, x in enumerate(q):
                hits[i] += x == root
                steps[i] += 1
        if len(q) == 32:
            same += sum(q[i] == q[i + 16] for i in range(16))
            half += 16
        if len(p) == 4:
            do("undo")
            assert pat.pattern() == p
counts.sort()
print(f"randomize: single note, length kept; 16 steps have {counts[len(counts) // 20]}-{counts[-len(counts) // 20]} notes "
      f"(90%), average {sum(counts) / len(counts):.1f}; second half repeats {same / half:.0%}")
print("  hits per step:", " ".join(f"{100 * h // c}" for h, c in zip(hits, steps)))

# 6. Spice and dice.
base = [36, R, 36, 39, 36, 41, R, 43, 36, 36, R, 39, 41, R, 36, 43]
pat.reset(base)
assert pat.loop() == heard(base)
do("dice")
assert pat.ex() == (3, 1, 1)
roll = {}
for amount in range(1, 8):
    pat.reset(base)
    for _ in range(amount):
        do("spup")
    assert pat.ex() == (amount, 1, 0)
    seen, mute, fill, up, notes, rests, first = set(), 0, 0, 0, 0, 0, 0
    for d in range(300):
        do("dice")
        out = pat.loop()
        roll[amount, d] = out
        assert out == pat.loop(), "same dice, same groove, every loop"
        assert pat.pattern() == base, "stored pattern untouched"
        seen.add(tuple(out))
        for b, o in zip(base, out):
            if b == R:
                rests += 1
                fill += o is not None
            else:
                notes += 1
                mute += o is None
                up += o is not None and o != b
                assert o is None or o - b in (0, 7, 12, 19, 24)
        first += out[0] is None
    assert first == 0, "step 1 always plays"
    print(f"  amount {amount}: {len(seen)} different grooves of 300, muted {mute / notes:.0%}, "
          f"raised {up / notes:.0%}, rests filled {fill / rests:.0%}")
for _ in range(3):
    do("diceback")
assert pat.ex()[2] == 297 and pat.loop() == roll[7, 296], "dice back returns to the same groove"
for _ in range(3):
    do("dice")
assert pat.loop() == roll[7, 299]
do("spup")
assert pat.ex()[0] == 7
groove = pat.loop()
do("sptoggle")
assert pat.ex()[1] == 0 and pat.loop() == heard(base), "toggle: original"
do("sptoggle")
assert pat.loop() == groove, "toggle: groove back"
for _ in range(9):
    do("spdown")
assert pat.ex()[0] == 0 and pat.loop() == heard(base), "amount 0: original"
pat.reset(base)
do("diceback")
assert pat.ex() == (3, 1, 0xFFFF)
pat.loop()
pat.reset(base)
for _ in range(5):
    do("dice")
do("spup")
groove = pat.loop()
do("bake")
assert pat.ex()[1] == 0
assert heard(pat.pattern()) == groove and len(pat.pattern()) == len(base), "bake = groove"
assert pat.loop() == groove
do("undo")
assert pat.pattern() == base
pat.reset(base)
do("bake")
assert pat.pattern() == base, "bake does nothing when off"
pat.reset([116] * 8)
for _ in range(7):
    do("spup")
for _ in range(100):
    do("dice")
    assert all(x is None or x <= 119 for x in pat.loop())
for octaves in range(4):
    pat.reset(base)
    pat.set(0x18, octaves)
    do("dice")
    pat.loop(64)
    pat.set(0x1A, 1)
    pat.loop(64)
print("spice/dice: repeatable, non-destructive, step back and forward, toggle, bake, bounds")

# 7. Note repeat: Green+Blue+C2 held.
BT = 0x20001EB8


def hold(*idx):
    pat.u.mem_write(BT, bytes(1 if k in idx else 0 for k in range(20)))


seq = [36, R, 39, R, R, 41, 43, R]
for octaves in (0, 1, 2, 3):
    for at in range(1, 9):
        for mode in (1,):
            pat.reset(seq)
            pat.set(0x18, octaves)
            pat.set(0x10, 0xFF)
            plain = [pat.step() for _ in range(24)]
            pat.reset(seq)
            pat.set(0x18, octaves)
            pat.set(0x10, 0xFF)
            got = [pat.step() for _ in range(at)]
            hold(7, 0, 16)
            rep = [pat.step() for _ in range(7)]
            hold()
            got2 = [pat.step() for _ in range(24 - at - 7)]
            assert got == plain[:at] and got2 == plain[at + 7:], "sequence carries on in place"
            raw = [x for x in seq[:at] if x < R][-1]
            assert all(x is not None and (x - raw) % 12 == 0 and 0 <= x - raw <= 12 * octaves for x in rep)
            if octaves == 0:
                assert rep == [raw] * 7
            assert pat.pattern() == seq
for held in ((7, 0), (16,), (7, 16), (0, 16)):
    pat.reset(seq)
    hold(*held)
    assert pat.loop() == heard(seq), "all three buttons needed"
pat.reset([R] * 8)
hold(7, 0, 16)
assert pat.loop() == [None] * 8, "nothing played yet: nothing to repeat"
pat.reset(seq)
pat.loop()
do("dice")
hold(7, 0, 16)
assert pat.loop() == [43] * 8, "repeats through spice"
hold()
gone.reset(seq)
gone.u.mem_write(BT, bytes([1]) * 20)
assert gone.loop() == heard(seq), "no extra block: stock"
print("note repeat: holds the current note, carries on in place, works with octaves and spice")
print("ALL PASS")
