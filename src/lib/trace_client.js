// Live trace client — tails a run's observability log while it happens.
//
// WHY POLLING
// -----------
// The backend runs gunicorn with `--workers 1 --threads 8` (backend/Dockerfile).
// An SSE stream holds a thread for as long as somebody is watching, so three
// open observatories would take three of the eight threads the whole app has.
// Events in the simulation stage land every 2-9 seconds, so a one-second tail
// poll is indistinguishable from a push and costs nothing while nobody looks.
//
// The offset is a BYTE offset into the trace file, so a poll is a seek rather
// than a re-read: the cost stays flat while the file grows for half an hour.

import { authFetchJson } from './api.js';

const LIVE_MS = 1000;      // while the run is still writing
const IDLE_MS = 4000;      // after a stall — see the backoff note below

/**
 * Follow a run's trace until it finishes.
 *
 * Keyed on runId when there is one, and NOT on projectId — the project id is
 * minted part-way through the run by world_building, so for the first two
 * stages of every run there is no project to ask about. Asking by project id
 * during that window is what made a live run report "no recorded trace": the
 * executor writes into uploads/projects/_run_<runId>/ and only renames that
 * onto the project dir when the last node closes.
 *
 * @param {{runId?: string, projectId?: string}} target
 * @param {(events:object[], info:{done:boolean, instrumented:boolean}) => void} onEvents
 *        Called with each new batch, in order. Never called with an empty batch
 *        unless the run has just finished, so a caller can repaint on any call.
 * @param {{signal?: AbortSignal, intervalMs?: number}} [opts]
 * @returns {Promise<{done:boolean, instrumented:boolean, total:number}>}
 */
export async function followTrace(target, onEvents, opts = {}) {
  const { signal } = opts;
  const t = typeof target === 'string' ? { projectId: target } : (target || {});
  const base = t.runId
    ? `/api/workflow/run/${encodeURIComponent(t.runId)}/trace`
    : `/api/project/${encodeURIComponent(t.projectId)}/trace`;
  let after = 0;
  let total = 0;
  let quiet = 0;
  let instrumented = true;

  for (;;) {
    if (signal && signal.aborted) return { done: false, instrumented, total };

    let res;
    try {
      res = await authFetchJson(`${base}?after=${after}`);
    } catch (e) {
      // Auth rejections (401/403 — e.g. anonymous viewer opening a shared
      // link, since /trace is owner/login-only) and 404 will never succeed on
      // retry. Stop immediately instead of hammering the backend every 4s.
      const st = e && e.status;
      if (st === 401 || st === 403 || st === 404) {
        const unauthorized = st === 401 || st === 403;
        onEvents([], { done: true, instrumented: false, unauthorized });
        return { done: true, instrumented: false, unauthorized, total };
      }
      // A transient hiccup mid-run must not end the follow: the run is still
      // going and the offset is still valid, so the next tick simply asks again.
      res = null;
    }

    if (res && res.success) {
      instrumented = res.instrumented !== false;
      if (!instrumented) {
        // Two very different things arrive here. A FINISHED run with no trace
        // predates the instrumentation and will never grow one, so stop. A run
        // still going has simply not written its first event yet — stopping
        // there is what made the observatory declare "no recorded trace" over
        // a run that was mid-flight, so keep polling instead.
        if (res.done) {
          onEvents([], { done: true, instrumented: false });
          return { done: true, instrumented: false, total: 0 };
        }
        quiet += 1;
        await new Promise((r) => setTimeout(r, opts.intervalMs || LIVE_MS));
        continue;
      }
      const batch = res.events || [];
      if (batch.length) {
        after = res.next;
        total += batch.length;
        quiet = 0;
        onEvents(batch, { done: !!res.done, instrumented: true });
      } else {
        quiet += 1;
      }
      if (res.done && !batch.length) {
        // Finished AND drained. Emitting one last empty batch lets the caller
        // flip the UI out of its live state in the same code path it uses for
        // every other update.
        onEvents([], { done: true, instrumented: true });
        return { done: true, instrumented: true, total };
      }
    } else {
      quiet += 1;
    }

    // Back off when nothing is arriving. A run spends minutes inside a single
    // node, and hammering once a second through that buys nothing.
    const wait = quiet > 5 ? IDLE_MS : (opts.intervalMs || LIVE_MS);
    await new Promise((r) => setTimeout(r, wait));
  }
}

/** Fetch one prompt/response that was too long to inline in its event. */
export async function fetchTraceBlob(target, ref) {
  if (!ref || ref.off == null) return '';
  const t = typeof target === 'string' ? { projectId: target } : (target || {});
  const base = t.runId
    ? `/api/workflow/run/${encodeURIComponent(t.runId)}/trace/blob`
    : `/api/project/${encodeURIComponent(t.projectId)}/trace/blob`;
  try {
    const r = await authFetchJson(`${base}?off=${ref.off}&len=${ref.len}`);
    return (r && r.text) || '';
  } catch (e) {
    return '';
  }
}
