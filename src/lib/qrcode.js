// qrcode.js — Zero-dependency ISO/IEC 18004 QR Code encoder (Byte mode, EC Level M, Versions 1–14)
// Supports up to 362 UTF-8 bytes — produces 100% standard scannable QR matrices for SVG & Canvas.

// GF(256) with primitive polynomial 0x11D
const GF_EXP = new Uint8Array(512);
const GF_LOG = new Uint8Array(256);
{
  let x = 1;
  for (let i = 0; i < 255; i++) {
    GF_EXP[i] = x;
    GF_LOG[x] = i;
    x <<= 1;
    if (x & 0x100) x ^= 0x11d;
  }
  for (let i = 255; i < 512; i++) {
    GF_EXP[i] = GF_EXP[i - 255];
  }
}

function gfMul(a, b) {
  if (a === 0 || b === 0) return 0;
  return GF_EXP[GF_LOG[a] + GF_LOG[b]];
}

function rsGeneratorPoly(degree) {
  let poly = [1];
  for (let i = 0; i < degree; i++) {
    const next = new Array(poly.length + 1).fill(0);
    const factor = GF_EXP[i];
    for (let j = 0; j < poly.length; j++) {
      next[j] ^= poly[j];
      next[j + 1] ^= gfMul(poly[j], factor);
    }
    poly = next;
  }
  return poly;
}

function rsEncode(data, ecLen) {
  const gen = rsGeneratorPoly(ecLen);
  const rem = new Uint8Array(ecLen);
  for (let i = 0; i < data.length; i++) {
    const factor = data[i] ^ rem[0];
    for (let j = 0; j < ecLen - 1; j++) {
      rem[j] = rem[j + 1] ^ gfMul(gen[j + 1], factor);
    }
    rem[ecLen - 1] = gfMul(gen[ecLen], factor);
  }
  return rem;
}

// ISO/IEC 18004 Table 9 for EC Level M (Versions 1..14):
// [ecCodewordsPerBlock, group1Blocks, group1DataCW, group2Blocks, group2DataCW]
const EC_M_TABLE = {
  1:  [10, 1, 16, 0, 0],
  2:  [16, 1, 28, 0, 0],
  3:  [26, 1, 44, 0, 0],
  4:  [18, 2, 32, 0, 0],
  5:  [24, 2, 43, 0, 0],
  6:  [16, 4, 27, 0, 0],
  7:  [18, 4, 31, 0, 0],
  8:  [22, 2, 38, 2, 39],
  9:  [22, 3, 36, 2, 37],
  10: [26, 4, 43, 1, 44],
  11: [30, 1, 50, 4, 51],
  12: [22, 6, 36, 2, 37],
  13: [22, 8, 37, 1, 38],
  14: [24, 4, 40, 5, 41],
};

// Alignment pattern center coordinates (ISO/IEC 18004 Annex E)
const ALIGNMENT_COORDS = {
  1:  [],
  2:  [6, 18],
  3:  [6, 22],
  4:  [6, 26],
  5:  [6, 30],
  6:  [6, 34],
  7:  [6, 22, 38],
  8:  [6, 24, 42],
  9:  [6, 26, 46],
  10: [6, 28, 50],
  11: [6, 30, 54],
  12: [6, 32, 58],
  13: [6, 34, 62],
  14: [6, 26, 46, 66],
};

function totalDataCodewords(ver) {
  const [, b1, d1, b2, d2] = EC_M_TABLE[ver];
  return b1 * d1 + b2 * d2;
}

function selectVersion(byteLen) {
  for (let v = 1; v <= 14; v++) {
    const capBytes = totalDataCodewords(v);
    const countBits = v <= 9 ? 8 : 16;
    const neededBits = 4 + countBits + byteLen * 8;
    if (neededBits <= capBytes * 8) return v;
  }
  return 14;
}

function buildDataCodewords(bytes, ver) {
  const cap = totalDataCodewords(ver);
  const countBits = ver <= 9 ? 8 : 16;
  const maxBytes = Math.floor((cap * 8 - 4 - countBits) / 8);
  const clipped = bytes.length > maxBytes ? bytes.subarray(0, maxBytes) : bytes;

  const bits = [];
  const pushBits = (val, len) => {
    for (let i = len - 1; i >= 0; i--) bits.push((val >>> i) & 1);
  };

  // Byte mode indicator (0100)
  pushBits(0b0100, 4);
  pushBits(clipped.length, countBits);
  for (let i = 0; i < clipped.length; i++) pushBits(clipped[i], 8);

  // Terminator (up to 4 zero bits)
  const totalBits = cap * 8;
  const term = Math.min(4, totalBits - bits.length);
  for (let i = 0; i < term; i++) bits.push(0);

  // Pad to byte boundary
  while (bits.length % 8 !== 0) bits.push(0);

  const out = new Uint8Array(cap);
  let idx = 0;
  for (let i = 0; i < bits.length; i += 8) {
    let b = 0;
    for (let j = 0; j < 8; j++) b = (b << 1) | bits[i + j];
    out[idx++] = b;
  }

  // Alternating pad bytes 0xEC, 0x11
  let padToggle = 0;
  while (idx < cap) {
    out[idx++] = padToggle === 0 ? 0xec : 0x11;
    padToggle ^= 1;
  }
  return out;
}

