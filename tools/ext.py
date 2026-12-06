"""Code for the extra flash block at 0x0800d400 (see build.py for how it is entered).

RAM used, all above the app's stack top (0x20002d70):
  LOCK 0x20002d9c (pattern + 0x1a00): locked pattern length, valid only while it
       equals the real length.
  EX   0x20002da0: marker, +4 spice amount, +5 spice on, +6 dice (u16),
       +8 undo count, +9 redo count, +10 last note played, +0x10 undo stack, +0xc4 redo stack,
       five 36-byte entries each (32 notes as bytes, lock byte, padding).
"""
EXT = 0x0800D400
EXT_MARK = 0x00C500C5
# CORE stubs run this first; Z is set only if the extra block is really there.
GUARD = """
        movw ip, #0xd400
        movt ip, #0x0800
        ldr.w ip, [ip]
        cmp.w ip, #0x00c500c5
"""

EXTCODE = {
    # Called instead of the stock key handlers. Green and Blue held in sequencer mode:
    # handle the key here and keep the stock edge latches in step, so nothing fires
    # when the modifiers are released before the key.
    "layer": """
        movw r0, #0x1eb8
        movt r0, #0x2000
        ldrb r1, [r0, #7]
        cbz r1, lstock
        ldrb r1, [r0]
        cbz r1, lstock
        movw r3, #0x18
        movt r3, #0x2000
        ldrb r1, [r3, #9]
        cmp r1, #1
        beq lmine
    lstock:
        push.w {r2, r3, r4, r5, r6, r7, r8, sb, sl, fp, ip, lr}
        b.w 0x080073ac
    lmine:
        push {r4, r5, r6, r7, lr}
        mov r5, r0
        movw r6, #0xb2
        movt r6, #0x2000
        movs r4, #0
    lloop:
        movw r1, #{keytab_lo}
        movt r1, #0x0800
        ldrb r0, [r1, r4]
        ldrb r0, [r5, r0]
        ldrb r3, [r6, r4]
        strb r0, [r6, r4]
        cbnz r3, lnext
        cbz r0, lnext
        movw r1, #{jump_lo}
        movt r1, #0x0800
        ldrh.w r1, [r1, r4, lsl #1]
        orr r1, r1, #0x08000000
        blx r1
    lnext:
        adds r4, #1
        cmp r4, #13
        blo lloop
        pop {r4, r5, r6, r7, pc}
    """,
    "nothing": """
        bx lr
    """,
    # out: r2 = EX, initialised. clobbers r3.
    "init": """
        movw r2, #0x2da0
        movt r2, #0x2000
        ldr r3, [r2]
        cmp.w r3, #0x00b200b2
        beq idone
        movs r3, #0
        str r3, [r2, #4]
        str r3, [r2, #8]
        mov.w r3, #0x00b200b2
        str r3, [r2]
    idone:
        bx lr
    """,
    "pack": """
        movw r1, #0x139c
        movt r1, #0x2000
        movs r2, #32
    pkl:
        ldr r3, [r1], #4
        strb r3, [r0], #1
        subs r2, #1
        bne pkl
        add.w r1, r1, #0x1980
        ldrb r3, [r1]
        strb r3, [r0]
        bx lr
    """,
    "unpack": """
        movw r1, #0x139c
        movt r1, #0x2000
        movs r2, #32
    upl:
        ldrb r3, [r0], #1
        str r3, [r1], #4
        subs r2, #1
        bne upl
        add.w r1, r1, #0x1980
        ldrb r3, [r0]
        strb r3, [r1]
        bx lr
    """,
    # Push the current pattern. r4 = stack, r5 = its count. Drops the oldest when full.
    "stpush": """
        push {r6, lr}
        ldrb r6, [r5]
        cmp r6, #5
        bne sproom
        movs r6, #4
        mov r0, r4
        add.w r1, r4, #36
        movs r2, #36
    spl:
        ldr r3, [r1], #4
        str r3, [r0], #4
        subs r2, #1
        bne spl
    sproom:
        movs r0, #36
        mul r0, r6, r0
        add r0, r4
        bl {pack}
        adds r6, #1
        strb r6, [r5]
        pop {r6, pc}
    """,
    "stpop": """
        push {r6, lr}
        ldrb r6, [r5]
        subs r6, #1
        strb r6, [r5]
        movs r0, #36
        mul r0, r6, r0
        add r0, r4
        bl {unpack}
        pop {r6, pc}
    """,
    # A change is about to happen: remember the pattern, forget redo.
    # Keeps r0, r4-r11; clobbers r1-r3, ip.
    "push": """
        push {r0, r4, r5, r6, r7, lr}
        bl {init}
        mov r7, r2
        add.w r4, r7, #0x10
        add.w r5, r7, #8
        bl {stpush}
        movs r0, #0
        strb r0, [r7, #9]
        pop {r0, r4, r5, r6, r7, pc}
    """,
    # r6 = 8 (undo) or 9 (redo), r7 = EX -> r4 = that stack, r5 = its count.
    "sel": """
        adds r5, r7, r6
        sub.w r0, r6, #8
        movs r1, #0xb4
        mul r4, r1, r0
        add r4, r7
        adds r4, #0x10
        bx lr
    """,
    # Move one step from stack r0 to the other: save the present there, take the past.
    "xfer": """
        push {r4, r5, r6, r7, lr}
        mov r6, r0
        bl {init}
        mov r7, r2
        ldrb r0, [r7, r6]
        cbz r0, xdone
        eor r6, r6, #1
        bl {sel}
        bl {stpush}
        eor r6, r6, #1
        bl {sel}
        bl {stpop}
    xdone:
        pop {r4, r5, r6, r7, pc}
    """,
    "undo": """
        movs r0, #8
        b.w {xfer}
    """,
    "redo": """
        movs r0, #9
        b.w {xfer}
    """,
    "length": """
        push {r4, lr}
        bl {push}
        movw r3, #0x139c
        movt r3, #0x2000
        bl {scan}
        add.w r2, r3, #0x1a00
        ldrb r0, [r2]
        cmp r0, r1
        bne snaplen
        lsls r0, r1, #1
        beq snaplen
        cmp r0, #32
        bls fill
        movs r0, #8
        b fill
    snaplen:
        movs r0, #8
        cmp r1, #12
        blo fill
        movs r0, #16
        cmp r1, #24
        blo fill
        movs r0, #32
    fill:
        strb r0, [r2]
        movs r1, #31
    floop:
        movs r2, #0xff
        cmp r1, r0
        bhs fput
        ldr.w r2, [r3, r1, lsl #2]
        cmp r2, #0xff
        bne fput
        movs r2, #0xfe
    fput:
        str.w r2, [r3, r1, lsl #2]
        subs r1, #1
        bpl floop
        pop {r4, pc}
    """,
    # New one-note groove, same length (16 if empty). The note is the last one entered,
    # else the pattern's first, else the keyboard octave's C. Step 1 always plays; the
    # others by GROOVE chance (out of 128). Steps 17-32 mostly repeat 1-16.
    "randomize": """
        push {r4, r5, r6, r7, lr}
        bl {push}
        movw r3, #0x139c
        movt r3, #0x2000
        bl {scan}
        cbnz r1, rhave
        movs r1, #16
    rhave:
        mov r7, r1
        mov r5, r3
        movw r2, #0x18
        movt r2, #0x2000
        ldrb.w r6, [r2, #0x54]
        subs r0, r6, #1
        cmp r0, #0x77
        blo rgen
        movs r4, #0
    rfind:
        ldr.w r6, [r5, r4, lsl #2]
        cmp r6, #0xfe
        blo rgen
        adds r4, #1
        cmp r4, #32
        blo rfind
        ldrb r6, [r2, #5]
        add.w r6, r6, r6, lsl #1
        lsls r6, r6, #2
    rgen:
        movs r4, #0
    rl:
        bl 0x080031d4
        lsrs r0, r0, #8
        cbz r4, rnote
        and r1, r0, #0x7f
        cmp r4, #16
        blo rfresh
        ubfx r0, r0, #8, #3
        cbz r0, rfresh
        sub.w r2, r4, #16
        ldr.w r0, [r5, r2, lsl #2]
        b rst
    rfresh:
        movw r2, #{groove_lo}
        movt r2, #0x0800
        and r3, r4, #15
        ldrb r2, [r2, r3]
        movs r0, #0xfe
        cmp r1, r2
        bhs rst
    rnote:
        mov r0, r6
    rst:
        str.w r0, [r5, r4, lsl #2]
        adds r4, #1
        cmp r4, r7
        blo rl
        pop {r4, r5, r6, r7, pc}
    """,
    # r2 = EX: switch variation on, with a medium amount if it was zero.
    "spon": """
        movs r3, #1
        strb r3, [r2, #5]
        ldrb r3, [r2, #4]
        cbnz r3, sponx
        movs r3, #3
        strb r3, [r2, #4]
    sponx:
        bx lr
    """,
    "dicec": """
        push {r4, lr}
        bl {init}
        ldrh r3, [r2, #6]
        adds r3, r3, r0
        strh r3, [r2, #6]
        bl {spon}
        pop {r4, pc}
    """,
    "dice": """
        movs r0, #1
        b.w {dicec}
    """,
    "diceback": """
        movs r0, #0
        subs r0, #1
        b.w {dicec}
    """,
    "spup": """
        push {r4, lr}
        bl {init}
        ldrb r3, [r2, #4]
        cmp r3, #7
        bhs spupx
        adds r3, #1
        strb r3, [r2, #4]
    spupx:
        movs r3, #1
        strb r3, [r2, #5]
        pop {r4, pc}
    """,
    "spdown": """
        push {r4, lr}
        bl {init}
        ldrb r3, [r2, #4]
        cbz r3, spdnx
        subs r3, #1
        strb r3, [r2, #4]
    spdnx:
        pop {r4, pc}
    """,
    "sptoggle": """
        push {r4, lr}
        bl {init}
        ldrb r3, [r2, #5]
        cbz r3, spturnon
        movs r3, #0
        strb r3, [r2, #5]
        pop {r4, pc}
    spturnon:
        bl {spon}
        pop {r4, pc}
    """,
    # Variation of one step. r0 = step, r1 = word, r2 = EX, r5 = pattern -> r1.
    # Same dice and step always give the same result. clobbers r2-r4, r7.
    # Chances out of 256, for amount 1-7: mute 14 (7 on every fourth step, 0 on step 1),
    # raise 16, fill a rest with the note before it 10, each times the amount.
    "vary": """
        ldrb r4, [r2, #4]
        ldrh r3, [r2, #6]
        movw r7, #0x9e37
        mul r3, r7, r3
        adds r3, r3, r0
        adds r3, #1
        movw r7, #0x79b1
        movt r7, #0x9e37
        mul r3, r7, r3
        eor.w r3, r3, r3, lsr #15
        movw r7, #0xca6b
        movt r7, #0x85eb
        mul r3, r7, r3
        eor.w r3, r3, r3, lsr #13
        cmp r1, #0xfe
        beq vrest
        bhi vout
        cbz r0, vtone
        movs r2, #14
        mul r2, r4, r2
        tst.w r0, #3
        bne vmute
        lsrs r2, r2, #1
    vmute:
        uxtb r7, r3
        cmp r7, r2
        bhs vtone
        movs r1, #0xfe
        bx lr
    vrest:
        lsrs r7, r3, #24
        movs r2, #10
        mul r2, r4, r2
        cmp r7, r2
        bhs vout
        mov r2, r0
    vseek:
        cbz r2, vout
        subs r2, #1
        ldr.w r7, [r5, r2, lsl #2]
        cmp r7, #0xfe
        bhs vseek
        mov r1, r7
    vtone:
        ubfx r7, r3, #8, #8
        lsls r2, r4, #4
        cmp r7, r2
        bhs vout
        ubfx r7, r3, #16, #3
        movw r2, #{tones_lo}
        movt r2, #0x0800
        ldrb r7, [r2, r7]
        adds r7, r7, r1
        cmp r7, #0x77
        bhi vout
        mov r1, r7
    vout:
        bx lr
    """,
    # Every step: variation, then note repeat (Green+Blue+C2 held: play the last note
    # again, whatever the step holds; the sequence position keeps running).
    "spice": """
        bl {init}
        ldrb r3, [r2, #5]
        cbz r3, sprep
        ldrb r3, [r2, #4]
        cbz r3, sprep
        bl {vary}
    sprep:
        bl {init}
        movw r3, #0x1eb8
        movt r3, #0x2000
        ldrb r4, [r3, #7]
        ldrb r7, [r3]
        ands r4, r7
        ldrb r7, [r3, #16]
        ands r4, r7
        cbz r4, spkeep
        ldrb r4, [r2, #10]
        cbz r4, spout
        mov r1, r4
        b spout
    spkeep:
        cmp r1, #0xfe
        bhs spout
        strb r1, [r2, #10]
    spout:
        b.w 0x0800a38c
    """,
    # Write the variation into the pattern (undoable), last step first because a
    # filled rest copies an earlier note.
    "bake": """
        push {r4, r5, r6, r7, lr}
        bl {init}
        ldrb r3, [r2, #5]
        cbz r3, bkend
        ldrb r3, [r2, #4]
        cbz r3, bkend
        bl {push}
        movw r5, #0x139c
        movt r5, #0x2000
        movs r6, #31
    bkl:
        mov r0, r6
        ldr.w r1, [r5, r6, lsl #2]
        bl {init}
        bl {vary}
        str.w r1, [r5, r6, lsl #2]
        subs r6, #1
        bpl bkl
        bl {init}
        movs r3, #0
        strb r3, [r2, #5]
    bkend:
        pop {r4, r5, r6, r7, pc}
    """,
}
# Green+Blue + key, C to C2.
# C undo, C# length, D redo, E groove, F dice back, G dice, G# bake, A spice-,
# A# spice on/off, B spice+ (C2 is note repeat, handled in the step player).
KEYS = ["undo", "length", "redo", "nothing", "randomize", "diceback", "nothing",
        "dice", "bake", "spdown", "sptoggle", "spup", "nothing"]
KEYTAB = bytes([9, 2, 10, 3, 11, 12, 4, 13, 5, 14, 6, 15, 16])
TONES = bytes([12, 12, 12, 7, 12, 19, 24, 7])
# Chance out of 128 that each of 16 steps plays: syncopated, about five notes per bar.
GROOVE = bytes([128, 8, 32, 64, 20, 8, 72, 24, 28, 16, 64, 32, 20, 12, 56, 32])
