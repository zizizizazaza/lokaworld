// event_pacer.js — drip-feeds backend timeline events to the UI.
//
// Why: the backend buffers events; the frontend polls every ~1.5s and
// receives them in batches. If we re-dispatch each batch immediately,
// 12 stakeholders would all pop into the panel at once — no sense of
// 'live generation'. The pacer queues incoming events and emits them
// one-by-one at ~100ms (adaptive: faster if queue is backing up so
// we don't fall behind the simulation, slower for normal flow).
//
// Public API:
//   paceEvent(event)   — add an event to the queue
//   flushEvents()      — drain the queue immediately (call on run-completed)
//   pacerSetEnabled(b) — for tests / opt-out (default true)
//
// Output: dispatches `loka:run-event` window events one at a time.
// All consumers (agents.js render layers, director-panel.js,
// agents.js prog-node sink) subscribe to that single channel.

const queue = [];
let timer = null;
let enabled = true;

// Adaptive cadence: speed up if events back up so we don't fall behind
// long-running simulations that emit thousands of round_action events.
function nextDelay() {
  const n = queue.length;
  if (n > 60)  return 25;   // catch-up mode
  if (n > 20)  return 60;
  if (n > 6)   return 110;
  return 150;                // savor each event
}

function tick() {
  if (queue.length === 0) {
    timer = null;
    return;
  }
  const evt = queue.shift();
  try {
    window.dispatchEvent(new CustomEvent('loka:run-event', {
      detail: { event: evt },
    }));
  } catch (e) {
    // Don't let a bad listener freeze the queue
    console.warn('event pacer dispatch failed:', e);
  }
  timer = setTimeout(tick, nextDelay());
}

export function paceEvent(event) {
  if (!event) return;
  if (!enabled) {
    window.dispatchEvent(new CustomEvent('loka:run-event', {
      detail: { event },
    }));
    return;
  }
  queue.push(event);
  if (!timer) timer = setTimeout(tick, 0);
}

export function flushEvents() {
  // Used on run-completed/failed so the final 'node_completed' /
  // 'round_action' events aren't left dangling in the queue.
  while (queue.length > 0) {
    const evt = queue.shift();
    try {
      window.dispatchEvent(new CustomEvent('loka:run-event', {
        detail: { event: evt },
      }));
    } catch (e) {
      console.warn('event pacer flush failed:', e);
    }
  }
  if (timer) {
    clearTimeout(timer);
    timer = null;
  }
}

export function pacerSetEnabled(b) {
  enabled = !!b;
}

export function pacerQueueSize() {
  return queue.length;
}
