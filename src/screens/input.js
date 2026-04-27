// Input Screen — Step 1 of 2.
//
// Collects the scenario description, data sources, and model parameters.
// The primary action ("Generate plan →") hands the scenario to the Plan
// screen (src/screens/plan.js) which handles participation mode, decision
// points, and execution.
//
// Ported from peter-jim/lokafish:loka-participation with minor tweaks for
// our backend (agent count / rounds sliders feed through to planWorkflow).

export function createInput(onSubmit) {
  const el = document.createElement('div');
  el.className = 'screen input-screen';
  el.id = 'screen-input';

  const defaultScenario = "Predict the economic impact of Taylor Swift's Eras Tour concert series in Singapore. Analyze the effects on tourism, hospitality, aviation, local businesses, and overall GDP contribution. Consider both direct and indirect economic multiplier effects across all relevant industries.";

  el.innerHTML = `
    <div class="input-screen__container">
      <div class="input-screen__main anim-fade-up">
        <div class="input-screen__step">Step 1 of 2</div>
        <h2 class="input-screen__heading">Configure your simulation</h2>
        <p class="input-screen__lead">Describe the scenario. The Manager Agent will plan a workflow for it, then you pick how much human input to allow.</p>

        <div class="input-section-label">Scenario</div>
        <div class="input-screen__textarea-wrap">
          <textarea class="input-screen__textarea" id="scenario-input" placeholder="e.g., Predict the economic impact of a major event on a city's GDP, tourism, and local businesses...">${defaultScenario}</textarea>
          <div class="input-screen__char-count" id="char-count"></div>
        </div>

        <div class="input-section-label">Data sources</div>
        <div class="input-screen__toggles">
          <div class="input-screen__toggle-row">
            <div>
              <div class="input-screen__toggle-label">Autonomous Data Collection</div>
              <div class="input-screen__toggle-desc">Loka agents autonomously gather and synthesize relevant public data</div>
            </div>
            <div class="toggle-switch on" id="toggle-ai-data"><div class="toggle-switch__knob"></div></div>
          </div>

          <div class="input-screen__toggle-row">
            <div>
              <div class="input-screen__toggle-label">Upload Custom Data</div>
              <div class="input-screen__toggle-desc">Provide proprietary datasets, internal reports, or research papers</div>
            </div>
            <div class="toggle-switch" id="toggle-upload"><div class="toggle-switch__knob"></div></div>
          </div>
        </div>

        <div class="input-screen__upload" id="upload-area">
          <div style="font-size: 28px; margin-bottom: 6px; opacity: 0.4;">↑</div>
          <div style="font-size: 14px; color: var(--text-secondary); margin-bottom: 4px;">Drop files here or click to browse</div>
          <div>Supports PDF, CSV, XLSX, JSON — Max 50MB per file</div>
        </div>

        <div class="input-section-label">Model parameters</div>
        <div class="advanced-panel" id="advanced-panel">
          <div class="advanced-panel__header" id="advanced-toggle">
            <span class="advanced-panel__arrow" id="advanced-arrow">▸</span>
            <span>Advanced Configuration</span>
          </div>
          <div class="advanced-panel__body" id="advanced-body">
            <div class="advanced-panel__grid">
              <div class="advanced-param">
                <div class="advanced-param__header">
                  <span class="advanced-param__label">Simulation Rounds</span>
                  <span class="advanced-param__value mono" id="val-rounds">10</span>
                </div>
                <input type="range" min="3" max="200" value="10" step="1" id="slider-rounds" />
                <div class="advanced-param__hint">Higher = more precise predictions, longer runtime. Demo: 10. Showcase: 40+</div>
              </div>

              <div class="advanced-param">
                <div class="advanced-param__header">
                  <span class="advanced-param__label">Agent Population</span>
                  <span class="advanced-param__value mono" id="val-agents">200</span>
                </div>
                <input type="range" min="20" max="10000" value="200" step="20" id="slider-agents" />
                <div class="advanced-param__hint">20 = ~3min smoke test · 200 = ~12min demo · 2000+ = full showcase (hours)</div>
              </div>
            </div>
          </div>
        </div>

        <div class="input-screen__actions">
          <button class="btn btn--primary input-run-btn" id="btn-generate-plan">
            Generate plan
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14"/><path d="m12 5 7 7-7 7"/></svg>
          </button>
          <div class="input-screen__actions-hint">Next: Manager Agent plans the workflow, you choose participation mode.</div>
        </div>
      </div>

      <div class="input-screen__sidebar anim-fade-up delay-2">
        <div class="input-screen__sidebar-title">Example Scenarios</div>

        <div class="input-screen__scenario-card" data-scenario="Predict the economic impact of Taylor Swift's Eras Tour concert series in Singapore. Analyze effects on tourism, hospitality, aviation, and GDP.">
          <div class="tag">Entertainment</div>
          <div><strong>Taylor Swift Eras Tour × Singapore</strong></div>
          <div style="margin-top: 4px;">Concert-driven tourism & GDP analysis</div>
        </div>

        <div class="input-screen__scenario-card" data-scenario="Analyze how a 50 basis point Fed rate cut would impact Asian equity markets, currency pairs, and capital flows over the next 6 months.">
          <div class="tag" style="background: var(--orange-dim); color: var(--orange);">Macro</div>
          <div><strong>Fed Rate Decision → Asian Markets</strong></div>
          <div style="margin-top: 4px;">Cross-border capital flow simulation</div>
        </div>

        <div class="input-screen__scenario-card" data-scenario="Model the economic multiplier effects of the 2028 Los Angeles Olympics on Southern California's economy, including infrastructure, tourism, and employment.">
          <div class="tag" style="background: var(--green-dim); color: var(--green);">Sports</div>
          <div><strong>Olympics 2028 LA Economic Model</strong></div>
          <div style="margin-top: 4px;">Infrastructure & tourism multiplier</div>
        </div>

        <div class="input-screen__scenario-card" data-scenario="Simulate the ripple effects of an NVIDIA earnings beat/miss on the global semiconductor supply chain, AI infrastructure spending, and tech sector valuations.">
          <div class="tag">Technology</div>
          <div><strong>NVIDIA Earnings → Supply Chain</strong></div>
          <div style="margin-top: 4px;">Tech sector cascade analysis</div>
        </div>

        <div class="input-screen__scenario-card" data-scenario="Assess the economic impact of a new high-speed rail connecting Bangkok, Kuala Lumpur, and Singapore on regional trade and labor markets.">
          <div class="tag" style="background: var(--purple-dim); color: var(--purple);">Infrastructure</div>
          <div><strong>ASEAN High-Speed Rail</strong></div>
          <div style="margin-top: 4px;">Regional trade & labor dynamics</div>
        </div>
      </div>
    </div>
  `;

  // Toggles
  el.querySelector('#toggle-ai-data').addEventListener('click', function() { this.classList.toggle('on'); });
  el.querySelector('#toggle-upload').addEventListener('click', function() {
    this.classList.toggle('on');
    el.querySelector('#upload-area').classList.toggle('visible', this.classList.contains('on'));
  });

  // Advanced panel toggle
  el.querySelector('#advanced-toggle').addEventListener('click', () => {
    const body = el.querySelector('#advanced-body');
    const arrow = el.querySelector('#advanced-arrow');
    body.classList.toggle('open');
    arrow.textContent = body.classList.contains('open') ? '▾' : '▸';
  });

  // Slider value updates
  el.querySelector('#slider-rounds').addEventListener('input', (e) => {
    el.querySelector('#val-rounds').textContent = e.target.value;
  });
  el.querySelector('#slider-agents').addEventListener('input', (e) => {
    el.querySelector('#val-agents').textContent = parseInt(e.target.value).toLocaleString();
  });

  // Char counter
  const scenarioInput = el.querySelector('#scenario-input');
  const charCountEl   = el.querySelector('#char-count');
  function updateCharCount() {
    const n = scenarioInput.value.length;
    charCountEl.textContent = n > 0 ? `${n} chars` : '';
  }
  scenarioInput.addEventListener('input', updateCharCount);
  updateCharCount();

  // Scenario cards
  el.querySelectorAll('.input-screen__scenario-card').forEach(card => {
    card.addEventListener('click', () => {
      scenarioInput.value = card.dataset.scenario;
      updateCharCount();
    });
  });

  // Primary action — hand the scenario + tunables to the Plan screen.
  el.querySelector('#btn-generate-plan').addEventListener('click', () => {
    const scenario = scenarioInput.value.trim();
    if (!scenario) return;
    const agentCount = parseInt(el.querySelector('#slider-agents').value, 10) || 200;
    const maxRounds  = parseInt(el.querySelector('#slider-rounds').value, 10) || 10;
    onSubmit(scenario, { agentCount, maxRounds });
  });

  return el;
}
