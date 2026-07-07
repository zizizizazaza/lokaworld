// Dot-globe — a point-cloud Earth rendered as small ring outlines, à la the
// Aaru "rendering human granularity" hero. A lat/long grid of rings on a
// sphere; land cells glow bright, ocean cells stay faint, so the continents
// read out of the dots. Front hemisphere only; depth fades toward the limb.
//
// v1 land mask is a hand-authored set of coarse continent polygons —
// recognizable, not survey-accurate. Swap `CONTINENTS` for a real
// equirectangular land bitmap later for true geographic fidelity.
//
// mountDotGlobe(canvas, opts) → { renderStatic, start, stop, resize }

const CONTINENTS = [
  // North America
  [[-168,65],[-160,71],[-140,70],[-120,71],[-95,73],[-82,73],[-64,60],[-64,46],[-70,42],[-81,25],[-97,18],[-105,20],[-114,29],[-124,40],[-124,48],[-135,57],[-150,59],[-168,65]],
  // Greenland
  [[-45,60],[-28,60],[-18,70],[-22,80],[-40,83],[-56,80],[-58,70],[-45,60]],
  // South America
  [[-80,9],[-60,11],[-50,0],[-35,-6],[-38,-20],[-48,-25],[-58,-35],[-66,-45],[-71,-53],[-74,-50],[-72,-38],[-70,-28],[-72,-18],[-79,-5],[-80,9]],
  // Europe
  [[-10,36],[-9,44],[-2,49],[3,51],[-4,58],[6,62],[14,66],[26,71],[40,66],[38,55],[30,48],[24,44],[14,40],[3,43],[-6,36],[-10,36]],
  // Africa
  [[-17,15],[-16,28],[-8,35],[11,37],[25,32],[34,31],[43,12],[51,12],[42,-4],[40,-16],[32,-27],[20,-35],[12,-18],[9,4],[-8,5],[-17,15]],
  // Asia
  [[38,45],[46,55],[60,68],[90,75],[115,74],[145,72],[168,68],[150,60],[140,52],[142,45],[132,42],[122,40],[128,35],[122,30],[120,22],[108,20],[105,10],[100,6],[95,16],[88,22],[80,8],[77,8],[72,20],[60,25],[52,38],[44,40],[38,45]],
  // India-ish extra fill
  [[68,24],[78,30],[88,24],[80,8],[72,16],[68,24]],
  // Australia
  [[114,-22],[130,-12],[142,-11],[150,-24],[153,-28],[148,-38],[138,-38],[128,-32],[116,-34],[114,-22]],
  // Southeast Asia island smears
  [[95,5],[120,0],[130,-5],[118,-8],[100,-2],[95,5]],
  // Japan smear
  [[130,32],[140,38],[143,44],[138,36],[132,31],[130,32]],
  // Antarctica hint (thin bottom band)
  [[-180,-78],[180,-78],[180,-88],[-180,-88],[-180,-78]],
];

function buildLandMask(W, H) {
  const cv = document.createElement('canvas');
  cv.width = W; cv.height = H;
  const c = cv.getContext('2d');
  c.fillStyle = '#000'; c.fillRect(0, 0, W, H);
  c.fillStyle = '#fff';
  const px = (lon) => ((lon + 180) / 360) * W;
  const py = (lat) => ((90 - lat) / 180) * H;
  for (const poly of CONTINENTS) {
    c.beginPath();
    poly.forEach(([lon, lat], i) => {
      const x = px(lon), y = py(lat);
      if (i === 0) c.moveTo(x, y); else c.lineTo(x, y);
    });
    c.closePath();
    c.fill();
  }
  return c.getImageData(0, 0, W, H).data;
}