function interleaveBlocks(dataCW, ver) {
  const [ecPerBlock, b1, d1, b2, d2] = EC_M_TABLE[ver];
  const dataBlocks = [];
  const ecBlocks = [];
  let offset = 0;

  for (let i = 0; i < b1; i++) {
    const blk = dataCW.subarray(offset, offset + d1);
    offset += d1;
    dataBlocks.push(blk);
    ecBlocks.push(rsEncode(blk, ecPerBlock));
  }
  for (let i = 0; i < b2; i++) {
    const blk = dataCW.subarray(offset, offset + d2);
    offset += d2;
    dataBlocks.push(blk);
    ecBlocks.push(rsEncode(blk, ecPerBlock));
  }

  const maxDataLen = Math.max(d1, d2);
  const result = [];
  for (let col = 0; col < maxDataLen; col++) {
    for (let b = 0; b < dataBlocks.length; b++) {
      if (col < dataBlocks[b].length) result.push(dataBlocks[b][col]);
    }
  }
  for (let col = 0; col < ecPerBlock; col++) {
    for (let b = 0; b < ecBlocks.length; b++) {
      result.push(ecBlocks[b][col]);
    }
  }
  return result;
}

function computeFormatBits(mask) {
  // EC Level M = 0b00 (ISO/IEC 18004 Table 25)
  const data = (0b00 << 3) | (mask & 0b111);
  let rem = data << 10;
  const poly = 0x537;
  for (let i = 14; i >= 10; i--) {
    if ((rem >>> i) & 1) rem ^= poly << (i - 10);
  }
  return ((data << 10) | rem) ^ 0x5412;
}

function computeVersionBits(ver) {
  let rem = ver << 12;
  const poly = 0x1f25;
  for (let i = 17; i >= 12; i--) {
    if ((rem >>> i) & 1) rem ^= poly << (i - 12);
  }
  return (ver << 12) | rem;
}

function buildBaseMatrix(ver) {
  const N = ver * 4 + 17;
  const m = Array.from({ length: N }, () => new Uint8Array(N));
  const isFunc = Array.from({ length: N }, () => new Uint8Array(N));

  const setFunc = (r, c, val) => {
    if (r >= 0 && r < N && c >= 0 && c < N) {
      m[r][c] = val ? 1 : 0;
      isFunc[r][c] = 1;
    }
  };

  // Finder patterns + 1-module separators
  const putFinder = (r0, c0) => {
    for (let dr = -1; dr <= 7; dr++) {
      for (let dc = -1; dc <= 7; dc++) {
        const r = r0 + dr;
        const c = c0 + dc;
        if (r < 0 || r >= N || c < 0 || c >= N) continue;
        const inBox = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6;
        const dark = inBox && (
          dr === 0 || dr === 6 || dc === 0 || dc === 6
          || (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4)
        );
        setFunc(r, c, dark);
      }
    }
  };
  putFinder(0, 0);
  putFinder(0, N - 7);
  putFinder(N - 7, 0);

  // Timing patterns
  for (let i = 8; i < N - 8; i++) {
    setFunc(6, i, i % 2 === 0);
    setFunc(i, 6, i % 2 === 0);
  }

  // Alignment patterns
  const coords = ALIGNMENT_COORDS[ver] || [];
  for (let i = 0; i < coords.length; i++) {
    for (let j = 0; j < coords.length; j++) {
      const cr = coords[i];
      const cc = coords[j];
      // Skip finder overlaps
      if ((cr <= 8 && cc <= 8) || (cr <= 8 && cc >= N - 9) || (cr >= N - 9 && cc <= 8)) continue;
      for (let dr = -2; dr <= 2; dr++) {
        for (let dc = -2; dc <= 2; dc++) {
          const dist = Math.max(Math.abs(dr), Math.abs(dc));
          setFunc(cr + dr, cc + dc, dist === 0 || dist === 2);
        }
      }
    }
  }

  // Reserve format info areas + dark module
  for (let i = 0; i <= 8; i++) {
    if (i !== 6) {
      setFunc(8, i, 0);
      setFunc(i, 8, 0);
    }
  }
  for (let i = N - 8; i < N; i++) {
    setFunc(8, i, 0);
    setFunc(i, 8, 0);
  }
  setFunc(N - 8, 8, 1);

  // Version info areas (Version >= 7)
  if (ver >= 7) {
    const vBits = computeVersionBits(ver);
    for (let i = 0; i < 18; i++) {
      const bit = (vBits >>> i) & 1;
      const r = Math.floor(i / 3);
      const c = N - 11 + (i % 3);
      setFunc(r, c, bit);
      setFunc(c, r, bit);
    }
  }

  return { m, isFunc, N };
}

