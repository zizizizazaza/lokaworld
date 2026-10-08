// Debounced hover for the bottom tray (.d-bottom) on the v4 world page.
//
// The prototype opened the tray with a pure CSS `.d-bottom:hover`. Opening
// slides the band up 150px and hides the handle (pointer-events:none), while
// the band itself is pointer-events:none — so a cursor resting in a gap between
// the tray's panels loses :hover, the tray drops back under the cursor, the
// handle re-triggers :hover, and the tray bounces open/closed in a loop.
//
// Here the CSS :hover is neutralised and replaced by a [data-hover] flag set
// with an enter delay and a leave grace period; while open, the whole band
// catches the pointer so gaps between panels still count as "inside".

const ENTER_DELAY = 120;
const LEAVE_DELAY = 300;

const style = document.createElement('style');
style.textContent = `
.d-bottom:hover{transform:translateY(100%)}
.d-bottom:hover .d-handle{opacity:1;pointer-events:auto}
.d-bottom[data-hover],.d-bottom:focus-within,.d-bottom.d-open{transform:translateY(0)}
.d-bottom[data-hover] .d-handle,.d-bottom:focus-within .d-handle,.d-bottom.d-open .d-handle{opacity:0;pointer-events:none}
.d-bottom[data-hover]{pointer-events:auto}
`;
document.head.appendChild(style);

let enterTimer = 0;
let leaveTimer = 0;
const trayOf = (node) => (node && node.closest ? node.closest('.d-bottom') : null);

document.addEventListener('pointerover', (e) => {
  const tray = trayOf(e.target);
  if (!tray) return;
  clearTimeout(leaveTimer);
  if (tray.hasAttribute('data-hover')) return;
  clearTimeout(enterTimer);
  enterTimer = setTimeout(() => tray.setAttribute('data-hover', ''), ENTER_DELAY);
});

document.addEventListener('pointerout', (e) => {
  const tray = trayOf(e.target);
  if (!tray || trayOf(e.relatedTarget) === tray) return;
  clearTimeout(enterTimer);
  clearTimeout(leaveTimer);
  leaveTimer = setTimeout(() => tray.removeAttribute('data-hover'), LEAVE_DELAY);
});
