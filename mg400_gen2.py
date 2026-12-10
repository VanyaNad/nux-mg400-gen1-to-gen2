#!/usr/bin/env python3
"""Convert NUX MG-400 presets from Gen1 firmware (V2.x) to Gen2 firmware (V3.x).

Input:  Gen1 .mg400patch files (single presets, 8416 bytes) and/or a Gen1 AllPatch
        backup (N x 8416 bytes, as exported by the old QuickTone 2.5.x).
Output: one Gen2 .mg400patch (8696 bytes) per preset, named "<slot> <name>.mg400patch",
        ready to import one by one in QuickTone 2.6.x.

Two fixes are applied:
1. Layout: the same rules NUX applied to its own 56 factory presets V2.1.1 -> V3.0.3
   (derived by diffing them byte by byte): 3 scene blocks with block on/off taken from
   the Gen1 scene masks, volume pedal (PL) enabled, Gen1 high-nibble flags stripped,
   unused parameter slots cleared, level slot widened to 3 values, chain rotated.
2. Headroom: user IRs often boost +9..+12 dB. Gen1 tolerated it; Gen2 clips inside the
   DSP (crackle, "glassy" sound, even at low master). In every scene the IR level is
   lowered so the IR peak is about +1 dB. The preset LEVEL is left as it was: raising it
   to win the loudness back clipped the output and brought the crackle right back.
   Turn up the pedal's master volume instead.

Usage:
  python3 mg400_gen2.py OUT_DIR INPUT [INPUT ...]          convert
  python3 mg400_gen2.py --info INPUT [INPUT ...]           list presets, IR boost, levels
Options:
  --slots 1A,1B,2A-4D   only these slots (by the slot number stored in the file)
  --no-headroom         layout fix only
  --target-db 1.0       IR peak target in dB
  --max-level-db N      raise the preset LEVEL to make up for the IR cut, up to N dB
                        (off by default)
"""
import argparse
import math
import os
import struct
import sys

G1, G2 = 8416, 8696
P = 12                       # parameter region start inside a 140-byte block
SLOTS = [('CMP', 3, 4), ('EFX', 8, 6), ('AMP', 15, 8), ('EQ', 24, 12), ('GATE', 37, 4),
         ('MOD', 42, 6), ('DLY', 49, 8), ('RVB', 58, 4), ('IR', 63, 6)]
PL = 10                      # module index of the volume pedal
# Gen1 model count per module that can host another block type (CMP->EFX, EFX->MOD, MOD->EFX, RVB->DLY)
GEN1_NATIVE = {1: 3, 2: 15, 6: 14, 8: 6}
IR_LEVEL, PRESET_LEVEL = 78, 88   # byte offsets inside a block; 0..100 = -12..+12 dB


def slot_name(idx):
    return f"{idx // 4 + 1}{'ABCD'[idx % 4]}"


def parse_slots(spec):
    out = set()
    for part in spec.upper().split(','):
        a, _, b = part.strip().partition('-')
        def to_idx(s):
            return (int(s[:-1]) - 1) * 4 + 'ABCD'.index(s[-1])
        lo = to_idx(a)
        hi = to_idx(b) if b else lo
        out.update(range(lo, hi + 1))
    return out


def preset_name(rec):
    return rec[109:125].split(b'\0')[0].decode('ascii', 'replace').strip()


# ---------- 1. layout ----------
def base_block(blk):
    b = bytearray(blk)
    # Effects in another block's slot (a drive in CMP, a harmony in EFX...). Gen1 numbers them after
    # the slot's own models; Gen2 numbers them inside the other list and sets bit 0x20.
    for m, native in GEN1_NATIVE.items():
        n = b[m] & 0x1F
        if not b[m] & 0x20 and n > native:
            b[m] = (b[m] & 0x40) | 0x20 | (n - native)
    for i in range(P, P + 70):
        if b[i] >= 0x80:
            b[i] &= 0x0F
    for _, c, cap in SLOTS:
        cnt = b[P + c]
        for j in range(cnt, cap):
            b[P + c + 1 + j] = 0
    # A delay in the RVB slot came with 3 params on Gen1; Gen2 also reads SUBDIV, and 0 there is
    # 1/32 (a metallic ring). Use the NUX default, dotted 1/8.
    if b[8] & 0x20 and b[P + 58] < 4:
        b[P + 58] = 4
        b[P + 62] = 5
    b[P + 70:P + 73] = b'\x00\x00\x00'
    b[P + 73] = 3
    if b[92] == 0x03:
        b[92] = 0x0B
    ch = b[93:105]
    if ch[0] == 0:
        b[93:105] = ch[1:] + ch[:1]
    return b