function writeFormatInfo(m, N, mask) {
  const bits = computeFormatBits(mask);
  // Around top-left finder
  const seq1 = [
    [8, 0], [8, 1], [8, 2], [8, 3], [8, 4], [8, 5], [8, 7], [8, 8],
    [7, 8], [5, 8], [4, 8], [3, 8], [2, 8], [1, 8], [0, 8],
  ];
  for (let i = 0; i < 15; i++) {
    const bit = (bits >>> (14 - i)) & 1;
    const [r, c] = seq1[i];
    m[r][c] = bit;
  }
  // Bottom-left and top-right
  for (let i = 0; i < 7; i++) {
    m[N - 1 - i][8] = (bits >>> (14 - i)) & 1;
  }
  for (let i = 0; i < 8; i++) {
    m[8][N - 8 + i] = (bits >>> (7 - i)) & 1;
  }
}

function placeCodewords(m, isFunc, N, codewords) {
  let bitIdx = 0;
  const totalBits = codewords.length * 8;
  let upward = true;

  for (let right = N - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5; // Skip vertical timing column
    for (let step = 0; step < N; step++) {
      const r = upward ? (N - 1 - step) : step;
      for (let dx = 0; dx < 2; dx++) {
        const c = right - dx;
        if (isFunc[r][c]) continue;
        let bit = 0;
        if (bitIdx < totalBits) {
          bit = (codewords[bitIdx >>> 3] >>> (7 - (bitIdx & 7))) & 1;
        }
        m[r][c] = bit;
        bitIdx++;
      }
    }
    upward = !upward;
  }
}

function maskCondition(mask, r, c) {
  switch (mask) {
    case 0: return (r + c) % 2 === 0;
    case 1: return r % 2 === 0;
    case 2: return c % 3 === 0;
    case 3: return (r + c) % 3 === 0;
    case 4: return (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0;
    case 5: return ((r * c) % 2) + ((r * c) % 3) === 0;
    case 6: return (((r * c) % 2) + ((r * c) % 3)) % 2 === 0;
    case 7: return (((r + c) % 2) + ((r * c) % 3)) % 2 === 0;
    default: return false;
  }
}

function evaluatePenalty(m, N) {
  let score = 0;
  // N1: 5+ consecutive same-color modules in row or col
  for (let r = 0; r < N; r++) {
    let runColor = m[r][0];
    let runLen = 1;
    for (let c = 1; c < N; c++) {
      if (m[r][c] === runColor) {
        runLen++;
      } else {
        if (runLen >= 5) score += 3 + (runLen - 5);
        runColor = m[r][c];
        runLen = 1;
      }
    }
    if (runLen >= 5) score += 3 + (runLen - 5);
  }
  for (let c = 0; c < N; c++) {
    let runColor = m[0][c];
    let runLen = 1;
    for (let r = 1; r < N; r++) {
      if (m[r][c] === runColor) {
        runLen++;
      } else {
        if (runLen >= 5) score += 3 + (runLen - 5);
        runColor = m[r][c];
        runLen = 1;
      }
    }
    if (runLen >= 5) score += 3 + (runLen - 5);
  }
  // N2: 2x2 blocks of same color
  for (let r = 0; r < N - 1; r++) {
    for (let c = 0; c < N - 1; c++) {
      const v = m[r][c];
      if (v === m[r][c + 1] && v === m[r + 1][c] && v === m[r + 1][c + 1]) score += 3;
    }
  }
  // N4: dark module balance
  let dark = 0;
  for (let r = 0; r < N; r++) {
    for (let c = 0; c < N; c++) dark += m[r][c];
  }
  const pct = (dark * 100) / (N * N);
  score += Math.floor(Math.abs(pct - 50) / 5) * 10;
  return score;
}

/**
 * Encode any UTF-8 text/URL into a standard scannable ISO/IEC 18004 QR Code matrix.
 * Returns a 2D array of 0/1 values (N x N).
 */
export function encodeQrMatrix(text) {
  const str = String(text || 'https://world.loka.global');
  const bytes = new TextEncoder().encode(str);
  const ver = selectVersion(bytes.length);
  const dataCW = buildDataCodewords(bytes, ver);
  const codewords = interleaveBlocks(dataCW, ver);

  const { m: base, isFunc, N } = buildBaseMatrix(ver);
  placeCodewords(base, isFunc, N, codewords);

  let bestScore = Infinity;
  let bestMatrix = null;

  for (let mask = 0; mask < 8; mask++) {
    const cand = base.map(row => new Uint8Array(row));
    for (let r = 0; r < N; r++) {
      for (let c = 0; c < N; c++) {
        if (!isFunc[r][c] && maskCondition(mask, r, c)) {
          cand[r][c] ^= 1;
        }
      }
    }
    writeFormatInfo(cand, N, mask);
    const sc = evaluatePenalty(cand, N);
    if (sc < bestScore) {
      bestScore = sc;
      bestMatrix = cand;
    }
  }

  return bestMatrix.map(row => Array.from(row));
}
