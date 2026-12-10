# .mg400patch format notes (MG-400 Gen1 V2.1.1 / Gen2 V3.0.3)

Found by diffing the factory presets present in both firmwares, plus listening tests.

## Record layout
| | Gen1 | Gen2 |
|---|---|---|
| single preset | 8416 bytes | 8696 bytes |
| header | 4 bytes: slot index, little-endian (0 = 1A, 1 = 1B, … 4 per bank) | same |
| preset data | one 140-byte block | three 140-byte blocks (S1, S2, S3) |
| then | 36 bytes: IR slot flag + IR name | same, unchanged |
| then | 8236 bytes: embedded IR | same, unchanged |

An AllPatch export is just records concatenated (128 records). Empty slots have an empty name.

## 140-byte block
- `0..11`: module bytes, one per module. Bit `0x40` set = module off; the low bits are the model.
  - Module order: 0 = ?, 1 = CMP, 2 = EFX, 3 = AMP, 4 = EQ, 5 = GATE, 6 = MOD, 7 = DLY, 8 = RVB, 9 = IR, 10 = PL, 11 = ?
- `12..81`: parameter slots, starting at P = 12. Each slot is a count byte followed by its values:
  - CMP @P+3 (4), EFX @P+8 (6), AMP @P+15 (8), EQ @P+24 (12)
  - GATE @P+37 (4), MOD @P+42 (6), DLY @P+49 (8), RVB @P+58 (4), IR @P+63 (6)
  - Inside the IR slot, value 3 (byte 78) is the **IR level**: 0..100 = −12..+12 dB, 50 = 0 dB.
    The next values are low cut and high cut.
- `82..92`: PL / level slot.
  - Gen2 holds 3 values (count byte 85 = 3): PL MIN, PL MAX, and **preset LEVEL** at byte 88 (0..100 = −12..+12 dB).
  - Byte 92: NUX changed `0x03` to `0x0B`.
- `93..104`: chain order. Gen1 starts with module 0; Gen2 has it last.
- `105..120`: preset name. In the file it sits at offset 109 from the record start: 4-byte header + 105.
- `134..139` (Gen1 only): three 16-bit masks of the modules switched on in scenes 1/2/3.
- Gen1 stores flags in the high nibble of parameter bytes (`0x80`+). Gen2 wants the low nibble only.

## Effects in another block's slot

CMP can hold an EFX model, EFX a MOD model, MOD an EFX model and RVB a DLY model.
Gen1 counts on past the slot's own list: CMP 8 is T SCREAMER (3 compressors, then the drives),
EFX 28 is HARMONY (15 drives, then the modulations), MOD 18 is DIST UNO, RVB 13 is PHI DELAY.
Gen2 sets bit `0x20` and uses the number inside the other list: CMP T SCREAMER is `0x25`.
Copied as-is, Gen2 shows an unknown model there and the pedal plays the wrong effect.
A delay in the RVB slot has only 3 params on Gen1. Gen2 reads a 4th one, SUBDIV, where 0 means 1/32,
so fill it in (5 = dotted 1/8, the NUX default) or the delay rings.

## Embedded IR
- A 44-byte WAV header (sometimes zeroed out), then 2048 float32 samples stored time-reversed.
- Gen2 files label the header 24-bit / 6144 bytes, but the payload is still 2048 float32 samples. Both labels work on Gen2.
- Factory IRs peak around +5…+8 dB. Bought or user IRs often peak around +10…+12 dB, which clips on Gen2.

## Things NUX changed by hand on its factory presets
- Some amp parameters were trimmed by a few points, per preset.
- Some preset levels were lowered.
- These are taste tweaks, not rules, so the converter does not copy them.
