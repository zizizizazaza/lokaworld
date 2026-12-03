// Two-step explainer-video modal for the Report header.
//
// Step 1 (Doc-style Script):
//   - Owner opens modal when idle -> POST /api/project/<id>/report/video/script
//   - Shows a calm, consumer-friendly reading/editing view: mini 16:9 black-gold
//     thumbnail on the left + directly editable voiceover paragraph on the right.
//   - Tone chips & a natural-language "AI Rewrite" bar let users restyle the
//     script in one click; per-scene visual controls stay tucked behind an
//     optional "Adjust visual" drawer.
// Step 2 (Render & Play):
//   - Click "Generate Video" -> POST /api/project/<id>/report/video with the
//     edited storyboard JSON, polls /report/video/status every 2s, plays MP4.
//   - Closing the modal while rendering continues in the background and keeps
//     the report header button updated with live percentage + ready toast.

import { authFetch } from '../lib/api.js';
import { withShareToken } from '../lib/share_mode.js';

const NS = 'loka-video-modal';

const TONES = [
  { id: 'rational', zh: '理性客观', en: 'Balanced' },
  { id: 'sharp',    zh: '犀利直接', en: 'Sharp' },
  { id: 'story',    zh: '故事口语', en: 'Storytelling' },
  { id: 'risk',     zh: '强调风险', en: 'Risk-first' },
];

const THEMES = [
  { id: 'editorial_paper', zh: '杂志纸感', en: 'Editorial Paper', bg: '#F4EFE6', fg: '#181715', accent: '#C83E2B' },
  { id: 'obsidian_gold',   zh: '黑金纪录', en: 'Obsidian Gold',   bg: '#0E0D0B', fg: '#F5F2EB', accent: '#F5B041' },
  { id: 'slate_teal',      zh: '科技青灰', en: 'Slate Teal',      bg: '#0E1820', fg: '#F1F5F9', accent: '#2DD4BF' },
  { id: 'forest_ledger',   zh: '财报墨绿', en: 'Forest Ledger',   bg: '#0D1F18', fg: '#F4F1EA', accent: '#E5B94E' },
  { id: 'cobalt_brief',    zh: '策略钴蓝', en: 'Cobalt Brief',    bg: '#0D1730', fg: '#F8FAFC', accent: '#60A5FA' },
];

const SCENE_TYPES = [
  { id: 'photo_split',    zh: '实景分屏', en: 'Photo Split' },
  { id: 'chart',          zh: '动态图表', en: 'Data Chart' },
  { id: 'evidence',       zh: '荧光笔证据', en: 'Evidence' },
  { id: 'prop_spotlight', zh: '3D 道具',  en: '3D Prop' },
  { id: 'hero_stat',      zh: '大数字',   en: 'Big Stat' },
  { id: 'compare',        zh: '双方案',   en: 'Compare' },
  { id: 'arrow',          zh: '对比箭头', en: 'Arrow' },
  { id: 'icon_card',      zh: '信息卡',   en: 'Card' },
  { id: 'quote',          zh: '金句',     en: 'Quote' },
  { id: 'outro',          zh: '片尾',     en: 'Outro' },
];

function _getTheme(id) {
  return THEMES.find((t) => t.id === id) || THEMES[0];
}

function _esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function _estSceneSec(narration, lang) {
  const txt = String(narration || '').trim();
  if (!txt) return 3.5;
  if (lang === 'zh') {
    const chars = txt.replace(/\s+/g, '').length;
    return Math.max(3.5, chars / 4.35 + 0.6);
  }
  const words = txt.split(/\s+/).filter(Boolean).length;
  return Math.max(3.5, words / 2.55 + 0.6);
}

function _fmtMinSec(sec) {
  const s = Math.max(0, Math.round(sec || 0));
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
}

function _autoGrow(ta) {
  if (!ta) return;
  ta.style.height = 'auto';
  ta.style.height = `${Math.max(42, ta.scrollHeight)}px`;
}

function _renderMiniFrame(sc) {
  const t = sc.type || 'quote';
  if (t === 'photo_split') {
    return `
      <div class="${NS}__mf-split">
        <div class="${NS}__mf-photo">IMG</div>
        <div class="${NS}__mf-stxt">
          <div class="${NS}__mf-k">${_esc((sc.kicker || sc.chapter || '').slice(0, 8))}</div>
          <div class="${NS}__mf-q">${_esc((sc.headline || '').slice(0, 10))}</div>
        </div>
      </div>`;
  }
  if (t === 'chart') {
    return `
      <div class="${NS}__mf-k">${_esc((sc.title || sc.chapter || '').slice(0, 12))}</div>
      <div class="${NS}__mf-bars">
        <i style="height:45%"></i><i style="height:82%"></i><i style="height:60%"></i><i style="height:95%"></i>
      </div>`;
  }
  if (t === 'evidence') {
    return `
      <div class="${NS}__mf-ev">
        <div class="${NS}__mf-k">${_esc((sc.speaker || '原话').slice(0, 10))}</div>
        <div class="${NS}__mf-ev-hl">${_esc((sc.highlight || sc.quote || '').slice(0, 12))}</div>
      </div>`;
  }
  if (t === 'prop_spotlight') {
    return `
      <div class="${NS}__mf-split">
        <div class="${NS}__mf-stxt">
          <div class="${NS}__mf-k">${_esc((sc.kicker || sc.chapter || '').slice(0, 8))}</div>
          <div class="${NS}__mf-q">${_esc((sc.headline || '').slice(0, 10))}</div>
        </div>
        <div class="${NS}__mf-prop">3D</div>
      </div>`;
  }
  if (t === 'arrow') {
    return `
      <div class="${NS}__mf-cards">
        <span>${_esc((sc.left || 'A').slice(0, 7))}</span>
        <b>&rarr;</b>
        <span class="g">${_esc((sc.right || 'B').slice(0, 7))}</span>
      </div>`;
  }
  if (t === 'hero_stat') {
    return `
      <div class="${NS}__mf-k">${_esc((sc.kicker || sc.chapter || '').slice(0, 12))}</div>
      <div class="${NS}__mf-v">${_esc((sc.stat || '—').slice(0, 10))}</div>`;
  }
  if (t === 'compare') {
    const L = sc.left || {}, R = sc.right || {};
    return `
      <div class="${NS}__mf-cards">
        <span>${_esc((L.value || L.label || 'A').slice(0, 7))}</span>
        <b>vs</b>
        <span class="g">${_esc((R.value || R.label || 'B').slice(0, 7))}</span>
      </div>`;
  }
  if (t === 'icon_card') {
    return `
      <div class="${NS}__mf-k">${_esc((sc.title || sc.chapter || '').slice(0, 12))}</div>
      <div class="${NS}__mf-v ${NS}__mf-v--sm">${_esc((sc.keyword || sc.badge || '重点').slice(0, 8))}</div>`;
  }
  if (t === 'outro') {
    return `
      <div class="${NS}__mf-v ${NS}__mf-v--sm" style="color:var(--mf-fg)">${_esc((sc.brand || 'Loka World').slice(0, 14))}</div>
      <div class="${NS}__mf-k" style="color:var(--mf-accent)">${_esc((sc.slogan || '').slice(0, 12))}</div>`;
  }
  return `
    <div class="${NS}__mf-q">${_esc((sc.line1 || sc.chapter || '').slice(0, 14))}</div>
    <div class="${NS}__mf-k" style="color:var(--mf-accent)">${_esc((sc.line2 || '').slice(0, 14))}</div>`;
}

