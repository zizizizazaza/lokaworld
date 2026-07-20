// report_chat.js — shared "Ask the model" helper: stream a chat answer
// grounded in a finished report via POST /api/chat/stream (the backend's
// only true SSE endpoint; stateless, takes messages + context + system).
//
// Extracted from the #report page's side panel so the Studio session's
// composer can reuse the exact same mechanism. The caller owns the message
// history array and the system prompt (the two screens differ on language
// policy), this module owns payload shaping + SSE parsing.

import { authFetch } from './api.js';

export const MAX_HISTORY_TURNS = 16;
export const CONTEXT_CHAR_BUDGET = 12000;

/**
 * Shape the /api/chat/stream payload. Pushes the user turn into `history`
 * (caller keeps the array across turns) and trims to MAX_HISTORY_TURNS.
 *
 * @param {object} opts
 * @param {Array}  opts.history        [{role, content}] — mutated in place
 * @param {string} opts.userText
 * @param {string} opts.reportTitle
 * @param {string} opts.reportMarkdown plain-text/markdown report content
 * @param {string} opts.system         full system prompt (screen-specific)
 */
export function buildReportChatPayload({ history, userText, reportTitle, reportMarkdown, system }) {
  history.push({ role: 'user', content: userText });
  const payload = {
    messages: history.slice(-MAX_HISTORY_TURNS),
    system,
  };
  const md = (reportMarkdown || '').slice(0, CONTEXT_CHAR_BUDGET);
  if (md) {
    payload.context = `Report title: ${reportTitle || 'Loka Analysis'}\n\n`
      + `Report content (markdown, truncated):\n${md}`;
  }
  return payload;
}

/**
 * POST the payload to /api/chat/stream and surface deltas as they arrive.
 * `onText(accumulated)` fires per delta with the FULL text so far (simplest
 * for re-rendering a bubble). Resolves with the final text; rejects on
 * transport errors or an {error} event from the backend.
 */
export async function streamReportChat(payload, onText) {
  const res = await authFetch('/api/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`chat ${res.status}`);
  if (!res.body) throw new Error('chat: no response body to stream');

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let acc = '';
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() || '';   // keep the trailing partial line
    for (const line of lines) {
      const t = line.trim();
      if (!t.startsWith('data:')) continue;
      let ev;
      try { ev = JSON.parse(t.slice(5).trim()); } catch { continue; }
      if (ev.error) throw new Error(ev.error);
      if (ev.done) return acc;
      if (ev.delta) {
        acc += ev.delta;
        try { onText && onText(acc); } catch { /* rendering must not kill the stream */ }
      }
    }
  }
  return acc;
}
