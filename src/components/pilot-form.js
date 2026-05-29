// Shared "Request a pilot" modal — opened from the homepage hero CTA and the
// in-demo CTA. Single instance enforced; closes on backdrop, X, or Escape.
//
// Submissions go to Web3Forms (https://web3forms.com) — a free contact-form
// relay that emails the submission to whoever owns the access key. No
// backend changes needed; the key is a public client identifier (their
// model is "spam-protected by hCaptcha + rate limits" rather than secret).

const WEB3FORMS_ACCESS_KEY = '3181ff54-df0a-4280-9f85-33c11d4b064e';
const WEB3FORMS_ENDPOINT   = 'https://api.web3forms.com/submit';

export function openPilotForm() {
  if (document.querySelector('.pilot-modal')) return;
  const overlay = document.createElement('div');
  overlay.className = 'pilot-modal';
  overlay.innerHTML = `
    <div class="pilot-modal__backdrop"></div>
    <div class="pilot-modal__card" role="dialog" aria-modal="true" aria-label="Request a pilot">
      <button class="pilot-modal__close" aria-label="Close">×</button>
      <div class="pilot-modal__head">
        <div class="pilot-modal__eyebrow">Get in touch</div>
        <h3 class="pilot-modal__title">Request a pilot.</h3>
        <p class="pilot-modal__sub">Tell us about the scenario you'd like to simulate and we'll be in touch within two business days. Or email <a href="mailto:hello@loka.inc">hello@loka.inc</a>.</p>
      </div>
      <form class="pilot-form" novalidate>
        <label class="pilot-field">
          <span class="pilot-field__label">I'm reaching out about <i>*</i></span>
          <select name="reason" required>
            <option value="">Select one…</option>
            <option>Simulation pilot</option>
            <option>Strategic partnership</option>
            <option>Research collaboration</option>
            <option>Investor inquiry</option>
            <option>Other</option>
          </select>
        </label>
        <div class="pilot-row">
          <label class="pilot-field">
            <span class="pilot-field__label">Name</span>
            <input name="name" type="text" autocomplete="name"/>
          </label>
          <label class="pilot-field">
            <span class="pilot-field__label">Email <i>*</i></span>
            <input name="email" type="email" required autocomplete="email"/>
          </label>
        </div>
        <label class="pilot-field">
          <span class="pilot-field__label">Organization</span>
          <input name="org" type="text" autocomplete="organization"/>
        </label>
        <label class="pilot-field">
          <span class="pilot-field__label">Message <i>*</i></span>
          <textarea name="message" rows="4" required placeholder="Briefly describe the scenario, decision, or research question you'd like to explore."></textarea>
        </label>
        <div class="pilot-form__actions">
          <button type="submit" class="pilot-form__submit">Submit inquiry →</button>
        </div>
        <div class="pilot-form__error" hidden></div>
        <div class="pilot-form__success" hidden>Thanks — we'll be in touch shortly.</div>
      </form>
    </div>
  `;
  document.body.appendChild(overlay);
  document.body.style.overflow = 'hidden';

  const close = () => {
    overlay.classList.add('is-leaving');
    setTimeout(() => {
      overlay.remove();
      document.body.style.overflow = '';
      document.removeEventListener('keydown', onKey);
    }, 180);
  };
  const onKey = (e) => { if (e.key === 'Escape') close(); };
  document.addEventListener('keydown', onKey);
  overlay.querySelector('.pilot-modal__backdrop').addEventListener('click', close);
  overlay.querySelector('.pilot-modal__close').addEventListener('click', close);

  const form    = overlay.querySelector('.pilot-form');
  const success = overlay.querySelector('.pilot-form__success');
  const errorEl = overlay.querySelector('.pilot-form__error');
  const submit  = overlay.querySelector('.pilot-form__submit');

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!form.checkValidity()) { form.reportValidity(); return; }

    // Disable everything during the in-flight POST so the user can't
    // double-submit or edit mid-flight. Re-enabled in the error path.
    const inputs = form.querySelectorAll('input, select, textarea, button');
    inputs.forEach(el => el.disabled = true);
    submit.textContent = 'Sending…';
    errorEl.hidden = true;
    errorEl.textContent = '';

    try {
      // Web3Forms expects multipart/form-data with an `access_key` field
      // alongside the normal form inputs. We also pass a subject + a
      // 'from_name' so the email landing in the team's inbox is
      // searchable instead of just titled "New Submission".
      const fd = new FormData(form);
      fd.append('access_key', WEB3FORMS_ACCESS_KEY);
      const submittedName = (fd.get('name') || '').toString().trim();
      const submittedEmail = (fd.get('email') || '').toString().trim();
      fd.append('subject',
        `Loka pilot request${submittedName ? ' — ' + submittedName : ''}`);
      fd.append('from_name', submittedName || submittedEmail || 'Loka site');

      const res = await fetch(WEB3FORMS_ENDPOINT, {
        method: 'POST',
        body: fd,
      });
      let body = null;
      try { body = await res.json(); } catch {}
      // Web3Forms returns { success: true, message: "..." } on accept;
      // anything else is a real failure we need to surface.
      if (!res.ok || !body || body.success !== true) {
        const msg = (body && body.message) || `HTTP ${res.status}`;
        throw new Error(msg);
      }

      success.hidden = false;
      submit.textContent = 'Sent ✓';
      setTimeout(close, 1600);
    } catch (err) {
      console.warn('pilot form submission failed:', err);
      // Re-enable inputs so the user can edit + retry. Don't auto-close
      // on error — give them a clear path to fix or reach out by email.
      inputs.forEach(el => el.disabled = false);
      submit.textContent = 'Submit inquiry →';
      errorEl.textContent =
        'Submission failed. Please try again, or email us directly at ' +
        'hello@loka.inc — we\'ll get back to you.';
      errorEl.hidden = false;
    }
  });

  requestAnimationFrame(() => overlay.classList.add('is-open'));
}