export function mountDotGlobe(canvas, opts = {}) {
  const ctx = canvas.getContext('2d');
  const tilt = opts.tilt != null ? opts.tilt : 0.42;
  const spinSpeed = opts.spinSpeed != null ? opts.spinSpeed : 0.00026; // rad/ms (~24s / rev)
  const startRot = opts.startRot != null ? opts.startRot : 0.6;

  // land lookup
  const MW = 512, MH = 256;
  const mask = buildLandMask(MW, MH);
  const isLand = (lon, lat) => {
    const x = Math.floor(((lon + 180) / 360) * MW) % MW;
    const y = Math.floor(((90 - lat) / 180) * MH);
    const i = (y * MW + (x < 0 ? x + MW : x)) * 4;
    return mask[i] > 127;
  };

  // FLAT 2D dot grid clipped to a circle (orthographic disc — not a 3D
  // sphere). Each cell holds a fixed screen position (nx,ny) and the front-
  // hemisphere z it maps to; land/ocean is sampled per frame from the
  // rotating globe, so continents scroll across a flat, uniform dot grid.
  const hash = (i) => { const x = Math.sin(i * 12.9898 + 4.1) * 43758.5453; return x - Math.floor(x); };

  const COLS = opts.cols || 42;
  const pts = [];
  let idx = 0;
  for (let iy = 0; iy < COLS; iy++) {
    const ny = -1 + (2 * (iy + 0.5)) / COLS;
    for (let ix = 0; ix < COLS; ix++) {
      const nx = -1 + (2 * (ix + 0.5)) / COLS;
      const r2 = nx * nx + ny * ny;
      if (r2 > 0.97) continue;                  // clip to the disc
      pts.push({
        nx, ny, z: Math.sqrt(1 - r2),
        ph: (idx * 2.3994) % 6.2832,
        r1: hash(idx * 3.7),                    // ocean-speckle roll (fixed per cell)
        r2v: hash(idx * 5.31),                  // land texture roll (fixed per cell)
      });
      idx++;
    }
  }
  const DEG = 180 / Math.PI;

  // Sprites (color themeable via opts.color):
  //  solid       — filled disc with a small punched centre hole ("◎")
  //  hollow      — thin ring outline
  //  solidGlyph* — filled disc with a letter/digit knocked out (sparse accent)
  const COLOR = opts.color || '#eef4ff';
  const GLYPHS = (opts.glyphs || 'LOKA0147').split('');
  const SP = 30;
  const R0 = SP / 2 - 4;
  const solid = document.createElement('canvas');
  solid.width = SP; solid.height = SP;
  {
    const g = solid.getContext('2d');
    g.fillStyle = COLOR;
    g.beginPath(); g.arc(SP / 2, SP / 2, R0, 0, Math.PI * 2); g.fill();
    g.globalCompositeOperation = 'destination-out';        // punch the centre hole
    g.beginPath(); g.arc(SP / 2, SP / 2, R0 * 0.32, 0, Math.PI * 2); g.fill();
  }
  const hollow = document.createElement('canvas');
  hollow.width = SP; hollow.height = SP;
  {
    const g = hollow.getContext('2d');
    g.strokeStyle = COLOR; g.lineWidth = 1.7;
    g.beginPath(); g.arc(SP / 2, SP / 2, R0 * 0.82, 0, Math.PI * 2); g.stroke();
  }
  const solidGlyphs = GLYPHS.map((ch) => {
    const cv = document.createElement('canvas');
    cv.width = SP; cv.height = SP;
    const g = cv.getContext('2d');
    g.fillStyle = COLOR;
    g.beginPath(); g.arc(SP / 2, SP / 2, R0, 0, Math.PI * 2); g.fill();
    g.globalCompositeOperation = 'destination-out';        // knock the glyph out
    g.font = `700 ${Math.round(SP * 0.46)}px 'JetBrains Mono', monospace`;
    g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillText(ch, SP / 2, SP / 2 + 0.5);
    return cv;
  });

  let W = 0, Hc = 0, dpr = 1;
  function resize() {
    dpr = Math.min(2, window.devicePixelRatio || 1);
    W = Math.max(1, canvas.clientWidth);
    Hc = Math.max(1, canvas.clientHeight);
    canvas.width = W * dpr; canvas.height = Hc * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function draw(rot, time, twinkleOn) {
    ctx.clearRect(0, 0, W, Hc);                    // transparent — sits on the dark hero
    const cx = W / 2, cy = Hc / 2;
    const R = Math.min(W, Hc) * 0.47;
    const cell = (2 * R) / COLS;
    const s = cell * 0.92;                          // ring roughly fills its cell
    const cr = Math.cos(rot), sr = Math.sin(rot);
    const ct = Math.cos(tilt), st = Math.sin(tilt);
    for (const p of pts) {
      // un-project the flat cell back to geographic coords on the globe:
      // remove view tilt (X), then the spin (Y) → geo unit vector.
      const y1 = p.ny * ct + p.z * st;
      const z1 = -p.ny * st + p.z * ct;
      const gx = p.nx * cr - z1 * sr;
      const gy = y1;
      const gz = p.nx * sr + z1 * cr;
      const lat = Math.asin(Math.max(-1, Math.min(1, gy))) * DEG;
      const lon = Math.atan2(gx, gz) * DEG;
      const land = isLand(lon, lat);
      const sx = cx + p.nx * R, sy = cy - p.ny * R;
      // Texture is anchored to GEOGRAPHY (quantized lon/lat hash), not to the
      // screen grid — so ocean speckle and land texture rotate with the globe
      // instead of sitting frozen while continents scroll beneath them.
      const gq = hash(Math.round(lon / 5) * 191.3 + Math.round(lat / 5) * 71.7);
      if (land) {
        // Land: dense solid discs forming clear continents; ~15% hollow for
        // texture, and ~15% carry a knocked-out letter/digit (both
        // geo-anchored). Gentle breathe only — no strobe.
        const breathe = twinkleOn ? (0.9 + 0.1 * Math.sin(time * 0.0011 + p.ph)) : 1;
        ctx.globalAlpha = Math.min(1, (0.86 + 0.14 * p.z) * breathe);
        let spr;
        if (gq < 0.15) spr = hollow;
        else if (gq > 0.85) spr = solidGlyphs[Math.floor((gq - 0.85) / 0.15 * solidGlyphs.length) % solidGlyphs.length];
        else spr = solid;
        ctx.drawImage(spr, sx - s / 2, sy - s / 2, s, s);
      } else {
        // Ocean: ~45% of cells carry a smaller, fainter hollow ring
        // (geo-anchored → they travel with the rotation); sizes vary.
        if (gq > 0.45) continue;
        const os = s * (0.4 + 0.42 * hash(gq * 977.7));   // smaller than land discs
        const breathe = twinkleOn ? (0.75 + 0.25 * Math.sin(time * 0.0009 + p.ph * 2)) : 1;
        ctx.globalAlpha = 0.45 * breathe;                  // visible, still behind the land
        ctx.drawImage(hollow, sx - os / 2, sy - os / 2, os, os);
      }
    }
    ctx.globalAlpha = 1;
  }

  let raf = null, t0 = null;
  function loop(ts) {
    if (t0 === null) t0 = ts;
    const time = ts - t0;
    draw(startRot + time * spinSpeed, time, true);
    raf = requestAnimationFrame(loop);
  }

  // Render as soon as the element actually has a box (handles first paint,
  // layout, container resize) without depending on a screen activate hook.
  const ro = new ResizeObserver(() => {
    if (!canvas.clientWidth) return;
    resize();
    if (!raf) { raf = requestAnimationFrame(loop); }   // auto-animate once it has a box
  });
  ro.observe(canvas);

  return {
    resize,
    renderStatic() { if (canvas.clientWidth) { resize(); draw(startRot, 0, false); } },
    start() { if (!raf) { resize(); t0 = null; raf = requestAnimationFrame(loop); } },
    stop() { if (raf) { cancelAnimationFrame(raf); raf = null; t0 = null; } },
    destroy() { ro.disconnect(); if (raf) cancelAnimationFrame(raf); },
  };
}
