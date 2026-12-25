// Giao diện máy tính: phím tắt, lưới, phóng to bằng chuột.
// ------------------------------------------------------------ phím tắt. Việc nằm ở desk/mod.rs, ở đây chỉ chọn phím nào app nhận
const KEYS = new Set("t x g d o 0 1 2 3 4 5 6 7 8 9 \\ Enter Escape Home End ArrowLeft ArrowRight ArrowUp ArrowDown".split(" ").concat(" "));
const CTRL_KEYS = new Set("a z y c v r u e o n i".split(" "));
let slid = 0;
addEventListener("keydown", e => {
  const k = e.key.length === 1 ? e.key.toLowerCase() : e.key, ctrl = e.ctrlKey || e.metaKey, on = document.activeElement;
  if (on?.matches("input[type=text], input[type=search]")) { if (k === "Escape" || k === "Enter") on.blur(); return; }
  if (on?.matches("input[type=range]") && !ctrl && /^(Arrow|Page|Home|End)/.test(k)) { slid = performance.now(); return; }   // đang chọn một thanh: mũi tên chỉnh thanh đó
  if (on?.tagName === "SELECT" && !ctrl && k !== "Escape") return;
  if (ctrl && e.altKey && /^Digit[1234]$/.test(e.code)) { e.preventDefault(); return tell({ t: "tab", n: +e.code[5] }); }      // Culling, Develop, Retouch, Export
  if (e.altKey || !(ctrl ? CTRL_KEYS : KEYS).has(k)) return;
  if ((k === "Enter" || k === " ") && on?.closest?.(".dialog")) return;
  e.preventDefault();
  if (on?.tagName === "BUTTON") on.blur();                              // Space, Enter không bấm lại nút vừa bấm
  tell({ t: "key", k, n: (ctrl ? 1 : 0) + (e.shiftKey ? 2 : 0) });
});
// chỉnh thanh bằng phím: mỗi lần nhấn là một "change"; gom lại, ngừng tay mới ghi một bước vào History
let slideTimer = 0;
document.addEventListener("change", e => {
  if (e.isTrusted && e.target.type === "range" && performance.now() - slid < 120) {
    e.stopPropagation();
    clearTimeout(slideTimer);
    slideTimer = setTimeout(() => e.target.dispatchEvent(new Event("change", { bubbles: true })), 450);
  }
}, true);
// kéo thanh xong thì trả bàn phím về cho phím tắt; muốn chỉnh bằng mũi tên thì bấm vào thanh mà không kéo
document.addEventListener("pointerup", e => { const i = e.target; if (i.type === "range" && i.value !== i.dataset.from) setTimeout(() => i.blur(), 0); });
document.addEventListener("pointerdown", e => { if (e.target.type === "range") e.target.dataset.from = e.target.value; });

// ------------------------------------------------------------ lưới: Rust chỉ vẽ các ô trong tầm mắt
let portWait = 0;
function cesPort() {
  portWait = 0;
  const g = $("#grid");
  if (g) tell({ t: "port", a: g.scrollTop, b: g.clientHeight, c: g.clientWidth });
}
const portSoon = () => { if (!portWait) portWait = requestAnimationFrame(cesPort); };
document.addEventListener("scroll", e => { if (e.target.id === "grid") portSoon(); }, true);
addEventListener("resize", portSoon);
function cesGrid(top) { const g = $("#grid"); if (!g) return; g.scrollTop = top; new ResizeObserver(portSoon).observe(g); cesPort(); }
function cesReveal(from, to) {
  const g = $("#grid");
  if (!g) return;
  if (from < g.scrollTop) g.scrollTop = from - 6; else if (to > g.scrollTop + g.clientHeight) g.scrollTop = to - g.clientHeight + 6;
}
function cesFilm() { $(".film .now")?.scrollIntoView({ block: "nearest", inline: "center" }); }
document.addEventListener("wheel", e => { const f = e.target.closest?.(".film"); if (f && !e.deltaX) { f.scrollLeft += e.deltaY; e.preventDefault(); } }, { passive: false });

