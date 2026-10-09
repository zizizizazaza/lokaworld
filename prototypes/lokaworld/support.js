// Minimal stand-in for the design-canvas runtime that LokaWorld's .dc.html
// prototypes were authored against. It supports exactly what those pages use:
//   <x-dc>        template root; <helmet> children are hoisted into <head>
//   {{a.b}}       path lookups in text and attributes ({{ false }} etc. are literals)
//   <sc-for list="{{xs}}" as="x">  /  <sc-if value="{{cond}}">
//   on<Event> / on<Event>Capture (text-input onChange fires per keystroke, React-style)
//   data-dc-external on an element: its children are owned by outside code
//   <dc-table>, <dc-tr>, ...: table tags renamed at conversion time, rendered as real ones
//   window.dcApp + a 'dc:render' event after every render, for add-on scripts
//   class Component extends DCLogic { state, setState, renderVals(), componentDidMount() }
// DOM is patched in place, keyed by template position + loop index, so CSS
// animations and input focus survive the periodic setState ticks.

const LITERALS = { true: true, false: false, null: null, undefined: undefined };

function lookup(expr, scope) {
  const e = expr.trim();
  if (e in LITERALS) return LITERALS[e];
  if (/^-?\d+(\.\d+)?$/.test(e)) return Number(e);
  if (/^(['"]).*\1$/.test(e)) return e.slice(1, -1);
  let cur = scope;
  for (const part of e.split('.')) {
    if (cur == null) return undefined;
    cur = cur[part];
  }
  return cur;
}

const WHOLE = /^\{\{([^}]*)\}\}$/;
const ANY = /\{\{([^}]*)\}\}/g;

function evalAttr(raw, scope) {
  const m = raw.match(WHOLE);
  if (m) return lookup(m[1], scope);
  return raw.replace(ANY, (_, e) => { const v = lookup(e, scope); return v == null ? '' : String(v); });
}

const truthy = (v) => !!v && v !== 'false';

// --- template compile: DOM nodes -> tiny IR ---------------------------------
const DC_TABLE_TAGS = new Set(['table', 'caption', 'colgroup', 'col', 'thead', 'tbody', 'tfoot', 'tr', 'th', 'td'].map((t) => 'dc-' + t));
let uid = 0;
function compile(node) {
  if (node.nodeType === 3) return { t: 'text', id: uid++, raw: node.data, dyn: node.data.includes('{{') };
  if (node.nodeType !== 1) return null;
  // Table markup arrives as <dc-table>/<dc-tr>/...: a real <table> would make the
  // HTML parser hoist <sc-for> out of <tbody> and leave its rows behind empty.
  const tag = DC_TABLE_TAGS.has(node.localName) ? node.localName.slice(3) : node.localName;
  const kids = () => Array.from(node.childNodes).map(compile).filter(Boolean);
  if (tag === 'sc-for') return { t: 'for', id: uid++, list: node.getAttribute('list'), as: node.getAttribute('as'), kids: kids() };
  if (tag === 'sc-if') return { t: 'if', id: uid++, value: node.getAttribute('value'), kids: kids() };
  const attrs = [];
  for (const a of Array.from(node.attributes)) {
    if (a.name.startsWith('hint-')) continue;
    // dc-attr-* is how the page parks bound SVG geometry (d, points, ...) so
    // the browser doesn't reject "{{...}}" before we render it.
    let name = a.name.startsWith('dc-attr-') ? a.name.slice(8) : a.name;
    if (name === 'viewbox') name = 'viewBox';
    attrs.push({ name, raw: a.value, dyn: a.value.includes('{{') });
  }
  return { t: 'el', id: uid++, tag, ns: node.namespaceURI, attrs, kids: kids() };
}

// --- render: IR + scope -> vnodes ---------------------------------------------
function render(irs, scope, keyBase, out) {
  for (const ir of irs) {
    if (ir.t === 'text') {
      out.push({ text: ir.dyn ? ir.raw.replace(ANY, (_, e) => { const v = lookup(e, scope); return v == null ? '' : String(v); }) : ir.raw, key: keyBase + 't' + ir.id });
    } else if (ir.t === 'if') {
      if (truthy(evalAttr(ir.value, scope))) render(ir.kids, scope, keyBase + 'i' + ir.id + '/', out);
    } else if (ir.t === 'for') {
      const list = evalAttr(ir.list, scope) || [];
      list.forEach((item, i) => {
        render(ir.kids, Object.assign(Object.create(scope), { [ir.as]: item }), keyBase + 'f' + ir.id + '.' + i + '/', out);
      });
    } else {
      const attrs = {}, events = {};
      for (const a of ir.attrs) {
        const v = a.dyn ? evalAttr(a.raw, scope) : a.raw;
        if (/^on[a-z]+$/.test(a.name)) { if (typeof v === 'function') events[a.name.slice(2)] = v; } else attrs[a.name] = v;
      }
      const kids = [];
      render(ir.kids, scope, keyBase + 'e' + ir.id + '/', kids);
      out.push({ tag: ir.tag, ns: ir.ns, attrs, events, kids, key: keyBase + 'e' + ir.id });
    }
  }
  return out;
}

// --- patch: vnodes -> live DOM -------------------------------------------------
function create(v) {
  if ('text' in v) { const n = document.createTextNode(v.text); n.__k = v.key; return n; }
  const el = document.createElementNS(v.ns, v.tag);
  el.__k = v.key; el.__a = {}; el.__e = {};
  update(el, v, true);
  return el;
}

function setAttr(el, name, val, first) {
  if (name === 'value' && 'value' in el && el.localName !== 'option' && el.localName !== 'li') {
    const s = val == null ? '' : String(val);
    if (first) el.setAttribute('value', s);
    if (el.value !== s) el.value = s;
    return;
  }
  if (name === 'disabled' || name === 'checked' || name === 'selected') {
    const on = truthy(val);
    el[name] = on;
    on ? el.setAttribute(name, '') : el.removeAttribute(name);
    return;
  }
  if (val === false || val == null) el.removeAttribute(name);
  else el.setAttribute(name, val === true ? '' : String(val));
}

function update(el, v, first) {
  const prev = el.__a;
  for (const k in prev) if (!(k in v.attrs)) el.removeAttribute(k);
  for (const k in v.attrs) if (first || prev[k] !== v.attrs[k]) setAttr(el, k, v.attrs[k], first);
  el.__a = v.attrs;

  for (const type in v.events) {
    if (!el.__e[type]) {
      // onClickCapture etc. -> capture-phase listener, as in React
      const capture = type.length > 7 && type.endsWith('capture');
      const base = capture ? type.slice(0, -7) : type;
      const domType = base === 'change' && (el.localName === 'input' || el.localName === 'textarea') ? 'input' : base;
      el.addEventListener(domType, (ev) => { const h = el.__e[type]; if (h) h(ev); }, { capture });
    }
  }
  const handlers = {};
  for (const type in el.__e) handlers[type] = null;
  el.__e = Object.assign(handlers, v.events);

  // data-dc-external: an empty slot whose children belong to an add-on script
  // (e.g. the lite pages' invite list); the runtime leaves them alone.
  if (!('data-dc-external' in v.attrs)) patchChildren(el, v.kids);
}

// Never move a node that stays: re-inserting an element restarts its CSS
// animations (the page's intro wipe/slide-ins would replay on every toggle).
// So drop departing nodes first, then walk in order and only insert new ones.
function patchChildren(parent, vkids) {
  const wanted = new Set(vkids.map((v) => v.key));
  const existing = new Map();
  for (const n of Array.from(parent.childNodes)) {
    if (n.__k !== undefined && wanted.has(n.__k) && !existing.has(n.__k)) existing.set(n.__k, n);
    else parent.removeChild(n);
  }
  let cursor = parent.firstChild;
  for (const v of vkids) {
    let n = existing.get(v.key);
    const reusable = n && ('text' in v ? n.nodeType === 3 : n.nodeType === 1 && n.localName === v.tag);
    if (reusable) {
      if ('text' in v) { if (n.data !== v.text) n.data = v.text; } else update(n, v, false);
    } else {
      if (n) { if (n === cursor) cursor = cursor.nextSibling; n.remove(); }
      n = create(v);
    }
    if (n === cursor) cursor = cursor.nextSibling;
    else parent.insertBefore(n, cursor);
  }
}

// --- component base -------------------------------------------------------------
class DCLogic {
  constructor(props) { this.props = props || {}; this.state = {}; this.__queued = false; }
  setState(patch) {
    const next = typeof patch === 'function' ? patch(this.state, this.props) : patch;
    this.state = Object.assign({}, this.state, next);
    if (!this.__queued && this.__flush) {
      this.__queued = true;
      queueMicrotask(() => { this.__queued = false; this.__flush(); });
    }
  }
  renderVals() { return {}; }
}
window.DCLogic = DCLogic;

function boot() {
  const root = document.querySelector('x-dc');
  if (!root) return;
  const helmet = root.querySelector(':scope > helmet');
  if (helmet) { for (const n of Array.from(helmet.childNodes)) document.head.appendChild(n); helmet.remove(); }

  const ir = Array.from(root.childNodes).map(compile).filter(Boolean);
  const host = document.createElement('div');
  host.className = 'dc-root';
  root.replaceWith(host);

  const script = document.querySelector('script[type="text/x-dc"]');
  let props = {};
  try {
    const spec = JSON.parse(script.getAttribute('data-props') || '{}');
    for (const k in spec) if (!k.startsWith('$') && spec[k] && 'default' in spec[k]) props[k] = spec[k].default;
  } catch (e) { /* no props */ }
  const params = new URLSearchParams(location.search);
  for (const k in props) if (params.has(k)) props[k] = params.get(k);

  const Component = new Function('DCLogic', script.textContent + '\n;return Component;')(DCLogic);
  const comp = new Component(props);
  comp.__flush = () => {
    patchChildren(host, render(ir, comp.renderVals(), '', []));
    document.dispatchEvent(new CustomEvent('dc:render', { detail: comp }));
  };
  // Add-on scripts (the lite pages' cross-page sync) read and patch the page
  // component through this handle and listen for 'dc:render'.
  window.dcApp = comp;
  comp.__flush();
  if (comp.componentDidMount) comp.componentDidMount();
  window.addEventListener('pagehide', () => comp.componentWillUnmount && comp.componentWillUnmount());
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
else boot();