function _drawerFieldsHtml(sc, zh) {
  const t = sc.type || 'quote';
  const f = (label, key, val, wide = false, ph = '') => `
    <label class="${NS}__df ${wide ? `${NS}__df--wide` : ''}">
      <span>${_esc(label)}</span>
      <input class="${NS}__df-inp" data-k="${key}" value="${_esc(val)}" ${ph ? `placeholder="${_esc(ph)}"` : ''} />
    </label>`;

  let fields = f(zh ? '章节标题' : 'Chapter', 'chapter', sc.chapter || '');
  if (t === 'photo_split') {
    fields += f(zh ? '眉标 Kicker' : 'Kicker', 'kicker', sc.kicker || '');
    fields += f(zh ? '主标题' : 'Headline', 'headline', sc.headline || '', true);
    fields += f(zh ? '副标题说明' : 'Subtitle', 'sub', sc.sub || '', true);
    fields += f(zh ? '实景配图英文词' : 'Photo search query', 'photo_query', sc.photo_query || '', false, 'e.g. modern skyline');
    fields += f(zh ? '3D 道具描述（可选）' : '3D prop prompt (optional)', 'prop_prompt', sc.prop_prompt || '', false, 'e.g. miniature house');
  } else if (t === 'chart') {
    fields += f(zh ? '图表标题' : 'Chart title', 'title', sc.title || '', true);
    fields += f(zh ? '图表解读' : 'Chart subtitle', 'sub', sc.sub || '', true);
  } else if (t === 'evidence') {
    fields += f(zh ? '说话人' : 'Speaker', 'speaker', sc.speaker || '');
    fields += f(zh ? '身份标签' : 'Role', 'role', sc.role || '');
    fields += f(zh ? '来源标签' : 'Source', 'source', sc.source || '');
    fields += f(zh ? '引用原话' : 'Quote', 'quote', sc.quote || '', true);
    fields += f(zh ? '荧光笔高亮词' : 'Highlighter phrase', 'highlight', sc.highlight || '', true);
  } else if (t === 'prop_spotlight') {
    fields += f(zh ? '眉标 Kicker' : 'Kicker', 'kicker', sc.kicker || '');
    fields += f(zh ? '主标题' : 'Headline', 'headline', sc.headline || '', true);
    fields += f(zh ? '3D 道具英文描述' : '3D prop prompt', 'prop_prompt', sc.prop_prompt || '', false, 'e.g. brass balance scale');
    fields += f(zh ? '备用配图英文词' : 'Fallback photo query', 'photo_query', sc.photo_query || '', false, 'e.g. desk notebook');
  } else if (t === 'arrow') {
    fields += f(zh ? '左卡片' : 'Left card', 'left', sc.left || '');
    fields += f(zh ? '右卡片' : 'Right card', 'right', sc.right || '');
    fields += f(zh ? '底部说明' : 'Subtitle', 'sub', sc.sub || '', true);
    fields += f(zh ? '氛围背景图英文词（可选）' : 'Backdrop photo query', 'photo_query', sc.photo_query || '', true, 'e.g. city aerial');
  } else if (t === 'hero_stat') {
    fields += f(zh ? '上方小标' : 'Kicker', 'kicker', sc.kicker || '');
    fields += f(zh ? '大数字' : 'Big stat', 'stat', sc.stat || '');
    fields += f(zh ? '补充说明' : 'Subtitle', 'sub', sc.sub || '', true);
    fields += f(zh ? '氛围背景图英文词（可选）' : 'Backdrop photo query', 'photo_query', sc.photo_query || '', true, 'e.g. finance architecture');
  } else if (t === 'compare') {
    const L = sc.left || {}, R = sc.right || {};
    fields += f(zh ? '对比标题' : 'Headline', 'title', sc.title || '', true);
    fields += f(zh ? '方案A名称' : 'Option A', 'left.label', L.label || '');
    fields += f(zh ? '方案A数值' : 'Value A', 'left.value', L.value || '');
    fields += f(zh ? '方案B名称' : 'Option B', 'right.label', R.label || '');
    fields += f(zh ? '方案B数值' : 'Value B', 'right.value', R.value || '');
  } else if (t === 'icon_card') {
    fields += f(zh ? '卡片标题' : 'Card title', 'title', sc.title || '');
    fields += f(zh ? '右侧强调词' : 'Right callout', 'keyword', sc.keyword || '');
    fields += f(zh ? '卡片说明' : 'Card subtitle', 'sub', sc.sub || '', true);
    fields += f(zh ? '3D 道具描述（可选）' : '3D prop prompt', 'prop_prompt', sc.prop_prompt || '', true);
  } else if (t === 'outro') {
    fields += f(zh ? '品牌名' : 'Brand', 'brand', sc.brand || 'Loka World');
    fields += f(zh ? '标语' : 'Slogan', 'slogan', sc.slogan || '');
  } else {
    fields += f(zh ? '第一行主句' : 'Line 1', 'line1', sc.line1 || '');
    fields += f(zh ? '第二行金句' : 'Line 2', 'line2', sc.line2 || '');
    fields += f(zh ? '高亮词（可选）' : 'Highlight word', 'highlight', sc.highlight || '', true);
    fields += f(zh ? '氛围背景图英文词（可选）' : 'Backdrop photo query', 'photo_query', sc.photo_query || '', true);
  }
  return fields;
}

