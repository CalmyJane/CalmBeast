"""Build Calm Beast from the stock East Beast v1.5 file.  usage: build.py stock.dfu out.dfu"""
import hashlib
import os
import re
import struct
import sys

from capstone import CS_ARCH_ARM, CS_MODE_MCLASS, CS_MODE_THUMB, Cs
from keystone import KS_ARCH_ARM, KS_MODE_THUMB, Ks

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pke
from ext import EXT, EXT_MARK, EXTCODE, GROOVE, GUARD, KEYS, KEYTAB, TONES

STOCK_SHA = "9c06648a52530f3130c7e368c3db7411b693d8d7682b1d096fe405e0fd8d3b2b"
CAVE, CAVE_END = 0x0800D30C, 0x0800D400  # 0xFF padding inside the stock image

# CORE: small pieces inside the stock image (its padding, and bytes freed by sharing
# identical stock blocks). EXTCODE (ext.py) lives in one extra 1 KB block. CORE enters
# it only through GUARDed stubs, so without the block the firmware behaves like stock
# plus tap recording.
CORE = {
    "scan": """
        movs r1, #32
    sloop:
        subs r1, #1
        bmi sfound
        ldr.w r2, [r3, r1, lsl #2]
        cmp r2, #0xff
        beq sloop
    sfound:
        adds r1, #1
        bx lr
    """,
    "add": """
        ldrb.w r1, [sb, #9]
        cmp r1, #1
        bne stock
        ldrb.w r1, [sb, #0x16]
        cbnz r1, stock
        bl {addpre}
        mov r3, r4
        bl {scan}
        add.w r5, r4, #0x1a00
        cbz r1, empty
        ldrb r2, [r5]
        cmp r2, r1
        beq record
        b stock
    empty:
        strb r1, [r5]
    stock:
        mov r2, sb
        ldrb.w lr, [sb, #9]
        b.w 0x08003310
    record:
        ldrb.w r6, [sb, #0x10]
        cmp r6, r1
        blo running
        movs r6, #0
        b now
    running:
        ldrb.w r5, [sb, #0x1a]
        cbnz r5, now
        ldr.w r7, [sb, #0xac]
        ldr.w r5, [sb, #0xfc]
        subs r7, r7, r5
        ldr.w r5, [sb, #0xbc]
        cmp.w r5, r7, lsl #1
        bhs now
        adds r6, #1
        cmp r6, r1
        blo next
        movs r6, #0
    next:
        str.w r0, [r4, r6, lsl #2]
    done:
        b.w 0x080033d4
    now:
        str.w r0, [r4, r6, lsl #2]
        cmp r0, #0xfe
        bhs done
        strb.w r0, [sb, #0x12]
        mov ip, sb
        pop.w {r4, r5, r6, r7, r8, sb, sl, fp, lr}
        push.w {r4, r5, r6, r7, r8, lr}
        mov r6, ip
        b.w 0x0800a418
    """,
    "loaded": """
        strb.w r0, [r3, #0x30]
        add.w r1, r2, #0x1a00
        strb r0, [r1]
        pop {r4, pc}
    """,
    # Start of the key handler routine: third layer first.
    "g_layer": GUARD + """
        bne layerstock
        b.w {layer}
    layerstock:
        push.w {r2, r3, r4, r5, r6, r7, r8, sb, sl, fp, ip, lr}
        b.w 0x080073ac
    """,
    # Player, step word load: r5 = pattern, r0 = step.
    "g_spice": """
        ldr.w r1, [r5, r0, lsl #2]
    """ + GUARD + """
        bne spstock
        b.w {spice}
    spstock:
        b.w 0x0800a38c
    """,
    # Remember the pattern for undo. Keeps r0, r4-r11; clobbers r1-r3, ip.
    "snap": GUARD + """
        bne nosnap
        b.w {push}
    nosnap:
        bx lr
    """,
    "load": """
        push {r3}
        bl {snap}
        pop {r3}
        ldrb.w r1, [r3, #0x30]
        b.w 0x0800708c
    """,
    "clr": """
        mov.w ip, #0x60
    cloop:
        str.w r4, [r7, ip]
        subs.w ip, ip, #4
        cmp.w ip, #0x10
        bne cloop
        str r4, [r6, #0x78]
        bx lr
    """,
    "addpre": """
        add.w r5, r4, #0x1a00
        ldrb r2, [r5]
        cmp r2, #32
        beq asnap
        ldr r3, [r4, #0x7c]
        cmp r3, #0xff
        beq asnap
        bx lr
    asnap:
        b.w {snap}
    """,
    "clear": """
        bl {snap}
        movs r1, #0
        movw r3, #0x139c
        movt r3, #0x2000
        b.w 0x0800951e
    """,
    "random": """
        bl {snap}
        movs r7, #0xff
        strb r7, [r5, #0xf]
        b.w 0x08008242
    """,
}
ASM = {**CORE, **EXTCODE}

# Identical stock blocks zero all display timers but one (which was just set
# from rX). Each becomes: bl clr / str rX,[r7,#off] / b end, freeing 32 bytes.
TIMERS = [o for o in range(0x14, 0x64, 4)]
SITES = [(0x08007AB8, 1, 0x2C), (0x08007C88, 1, 0x28), (0x08008214, 1, 0x24),
         (0x080087BE, 0, 0x34)]
LAYOUT = [["scan", "add", "loaded", "g_layer", "g_spice", "load"],
          ["clr"], ["snap"], ["addpre"], ["clear", "random"]]


