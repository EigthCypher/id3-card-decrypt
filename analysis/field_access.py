#!/usr/bin/env python3
"""List every instruction that reads or writes a RAM address.

Why this exists: find_refs.py finds an address only where the program holds
it as a constant. The compiler usually holds the *start* of a group of
variables and adds an offset, so most uses of a variable are missed. This
follows the constants through the registers instead.

How: the program is read straight through once. For each register the script
remembers the value if it is known (loaded from a constant, copied, or added
to) and forgets it otherwise. After a call the registers a function may
change (r0-r7) are forgotten, after a return all of them.

Limits: jumps are not followed, so an address worked out before a branch and
used elsewhere, or indexed in a loop, is missed. Check a "nobody writes it"
result against a field whose uses are known.

Usage (addresses in hex, several allowed; ROM image or extracted program):
    python3 field_access.py <rom.bin> 0c31ce60 0c31ce42

Used on 2026-12-29 for lcl_ver, tunedoff and e1/e2 (see FIELD_MAP.md). Their
addresses per program:
    program                 lcl_ver     tunedoff    e1/e2
    Ver.2 Japan  0026       (none)      0c2bc63a    0c2bc336
    Ver.2 Japan  0026A      0c2bfd10    0c2bfcf2    0c2bf9ee
    Ver.2 Japan  0026B      0c2d4390    0c2d4372    0c2d406e
    Ver.2 export 0027       0c2d5530    0c2d5512    0c2d520e
    Ver.3 Japan  0032B      0c3281e0    0c3281c2    0c327dc2
    Ver.3 Japan  0032C      0c3286e4    0c3286c6    0c3282c6
    Ver.3 export 0033       0c31ce60    0c31ce42    0c31ca42
    Ver.3 Cycraft 0039A     0c326df0    0c326dd2    0c3269d2
"""
import struct
import sys

from sh4dis import Image, RAM_BASE, s8

CODE_END = 0x220000         # code is in the first 2.1 MB, data follows


def accesses(image, wanted):
    """[(instruction address, 'read' or 'write', RAM address)] for wanted."""
    data = image.data
    count = min(len(data), CODE_END) // 2
    words = struct.unpack_from('<%dH' % count, data)
    reg = [None] * 16
    found = []
    forget = 0              # registers to forget after the delay slot

    def hit(pc, kind, addr):
        if addr is not None and addr & 0xffffffff in wanted:
            found.append((pc, kind, addr & 0xffffffff))

    def plus(a, b):
        return None if a is None or b is None else a + b

    for i, op in enumerate(words):
        pc = RAM_BASE + 2 * i
        group, n, m, low, imm = op >> 12, op >> 8 & 15, op >> 4 & 15, op & 15, op & 255
        after, forget = forget, 0
        if op == 0x000b or op & 0xf0ff == 0x402b:                       # rts, jmp
            forget = 16
        elif group == 0xb or op & 0xf0ff in (0x400b, 0x0003):           # bsr, jsr, bsrf
            forget = 8
        elif group == 0xd:                                              # mov.l constant
            at = ((pc + 4) & ~3) + imm * 4 - RAM_BASE
            reg[n] = struct.unpack_from('<I', data, at)[0] if at + 4 <= len(data) else None
        elif group == 9:                                                # mov.w constant
            at = pc + 4 + imm * 2 - RAM_BASE
            reg[n] = struct.unpack_from('<h', data, at)[0] if at + 2 <= len(data) else None
        elif group == 0xe:                                              # mov #imm
            reg[n] = s8(imm)
        elif group == 7:                                                # add #imm
            reg[n] = plus(reg[n], s8(imm))
        elif group == 3:
            if low == 0xc:                                              # add
                reg[n] = plus(reg[n], reg[m])
            elif low in (4, 8, 0xa, 0xb, 0xe, 0xf):
                reg[n] = None
        elif group == 6:
            if low == 3:                                                # mov
                reg[n] = reg[m]
            else:
                if low in (0, 1, 2, 4, 5, 6):                           # load
                    hit(pc, 'read', reg[m])
                if low in (4, 5, 6):                                    # load, then step on
                    reg[m] = plus(reg[m], 1 << (low - 4))
                reg[n] = None
        elif group == 2:
            if low in (0, 1, 2):                                        # store
                hit(pc, 'write', reg[n])
            elif low in (4, 5, 6):                                      # step back, then store
                reg[n] = plus(reg[n], -(1 << (low - 4)))
                hit(pc, 'write', reg[n])
            elif low in (9, 0xa, 0xb, 0xd):
                reg[n] = None
        elif group == 1:                                                # store with offset
            hit(pc, 'write', plus(reg[n], low * 4))
        elif group == 5:                                                # load with offset
            hit(pc, 'read', plus(reg[m], low * 4))
            reg[n] = None
        elif group == 8 and n in (0, 1):                                # byte/word store
            hit(pc, 'write', plus(reg[m], low * (n + 1)))
        elif group == 8 and n in (4, 5):                                # byte/word load
            hit(pc, 'read', plus(reg[m], low * (n - 3)))
            reg[0] = None
        elif group == 0:
            if low in (4, 5, 6):                                        # store at r0 + rn
                hit(pc, 'write', plus(reg[0], reg[n]))
            elif low in (0xc, 0xd, 0xe):                                # load at r0 + rm
                hit(pc, 'read', plus(reg[0], reg[m]))
                reg[n] = None
            elif low in (2, 9, 0xa) and op != 9:
                reg[n] = None
        elif group == 4 and low in (2, 3):                              # push a system register
            reg[n] = plus(reg[n], -4)
        elif group == 4 and low in (6, 7):                              # pop a system register
            reg[n] = plus(reg[n], 4)
        elif group == 4 and (low in (0, 1, 4, 5, 8, 9, 0xc, 0xd) and imm not in (0x11, 0x15)):
            reg[n] = None                                               # shifts
        elif group == 0xc:
            if n == 7:                                                  # mova
                reg[0] = ((pc + 4) & ~3) + imm * 4
            elif n in (4, 5, 6, 9, 0xa, 0xb):
                reg[0] = None
        if after:
            reg[:after] = [None] * after
    return found


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    image = Image(sys.argv[1])
    wanted = [int(a, 16) for a in sys.argv[2:]]
    found = accesses(image, set(wanted))
    for addr in wanted:
        uses = [(pc, kind) for pc, kind, a in found if a == addr]
        print('%08x: %d uses' % (addr, len(uses)))
        for pc, kind in uses:
            print('   %08x  %s' % (pc, kind))


if __name__ == '__main__':
    main()