function _injectStyles() {
  if (document.getElementById(NS + '-style')) return;
  const style = document.createElement('style');
  style.id = NS + '-style';
  style.textContent = `
    @keyframes ${NS}-fade { from { opacity:0; } to { opacity:1; } }
    @keyframes ${NS}-pop {
      from { opacity:0; transform: translateY(10px) scale(0.985); }
      to   { opacity:1; transform: translateY(0) scale(1); }
    }
    .${NS} {
      position: fixed; inset: 0; z-index: 9999;
      display: flex; align-items: center; justify-content: center;
      padding: 18px;
      background: rgba(12, 17, 29, 0.56);
      backdrop-filter: blur(6px);
      animation: ${NS}-fade 160ms ease-out;
    }
    .${NS}__card {
      width: 100%; max-width: 760px; max-height: 90vh;
      display: flex; flex-direction: column;
      background: #FFFFFF; color: #0F172A;
      border-radius: 18px;
      border: 1px solid rgba(15, 23, 42, 0.10);
      box-shadow: 0 24px 64px rgba(15, 23, 42, 0.26);
      padding: 22px 24px;
      animation: ${NS}-pop 190ms cubic-bezier(.2,.8,.2,1);
      font-family: "Inter Tight", "Inter", -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
    }
    .${NS}__head {
      display: flex; align-items: flex-start; justify-content: space-between;
      gap: 12px; margin-bottom: 14px; flex: none;
    }
    .${NS}__head-right {
      display: flex; align-items: center; gap: 8px; flex: none;
    }
    .${NS}__pill {
      font-size: 12px; font-weight: 500; color: #64748B;
      background: #F1F5F9; padding: 4px 11px; border-radius: 999px;
      white-space: nowrap;
    }
    .${NS}__title { margin: 0; font-size: 18px; font-weight: 700; color: #0F172A; letter-spacing: -0.01em; }
    .${NS}__sub { margin: 3px 0 0; font-size: 12.5px; color: #64748B; }
    .${NS}__close {
      border: none; background: transparent; cursor: pointer;
      width: 32px; height: 32px; border-radius: 999px;
      display: inline-flex; align-items: center; justify-content: center;
      color: #64748B; font-size: 20px; line-height: 1;
    }
    .${NS}__close:hover { background: rgba(15, 23, 42, 0.06); color: #0F172A; }
    .${NS}__body { overflow-y: auto; flex: 1; min-height: 0; padding-right: 2px; }
    .${NS}__stage {
      background: #0B0A09; color: #F5F2EB;
      border-radius: 12px; padding: 30px 24px; text-align: center;
      border: 1px solid rgba(245, 176, 65, 0.24);
    }
    .${NS}__bar {
      width: 100%; height: 7px; border-radius: 999px;
      background: rgba(255, 255, 255, 0.14);
      overflow: hidden; margin: 16px 0 10px;
    }
    .${NS}__fill {
      height: 100%; width: 0%;
      background: linear-gradient(90deg, #D98E26, #F5B041, #FDE3A7);
      transition: width 320ms ease;
    }
    .${NS}__meta { font-size: 12.5px; color: #64748B; }
    .${NS}__stage .${NS}__meta { color: #CBD5E1; }
    .${NS}__video {
      width: 100%; aspect-ratio: 16 / 9;
      border-radius: 12px; background: #000; display: block;
    }
    .${NS}__video.is-portrait {
      width: auto; max-width: 100%; height: min(64vh, 580px);
      aspect-ratio: 9 / 16; margin: 0 auto;
    }
    .${NS}__err {
      background: #FEF2F2; color: #B91C1C;
      border: 1px solid #FECACA;
      border-radius: 12px; padding: 14px 16px;
      font-size: 13.5px; line-height: 1.5;
    }

    /* Tone chips bar */
    .${NS}__tones {
      display: flex; align-items: center; gap: 7px; flex-wrap: wrap;
      margin-bottom: 14px;
    }
    .${NS}__tone-lbl {
      font-size: 12px; font-weight: 500; color: #64748B; margin-right: 2px;
    }
    .${NS}__tone {
      border: 1px solid rgba(15, 23, 42, 0.13);
      background: #FFFFFF; color: #334155;
      border-radius: 999px; padding: 5px 13px;
      font-size: 12.5px; font-weight: 500; cursor: pointer;
      transition: all 140ms ease;
    }
    .${NS}__tone:hover { border-color: #2563EB; color: #1D4ED8; }
    .${NS}__tone.is-active {
      background: #2563EB; border-color: #2563EB; color: #FFFFFF; font-weight: 600;
    }
    .${NS}__tone:disabled { opacity: 0.55; cursor: wait; }
    .${NS}__busy-note {
      font-size: 12px; color: #2563EB; font-weight: 500; margin-left: auto;
    }

    /* Doc-style scene list */
    .${NS}__list { display: flex; flex-direction: column; gap: 10px; }
    .${NS}__row {
      display: grid; grid-template-columns: 112px 1fr; gap: 14px;
      padding: 12px 14px; border-radius: 13px;
      border: 1px solid rgba(15, 23, 42, 0.09);
      background: #FAFAFB; align-items: start;
      transition: border-color 140ms ease, background 140ms ease;
    }
    .${NS}__row:focus-within {
      border-color: rgba(37, 99, 235, 0.35);
      background: #FFFFFF;
    }
    @media (max-width: 560px) {
      .${NS}__row { grid-template-columns: 1fr; }
    }
    .${NS}__mf {
      width: 112px; aspect-ratio: 16 / 9; border-radius: 8px;
      background: var(--mf-bg, #0E0B08);
      border: 1px solid rgba(15, 23, 42, 0.16);
      color: var(--mf-fg, #FFFFFF); padding: 5px; text-align: center;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      overflow: hidden; margin-top: 2px;
    }
    .${NS}__mf-k {
      font-size: 7.5px; color: var(--mf-fg, #fff); opacity: 0.68; line-height: 1.2;
      max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    }
    .${NS}__mf-v {
      font-size: 14px; font-weight: 800; color: var(--mf-accent, #F5B041); line-height: 1.15;
      max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    }
    .${NS}__mf-v--sm { font-size: 11.5px; }
    .${NS}__mf-q {
      font-size: 8.5px; font-weight: 700; color: var(--mf-fg, #FFFFFF); line-height: 1.22;
      max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    }
    .${NS}__mf-cards {
      display: flex; align-items: center; gap: 3px; font-size: 8px; font-weight: 700;
      max-width: 100%;
    }
    .${NS}__mf-cards span {
      padding: 2px 4px; border-radius: 3px; background: rgba(128, 128, 128, 0.18);
      max-width: 44px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    }
    .${NS}__mf-cards span.g { color: var(--mf-accent, #F5B041); }
    .${NS}__mf-cards b { color: var(--mf-accent, #F5B041); font-size: 8px; }
    .${NS}__mf-split {
      width: 100%; height: 100%; display: grid; grid-template-columns: 1fr 1fr; gap: 4px; align-items: center;
    }
    .${NS}__mf-photo {
      height: 100%; border-radius: 4px; background: linear-gradient(135deg, var(--mf-accent, #C83E2B), rgba(128,128,128,0.35));
      display: flex; align-items: center; justify-content: center;
      font-size: 8px; font-weight: 800; color: #fff; letter-spacing: 0.06em;
    }
    .${NS}__mf-prop {
      width: 34px; height: 34px; margin: 0 auto; border-radius: 50%;
      border: 1.5px dashed var(--mf-accent, #F5B041); color: var(--mf-accent, #F5B041);
      display: flex; align-items: center; justify-content: center;
      font-size: 9px; font-weight: 900;
    }
    .${NS}__mf-stxt { min-width: 0; text-align: left; }
    .${NS}__mf-bars {
      width: 80%; height: 28px; display: flex; align-items: flex-end; justify-content: center; gap: 5px; margin-top: 4px;
    }
    .${NS}__mf-bars i {
      flex: 1; display: block; border-radius: 2px 2px 0 0; background: var(--mf-accent, #C83E2B);
    }
    .${NS}__mf-ev {
      width: 92%; border-left: 2.5px solid var(--mf-accent, #C83E2B); padding-left: 5px; text-align: left;
    }
    .${NS}__mf-ev-hl {
      margin-top: 2px; font-size: 8px; font-weight: 700; color: var(--mf-fg, #fff);
      background: rgba(255, 225, 105, 0.35); padding: 1px 3px; border-radius: 2px;
      overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    }
    .${NS}__theme-chip {
      display: inline-flex; align-items: center; gap: 6px;
      border: 1px solid rgba(15, 23, 42, 0.13);
      background: #FFFFFF; color: #334155;
      border-radius: 999px; padding: 4px 11px 4px 7px;
      font-size: 12px; font-weight: 500; cursor: pointer;
      transition: all 140ms ease;
    }
    .${NS}__theme-chip:hover { border-color: #2563EB; color: #1D4ED8; }
    .${NS}__theme-chip.is-active {
      border-color: #0F172A; background: #0F172A; color: #FFFFFF; font-weight: 600;
    }
    .${NS}__swatch {
      width: 14px; height: 14px; border-radius: 50%; border: 1px solid rgba(15, 23, 42, 0.22);
      display: inline-block; flex: none;
    }

    .${NS}__rbody { min-width: 0; display: flex; flex-direction: column; gap: 4px; }
    .${NS}__rtop {
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
    }
    .${NS}__rtitle { font-size: 12.5px; font-weight: 700; color: #0F172A; }
    .${NS}__rtitle span { font-weight: 400; color: #94A3B8; margin-left: 6px; font-size: 12px; }
    .${NS}__tweak {
      border: none; background: transparent; cursor: pointer; padding: 0;
      font-size: 12px; color: #64748B; text-decoration: underline; text-underline-offset: 2px;
    }
    .${NS}__tweak:hover { color: #1D4ED8; }
    .${NS}__narr {
      width: 100%; border: 1px solid rgba(15, 23, 42, 0.11);
      background: #FFFFFF; color: #1E293B;
      border-radius: 8px; padding: 7px 10px; margin-top: 2px;
      font: inherit; font-size: 13.5px; line-height: 1.55;
      resize: none; outline: none; overflow: hidden;
      transition: border-color 140ms ease, box-shadow 140ms ease;
    }
    .${NS}__narr:hover {
      border-color: rgba(37, 99, 235, 0.45);
    }
    .${NS}__narr:focus {
      border-color: #2563EB;
      box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.16);
    }
    .${NS}__narr-lbl {
      font-size: 11px; color: #94A3B8; font-weight: 500; margin-top: 2px;
    }

    /* Optional collapsible visual drawer */
    .${NS}__drawer {
      margin-top: 8px; padding-top: 10px;
      border-top: 1px dashed rgba(15, 23, 42, 0.12);
      display: none; flex-direction: column; gap: 8px;
    }
    .${NS}__drawer.is-open { display: flex; }
    .${NS}__tpls { display: flex; gap: 5px; flex-wrap: wrap; }
    .${NS}__tpl {
      border: 1px solid rgba(15, 23, 42, 0.13);
      background: #FFFFFF; color: #475569;
      border-radius: 7px; padding: 3px 9px; font-size: 11.5px; cursor: pointer;
    }
    .${NS}__tpl.is-active {
      border-color: #D97706; background: #FEF3C7; color: #92400E; font-weight: 600;
    }
    .${NS}__df-grid {
      display: grid; grid-template-columns: 1fr 1fr; gap: 8px;
    }
    .${NS}__df {
      display: flex; flex-direction: column; gap: 3px;
      font-size: 11px; color: #64748B; font-weight: 500;
    }
    .${NS}__df--wide { grid-column: 1 / -1; }
    .${NS}__df-inp {
      font: inherit; font-size: 12.5px; color: #0F172A;
      background: #FFFFFF; border: 1px solid rgba(15, 23, 42, 0.14);
      border-radius: 7px; padding: 5px 8px;
    }
    .${NS}__df-inp:focus { outline: none; border-color: #2563EB; }
    .${NS}__del {
      align-self: flex-end; border: none; background: transparent;
      color: #94A3B8; font-size: 11.5px; cursor: pointer; padding: 2px 4px;
    }
    .${NS}__del:hover { color: #DC2626; }

    .${NS}__add-row {
      margin-top: 10px; text-align: center;
    }
    .${NS}__add-btn {
      border: 1px dashed rgba(15, 23, 42, 0.18); background: transparent;
      color: #64748B; border-radius: 999px; padding: 5px 14px;
      font-size: 12px; font-weight: 500; cursor: pointer;
    }
    .${NS}__add-btn:hover { border-color: #2563EB; color: #1D4ED8; background: #EFF6FF; }

    /* Footer */
    .${NS}__foot {
      display: flex; align-items: center; justify-content: space-between;
      gap: 10px; margin-top: 14px; padding-top: 14px;
      border-top: 1px solid rgba(15, 23, 42, 0.08);
      flex-wrap: wrap; flex: none;
    }
    .${NS}__ask {
      flex: 1; min-width: 240px;
      display: flex; align-items: center; gap: 6px;
      background: #F8FAFC; border: 1px solid rgba(15, 23, 42, 0.13);
      border-radius: 999px; padding: 5px 6px 5px 14px;
    }
    .${NS}__ask:focus-within { border-color: #2563EB; background: #FFFFFF; }
    .${NS}__ask input {
      flex: 1; border: none; background: transparent; outline: none;
      font: inherit; font-size: 12.5px; color: #0F172A; min-width: 0;
    }
    .${NS}__ask-btn {
      border: none; background: #E2E8F0; color: #0F172A;
      border-radius: 999px; padding: 6px 12px;
      font-size: 12px; font-weight: 600; cursor: pointer; white-space: nowrap;
    }
    .${NS}__ask-btn:hover { background: #CBD5E1; }
    .${NS}__ask-btn.is-ready { background: #DBEAFE; color: #1D4ED8; }
    .${NS}__ask-btn.is-ready:hover { background: #BFDBFE; }
    .${NS}__ask-btn:disabled { opacity: 0.55; cursor: wait; }

    .${NS}__btns { display: flex; gap: 9px; flex-wrap: wrap; }
    .${NS}__btn {
      border: 1px solid rgba(15, 23, 42, 0.14);
      background: #FFFFFF; color: #0F172A;
      border-radius: 999px; padding: 9px 18px;
      font-size: 13.5px; font-weight: 600; cursor: pointer;
      display: inline-flex; align-items: center; gap: 6px;
    }
    .${NS}__btn:hover { background: #F1F5F9; }
    .${NS}__btn--primary { background: #2563EB; border-color: #2563EB; color: #FFFFFF; }
    .${NS}__btn--primary:hover { background: #1D4ED8; }
    .${NS}__btn:disabled { opacity: 0.55; cursor: not-allowed; }
    .${NS}-toast {
      position: fixed; right: 22px; bottom: 22px; z-index: 9998;
      display: flex; align-items: center; gap: 10px;
      background: #0F172A; color: #F8FAFC;
      border: 1px solid rgba(52, 211, 153, 0.45);
      border-radius: 999px; padding: 10px 18px;
      font-family: "Inter Tight", "Inter", -apple-system, sans-serif;
      font-size: 13.5px; font-weight: 600; cursor: pointer;
      box-shadow: 0 14px 36px rgba(15, 23, 42, 0.35);
      animation: ${NS}-pop 200ms cubic-bezier(.2,.8,.2,1);
    }
    .${NS}-toast:hover { background: #1E293B; }
    .${NS}-toast-dot {
      width: 9px; height: 9px; border-radius: 50%;
      background: #10B981; box-shadow: 0 0 10px rgba(16, 185, 129, 0.9);
    }
  `;
  document.head.appendChild(style);
}

