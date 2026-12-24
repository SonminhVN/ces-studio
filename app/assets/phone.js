// Phần phải chạy ngay trong khung web để theo kịp ngón tay: thanh kéo, lướt ảnh, chụm phóng to, giữ để xem gốc, gửi ảnh vào app.
"use strict";
let tell = () => {};                     // gửi tin cho Rust; phone/mod.rs gắn vào lúc mở
let answered = null;                     // Rust trả lời xong phần vừa gửi
const $ = s => document.querySelector(s);
const wait = ms => new Promise(r => setTimeout(r, ms));

// ------------------------------------------------------------ chọn ảnh từ máy
const ANDROID = /Android/.test(navigator.userAgent), RAWS = ".dng,.arw,.cr2,.cr3,.nef,.raf,.orf,.rw2,.pef,.srw";
const PART = 1 << 20;                    // gửi mỗi lần 1 MB, không phần nào phải giữ cả file

const base64 = blob => new Promise((ok, no) => {
  const r = new FileReader();
  r.onload = () => ok(r.result.slice(r.result.indexOf(",") + 1));
  r.onerror = () => no(r.error);
  r.readAsDataURL(blob);
});
const ask = m => new Promise(r => { answered = r; tell(m); });

async function send(files) {
  if (!files.length) return;
  tell({ t: "come", n: files.length });
  for (const f of files) {
    try {
      if (!await ask({ t: "file", name: f.name || "anh.jpg", n: f.size })) continue;
      for (let at = 0; at < f.size; at += PART) if (!await ask({ t: "part", data: await base64(f.slice(at, at + PART)) })) break;
      await ask({ t: "end" });
    } catch (e) { console.warn("không đọc được", f.name, e); await ask({ t: "end" }); }
  }
  tell({ t: "sent" });
}

function choose() {
  const i = document.createElement("input");
  i.type = "file"; i.multiple = true;
  i.accept = ANDROID ? "image/*" : "image/jpeg,image/png," + RAWS;   // iPhone: ghi rõ JPG để máy tự đổi HEIC sang JPG
  i.style.display = "none";
  i.onchange = () => { send([...i.files]); i.remove(); };
  document.body.append(i);
  i.click();
}
document.addEventListener("click", e => { if (e.target.closest?.("[data-choose]")) choose(); });

// ------------------------------------------------------------ thanh kéo: kéo tương đối, lướt dọc thì vẫn cuộn
let dial = null, lastTap = 0, lastDial = null;
const show = (d, v) => d.el.style.setProperty("--p", (v - d.min) / (d.max - d.min));
document.addEventListener("pointerdown", e => {
  const el = e.target.closest?.(".dial");
  if (!el) return;
  const i = el.querySelector("input"), now = performance.now();
  if (el === lastDial && now - lastTap < 320) { i.value = 0; i.dispatchEvent(new Event("change", { bubbles: true })); lastDial = null; return; }
  lastTap = now; lastDial = el;
  dial = { el, i, id: e.pointerId, x: e.clientX, y: e.clientY, v: +i.value, min: +i.min, max: +i.max, step: +i.step, w: el.querySelector(".track").clientWidth, on: false, next: 0 };
});
document.addEventListener("pointermove", e => {
  const d = dial;
  if (!d || e.pointerId !== d.id) return;
  const dx = e.clientX - d.x;
  if (!d.on) {
    if (Math.abs(dx) < 5) return;
    d.on = true; d.x = e.clientX; lastDial = null;
    d.el.classList.add("held");
    try { d.el.setPointerCapture(d.id); } catch {}
    return;
  }
  let v = d.v + dx / d.w * (d.max - d.min);
  if (d.min < 0 && Math.abs(v) < (d.max - d.min) * .012) v = 0;      // hơi dính ở số 0
  v = Math.min(d.max, Math.max(d.min, Math.round(v / d.step) * d.step));
  show(d, v);
  d.to = v;
  if (!d.next) d.next = requestAnimationFrame(() => { d.next = 0; if (+d.i.value !== d.to) { d.i.value = d.to; d.i.dispatchEvent(new Event("input", { bubbles: true })); } });
});
const drop = e => {
  const d = dial;
  if (!d || e.pointerId !== d.id) return;
  dial = null;
  if (!d.on) return;
  cancelAnimationFrame(d.next);
  d.el.classList.remove("held");
  if (d.to !== undefined) d.i.value = d.to;
  d.i.dispatchEvent(new Event("change", { bubbles: true }));
};
document.addEventListener("pointerup", drop);
document.addEventListener("pointercancel", drop);

