// Same conversion as mg400_gen2.py, for the browser (and node, for testing).
// Keep the two in sync: the output must match byte for byte.
(function (root) {
  const G1 = 8416, G2 = 8696;
  const P = 12;                                   // parameter region start inside a 140-byte block
  const SLOTS = [[3, 4], [8, 6], [15, 8], [24, 12], [37, 4], [42, 6], [49, 8], [58, 4], [63, 6]];
  const PL = 10;                                  // module index of the volume pedal
  // Gen1 model count per module that can host another block type (CMP->EFX, EFX->MOD, MOD->EFX, RVB->DLY)
  const GEN1_NATIVE = [[1, 3], [2, 15], [6, 14], [8, 6]];
  const IR_LEVEL = 78, PRESET_LEVEL = 88;         // 0..100 = -12..+12 dB
  const CMP = 1, IR = 9;

  const slotName = i => `${Math.floor(i / 4) + 1}${'ABCD'[i % 4]}`;

  function presetName(rec) {
    let s = '';
    for (let i = 109; i < 125 && rec[i] !== 0; i++) s += rec[i] < 128 ? String.fromCharCode(rec[i]) : '�';
    return s.trim();
  }

  function baseBlock(blk) {
    const b = Uint8Array.from(blk);
    // Effects in another block's slot: Gen1 numbers them after the slot's own models,
    // Gen2 numbers them inside the other list and sets bit 0x20.
    for (const [m, native] of GEN1_NATIVE) {
      const n = b[m] & 0x1F;
      if (!(b[m] & 0x20) && n > native) b[m] = (b[m] & 0x40) | 0x20 | (n - native);
    }
    for (let i = P; i < P + 70; i++) if (b[i] >= 0x80) b[i] &= 0x0F;
    for (const [c, cap] of SLOTS) for (let j = b[P + c]; j < cap; j++) b[P + c + 1 + j] = 0;
    // A delay in the RVB slot came with 3 params on Gen1; Gen2 also reads SUBDIV, and 0 there is
    // 1/32 (a metallic ring). Use the NUX default, dotted 1/8.
    if ((b[8] & 0x20) && b[P + 58] < 4) { b[P + 58] = 4; b[P + 62] = 5; }
    b[P + 70] = b[P + 71] = b[P + 72] = 0;
    b[P + 73] = 3;
    if (b[92] === 0x03) b[92] = 0x0B;
    if (b[93] === 0) { const ch = Array.from(b.subarray(93, 105)); b.set(ch.slice(1).concat(ch[0]), 93); }
    return b;
  }

  function sceneBlock(b, scene) {
    const s = Uint8Array.from(b);
    const mask = b[134 + 2 * scene] | (b[135 + 2 * scene] << 8);
    for (let m = 0; m < 10; m++) s[m] = (mask >> m) & 1 ? s[m] & ~0x40 : s[m] | 0x40;
    s[PL] &= ~0x40;
    return s;
  }

  function toGen2(rec) {
    const b = baseBlock(rec.subarray(4, 144));
    const d = new Uint8Array(G2);
    d.set(rec.subarray(0, 4), 0);
    for (let k = 0; k < 3; k++) d.set(sceneBlock(b, k), 4 + k * 140);
    d.set(rec.subarray(144), 424);
    return d;
  }

  function irPeakDb(d) {
    const v = new DataView(d.buffer, d.byteOffset + 460 + 44, 8192);
    const s = new Float64Array(2048);
    for (let i = 0; i < 2048; i++) s[2047 - i] = v.getFloat32(i * 4, true);
    if (!s.some(x => Math.abs(x) > 1e-6) || !s.every(x => Math.abs(x) < 16)) return null;
    let best = -99;
    for (let k = 5; k < 214; k += 2) {
      const w = 2 * Math.PI * k / 2048;
      let re = 0, im = 0;
      for (let i = 0; i < 2048; i++) { re += s[i] * Math.cos(w * i); im += s[i] * Math.sin(w * i); }
      best = Math.max(best, 20 * Math.log10(Math.hypot(re, im) + 1e-12));
    }
    return best;
  }

  function roundHalfEven(x) {                     // Python's round()
    const f = Math.floor(x), r = x - f;
    if (r < 0.5) return f;
    if (r > 0.5) return f + 1;
    return f % 2 === 0 ? f : f + 1;
  }
  const db2b = db => Math.max(0, Math.min(100, roundHalfEven(50 + db * 100 / 24)));
  const b2db = b => (b - 50) * 24 / 100;

  function headroom(d, target, maxLevel) {
    const peak = irPeakDb(d);
    if (peak === null) return 0;
    const red = Math.max(0, peak - target);
    for (let s = 0; s < 3; s++) {
      const o = 4 + s * 140;
      d[o + IR_LEVEL] = db2b(b2db(d[o + IR_LEVEL]) - red);
      if (maxLevel !== null) {
        const v = b2db(d[o + PRESET_LEVEL]);
        d[o + PRESET_LEVEL] = db2b(Math.max(v, Math.min(v + red, maxLevel)));
      }
    }
    return red;
  }

  // Compressor placed after the cab: on Gen2 it can still crackle on palm mutes.
  function compAfterCab(d) {
    const ch = Array.from(d.subarray(4 + 93, 4 + 105));
    return ch.indexOf(CMP) > ch.indexOf(IR);
  }

  // data: Uint8Array of a .mg400patch file. Returns { error } or { presets: [...] }.
  function convert(data, opts = {}) {
    const target = opts.targetDb ?? 1.0, maxLevel = opts.maxLevelDb ?? null, fix = opts.headroom ?? true;
    if (data.length % G1) {
      if (data.length % G2 === 0) return { error: 'already in the Gen2 format, nothing to convert' };
      return { error: `not an MG-400 preset file (unexpected size ${data.length} bytes)` };
    }
    const presets = [];
    for (let k = 0; k < data.length / G1; k++) {
      const rec = data.subarray(k * G1, (k + 1) * G1);
      const name = presetName(rec);
      if (!name) continue;
      const idx = (rec[0] | rec[1] << 8 | rec[2] << 16) + rec[3] * 0x1000000;
      const d = toGen2(rec);
      const red = fix ? headroom(d, target, maxLevel) : 0;
      presets.push({
        slot: slotName(idx), name, data: d, irCut: red,
        level: b2db(d[4 + PRESET_LEVEL]), compAfterCab: compAfterCab(d),
        file: `${slotName(idx)} ${name}.mg400patch`.replace(/\//g, '-'),
      });
    }
    return { presets };
  }

  // Minimal zip writer (stored, no compression) for "download all".
  const CRC = (() => {
    const t = new Uint32Array(256);
    for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
    return t;
  })();
  function crc32(a) { let c = 0xFFFFFFFF; for (const x of a) c = CRC[(c ^ x) & 0xFF] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; }

  function zip(files) {                           // files: [{ name, data }]
    const enc = new TextEncoder(), parts = [], central = [];
    let off = 0;
    for (const f of files) {
      const name = enc.encode(f.name), crc = crc32(f.data), n = f.data.length;
      const h = new DataView(new ArrayBuffer(30));
      h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(6, 0x0800, true);
      h.setUint32(14, crc, true); h.setUint32(18, n, true); h.setUint32(22, n, true); h.setUint16(26, name.length, true);
      parts.push(new Uint8Array(h.buffer), name, f.data);
      const c = new DataView(new ArrayBuffer(46));
      c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true); c.setUint16(6, 20, true); c.setUint16(8, 0x0800, true);
      c.setUint32(16, crc, true); c.setUint32(20, n, true); c.setUint32(24, n, true); c.setUint16(28, name.length, true);
      c.setUint32(42, off, true);
      central.push(new Uint8Array(c.buffer), name);
      off += 30 + name.length + n;
    }
    const size = central.reduce((s, p) => s + p.length, 0);
    const e = new DataView(new ArrayBuffer(22));
    e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true);
    e.setUint32(12, size, true); e.setUint32(16, off, true);
    return new Blob([...parts, ...central, new Uint8Array(e.buffer)], { type: 'application/zip' });
  }

  const api = { convert, zip };
  if (typeof module !== 'undefined') module.exports = api; else root.MG400 = api;
})(this);