const _ICON_VIDEO = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2" ry="2"/></svg>';
const _ICON_SPIN = '<svg class="st-spin" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M21 12a9 9 0 1 1-6.22-8.56"/></svg>';
const _ICON_PLAY = '<svg viewBox="0 0 24 24" fill="currentColor"><polygon points="6 4 20 12 6 20 6 4"/></svg>';

export function applyVideoButtonState(btn, data) {
  if (!btn || !btn.isConnected) return;
  const st = data?.status || 'idle';
  btn.classList.remove('is-running', 'is-ready', 'is-error');
  if (st === 'queued' || st === 'running') {
    const pct = Math.max(1, Math.min(99, Math.round(data?.progress || 5)));
    btn.classList.add('is-running');
    btn.innerHTML = `${_ICON_SPIN}<span>Video · ${pct}%</span>`;
    btn.title = data?.stage || 'Rendering explainer video in background...';
  } else if (st === 'done') {
    btn.classList.add('is-ready');
    btn.innerHTML = `${_ICON_PLAY}<span>Watch Video</span>`;
    btn.title = 'Explainer video ready — click to watch or edit script';
  } else if (st === 'error') {
    btn.classList.add('is-error');
    btn.innerHTML = `${_ICON_VIDEO}<span>Video · Retry</span>`;
    btn.title = data?.error || 'Video generation failed — click to retry';
  } else {
    btn.innerHTML = `${_ICON_VIDEO}<span>Video</span>`;
    btn.title = 'Generate an editable script & narrated explainer video';
  }
}

