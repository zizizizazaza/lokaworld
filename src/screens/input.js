// Scenario screen — LokaWorld Flow design (Stage 1)
// Centered layout: a large scenario input + primary submit, with horizon /
// confidence / data-sources folded into a collapsed "Advanced settings"
// tray. Below, the same use-case cards from the landing (plus a Taylor
// Swift starter) let the visitor pre-fill the input with one click.


const STARTER_EXAMPLES = [
  {
    tag: 'Entertainment',
    title: 'Taylor Swift × Singapore — concert tourism & GDP',
    text: "Predict the economic impact of Taylor Swift's Eras Tour concert series in Singapore. Analyze the effects on tourism, hospitality, aviation, local businesses, and overall GDP contribution. Consider both direct and indirect economic multiplier effects across all relevant industries.",
    active: true,
  },
  {
    tag: 'Macro',
    title: 'Fed cut → Asian markets — cross-border capital flows',
    text: 'Analyze how a 50 basis point Fed rate cut would impact Asian equity markets, currency pairs, and capital flows over the next 6 months.',
  },
  {
    tag: 'Sports',
    title: 'Olympics 2028 LA — infrastructure & tourism multiplier',
    text: 'Model the economic multiplier effects of the 2028 Los Angeles Olympics on Southern California\'s economy, including infrastructure, tourism, and employment.',
  },
  {
    tag: 'Technology',
    title: 'NVIDIA → supply chain — tech-sector cascade',
    text: 'Simulate the ripple effects of an NVIDIA earnings beat/miss on the global semiconductor supply chain, AI infrastructure spending, and tech sector valuations.',
  },
  {
    tag: 'Infrastructure',
    title: 'ASEAN high-speed rail — regional trade & labor',
    text: 'Assess the economic impact of a new high-speed rail connecting Bangkok, Kuala Lumpur, and Singapore on regional trade and labor markets.',
  },
];

const HORIZON_OPTIONS = [
  ['1w',  '1 week'],
  ['2w',  '2 weeks'],
  ['4w',  '4 weeks'],
  ['12w', '12 weeks · quarter'],
  ['52w', '52 weeks · annual'],
];
const CONFIDENCE_OPTIONS = ['80', '90', '95', '99'];