// ------------------------------------------------------------ lướt ngang giữa các ảnh
let reelTimer = 0, reelQuiet = 0;
function cesReel(i, smooth) {
  const r = $("#reel");
  if (!r) return;
  const x = i * r.clientWidth;
  if (Math.abs(r.scrollLeft - x) < 2) return;
  reelQuiet = performance.now() + (smooth ? 500 : 120);
  r.scrollTo({ left: x, behavior: smooth ? "smooth" : "instant" });
}
document.addEventListener("scroll", e => {
  if (e.target.id !== "reel") return;
  clearTimeout(reelTimer);
  reelTimer = setTimeout(() => { if (performance.now() > reelQuiet) tell({ t: "slide", n: Math.round(e.target.scrollLeft / e.target.clientWidth) }); }, 70);
}, true);
addEventListener("resize", () => { const r = $("#reel"); if (r) { reelQuiet = performance.now() + 200; r.scrollLeft = +r.dataset.at * r.clientWidth; } });

// ------------------------------------------------------------ chụm phóng to, kéo khi đang phóng, chạm hai lần, giữ để xem ảnh gốc
const zoom = { el: null, s: 1, x: 0, y: 0 };
function place(el, s, x, y, soft) {
  const w = el.clientWidth, h = el.clientHeight;
  s = Math.min(8, Math.max(1, s));
  x = Math.min(0, Math.max(w - w * s, x)); y = Math.min(0, Math.max(h - h * s, y));
  Object.assign(zoom, { el, s, x, y });
  el.style.transition = soft ? "transform .2s" : "";
  el.style.transform = s === 1 ? "" : `translate(${x}px,${y}px) scale(${s})`;
  document.body.classList.toggle("zoomed", s > 1);
  if (s > 1.4 && el.dataset.id) tell({ t: "zoom", n: +el.dataset.id });
}
function unzoom() { if (zoom.el) place(zoom.el, 1, 0, 0); }
const spot = (el, x, y) => { const b = el.parentElement.getBoundingClientRect(); return [x - b.left, y - b.top]; };
let grip = null, holdTimer = 0, holding = false, tap = null;
const letGo = () => { clearTimeout(holdTimer); if (holding) { holding = false; tell({ t: "before", n: 0 }); } };
document.addEventListener("touchstart", e => {
  const el = e.target.closest?.(".zoom");
  if (!el) return;
  if (zoom.el !== el) { unzoom(); Object.assign(zoom, { el, s: 1, x: 0, y: 0 }); }
  const [a, b] = e.touches;
  if (b) {
    letGo(); tap = null;
    const [x, y] = spot(el, (a.clientX + b.clientX) / 2, (a.clientY + b.clientY) / 2);
    grip = { two: true, d: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY), px: (x - zoom.x) / zoom.s, py: (y - zoom.y) / zoom.s, s: zoom.s };
    e.preventDefault();
  } else {
    grip = { two: false, x: a.clientX - zoom.x, y: a.clientY - zoom.y, sx: a.clientX, sy: a.clientY };
    if (el.dataset.hold) holdTimer = setTimeout(() => { holding = true; tell({ t: "before", n: 1 }); }, 260);
  }
}, { passive: false });
document.addEventListener("touchmove", e => {
  if (!grip || !zoom.el) return;
  const [a, b] = e.touches;
  if (grip.two && b) {
    const [x, y] = spot(zoom.el, (a.clientX + b.clientX) / 2, (a.clientY + b.clientY) / 2), s = Math.min(8, Math.max(1, grip.s * Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY) / grip.d));
    place(zoom.el, s, x - grip.px * s, y - grip.py * s);
    e.preventDefault();
  } else if (!grip.two) {
    if (Math.hypot(a.clientX - grip.sx, a.clientY - grip.sy) > 8) { if (!holding) clearTimeout(holdTimer); grip.moved = true; }
    if (zoom.s > 1 && !holding) { place(zoom.el, zoom.s, a.clientX - grip.x, a.clientY - grip.y); e.preventDefault(); }
  }
}, { passive: false });
document.addEventListener("touchend", e => {
  if (!grip) return;
  const g = grip, held = holding;
  letGo();
  if (e.touches.length) { grip = null; return; }
  grip = null;
  if (zoom.s < 1.06) unzoom();
  if (g.two || g.moved || held) return;
  const now = performance.now(), el = zoom.el;
  if (tap && now - tap.t < 300 && Math.hypot(g.sx - tap.x, g.sy - tap.y) < 40) { tap = null; doubled(el, g.sx, g.sy); } else tap = { t: now, x: g.sx, y: g.sy };
});
document.addEventListener("touchcancel", () => { letGo(); grip = null; });
function doubled(el, cx, cy) {
  if (zoom.el === el && zoom.s > 1) return place(el, 1, 0, 0, true);
  const [x, y] = spot(el, cx, cy);
  place(el, 2.6, x - x * 2.6, y - y * 2.6, true);
}
document.addEventListener("dblclick", e => { const el = e.target.closest?.(".zoom"); if (el && !("ontouchstart" in window)) doubled(el, e.clientX, e.clientY); });