// ------------------------------------------------------------ xem lớn: bấm để xem 100 % đúng chỗ bấm, kéo để dời, Ctrl + lăn để phóng
let drag = null;
const real = el => Math.max(1.5, +el.dataset.w / el.clientWidth / devicePixelRatio);    // mức phóng để một điểm ảnh bằng một điểm màn hình
document.addEventListener("pointerdown", e => {
  const el = e.target.closest?.(".zoom");
  if (!el || e.button) return;
  if (zoom.el !== el) Object.assign(zoom, { el, s: 1, x: 0, y: 0 });
  drag = { el, x: e.clientX, y: e.clientY, zx: zoom.x, zy: zoom.y, moved: false };
  e.preventDefault();
});
addEventListener("pointermove", e => {
  if (!drag) return;
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
  if (Math.hypot(dx, dy) > 4) drag.moved = true;
  if (drag.moved && zoom.s > 1) place(drag.el, zoom.s, drag.zx + dx, drag.zy + dy);
});
addEventListener("pointerup", e => {
  const d = drag;
  drag = null;
  if (!d || d.moved) return;
  if (zoom.s > 1) return place(d.el, 1, 0, 0, true);
  const [x, y] = spot(d.el, e.clientX, e.clientY), s = real(d.el);
  place(d.el, s, x - x * s, y - y * s, true);
});
document.addEventListener("wheel", e => {
  const el = e.target.closest?.(".stagebox, .loupe")?.querySelector(".zoom");
  if (!el || !(e.ctrlKey || e.metaKey || zoom.s > 1)) return;
  e.preventDefault();
  if (zoom.el !== el) Object.assign(zoom, { el, s: 1, x: 0, y: 0 });
  if (!(e.ctrlKey || e.metaKey)) return place(el, zoom.s, zoom.x - e.deltaX, zoom.y - e.deltaY);
  const [x, y] = spot(el, e.clientX, e.clientY), s = Math.min(MOST, Math.max(1, zoom.s * Math.exp(-e.deltaY * .0022)));
  place(el, s, x - (x - zoom.x) / zoom.s * s, y - (y - zoom.y) / zoom.s * s);
}, { passive: false });
// ------------------------------------------------------------ Navigator: khung vùng đang xem, bấm hoặc kéo để dời, các mức FIT, FILL, 1:1, 2:1
const viewed = () => $(".stagebox .zoom");
const level = (el, k) => { const b = el.parentElement; return { fit: 1, fill: Math.max(b.clientWidth / el.clientWidth, b.clientHeight / el.clientHeight), one: real(el), two: 2 * real(el) }[k]; };
function cesNav() {
  const f = $("#navframe"), el = viewed();
  if (!el) return;
  const on = zoom.el === el && zoom.s > 1, s = on ? zoom.s : 1, b = el.parentElement, w = el.clientWidth * s, h = el.clientHeight * s, x = el.offsetLeft + (on ? zoom.x : 0), y = el.offsetTop + (on ? zoom.y : 0);
  if (f) {
    const l = Math.max(0, -x / w), t = Math.max(0, -y / h), r = Math.min(1, (b.clientWidth - x) / w), d = Math.min(1, (b.clientHeight - y) / h);
    f.style.cssText = on ? `display:block;left:${l * 100}%;top:${t * 100}%;width:${(r - l) * 100}%;height:${(d - t) * 100}%` : "display:none";
  }
  const best = ["fit", "fill", "one", "two"].find(k => Math.abs(level(el, k) - s) < .02);
  for (const z of document.querySelectorAll(".zooms button")) z.classList.toggle("on", z.dataset.z === best);
}
function cesZoom(k) {
  const el = viewed();
  if (!el) return;
  const s = Math.max(1, level(el, k)), w = el.clientWidth, h = el.clientHeight;
  place(el, s, (w - w * s) / 2, (h - h * s) / 2, true);
}
let navDrag = false;
function navTo(e) {
  const r = $("#nav").getBoundingClientRect(), el = viewed();
  if (!el) return;
  const s = zoom.el === el && zoom.s > 1 ? zoom.s : real(el), w = el.clientWidth, h = el.clientHeight;
  place(el, s, w / 2 - (e.clientX - r.left) / r.width * w * s, h / 2 - (e.clientY - r.top) / r.height * h * s);
}
document.addEventListener("pointerdown", e => { if (e.button === 0 && e.target.closest?.("#nav")) { navDrag = true; e.preventDefault(); navTo(e); } });
addEventListener("pointermove", e => { if (navDrag) navTo(e); });
addEventListener("pointerup", () => { navDrag = false; });
addEventListener("resize", () => cesNav());

function cesBeep() {
  const a = new AudioContext(), o = a.createOscillator(), g = a.createGain();
  o.frequency.value = 880; g.gain.value = .12; o.connect(g).connect(a.destination); o.start(); o.stop(a.currentTime + .18);
}

// đang phóng to mà ảnh vừa được chỉnh: xin lại bản đủ cỡ
new MutationObserver(() => { const el = zoom.el; if (zoom.s > 1.4 && el?.isConnected && el.dataset.id) tell({ t: "zoom", n: +el.dataset.id }); }).observe(document, { subtree: true, attributes: true, attributeFilter: ["data-ver"] });