def scene_block(b, scene):
    s = bytearray(b)
    mask = int.from_bytes(b[134 + 2 * scene:136 + 2 * scene], 'little')
    for m in range(10):
        s[m] = (s[m] & ~0x40) if mask >> m & 1 else (s[m] | 0x40)
    s[PL] &= ~0x40
    return bytes(s)


def to_gen2(rec):
    b = base_block(rec[4:144])
    return bytearray(rec[:4] + b''.join(scene_block(b, k) for k in range(3)) + rec[144:])


# ---------- 2. headroom ----------
def ir_peak_db(d):
    """Peak magnitude (dB) of the embedded IR between ~100 Hz and 5 kHz, or None."""
    t = d[460:]
    # Payload is always 2048 float32 samples at offset 44, stored time-reversed, whatever the
    # 44-byte WAV header says (24 or 32 bit); some presets have the header zeroed but keep the data.
    s = struct.unpack('<2048f', t[44:44 + 8192])[::-1]
    if not any(abs(v) > 1e-6 for v in s) or not all(abs(v) < 16 for v in s):
        return None
    best = -99.0
    for k in range(5, 214, 2):
        w = 2 * math.pi * k / 2048
        re = sum(s[i] * math.cos(w * i) for i in range(2048))
        im = sum(s[i] * math.sin(w * i) for i in range(2048))
        best = max(best, 20 * math.log10(math.hypot(re, im) + 1e-12))
    return best


def comp_after_cab(d):
    """Compressor placed after the cab in the chain: on Gen2 it can still crackle on palm mutes."""
    ch = list(d[4 + 93:4 + 105])
    return ch.index(1) > ch.index(9)


def db2b(db):
    return max(0, min(100, round(50 + db * 100 / 24)))


def b2db(b):
    return (b - 50) * 24 / 100


def headroom(d, target, max_level):
    peak = ir_peak_db(d)
    if peak is None:
        return 0.0
    red = max(0.0, peak - target)
    for s in range(3):
        o = 4 + s * 140
        d[o + IR_LEVEL] = db2b(b2db(d[o + IR_LEVEL]) - red)
        if max_level is not None:
            v = b2db(d[o + PRESET_LEVEL])
            d[o + PRESET_LEVEL] = db2b(max(v, min(v + red, max_level)))
    return red


# ---------- io ----------
def records(path):
    data = open(path, 'rb').read()
    if len(data) % G1:
        if len(data) % G2 == 0:
            sys.exit(f'{path}: already Gen2 format, nothing to convert')
        sys.exit(f'{path}: unknown size {len(data)} (Gen1 records are {G1} bytes)')
    for k in range(len(data) // G1):
        rec = data[k * G1:(k + 1) * G1]
        if preset_name(rec):
            yield struct.unpack('<I', rec[:4])[0], rec


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--info', action='store_true')
    ap.add_argument('--slots')
    ap.add_argument('--no-headroom', action='store_true')
    ap.add_argument('--target-db', type=float, default=1.0)
    ap.add_argument('--max-level-db', type=float, default=None)
    ap.add_argument('paths', nargs='+')
    a = ap.parse_args()
    out = None if a.info else a.paths.pop(0)
    want = parse_slots(a.slots) if a.slots else None
    if out:
        os.makedirs(out, exist_ok=True)
    for path in a.paths:
        for idx, rec in records(path):
            if want is not None and idx not in want:
                continue
            name = preset_name(rec)
            d = to_gen2(rec)
            if a.info:
                peak = ir_peak_db(d)
                print(f'{slot_name(idx):4} {name:16} IR peak {"-" if peak is None else f"{peak:+.1f} dB"}'
                      f'  level {b2db(d[4 + PRESET_LEVEL]):+.1f} dB' + ('  [compressor after the cab]' if comp_after_cab(d) else ''))
                continue
            red = 0.0 if a.no_headroom else headroom(d, a.target_db, a.max_level_db)
            fn = f'{slot_name(idx)} {name}.mg400patch'.replace('/', '-')
            open(os.path.join(out, fn), 'wb').write(d)
            print(f'ok {fn}' + (f'  (IR -{red:.1f} dB, level {b2db(d[4 + PRESET_LEVEL]):+.1f} dB)' if red else '')
                  + ('\n   compressor is after the cab: if this preset crackles, move it to the start of the chain' if comp_after_cab(d) else ''))


if __name__ == '__main__':
    main()