function _showReadyToast(onClick) {
  _injectStyles();
  const prev = document.querySelector(`.${NS}-toast`);
  if (prev) prev.remove();
  const t = document.createElement('button');
  t.type = 'button';
  t.className = `${NS}-toast`;
  t.innerHTML = `<span class="${NS}-toast-dot"></span><span>Explainer video ready — Click to watch</span>`;
  t.addEventListener('click', () => { t.remove(); if (onClick) onClick(); });
  document.body.appendChild(t);
  setTimeout(() => { if (t.isConnected) t.remove(); }, 10000);
}

export function watchVideoButton({ btn, projectId, projectTitle = '', readonly = false }) {
  if (!btn || !projectId) return { triggerPoll: () => {} };
  let timer = null;
  let wasRunning = false;
  const req = (path) => (readonly ? fetch(withShareToken(path)) : authFetch(path));

  async function check() {
    if (!btn.isConnected) return;
    try {
      const res = await req(`/api/project/${encodeURIComponent(projectId)}/report/video/status`);
      const json = await res.json().catch(() => ({}));
      const data = json?.data || {};
      if (!btn.isConnected) return;
      applyVideoButtonState(btn, data);
      if (data.status === 'queued' || data.status === 'running') {
        wasRunning = true;
        timer = setTimeout(check, 2500);
      } else if (data.status === 'done' && wasRunning) {
        wasRunning = false;
        if (!document.querySelector(`.${NS}`)) {
          _showReadyToast(() => openVideoModal({
            projectId,
            projectTitle,
            readonly,
            onStatusChange: (d) => applyVideoButtonState(btn, d),
            onCloseWhileRunning: () => { wasRunning = true; check(); },
          }));
        }
      }
    } catch (_) { /* silent background poll */ }
  }

  check();
  return {
    triggerPoll: () => {
      if (timer) clearTimeout(timer);
      wasRunning = true;
      check();
    },
  };
}

