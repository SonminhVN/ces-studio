// Phần chạy trong khung web, chung cho giao diện điện thoại (phone.js) và máy tính (desk.js).
"use strict";
let tell = () => {};                     // gửi tin cho Rust; mod.rs của mỗi giao diện gắn vào lúc mở
const $ = s => document.querySelector(s);
const wait = ms => new Promise(r => setTimeout(r, ms));

// ------------------------------------------------------------ phóng to một ảnh trong khung .zoom
// phóng nhiều nhất: 16 lần, hoặc 4 điểm màn hình cho một điểm ảnh khi ảnh lớn nằm trong khung nhỏ
const most = el => Math.max(16, 4 * (+el.dataset.w || 0) / el.clientWidth / devicePixelRatio);
const zoom = { el: null, s: 1, x: 0, y: 0 };
// so hai ảnh: hai khung cùng cỡ, phóng và dời như một. Khung cuối (ảnh sau) là khung chính, zoom.el luôn là khung chính
const both = el => [...el.closest(".panes")?.querySelectorAll(".zoom") ?? [el]], lead = el => both(el).at(-1);
function place(el, s, x, y, soft) {
  const w = el.clientWidth, h = el.clientHeight;
  s = Math.min(most(el), Math.max(1, s));
  x = Math.min(0, Math.max(w - w * s, x)); y = Math.min(0, Math.max(h - h * s, y));
  Object.assign(zoom, { el, s, x, y });
  for (const z of both(el)) {
    z.style.transition = soft ? "transform .2s" : "";
    z.style.transform = s === 1 ? "" : `translate(${x}px,${y}px) scale(${s})`;
  }
  document.body.classList.toggle("zoomed", s > 1);
  if (typeof cesNav === "function") cesNav();
  if (s > 1.4 && el.dataset.id) tell({ t: "zoom", n: +el.dataset.id });
  if (s > 1.05 && el.dataset.out) tell({ t: "out" });          // tab Export: cần đúng file thật
}
function unzoom() { if (zoom.el) place(zoom.el, 1, 0, 0); }
// chỗ (x, y) của màn hình ứng với điểm nào của khung ảnh khi chưa phóng
const spot = (el, x, y) => { const b = el.getBoundingClientRect(), on = zoom.el === lead(el); return [x - b.left + (on ? zoom.x : 0), y - b.top + (on ? zoom.y : 0)]; };

// ------------------------------------------------------------ vẽ khung hình Rust vừa dựng
let painted = 0;
async function cesPaint(n) {
  let c = $("#stage");
  for (let i = 0; !c && i < 20; i++) { await wait(16); c = $("#stage"); }
  if (!c || n < painted) return;
  const b = await (await fetch("/ces/s/" + n)).arrayBuffer(), [w, h] = new Uint32Array(b, 0, 2);
  const one = w * h * 4, at = b.byteLength - one;                // đang so hai ảnh thì có hai tấm: trước, rồi sau
  if (n < painted || at !== 8 && at !== 8 + one) return;
  painted = n;
  const put = (c, at) => {
    if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
    c.getContext("2d").putImageData(new ImageData(new Uint8ClampedArray(b, at, one), w, h), 0, 0);
  };
  if (at > 8 && $("#was")) put($("#was"), 8);
  put(c, at);
  c.dataset.n = n;
  window.cesScope?.(new Uint8Array(b, at, one), w, h);
}