export function createInput(onSubmit) {
  const el = document.createElement('div');
  el.className = 'screen flow-screen flow-screen--scenario';
  el.id = 'screen-input';

  const examplesHtml = STARTER_EXAMPLES.map((e, i) => `
    <div class="sc-example${e.active ? ' is-active' : ''}" data-idx="${i}">
      <span class="sc-example__tag">${e.tag}</span>
      <span class="sc-example__title">${e.title}</span>
    </div>
  `).join('');

  const horizonHtml = HORIZON_OPTIONS.map(([v, label]) =>
    `<option value="${v}"${v === '4w' ? ' selected' : ''}>${label}</option>`
  ).join('');
  const confHtml = CONFIDENCE_OPTIONS.map(c =>
    `<option value="${c}"${c === '80' ? ' selected' : ''}>${c}%</option>`
  ).join('');

  el.innerHTML = `
    <div class="flow-stage">
      <header class="flow-head flow-head--tight">
        <h1 class="flow-head__title">Describe your <em>scenario.</em></h1>
        <p class="flow-head__sub">One clear sentence — the swarm takes it from there.</p>
      </header>

      <div class="flow-scenario-grid flow-scenario-grid--centered">
        <div>
          <div class="sc-card">
            <div class="sc-field">
              <div class="sc-input-wrap">
                <textarea class="sc-input" id="scenario-input" placeholder="e.g. Predict the economic impact of…">${STARTER_EXAMPLES[0].text}</textarea>
                <div class="sc-input-meta">
                  <span id="char-count">0 chars</span>
                  <span><kbd>⌘</kbd> <kbd>↵</kbd> to submit</span>
                </div>
              </div>
            </div>

            <div class="sc-grid-2">
              <div class="sc-field">
                <label class="sc-field__label" for="select-horizon">Time horizon</label>
                <p class="sc-field__hint">How far ahead to forecast.</p>
                <div class="sc-select-wrap">
                  <select class="sc-select" id="select-horizon">${horizonHtml}</select>
                </div>
              </div>
              <div class="sc-field">
                <label class="sc-field__label" for="select-confidence">Confidence level</label>
                <p class="sc-field__hint">Width of the simulation confidence interval.</p>
                <div class="sc-select-wrap">
                  <select class="sc-select" id="select-confidence">${confHtml}</select>
                </div>
              </div>
            </div>

            <div class="sc-field">
              <span class="sc-field__label">Analysis focus</span>
              <div class="sc-param__chips sc-focus-chips" id="seg-analysis-focus">
                <button type="button" class="sc-param__chip is-on" data-val="economic">Economic impact</button>
                <button type="button" class="sc-param__chip" data-val="risk">Risk &amp; resilience</button>
                <button type="button" class="sc-param__chip" data-val="strategy">Strategy &amp; decisions</button>
                <button type="button" class="sc-param__chip" data-val="social">Social &amp; distribution</button>
                <button type="button" class="sc-param__chip" data-val="markets">Markets &amp; capital</button>
                <button type="button" class="sc-param__chip" data-val="stakeholders">Stakeholder behavior</button>
                <button type="button" class="sc-param__chip" data-val="policy">Policy &amp; regulation</button>
              </div>
            </div>

            <div class="sc-field">
              <span class="sc-field__label">Data sources</span>
              <p class="sc-field__hint">Choose where the agents pull data from. You can pick both.</p>
              <div class="sc-checkboxes">
                <label class="sc-check is-on" id="pill-ai-data">
                  <span class="sc-check__box"><svg viewBox="0 0 16 16"><polyline points="3,9 7,12 13,5"/></svg></span>
                  <span class="sc-check__body">
                    <span class="sc-check__name">Auto-collect public data</span>
                    <span class="sc-check__desc">Web search, news, public datasets, financial APIs.</span>
                  </span>
                </label>
                <label class="sc-check" id="pill-upload">
                  <span class="sc-check__box"><svg viewBox="0 0 16 16"><polyline points="3,9 7,12 13,5"/></svg></span>
                  <span class="sc-check__body">
                    <span class="sc-check__name">Upload my own data</span>
                    <span class="sc-check__desc">Attach PDFs, CSVs, or spreadsheets as context. Loka reads them to ground the scenario and cite your baseline figures — projected numbers are model-generated, not copied from the file.</span>
                  </span>
                </label>
              </div>
              <div class="sc-upload" id="upload-area">
                ↑ Drop files, or click to browse — PDF · CSV · XLSX · JSON · max 50 MB / file
              </div>
              <input type="file" id="scenario-file-input"
                     accept=".pdf,.csv,.xlsx,.json,.txt,.md"
                     style="display:none;">
              <div id="upload-file-info" style="display:none; margin-top:8px;
                   padding:10px 14px; background:rgba(34,197,94,0.06);
                   border:1px solid rgba(34,197,94,0.25); border-radius:6px;
                   font-size:13px; align-items:center; gap:10px;">
                <span style="color:#16a34a;">✓</span>
                <span id="upload-file-name" style="flex:1; font-family:monospace;"></span>
                <button type="button" id="upload-file-clear"
                        style="background:none; border:none; cursor:pointer;
                               color:#94a3b8; font-size:16px; padding:0 4px;">×</button>
              </div>
            </div>

            <!-- Advanced tray — always shown; the section title sits inside
                 the panel (top-left) instead of a separate toggle pill. -->
            <div class="sc-adv is-open" id="advanced">
              <div class="sc-adv__inner">
                <div class="sc-adv__title" style="font-family:'Inter Tight',sans-serif; font-size:0.95rem; font-weight:600; color:var(--flow-fg,#101116); margin:0 0 1.1rem;">Advanced settings</div>
                <div class="sc-adv__grid">
                  <div class="sc-param">
                    <div class="sc-param__head">
                      <span class="sc-param__label">Simulation rounds</span>
                      <span class="sc-param__value" id="val-rounds">10</span>
                    </div>
                    <input type="range" min="10" max="100" value="10" step="5" id="slider-rounds" />
                    <div class="sc-param__hint">Higher = more precise, longer runtime.</div>
                  </div>
                  <div class="sc-param">
                    <div class="sc-param__head">
                      <span class="sc-param__label">Agent population</span>
                      <span class="sc-param__value" id="val-agents">100</span>
                    </div>
                    <input type="range" min="100" max="2000" value="100" step="100" id="slider-agents" />
                    <div class="sc-param__hint">Heterogeneous agents in the sandbox.</div>
                  </div>
                  <div class="sc-param">
                    <div class="sc-param__head"><span class="sc-param__label">Scenario mode</span></div>
                    <div class="sc-param__seg" id="seg-scenario-mode">
                      <button type="button" data-val="single">Single</button>
                      <button type="button" data-val="dual" class="is-on">Dual</button>
                      <button type="button" data-val="triple">Triple</button>
                    </div>
                    <div class="sc-param__hint">Dual = optimistic + pessimistic. Triple adds a base case.</div>
                  </div>
                  <div class="sc-param" style="grid-column: 1 / -1;">
                    <div class="sc-param__head"><span class="sc-param__label">Economic models</span></div>
                    <div class="sc-param__chips" id="model-chips">
                      <button type="button" class="sc-param__chip is-on" data-key="io">Input-Output</button>
                      <button type="button" class="sc-param__chip is-on" data-key="cge">CGE</button>
                      <button type="button" class="sc-param__chip is-on" data-key="mc">Monte Carlo</button>
                      <button type="button" class="sc-param__chip" data-key="dsge">DSGE</button>
                      <button type="button" class="sc-param__chip" data-key="var">VAR / Bayesian</button>
                    </div>
                  </div>
                  <div class="sc-param" style="grid-column: 1 / -1;">
                    <div class="sc-param__head">
                      <span class="sc-param__label">Geographic scope</span>
                      <span style="font-family: 'Inter Tight', sans-serif; font-size: 0.82rem; color: var(--flow-muted-soft);">auto-extracted at plan time</span>
                    </div>
                    <div id="sc-geo-preview"
                         style="font-family: 'Inter Tight', sans-serif; font-size: 0.92rem; line-height: 1.6; color: var(--flow-muted);">
                      <em style="color: var(--flow-muted-soft); font-style: italic;">
                        Manager Agent + keyword extractor will read your
                        scenario and identify the affected regions when
                        you click <strong style="color: var(--flow-fg);">Generate plan</strong>.
                        The inferred countries/cities then shape the
                        downstream analysis and chart_aggregator's
                        regional breakdowns.
                      </em>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <div class="sc-submit-row">
              <button type="button" class="flow-btn flow-btn--lg" id="btn-generate-plan">
                Run simulation <span aria-hidden="true">→</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  `;

  const ta         = el.querySelector('#scenario-input');
  const charCount  = el.querySelector('#char-count');
  const submitBtn  = el.querySelector('#btn-generate-plan');
  const sliderR    = el.querySelector('#slider-rounds');
  const valR       = el.querySelector('#val-rounds');
  const sliderA    = el.querySelector('#slider-agents');
  const valA       = el.querySelector('#val-agents');
  const seg        = el.querySelector('#seg-scenario-mode');
  const focusSeg   = el.querySelector('#seg-analysis-focus');
  const checks     = el.querySelectorAll('.sc-check');
  const uploadArea = el.querySelector('#upload-area');
  let scenarioMode = 'dual';

  function updateChar() {
    const n = ta.value.length;
    charCount.textContent = `${n.toLocaleString()} chars`;
  }

  // ── Fold horizon / confidence / data-sources into the Advanced tray ─────
  // so the main view reads top-to-bottom: scenario input → analysis focus →
  // Advanced settings → Run button at the very bottom. The submit row keeps
  // its template position (after the advanced tray), so no reordering of it.
  (() => {
    const advInner = el.querySelector('.sc-adv__inner');
    const advGrid = el.querySelector('.sc-adv__grid');
    const grid2 = el.querySelector('.sc-grid-2');
    const dataField = uploadArea && uploadArea.closest('.sc-field');
    // Insert horizon/confidence + data-sources AFTER the "Advanced settings"
    // title (which is advInner's first child) and BEFORE the params grid, so
    // the title stays pinned to the top of the panel.
    if (advInner && grid2 && advGrid) advInner.insertBefore(grid2, advGrid);
    if (advInner && dataField && advGrid) advInner.insertBefore(dataField, advGrid);
  })();

  function bindSlider(slider, valEl) {
    slider.addEventListener('input', () => {
      valEl.textContent = parseInt(slider.value, 10).toLocaleString();
    });
  }

  ta.addEventListener('input', updateChar);
  updateChar();
  bindSlider(sliderR, valR);
  bindSlider(sliderA, valA);

  seg.querySelectorAll('button').forEach(btn => {
    btn.addEventListener('click', () => {
      seg.querySelectorAll('button').forEach(b => b.classList.remove('is-on'));
      btn.classList.add('is-on');
      scenarioMode = btn.dataset.val;
    });
  });

  // Analysis focus — multi-select: pick any dimensions the analysis should
  // emphasise. Collected into an array at submit time (like economicModels).
  if (focusSeg) {
    focusSeg.querySelectorAll('button').forEach(btn => {
      btn.addEventListener('click', () => btn.classList.toggle('is-on'));
    });
  }

  el.querySelectorAll('#model-chips .sc-param__chip').forEach(chip => {
    chip.addEventListener('click', () => chip.classList.toggle('is-on'));
  });

  checks.forEach(c => {
    c.addEventListener('click', e => {
      e.preventDefault();
      c.classList.toggle('is-on');
      if (c.id === 'pill-upload') {
        uploadArea.classList.toggle('is-visible', c.classList.contains('is-on'));
      }
    });
  });

  el.querySelectorAll('.sc-example').forEach(ex => {
    ex.addEventListener('click', () => {
      el.querySelectorAll('.sc-example').forEach(o => o.classList.remove('is-active'));
      ex.classList.add('is-active');
      ta.value = STARTER_EXAMPLES[parseInt(ex.dataset.idx, 10)].text;
      updateChar();
      ta.focus();
    });
  });

  // ── File upload wiring ──────────────────────────────────────────────
  // The Upload checkbox above already toggles `.sc-upload` visibility.
  // Here we wire the drop zone + invisible <input type="file"> into a
  // working pick-or-drop interaction. Selected file shows below with a
  // clear button. Validates type and size (≤ 50 MB) before accepting.
  const fileInput  = el.querySelector('#scenario-file-input');
  const fileInfo   = el.querySelector('#upload-file-info');
  const fileName   = el.querySelector('#upload-file-name');
  const fileClear  = el.querySelector('#upload-file-clear');
  const ALLOWED_EXT = ['pdf', 'csv', 'xlsx', 'xls', 'json', 'txt', 'md'];
  const MAX_SIZE   = 50 * 1024 * 1024;
  // Holds the text the backend extracted from the user's uploaded file.
  // Populated by setUploadedFile after a successful POST to
  // /api/project/extract-doc-text. Cleared when the user removes the
  // file. Forwarded as `docText` in params on Generate plan click.
  let extractedDocText = '';

  function setUploadedFile(file) {
    if (!file) {
      fileInput.value = '';
      fileInfo.style.display = 'none';
      fileName.textContent = '';
      extractedDocText = '';
      return;
    }
    const ext = (file.name.split('.').pop() || '').toLowerCase();
    if (!ALLOWED_EXT.includes(ext)) {
      alert(`Unsupported file type: .${ext}\nAllowed: ${ALLOWED_EXT.map(e => '.' + e).join(', ')}`);
      return;
    }
    if (file.size > MAX_SIZE) {
      alert(`File too large: ${(file.size / 1024 / 1024).toFixed(1)} MB\nMax allowed: 50 MB`);
      return;
    }
    // Stash in DataTransfer so fileInput.files reflects the picked file
    // (drop events don't auto-populate the input).
    const dt = new DataTransfer();
    dt.items.add(file);
    fileInput.files = dt.files;
    const sizeKb = file.size / 1024;
    const sizeStr = sizeKb < 1024
      ? sizeKb.toFixed(1) + ' KB'
      : (sizeKb / 1024).toFixed(2) + ' MB';
    fileName.textContent = `${file.name} · ${sizeStr} · extracting…`;
    fileInfo.style.display = 'flex';
    // Kick off server-side text extraction. We deliberately wait for
    // the response here (instead of doing it lazily at submit time)
    // so the user gets immediate feedback if their file is unusable —
    // a 30s wait on Generate plan after picking a file would feel
    // worse than a 2-3s wait now. The button's gate logic handles
    // cancel-while-extracting by checking `extractedDocText` later.
    (async () => {
      try {
        const { authFetch } = await import('../lib/api.js');
        const form = new FormData();
        form.append('file', file);
        const res = await authFetch('/api/project/extract-doc-text', {
          method: 'POST',
          body: form,
        });
        const body = await res.json();
        if (!res.ok || !body.success) {
          throw new Error((body && body.error) || `extract ${res.status}`);
        }
        extractedDocText = body.data.text || '';
        fileName.textContent =
          `${file.name} · ${sizeStr} · ${body.data.length.toLocaleString()} chars read for context`;
      } catch (e) {
        console.warn('doc extraction failed:', e);
        extractedDocText = '';
        fileName.textContent = `${file.name} · ${sizeStr} · extraction failed`;
      }
    })();
  }

  uploadArea.addEventListener('click', () => fileInput.click());
  uploadArea.addEventListener('dragover', e => {
    e.preventDefault();
    uploadArea.classList.add('is-dragover');
  });
  uploadArea.addEventListener('dragleave', () => {
    uploadArea.classList.remove('is-dragover');
  });
  uploadArea.addEventListener('drop', e => {
    e.preventDefault();
    uploadArea.classList.remove('is-dragover');
    const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) setUploadedFile(f);
  });
  fileInput.addEventListener('change', () => {
    const f = fileInput.files && fileInput.files[0];
    if (f) setUploadedFile(f);
  });
  fileClear.addEventListener('click', () => setUploadedFile(null));

  const horizonSel    = el.querySelector('#select-horizon');
  const confidenceSel  = el.querySelector('#select-confidence');
  const uploadInput    = el.querySelector('#scenario-file-input');
  const uploadCheck    = el.querySelector('#pill-upload');

  submitBtn.addEventListener('click', async () => {
    const scenario = ta.value.trim();
    if (!scenario) { ta.focus(); return; }

    // Invite-code gate: every plan generation must be backed by a valid
    // code. The backend's /api/workflow/plan re-validates against
    // INVITE_CODES env var so spoofing localStorage doesn't help. We
    // only check here to give immediate UX feedback (show the modal)
    // instead of waiting for the plan call to 403.
    try {
      const { hasStoredInviteCode } = await import('../lib/invite.js');
      if (!hasStoredInviteCode()) {
        const { openInviteModal } = await import('../components/invite_modal.js');
        const code = await openInviteModal();
        if (!code) return;  // user cancelled — abort the submission
      }
    } catch (e) {
      console.warn('invite gate check failed, allowing through:', e);
    }

    const agentCount = parseInt(sliderA.value, 10) || 100;
    const maxRounds  = parseInt(sliderR.value, 10) || 10;
    // Now real: time horizon (e.g. "4w") tunes simulation length + report
    // labels. Confidence level (e.g. "80") drives the CI width baked into
    // chart_aggregator's range computation.
    const timeHorizon     = (horizonSel && horizonSel.value) || '4w';
    const confidenceLevel = parseInt((confidenceSel && confidenceSel.value) || '80', 10);

    // Scenario mode (single/dual/triple) — drives how many outcome
    // paths the report's Scenario Analysis section narrates and how
    // many lines chart_aggregator emits on the GDP trajectory chart.
    // Captured from the segmented button block; default "dual".
    const scenarioModeValue = scenarioMode || 'dual';

    // Economic models — the chips the user toggled on. Passed through
    // as a hint to ReportAgent's methodology section; it will name
    // these models when explaining how findings were derived. Doesn't
    // run actual IO/CGE solvers (full implementation is out of scope),
    // but the LLM grounds its narrative in the requested methodologies.
    const economicModels = [];
    el.querySelectorAll('#model-chips .sc-param__chip.is-on').forEach(chip => {
      const k = chip.dataset.key;
      if (k) economicModels.push(k);
    });

    // Analysis focus — the emphasis chips the user toggled on (multi-select).
    const analysisFocus = [];
    el.querySelectorAll('#seg-analysis-focus .sc-param__chip.is-on').forEach(chip => {
      if (chip.dataset.val) analysisFocus.push(chip.dataset.val);
    });

    // File upload (NEW pipeline): when the user attached a file, the
    // text was already extracted server-side at pick time and lives in
    // `extractedDocText`. We forward only that text — not the file
    // itself — through the normal Generate-plan flow. Stakeholder
    // expansion uses it as extra_context so the LLM grounds its work
    // in the user's data.
    const uploadOn = uploadCheck && uploadCheck.classList.contains('is-on');
    const hasFile = uploadInput && uploadInput.files && uploadInput.files[0];
    const docText = (uploadOn && hasFile) ? extractedDocText : '';

    // Light confirm before committing: the run takes minutes and consumes
    // the account's single concurrent-run slot, so we no longer have the old
    // Plan-screen preview as a natural pause. One sentence, then go.
    try {
      const { showConfirmModal } = await import('../components/confirm_modal.js');
      const ok = await showConfirmModal({
        title: 'Run this simulation?',
        body: `Loka will plan and run a multi-agent simulation for this scenario (${agentCount.toLocaleString()} agents). It takes a few minutes and uses your one concurrent run slot.`,
        confirmText: 'Run simulation',
        cancelText: 'Keep editing',
        tone: 'info',
      });
      if (!ok) return; // user backed out — stay on Scenario
    } catch (e) {
      console.warn('run-confirm modal failed, proceeding:', e);
    }

    onSubmit && onSubmit(scenario, {
      agentCount,
      maxRounds,
      timeHorizon,
      confidenceLevel,
      scenarioMode: scenarioModeValue,
      economicModels,
      analysisFocus,
      docText,
    });
  });

  ta.addEventListener('keydown', e => {
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') submitBtn.click();
  });

  // Prefill the scenario box for a use-case demo walkthrough (driven by
  // main.js's conductor) so the input screen shows THIS case, not the
  // default Taylor Swift starter.
  el._setDemoScenario = (text) => {
    if (text && ta) { ta.value = text; }
  };

  // ── Run-waiting overlay ─────────────────────────────────────────────────
  // The Simulation screen is hidden from the flow, so the multi-minute run
  // happens with the user parked here on Scenario. This overlay covers the
  // page with a spinner + live status (fed by loka:run-status) so it doesn't
  // look frozen, then clears itself when the run ends (report navigation takes
  // over) or fails (lets the user try again).
  let _waitEl = null;
  let _waitWired = false;
  const _fmtStatus = (s) => {
    if (!s) return '';
    const msg = s.message || s.status || '';
    const pct = Number.isFinite(s.progress) ? ` · ${Math.round(s.progress)}%` : '';
    return `${msg}${pct}`;
  };
  el._showRunWaiting = () => {
    if (_waitEl) return;
    _waitEl = document.createElement('div');
    _waitEl.className = 'sc-run-wait';
    _waitEl.innerHTML = `
      <div class="sc-run-wait__box">
        <div class="sc-run-wait__spin" aria-hidden="true"></div>
        <h2 class="sc-run-wait__title">Running your simulation…</h2>
        <p class="sc-run-wait__status" id="sc-run-wait-status">Compiling the plan…</p>
        <p class="sc-run-wait__hint">This runs a multi-agent simulation and can take a few minutes. You'll be taken to the report automatically when it's ready.</p>
      </div>
      <style>
        .sc-run-wait{position:fixed;inset:0;z-index:50;display:flex;align-items:center;justify-content:center;
          background:rgba(247,246,243,0.92);backdrop-filter:blur(3px);font-family:'Inter Tight',system-ui,sans-serif;}
        .sc-run-wait__box{max-width:460px;text-align:center;padding:0 32px;}
        .sc-run-wait__spin{width:38px;height:38px;margin:0 auto 22px;border-radius:50%;
          border:3px solid rgba(251,124,77,0.18);border-top-color:#fb7c4d;animation:sc-run-spin .8s linear infinite;}
        .sc-run-wait__title{font-family:'Source Serif 4',Georgia,serif;font-size:24px;color:#101116;margin:0 0 10px;}
        .sc-run-wait__status{font-family:'JetBrains Mono',monospace;font-size:12.5px;color:#fb7c4d;letter-spacing:0.02em;margin:0 0 14px;min-height:16px;}
        .sc-run-wait__hint{font-size:13px;line-height:1.55;color:#8a8378;margin:0;}
        @keyframes sc-run-spin{to{transform:rotate(360deg)}}
        @media (prefers-reduced-motion: reduce){.sc-run-wait__spin{animation:none}}
      </style>`;
    el.appendChild(_waitEl);
  };
  el._hideRunWaiting = () => { if (_waitEl) { _waitEl.remove(); _waitEl = null; } };
  el._setRunWaitStatus = (txt) => {
    const s = _waitEl && _waitEl.querySelector('#sc-run-wait-status');
    if (s && txt) s.textContent = txt;
  };

  // Wire run events once → keep the overlay's status line live, and tear the
  // overlay down on terminal states (report nav handles success; failure/
  // cancel drops the user back onto the editable Scenario).
  if (!_waitWired) {
    _waitWired = true;
    window.addEventListener('loka:run-planning', (e) =>
      el._setRunWaitStatus((e.detail && e.detail.message) || 'Compiling the plan…'));
    window.addEventListener('loka:run-status', (e) =>
      el._setRunWaitStatus(_fmtStatus(e.detail && e.detail.status)));
    window.addEventListener('loka:run-started', () =>
      el._setRunWaitStatus('Simulation started — streaming agent activity…'));
    ['loka:run-failed', 'loka:run-cancelled'].forEach(evt =>
      window.addEventListener(evt, () => el._hideRunWaiting()));
    // On success the report screen takes over; drop the overlay so it isn't
    // left mounted underneath if the user navigates back to Scenario.
    window.addEventListener('loka:run-completed', () => el._hideRunWaiting());
  }

  return el;
}
