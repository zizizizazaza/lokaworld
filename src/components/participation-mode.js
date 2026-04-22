// Participation mode selector card group.
//
// Ported from peter-jim/lokafish:loka-participation. Simplified:
//   - No DECISION_POINTS picker (Loka uses real workflow DAG node ids, not
//     a hardcoded demo list — owner toggles live on each plan step row)
//   - Kept `communityAsReference` toggle (wired to localStorage but
//     backend support lands later)

import {
  PARTICIPATION_MODES,
  MODE_META,
} from '../data/participation_meta.js';
import {
  getConfig,
  setMode,
  setCommunityAsReference,
} from '../lib/participation_state.js';

export function createParticipationMode({ onChange } = {}) {
  const el = document.createElement('div');
  el.className = 'participation participation--compact';

  el.innerHTML = `
    <div class="participation__header">
      <div>
        <div class="participation__title">Participation mode</div>
        <div class="participation__subtitle">Who drives the key checkpoints.</div>
      </div>
    </div>

    <div class="participation__modes" id="participation-modes"></div>

    <label class="participation__ref" id="participation-ref" hidden>
      <input type="checkbox" id="community-ref" />
      <span>
        <strong>Show community votes as reference</strong> — appears on the
        decision card, but you still have final say.
      </span>
    </label>
  `;

  const modesWrap = el.querySelector('#participation-modes');
  const refLabel  = el.querySelector('#participation-ref');
  const refInput  = el.querySelector('#community-ref');

  // ---------- Build mode cards once ----------
  const cardEls = {};
  Object.values(MODE_META).forEach(meta => {
    const card = document.createElement('button');
    card.type = 'button';
    card.className = 'participation-mode-card';
    card.dataset.mode = meta.id;
    card.innerHTML = `
      <div class="participation-mode-card__top">
        <span class="participation-mode-card__icon">${meta.icon}</span>
        <span class="participation-mode-card__check">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
        </span>
      </div>
      <div class="participation-mode-card__title">${meta.title}</div>
      <div class="participation-mode-card__desc">${meta.description}</div>
    `;
    card.addEventListener('click', () => {
      const cfg = setMode(meta.id);
      renderAll(cfg);
      onChange?.(cfg);
    });
    cardEls[meta.id] = card;
    modesWrap.appendChild(card);
  });

  function renderModes(active) {
    Object.entries(cardEls).forEach(([id, card]) => {
      card.classList.toggle('active', id === active);
    });
  }

  function renderRef(cfg) {
    const isUser = cfg.mode === PARTICIPATION_MODES.USER;
    refLabel.hidden = !isUser;
    refInput.checked = !!cfg.communityAsReference;
  }

  function renderAll(cfg) {
    renderModes(cfg.mode);
    renderRef(cfg);
  }

  refInput.addEventListener('change', () => {
    const cfg = setCommunityAsReference(refInput.checked);
    onChange?.(cfg);
  });

  renderAll(getConfig());

  return el;
}