export function openVideoModal({ projectId, projectTitle = '', readonly = false, onStatusChange = null, onCloseWhileRunning = null }) {
  _injectStyles();
  const prev = document.querySelector(`.${NS}`);
  if (prev) prev.remove();

  let closed = false;
  let pollTimer = null;
  let blobUrl = '';
  let lastStatus = 'idle';
  let currentScript = null;
  let selectedTone = '';
  let rewriting = false;
  const openDrawers = new Set();

  const overlay = document.createElement('div');
  overlay.className = NS;
  overlay.setAttribute('role', 'dialog');
  overlay.setAttribute('aria-modal', 'true');
  overlay.innerHTML = `
    <div class="${NS}__card">
      <div class="${NS}__head">
        <div>
          <h2 class="${NS}__title" data-role="head-title">Report Explainer Video</h2>
          <p class="${NS}__sub" data-role="head-sub">${_esc(projectTitle || '16:9 editorial explainer video · ~1:30')}</p>
        </div>
        <div class="${NS}__head-right">
          <span class="${NS}__pill" data-role="head-pill" style="display:none"></span>
          <button type="button" class="${NS}__close" aria-label="Close">&times;</button>
        </div>
      </div>
      <div class="${NS}__body"></div>
      <div class="${NS}__foot" data-role="foot"></div>
    </div>
  `;
  document.body.appendChild(overlay);

  const headTitle = overlay.querySelector('[data-role="head-title"]');
  const headSub = overlay.querySelector('[data-role="head-sub"]');
  const headPill = overlay.querySelector('[data-role="head-pill"]');
  const bodyEl = overlay.querySelector(`.${NS}__body`);
  const footEl = overlay.querySelector('[data-role="foot"]');

  function close() {
    closed = true;
    if (pollTimer) clearTimeout(pollTimer);
    if (blobUrl) URL.revokeObjectURL(blobUrl);
    overlay.remove();
    document.removeEventListener('keydown', onKey);
    if ((lastStatus === 'queued' || lastStatus === 'running') && onCloseWhileRunning) {
      onCloseWhileRunning();
    }
  }
  function onKey(e) { if (e.key === 'Escape') close(); }
  document.addEventListener('keydown', onKey);
  overlay.querySelector(`.${NS}__close`).addEventListener('click', close);
  overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });

  const req = (path, opts) => (readonly
    ? fetch(withShareToken(path), opts)
    : authFetch(path, opts));

  function setDefaultHeader() {
    headTitle.textContent = 'Report Explainer Video';
    headSub.textContent = projectTitle || '16:9 editorial explainer video · ~1:30';
    headPill.style.display = 'none';
  }

  function renderProgress(pct, stage, note) {
    setDefaultHeader();
    const asp = currentScript?.aspect === '9:16' ? '9:16' : '16:9';
    bodyEl.innerHTML = `
      <div class="${NS}__stage">
        <div style="font-size:15px;font-weight:600;">${_esc(stage || 'Preparing...')}</div>
        <div class="${NS}__bar"><div class="${NS}__fill" style="width:${Math.max(4, Math.min(100, pct || 5))}%"></div></div>
        <div class="${NS}__meta">${Math.round(pct || 0)}% · ${_esc(note || `${asp} editorial 720p MP4 (~1:20)`)}</div>
      </div>
    `;
    footEl.innerHTML = `<span class="${NS}__meta">You can close this window — rendering continues in the background.</span>`;
  }

  function renderError(msg, retryFn) {
    setDefaultHeader();
    bodyEl.innerHTML = `<div class="${NS}__err">${_esc(msg || 'Video generation failed.')}</div>`;
    footEl.innerHTML = readonly ? '' : `
      <span></span>
      <div class="${NS}__btns">
        <button type="button" class="${NS}__btn ${NS}__btn--primary" data-act="retry">Retry</button>
      </div>
    `;
    const retry = footEl.querySelector('[data-act="retry"]');
    if (retry) retry.addEventListener('click', () => (retryFn ? retryFn() : loadScript(false)));
  }

  function updateDurationPill() {
    if (!currentScript) return;
    const lang = currentScript.lang || 'zh';
    const zh = lang === 'zh';
    const th = _getTheme(currentScript.theme);
    const total = (currentScript.scenes || []).reduce((sum, sc) => sum + _estSceneSec(sc.narration, lang), 0);
    headPill.style.display = '';
    headPill.textContent = zh
      ? `约 ${_fmtMinSec(total)} · ${th.zh}`
      : `~${_fmtMinSec(total)} · ${th.en}`;
  }

  async function doRewrite({ tone = '', instruction = '' }) {
    if (closed || rewriting || !currentScript) return;
    const zh = (currentScript.lang || 'zh') === 'zh';
    rewriting = true;
    renderScriptEditor(currentScript, zh ? 'AI 正在按你的要求改写脚本…' : 'AI is rewriting the script...');
    try {
      const res = await authFetch(`/api/project/${encodeURIComponent(projectId)}/report/video/script`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action: 'rewrite',
          tone: tone || currentScript.tone || 'rational',
          instruction,
          storyboard: currentScript,
        }),
      });
      const json = await res.json().catch(() => ({}));
      if (closed) return;
      rewriting = false;
      if (!res.ok || !json.success || !json.data) {
        renderScriptEditor(currentScript, json.error || (zh ? '改写失败，请重试' : 'Rewrite failed'));
        return;
      }
      openDrawers.clear();
      selectedTone = json.data.tone || tone || 'rational';
      renderScriptEditor(json.data);
    } catch (e) {
      if (!closed) {
        rewriting = false;
        renderScriptEditor(currentScript, `${zh ? '改写失败：' : 'Rewrite error: '}${e.message || e}`);
      }
    }
  }

  function renderScriptEditor(sb, statusMsg = '') {
    currentScript = JSON.parse(JSON.stringify(sb));
    const lang = currentScript.lang || 'zh';
    const zh = lang === 'zh';
    const appliedTone = currentScript.tone || 'rational';
    if (!selectedTone) selectedTone = appliedTone;

    headTitle.textContent = zh ? '生成解说视频' : 'Generate Explainer Video';
    headSub.textContent = zh
      ? '像看文章一样扫一眼口播稿，想改哪句直接点文字修改，满意就直接生成'
      : 'Scan the voiceover like a short note — click any sentence to edit, then generate.';
    updateDurationPill();

    const th = _getTheme(currentScript.theme);
    const curMode = currentScript.mode === 'editorial' ? 'editorial' : 'director';
    const curAspect = currentScript.aspect === '9:16' ? '9:16' : '16:9';
    const mfStyle = `--mf-bg:${th.bg};--mf-fg:${th.fg};--mf-accent:${th.accent};`;
    const modesHtml = [
      { id: 'director', zh: 'AI 导演 3.0（实证截图 + 专属动效）', en: 'AI Director 3.0 (Snapshots + GSAP)' },
      { id: 'editorial', zh: '极速杂志流（快速出片 + BGM）', en: 'Fast Editorial (Beat Flow + BGM)' },
    ].map((m) => `
      <button type="button" class="${NS}__tone ${curMode === m.id ? 'is-active' : ''}" data-mode="${m.id}" ${rewriting ? 'disabled' : ''}>
        ${_esc(zh ? m.zh : m.en)}
      </button>`).join('');
    const aspectsHtml = [
      { id: '16:9', zh: '16:9 横屏（X / 电脑）', en: '16:9 Landscape (X / Web)' },
      { id: '9:16', zh: '9:16 竖屏（Shorts / TikTok）', en: '9:16 Vertical (Shorts / TikTok)' },
    ].map((a) => `
      <button type="button" class="${NS}__tone ${curAspect === a.id ? 'is-active' : ''}" data-aspect="${a.id}" ${rewriting ? 'disabled' : ''}>
        ${_esc(zh ? a.zh : a.en)}
      </button>`).join('');
    const themesHtml = THEMES.map((t) => `
      <button type="button" class="${NS}__theme-chip ${th.id === t.id ? 'is-active' : ''}" data-theme="${t.id}" ${rewriting ? 'disabled' : ''}>
        <span class="${NS}__swatch" style="background:linear-gradient(135deg, ${t.bg} 50%, ${t.accent} 50%)"></span>
        ${_esc(zh ? t.zh : t.en)}
      </button>`).join('');

    const tonesHtml = TONES.map((t) => `
      <button type="button" class="${NS}__tone ${selectedTone === t.id ? 'is-active' : ''}" data-tone="${t.id}" ${rewriting ? 'disabled' : ''}>
        ${_esc(zh ? t.zh : t.en)}
      </button>`).join('');

    const rowsHtml = currentScript.scenes.map((sc, i) => {
      const sec = Math.round(_estSceneSec(sc.narration, lang));
      const isOpen = openDrawers.has(i);
      const tplBtns = SCENE_TYPES.map((tp) => `
        <button type="button" class="${NS}__tpl ${sc.type === tp.id ? 'is-active' : ''}" data-set-type="${tp.id}">
          ${_esc(zh ? tp.zh : tp.en)}
        </button>`).join('');

      return `
        <div class="${NS}__row" data-idx="${i}">
          <div class="${NS}__mf" data-role="mf" style="${mfStyle}">${_renderMiniFrame(sc)}</div>
          <div class="${NS}__rbody">
            <div class="${NS}__rtop">
              <div class="${NS}__rtitle">
                ${i + 1}. <span data-role="ch-lbl" style="color:inherit;font-weight:700;margin-left:0">${_esc(sc.chapter || (zh ? `第${i + 1}幕` : `Part ${i + 1}`))}</span>
                <span data-role="sc-sec">~${sec}${zh ? '秒' : 's'}</span>
              </div>
              <button type="button" class="${NS}__tweak" data-toggle="${i}">
                ${isOpen ? (zh ? '收起' : 'Hide') : (zh ? '微调画面' : 'Adjust visual')}
              </button>
            </div>
            <div class="${NS}__narr-lbl">${zh ? '口播文案（配音与字幕，直接点击可改）' : 'Voiceover & subtitle (click to edit)'}</div>
            <textarea class="${NS}__narr" rows="2" data-k="narration" placeholder="${zh ? '输入口播配音文案…' : 'Voiceover narration...'}">${_esc(sc.narration)}</textarea>
            <div class="${NS}__drawer ${isOpen ? 'is-open' : ''}">
              <div class="${NS}__tpls">${tplBtns}</div>
              <div class="${NS}__df-grid">${_drawerFieldsHtml(sc, zh)}</div>
              ${currentScript.scenes.length > 2 ? `<button type="button" class="${NS}__del" data-del="${i}">${zh ? '删除这一幕' : 'Remove scene'}</button>` : ''}
            </div>
          </div>
        </div>`;
    }).join('');

    bodyEl.innerHTML = `
      <div class="${NS}__tones" style="margin-bottom:8px">
        <span class="${NS}__tone-lbl">${zh ? '导演引擎' : 'Engine'}</span>
        ${modesHtml}
      </div>
      <div class="${NS}__tones" style="margin-bottom:8px">
        <span class="${NS}__tone-lbl">${zh ? '画幅比例' : 'Aspect'}</span>
        ${aspectsHtml}
      </div>
      <div class="${NS}__tones" style="margin-bottom:8px">
        <span class="${NS}__tone-lbl">${zh ? '画面风格' : 'Theme'}</span>
        ${themesHtml}
      </div>
      <div class="${NS}__tones">
        <span class="${NS}__tone-lbl">${zh ? '口吻风格' : 'Tone'}</span>
        ${tonesHtml}
        ${statusMsg ? `<span class="${NS}__busy-note">${_esc(statusMsg)}</span>` : ''}
      </div>
      <div class="${NS}__list">${rowsHtml}</div>
      <div class="${NS}__add-row">
        <button type="button" class="${NS}__add-btn" data-act="add-scene">${zh ? '+ 添加一幕' : '+ Add scene'}</button>
      </div>
    `;

    const toneChanged = selectedTone !== appliedTone;
    footEl.innerHTML = `
      <div class="${NS}__ask">
        <input type="text" data-role="ai-instr" placeholder="${zh ? '想整体改什么？直接说，比如：开头更有冲击力一点…' : 'Ask AI to adjust anything, e.g. make the opening punchier...'}" ${rewriting ? 'disabled' : ''} />
        <button type="button" class="${NS}__ask-btn ${toneChanged ? 'is-ready' : ''}" data-act="ai-rewrite" ${rewriting ? 'disabled' : ''}>${zh ? 'AI 帮我改' : 'AI Rewrite'}</button>
      </div>
      <button type="button" class="${NS}__btn ${NS}__btn--primary" data-act="render" ${rewriting ? 'disabled' : ''}>
        ${zh ? '生成视频' : 'Generate Video'}
      </button>
    `;

    // Auto-size all narration textareas to fit their content cleanly
    bodyEl.querySelectorAll(`.${NS}__narr`).forEach(_autoGrow);

    const instrInput = footEl.querySelector('[data-role="ai-instr"]');
    const rewriteBtn = footEl.querySelector('[data-act="ai-rewrite"]');
    const syncRewriteReady = () => {
      if (!rewriteBtn) return;
      const hasChange = selectedTone !== appliedTone || Boolean((instrInput?.value || '').trim());
      rewriteBtn.classList.toggle('is-ready', hasChange);
    };

    // Render engine mode chips -> immediate toggle (no LLM call needed)
    bodyEl.querySelectorAll('[data-mode]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const mode = btn.dataset.mode;
        if (!mode || rewriting) return;
        currentScript.mode = mode;
        renderScriptEditor(currentScript);
      });
    });

    // Aspect ratio chips (16:9 vs 9:16 Shorts/TikTok)
    bodyEl.querySelectorAll('[data-aspect]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const aspect = btn.dataset.aspect;
        if (!aspect || rewriting) return;
        currentScript.aspect = aspect;
        renderScriptEditor(currentScript);
      });
    });

    // Theme chips -> immediate visual palette switch (no LLM call needed)
    bodyEl.querySelectorAll('[data-theme]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const themeId = btn.dataset.theme;
        if (!themeId || rewriting) return;
        currentScript.theme = themeId;
        renderScriptEditor(currentScript);
      });
    });

    // Tone chips -> select only (no immediate LLM call; applied when user clicks AI Rewrite)
    bodyEl.querySelectorAll('[data-tone]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const tone = btn.dataset.tone;
        if (!tone || rewriting) return;
        selectedTone = tone;
        bodyEl.querySelectorAll('[data-tone]').forEach((b) => {
          b.classList.toggle('is-active', b.dataset.tone === selectedTone);
        });
        syncRewriteReady();
      });
    });

    // Add scene
    bodyEl.querySelector('[data-act="add-scene"]').addEventListener('click', () => {
      const insertAt = Math.max(0, currentScript.scenes.length - 1);
      currentScript.scenes.splice(insertAt, 0, {
        chapter: zh ? '补充要点' : 'Key Point',
        type: 'quote',
        badge: zh ? '模型模拟' : 'Simulation',
        line1: zh ? '在这里写主标题' : 'Main takeaway line',
        line2: zh ? '在这里写高亮关键词' : 'Key supporting insight',
        highlight: '',
        narration: zh ? '请输入这一幕的口播配音文案。' : 'Enter the narration for this scene.',
      });
      openDrawers.add(insertAt);
      renderScriptEditor(currentScript);
    });

    // Per-row bindings
    bodyEl.querySelectorAll(`.${NS}__row`).forEach((row) => {
      const idx = Number(row.dataset.idx);
      const toggleBtn = row.querySelector('[data-toggle]');
      if (toggleBtn) {
        toggleBtn.addEventListener('click', () => {
          if (openDrawers.has(idx)) openDrawers.delete(idx);
          else openDrawers.add(idx);
          renderScriptEditor(currentScript);
        });
      }
      row.querySelectorAll('[data-set-type]').forEach((btn) => {
        btn.addEventListener('click', () => {
          currentScript.scenes[idx].type = btn.dataset.setType;
          renderScriptEditor(currentScript);
        });
      });
      const del = row.querySelector('[data-del]');
      if (del) {
        del.addEventListener('click', () => {
          currentScript.scenes.splice(idx, 1);
          openDrawers.delete(idx);
          renderScriptEditor(currentScript);
        });
      }
      row.addEventListener('input', (e) => {
        const k = e.target.dataset.k;
        if (!k) return;
        const val = e.target.value;
        const sc = currentScript.scenes[idx];
        if (k.includes('.')) {
          const [p, c] = k.split('.');
          sc[p] = { ...(sc[p] || {}), [c]: val };
        } else {
          sc[k] = val;
        }
        if (k === 'narration') {
          _autoGrow(e.target);
          const secEl = row.querySelector('[data-role="sc-sec"]');
          if (secEl) secEl.textContent = `~${Math.round(_estSceneSec(val, lang))}${zh ? '秒' : 's'}`;
          updateDurationPill();
        } else {
          if (k === 'chapter') {
            const chEl = row.querySelector('[data-role="ch-lbl"]');
            if (chEl) chEl.textContent = val || (zh ? `第${idx + 1}幕` : `Part ${idx + 1}`);
          }
          const mf = row.querySelector('[data-role="mf"]');
          if (mf) mf.innerHTML = _renderMiniFrame(sc);
        }
      });
    });

    // Bottom AI rewrite + Generate Video
    const triggerRewrite = () => {
      const txt = (instrInput?.value || '').trim();
      if (!txt && selectedTone === appliedTone) {
        instrInput?.focus();
        return;
      }
      doRewrite({ tone: selectedTone, instruction: txt });
    };
    if (rewriteBtn) rewriteBtn.addEventListener('click', triggerRewrite);
    if (instrInput) {
      instrInput.addEventListener('input', syncRewriteReady);
      instrInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
          e.preventDefault();
          triggerRewrite();
        }
      });
    }
    const renderBtn = footEl.querySelector('[data-act="render"]');
    if (renderBtn) renderBtn.addEventListener('click', () => kickOffRender(currentScript));
  }

  async function loadScript(force) {
    if (closed) return;
    renderProgress(18, force ? 'Regenerating video script (~1:30)...' : 'Writing editable video script...', 'Typically takes 3–6 seconds');
    try {
      const res = await authFetch(`/api/project/${encodeURIComponent(projectId)}/report/video/script`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ force: !!force }),
      });
      const json = await res.json().catch(() => ({}));
      if (closed) return;
      if (!res.ok || !json.success || !json.data) {
        renderError(json.error || `Failed to generate script (HTTP ${res.status})`, () => loadScript(force));
        return;
      }
      selectedTone = json.data.tone || 'rational';
      renderScriptEditor(json.data);
    } catch (e) {
      if (!closed) renderError(`Could not generate script: ${e.message || e}`, () => loadScript(force));
    }
  }

  async function renderDone(meta) {
    renderProgress(98, 'Loading video...');
    try {
      const res = await req(`/api/project/${encodeURIComponent(projectId)}/report.mp4`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      if (closed) return;
      if (blobUrl) URL.revokeObjectURL(blobUrl);
      blobUrl = URL.createObjectURL(blob);
      setDefaultHeader();
      const isPortrait = meta?.aspect === '9:16' || currentScript?.aspect === '9:16';
      bodyEl.innerHTML = `<video class="${NS}__video${isPortrait ? ' is-portrait' : ''}" controls playsinline src="${blobUrl}"></video>`;
      const vidEl = bodyEl.querySelector('video');
      if (vidEl) {
        vidEl.addEventListener('loadedmetadata', () => {
          vidEl.classList.toggle('is-portrait', vidEl.videoHeight > vidEl.videoWidth);
        }, { once: true });
      }
      const dur = meta?.duration_s ? _fmtMinSec(meta.duration_s) : '';
      const mb = meta?.size_bytes ? `${(meta.size_bytes / 1048576).toFixed(1)} MB` : '';
      const aspLbl = meta?.aspect || (isPortrait ? '9:16' : '16:9');
      const metaText = [aspLbl, dur, mb, meta?.scenes ? `${meta.scenes} scenes` : ''].filter(Boolean).join(' · ');
      footEl.innerHTML = `
        <span class="${NS}__meta">${_esc(metaText)}</span>
        <div class="${NS}__btns">
          ${readonly ? '' : `<button type="button" class="${NS}__btn" data-act="edit-script">Edit Script</button>`}
          <button type="button" class="${NS}__btn ${NS}__btn--primary" data-act="dl">Download MP4</button>
        </div>
      `;
      footEl.querySelector('[data-act="dl"]').addEventListener('click', () => {
        const a = document.createElement('a');
        a.href = blobUrl;
        a.download = `${(projectTitle.replace(/[\\/:*?"<>|]+/g, '').slice(0, 80)) || 'Loka Report'}.mp4`;
        document.body.appendChild(a);
        a.click();
        a.remove();
      });
      const editBtn = footEl.querySelector('[data-act="edit-script"]');
      if (editBtn) editBtn.addEventListener('click', () => loadScript(false));
    } catch (e) {
      if (!closed) renderError(`Could not load video file: ${e.message || e}`);
    }
  }

  async function poll() {
    if (closed) return;
    try {
      const res = await req(`/api/project/${encodeURIComponent(projectId)}/report/video/status`);
      const json = await res.json().catch(() => ({}));
      const data = json?.data || {};
      if (closed) return;
      lastStatus = data.status || 'idle';
      if (onStatusChange) onStatusChange(data);
      if (data.status === 'done') {
        await renderDone(data);
        return;
      }
      if (data.status === 'error') {
        renderError(data.error || json.error || 'Video rendering failed.');
        return;
      }
      if (data.status === 'queued' || data.status === 'running') {
        renderProgress(data.progress || 8, data.stage || 'Rendering video...');
        pollTimer = setTimeout(poll, 2000);
        return;
      }
      if (readonly) {
        renderError('No video has been generated for this shared report yet.');
      } else {
        await loadScript(false);
      }
    } catch (e) {
      if (!closed) renderError(`Status check failed: ${e.message || e}`);
    }
  }

  async function kickOffRender(storyboard) {
    if (closed) return;
    renderProgress(5, 'Saving script & starting render...');
    try {
      const res = await authFetch(`/api/project/${encodeURIComponent(projectId)}/report/video`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ force: true, storyboard }),
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok || !json.success) {
        renderError(json.error || `Failed to start video job (HTTP ${res.status})`, () => kickOffRender(storyboard));
        return;
      }
      const data = json.data || {};
      lastStatus = data.status || 'queued';
      if (onStatusChange) onStatusChange(data);
      if (data.status === 'done') {
        await renderDone(data);
        return;
      }
      renderProgress(data.progress || 6, data.stage || 'Queued...');
      pollTimer = setTimeout(poll, 1800);
    } catch (e) {
      if (!closed) renderError(`Could not start video generation: ${e.message || e}`, () => kickOffRender(storyboard));
    }
  }

  if (!projectId) {
    renderError('Video generation requires a saved simulation project.');
    return;
  }
  renderProgress(4, 'Checking video status...');
  poll();
}