def asm(src, at):
    # Keystone mis-encodes conditional wide branches to absolute targets, so never
    # use them, and check that all branch targets in the output are in the image
    # and that targets outside the cave are ones named in the source.
    code = bytes(Ks(KS_ARCH_ARM, KS_MODE_THUMB).asm(src, at, as_bytes=True)[0])
    size = 0
    for x in Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS).disasm(code, at):
        size += x.size
        if x.mnemonic.startswith(("b", "cb")) and "#" in x.op_str and x.mnemonic not in ("bic", "bics", "bfi", "bfc"):
            t = int(x.op_str.split("#")[-1], 16)
            if not at <= t < at + len(code) and not any(int(w, 16) == t for w in re.findall(r"0x[0-9a-f]+", src)):
                raise ValueError(f"bad branch {x.address:#x} -> {t:#x}")
    if size != len(code):
        raise ValueError("assembled code does not decode cleanly")
    return code


def hw(*x):
    return struct.pack(f"<{len(x)}H", *x)


def patch(image):
    img = bytearray(image)

    def put(a, new, old):
        i = a - pke.BASE
        if bytes(img[i:i + len(old)]) != old or len(new) != len(old):
            raise ValueError(f"mismatch at {a:#x}: {bytes(img[i:i + len(old)]).hex()} / new {new.hex()}")
        img[i:i + len(new)] = new

    def src(name, sym):
        text = ASM[name]
        for k in (*ASM, "keytab_lo", "jump_lo", "groove_lo", "tones_lo"):
            text = text.replace("{" + k + "}", hex(sym.get(k, 0x9000 if k.endswith("_lo") else 0x08009000)))
        return text

    # Place the pieces, then assemble them with every address known.
    sym = {}
    size = {n: len(asm(src(n, {}), CAVE)) for n in ASM}
    regions = [(CAVE, CAVE_END)] + [(a + 8, a + 40) for a, _, _ in SITES]
    for (lo, hi), names in zip(regions, LAYOUT):
        for n in names:
            if lo + size[n] > hi:
                raise ValueError(f"{n} overflows its region by {lo + size[n] - hi}")
            sym[n] = lo
            lo += size[n]
    if len(img) != EXT - pke.BASE:
        raise ValueError("unexpected image size")
    at = EXT + 4
    for n in EXTCODE:
        sym[n] = at
        at += size[n]
    at = (at + 3) & ~3
    sym["jump_lo"], data = at & 0xFFFF, b"".join(struct.pack("<H", (sym[k] | 1) & 0xFFFF) for k in KEYS)
    for name, blob in (("keytab_lo", KEYTAB), ("tones_lo", TONES), ("groove_lo", GROOVE)):
        sym[name] = (at + len(data)) & 0xFFFF
        data += blob
    end = at + len(data)
    img += b"\xff" * (-(-(end - EXT) // 1024) * 1024)
    put(EXT, struct.pack("<I", EXT_MARK), b"\xff" * 4)
    put(at, data, b"\xff" * len(data))
    for a, reg, off in SITES:
        old = img[a - pke.BASE:a - pke.BASE + 40]
        stores = {struct.unpack_from("<H", old, i)[0] for i in range(0, 40, 2)}
        want = {0x67B4} | {0x6004 | 7 << 3 | (o // 4) << 6 for o in TIMERS if o != off}
        if stores != want:
            raise ValueError(f"unexpected block at {a:#x}")
        new = (asm(f"bl {sym['clr']:#x}", a) + hw(0x6000 | (off // 4) << 6 | 7 << 3 | reg)
               + asm(f"b {a + 40:#x}", a + 6))
        put(a, new + b"\xff" * 32, bytes(old))
    for n in ASM:
        code = asm(src(n, sym), sym[n])
        if len(code) != size[n]:
            raise ValueError(f"{n} changed size")
        put(sym[n], code, b"\xff" * len(code))
    # Add note: ldrb.w lr,[sb,#9]
    put(0x0800330C, asm(f"b.w {sym['add']:#x}", 0x0800330C), hw(0xF899, 0xE009))
    # Pattern loaded: strb.w r0,[r3,#0x30]
    put(0x080070A8, asm(f"b.w {sym['loaded']:#x}", 0x080070A8), hw(0xF883, 0x0030))
    # Undo snapshots: clear / random pattern / load
    put(0x0800951A, asm(f"b.w {sym['clear']:#x}", 0x0800951A), hw(0x2100, 0x4B16))
    put(0x0800823E, asm(f"b.w {sym['random']:#x}", 0x0800823E), hw(0x27FF, 0x73EF))
    put(0x08007088, asm(f"b.w {sym['load']:#x}", 0x08007088), hw(0xF893, 0x1030))
    # Third layer: push.w {r2-ip, lr} at the start of the key handlers
    put(0x080073A8, asm(f"b.w {sym['g_layer']:#x}", 0x080073A8), hw(0xE92D, 0x5FFC))
    # Spice: ldr.w r1,[r5,r0,lsl #2] in the player
    put(0x0800A388, asm(f"b.w {sym['g_spice']:#x}", 0x0800A388), hw(0xF855, 0x1020))
    return bytes(img), sym, end


if __name__ == "__main__":
    with open(sys.argv[1], "rb") as f:
        if hashlib.sha256(f.read()).hexdigest() != STOCK_SHA:
            sys.exit("not the stock East Beast v1.5 file")
    header, image, junk = pke.load(sys.argv[1])
    new, sym, end = patch(image)
    out = pke.dump(header, new, junk)
    with open(sys.argv[2], "wb") as f:
        f.write(out)
    print("extension", end - EXT, "bytes, blocks", (len(new) + 1024) // 1024)
    print("checksum", f"{sum(new) & 0xFFFF:04x}", "sha256", hashlib.sha256(out).hexdigest())
