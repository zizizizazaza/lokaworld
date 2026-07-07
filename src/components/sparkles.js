// sparkles.js — vanilla-JS port of Aceternity's SparklesCore (docs/新特效参考.md).
//
// The reference is a React component built on @tsparticles/react + framer-motion.
// This project is vanilla JS, so we drive the SAME tsparticles engine directly
// (no React shell). The particle `options` below are the reference's config
// faithfully carried over — a field of small points that twinkle (opacity
// animates 0.1→1 out of sync) and drift slowly — with the palette retuned to
// the app's amber/gold so it sits in the simulation's dark theme.
//
// Used as the "world model forming" ambience during the planning wait
// (agents.js), then faded out when the real run's graph takes over.

import { tsParticles } from '@tsparticles/engine';
import { loadSlim } from '@tsparticles/slim';

let _enginePromise = null;
// Load the slim bundle once per page; subsequent mounts reuse it.
function ensureEngine() {
  if (!_enginePromise) _enginePromise = loadSlim(tsParticles);
  return _enginePromise;
}

/**
 * Mount a sparkles field into a container element.
 * @param {HTMLElement} el   Positioned container (the canvas fills it).
 * @param {object} opts
 *   color            particle color (default amber)
 *   background       backdrop color ('transparent' to show what's behind)
 *   minSize/maxSize  particle radius range
 *   density          particle count knob (tsparticles "number.value")
 *   speed            twinkle (opacity-animation) speed
 * @returns {{ destroy: () => void, fadeOut: (ms?:number) => Promise<void>, el: HTMLElement }}
 */
export async function mountSparkles(el, opts = {}) {
  const {
    color = '#E7C878',            // warm gold — matches the sim theme accent
    background = 'transparent',
    minSize = 0.6,
    maxSize = 1.6,
    density = 140,
    speed = 3,
    title = '',                   // when set → reference composition (title + glow line + banded sparkles)
    subtitle = '',
  } = opts;

  // Outer wrapper (fades as one). When `title` is set we reproduce the
  // reference demo's layout: a centred title, a glowing gradient rule beneath
  // it, and the particle field masked into a band that fans out below — so it
  // reads like the Aceternity SparklesPreview, not a full-bleed starfield.
  const stage = document.createElement('div');
  stage.className = 'lw-sparkles-stage';
  stage.style.cssText =
    'position:absolute;inset:0;width:100%;height:100%;opacity:0;' +
    'transition:opacity 1s ease;pointer-events:none;' +
    'display:flex;flex-direction:column;align-items:center;justify-content:center;overflow:hidden;';
  el.appendChild(stage);

  // Particle host — full area, but masked to a centre band when `title` is on.
  const host = document.createElement('div');
  host.className = 'lw-sparkles';
  if (title) {
    // Title
    const h = document.createElement('div');
    h.textContent = title;
    h.style.cssText =
      "font-family:'Cormorant Garamond',Georgia,serif;font-weight:600;" +
      'font-size:clamp(2.4rem,6vw,5rem);letter-spacing:-0.01em;color:#f4f4f5;' +
      'z-index:2;line-height:1;margin:0 0 0.15em;text-align:center;';
    stage.appendChild(h);
    if (subtitle) {
      const s = document.createElement('div');
      s.textContent = subtitle;
      s.style.cssText =
        "font-family:'JetBrains Mono',monospace;font-size:0.62rem;letter-spacing:0.22em;" +
        'text-transform:uppercase;color:#8a8a93;z-index:2;margin-bottom:0.2em;text-align:center;';
      stage.appendChild(s);
    }
    // Glowing gradient rule (two layers: soft blur + crisp hairline), gold-tinted.
    const lineWrap = document.createElement('div');
    lineWrap.style.cssText = 'position:relative;width:min(42rem,70%);height:2px;z-index:1;';
    lineWrap.innerHTML =
      `<div style="position:absolute;inset:0;height:3px;filter:blur(2px);` +
      `background:linear-gradient(90deg,transparent,${color},transparent);"></div>` +
      `<div style="position:absolute;inset:0;height:1px;` +
      `background:linear-gradient(90deg,transparent,${color},transparent);"></div>` +
      // a brighter, narrower core glow in the middle (echoes the reference's sky-blue accent)
      `<div style="position:absolute;left:37%;width:26%;top:0;height:4px;filter:blur(2px);` +
      `background:linear-gradient(90deg,transparent,#fff,transparent);opacity:0.7;"></div>`;
    stage.appendChild(lineWrap);
    // Particle band sits BELOW the line and fans downward.
    host.style.cssText =
      'position:absolute;left:0;right:0;bottom:0;top:50%;width:100%;' +
      // radial mask: dense near the line (top of the band, centred) → fades out
      '-webkit-mask-image:radial-gradient(60% 90% at 50% 0%,#000 10%,transparent 75%);' +
      'mask-image:radial-gradient(60% 90% at 50% 0%,#000 10%,transparent 75%);';
    stage.appendChild(host);
  } else {
    host.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;';
    stage.appendChild(host);
  }

  await ensureEngine();

  const id = `lw-sparkles-${Math.floor(performance.now())}`;
  host.id = id;

  // Options ported from the reference SparklesCore. Trimmed to the keys that
  // actually shape the look; the rest were tsparticles defaults anyway.
  const container = await tsParticles.load({
    id,
    element: host,
    options: {
      background: { color: { value: background } },
      fullScreen: { enable: false },
      fpsLimit: 120,
      particles: {
        color: { value: color },
        move: {
          enable: true,
          direction: 'none',
          random: false,
          straight: false,
          outModes: { default: 'out' },
          speed: { min: 0.1, max: 1 },   // slow drift — reference values
        },
        number: {
          density: { enable: true, width: 400, height: 400 },
          value: density,
        },
        opacity: {
          value: { min: 0.1, max: 1 },
          animation: {                    // the twinkle: opacity oscillates, unsynced
            enable: true,
            speed,
            sync: false,
            startValue: 'random',
            mode: 'auto',
          },
        },
        shape: { type: 'circle' },
        size: { value: { min: minSize, max: maxSize } },
      },
      detectRetina: true,
    },
  });

  // Fade the whole stage in (mirrors framer-motion's opacity:0→1 on load).
  requestAnimationFrame(() => { stage.style.opacity = '1'; });

  let destroyed = false;
  const destroy = () => {
    if (destroyed) return;
    destroyed = true;
    try { container && container.destroy(); } catch {}
    try { stage.remove(); } catch {}
  };

  // Fade out (opacity → 0) then destroy. Resolves when removal is done.
  const fadeOut = (ms = 700) => new Promise((resolve) => {
    if (destroyed) return resolve();
    stage.style.transition = `opacity ${ms}ms ease`;
    stage.style.opacity = '0';
    setTimeout(() => { destroy(); resolve(); }, ms + 30);
  });

  return { destroy, fadeOut, el: stage };
}
