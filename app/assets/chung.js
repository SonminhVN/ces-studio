// Phần chạy trong khung web, chung cho giao diện điện thoại (phone.js) và máy tính (desk.js).
"use strict";
let tell = () => {};                     // gửi tin cho Rust; mod.rs của mỗi giao diện gắn vào lúc mở
const $ = s => document.querySelector(s);
const wait = ms => new Promise(r => setTimeout(r, ms));

// ------------------------------------------------------------ phóng to một ảnh trong khung .zoom
const MOST = 16;
const zoom = { el: null, s: 1, x: 0, y: 0 };
function place(el, s, x, y, soft) {
  const w = el.clientWidth, h = el.clientHeight;
  s = Math.min(MOST, Math.max(1, s));
  x = Math.min(0, Math.max(w - w * s, x)); y = Math.min(0, Math.max(h - h * s, y));
  Object.assign(zoom, { el, s, x, y });
  el.style.transition = soft ? "transform .2s" : "";
  el.style.transform = s === 1 ? "" : `translate(${x}px,${y}px) scale(${s})`;
  document.body.classList.toggle("zoomed", s > 1);
  if (typeof cesNav === "function") cesNav();
  if (s > 1.4 && el.dataset.id) tell({ t: "zoom", n: +el.dataset.id });
  if (s > 1.05 && el.dataset.out) tell({ t: "out" });          // tab Export: cần đúng file thật
}
function unzoom() { if (zoom.el) place(zoom.el, 1, 0, 0); }
// chỗ (x, y) của màn hình ứng với điểm nào của khung ảnh khi chưa phóng
const spot = (el, x, y) => { const b = el.getBoundingClientRect(), on = zoom.el === el; return [x - b.left + (on ? zoom.x : 0), y - b.top + (on ? zoom.y : 0)]; };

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
  window.cesScope?.(new Uint8Array(b, 8), w, h);
}