// ------------------------------------------------------------ giữ một ảnh trên lưới để chọn nhiều: thành sự kiện contextmenu mà Rust nghe
let press = null;
document.addEventListener("contextmenu", e => { if (e.isTrusted) { e.preventDefault(); e.stopPropagation(); } }, true);
document.addEventListener("pointerdown", e => {
  const el = e.target.closest?.(".cell");
  if (!el) return;
  press = { x: e.clientX, y: e.clientY, t: setTimeout(() => { press = null; navigator.vibrate?.(12); eatClick = performance.now() + 700; el.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true })); }, 380) };
});
let eatClick = 0;
const lift = () => { if (press) clearTimeout(press.t); press = null; };
document.addEventListener("pointermove", e => { if (press && Math.hypot(e.clientX - press.x, e.clientY - press.y) > 8) lift(); });
document.addEventListener("pointerup", lift);
document.addEventListener("pointercancel", lift);
document.addEventListener("click", e => { if (performance.now() < eatClick && e.target.closest?.(".cell")) { eatClick = 0; e.stopPropagation(); e.preventDefault(); } }, true);

// ------------------------------------------------------------ vẽ khung hình Rust vừa dựng
let painted = 0;
async function cesPaint(n) {
  let c = $("#stage");
  for (let i = 0; !c && i < 20; i++) { await wait(16); c = $("#stage"); }
  if (!c || n < painted) return;
  const b = await (await fetch("/ces/s/" + n)).arrayBuffer(), [w, h] = new Uint32Array(b, 0, 2);
  if (n < painted || b.byteLength !== 8 + w * h * 4) return;
  painted = n;
  if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
  c.getContext("2d").putImageData(new ImageData(new Uint8ClampedArray(b, 8), w, h), 0, 0);
  c.dataset.n = n;
}

// ------------------------------------------------------------ nút lùi của Android: mỗi lớp màn hình là một bước trong lịch sử
let depth = 0, skip = 0;
function cesDepth(d) {
  while (depth < d) { history.pushState({}, ""); depth++; }
  if (depth > d) { skip++; history.go(d - depth); depth = d; }
}
addEventListener("popstate", () => { if (skip) { skip--; return; } if (depth > 0) { depth--; tell({ t: "back" }); } });
