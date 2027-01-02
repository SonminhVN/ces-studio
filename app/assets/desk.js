// Giao diện máy tính: phím tắt, lưới, phóng to bằng chuột.
// ------------------------------------------------------------ phím tắt. Phím nào làm việc gì nằm ở desk/keys.rs, ở đây chỉ đọc ra tên phím
const NAMES = { " ": "Space", Escape: "Esc", ArrowLeft: "Left", ArrowRight: "Right", ArrowUp: "Up", ArrowDown: "Down", "+": "=", _: "-", "~": "`", "|": "\\", "<": ",", ">": ".", "?": "/" };
const MARKS = { Backquote: "`", Minus: "-", Equal: "=", Comma: ",", Period: ".", Slash: "/", Backslash: "\\" };
const HOLD = new Set("Left Right Up Down = - Shift+= Shift+- , . Ctrl+Z Ctrl+Shift+Z Ctrl+Y Ctrl+= Ctrl+-".split(" "));     // giữ phím thì chạy liên tục
const EDIT = /^Ctrl\+(Shift\+)?([ACVXYZ]|Left|Right|Up|Down|Home|End|Backspace|Delete)$/;      // phím sửa chữ, để ô gõ dùng
const SLIDE = /^(Shift\+)?(Left|Right|Up|Down|PageUp|PageDown|Home|End)$/;
/// Tên phím như "Ctrl+Shift+E". Shift, Alt và bộ gõ tiếng Việt làm đổi ký tự nhận được: khi đó lấy theo vị trí phím.
function combo(e) {
  let k = NAMES[e.key] || e.key;
  if (!/^[a-z0-9]$/i.test(k) && /^(Key.|Digit\d)$/.test(e.code)) k = e.code.slice(-1);
  else if (/^(Process|Dead|Unidentified)$/.test(k)) k = MARKS[e.code] || k;
  return (e.ctrlKey || e.metaKey ? "Ctrl+" : "") + (e.altKey ? "Alt+" : "") + (e.shiftKey ? "Shift+" : "") + (k.length === 1 ? k.toUpperCase() : k);
}
addEventListener("keydown", e => {
  if (/^(Control|Shift|Alt|AltGraph|Meta|CapsLock|NumLock)$/.test(e.key)) return;
  if (e.metaKey && !e.ctrlKey && !e.altKey && !e.shiftKey && /^Key[HM]$/.test(e.code)) return;            // macOS: ⌘H ẩn app, ⌘M thu nhỏ; phím của app ở đó là Control+H, Control+M
  const k = combo(e), on = document.activeElement, ctrl = e.ctrlKey || e.metaKey, plain = !ctrl && !e.altKey && !/^F\d+$/.test(e.key);
  if ($(".coach")) { e.preventDefault(); return tell({ t: "key", k: k === "Tab" ? "Right" : k }); }      // đang chỉ chỗ: mũi tên, Enter, Esc
  if (on?.closest(".helper") && (k === "Enter" || k === "Esc")) return;                                 // khung trợ lý tự lo
  if (on?.matches("input[type=text], input[type=search], input[type=password], textarea")) {
    if (k === "Esc") { on.value = on.dataset.old ?? on.value; return on.blur(); }
    if (k === "Enter" || k === "Ctrl+Enter") { e.preventDefault(); return on.blur(); }
    if (plain || EDIT.test(k)) return;
  }
  if ($("#drop")) { e.preventDefault(); return dropKey(k); }            // đang mở một menu: mũi tên, Enter, Esc
  if (e.altKey && !ctrl && !/(Left|Right|Y)$/.test(k) && !($(".menubar") && /^Alt\+[FEDIPSTVWH]$/.test(k))) return;          // Alt+F4 và các phím của hệ điều hành
  if ($(".dialog, .menu")) {                                            // đang mở một hộp: bàn phím thuộc về hộp đó
    if (k === "Enter" && !on?.matches("button, select, a")) { e.preventDefault(); return $(".dialog footer .main:not(:disabled):not(.no)")?.click(); }      // Enter là nút chính của hộp, trừ nút xoá
    if (plain && k !== "Esc") return;
    e.preventDefault();
    return k === "Esc" ? tell({ t: "key", k }) : undefined;
  }
  if (plain && k !== "Esc" && on?.tagName === "SELECT") return;
  if (plain && on?.matches("input[type=range]") && SLIDE.test(k)) {     // đã bấm vào một thanh: mũi tên chỉnh thanh đó
    e.preventDefault();
    const up = /(Right|Up|End)$/.test(k) ? 1 : -1, one = +(on.dataset.n || on.step || 1);
    return nudge(on, /(Home|End)$/.test(k) ? up * 1e9 : up * one * (/Shift|Page/.test(k) ? 10 : 1));
  }
  if (/Tab$/.test(k) && !$(".dev")) return;
  e.preventDefault();                                                   // kể cả phím không dùng: F5, Ctrl+R, Ctrl++ của khung web sẽ tải lại hay phóng cả giao diện
  if (e.repeat && !HOLD.has(k)) return;
  if (on?.matches("button, input[type=text], input[type=search], textarea")) on.blur();       // Space, Enter không bấm lại nút vừa bấm; rời ô gõ thì hộp vừa mở nhận được Esc
  line = line.then(() => send(k));
});
// Phím + và - đi một vòng qua Rust rồi mới về tới thanh. Phím bấm ngay sau đó (sang ảnh khác...) phải chờ các nấc còn đang đi tới nơi, không thì số rơi sang ảnh kế
/// Menu đang mở: lên, xuống trong một cột; phải: vào menu con hoặc sang menu bên cạnh; trái: ra ngoài.
function dropKey(k) {
  const on = document.activeElement?.closest?.("#drop button"), box = on ? on.closest(".drop") : $("#drop");
  const all = [...box.children].map(e => e.matches("button") ? e : e.querySelector(":scope > button")).filter(b => b && !b.disabled);
  const to = i => all[(i + all.length) % all.length]?.focus();
  if (k === "Down") to(all.indexOf(on) + 1); else if (k === "Up") to(on ? all.indexOf(on) - 1 : -1);
  else if (k === "Home" || k === "End") to(k === "Home" ? 0 : -1);
  else if (k === "Enter" || k === "Space") on?.nextElementSibling?.matches(".drop") ? on.nextElementSibling.querySelector("button:not(:disabled)")?.focus() : on?.click();
  else if (k === "Right" && on?.nextElementSibling?.matches(".drop")) on.nextElementSibling.querySelector("button:not(:disabled)")?.focus();
  else if (k === "Left" && box.id !== "drop") box.previousElementSibling.focus();
  else if (k === "Left" || k === "Right") tell({ t: "key", k: "Menu" + k });
  else if (k === "Esc" || /^Alt\+/.test(k)) tell({ t: "key", k });
}
/// Đặt menu vừa mở: dưới tên của nó trên thanh menu, hoặc ngay chỗ con trỏ; không tràn ra ngoài cửa sổ.
let mouse = [0, 0];
for (const t of ["pointerdown", "contextmenu"]) document.addEventListener(t, e => { mouse = [e.clientX, e.clientY]; }, true);
function cesDrop() {
  const d = $("#drop"), b = d && d.dataset.bar && $(`.menubar [data-bar="${d.dataset.bar}"]`);
  if (!d) return;
  const r = b?.getBoundingClientRect(), [x, y] = r ? [r.left, r.bottom] : mouse, w = d.offsetWidth, h = d.offsetHeight;
  d.style.left = Math.max(4, Math.min(x, innerWidth - w - 4)) + "px";
  d.style.top = Math.max(4, y + h > innerHeight - 4 ? (r ? innerHeight - h - 4 : y - h) : y) + "px";
  d.classList.toggle("flip", x + 2 * w > innerWidth);
  d.style.visibility = "visible";
}
let line = Promise.resolve(), due = 0;
async function send(k) {
  if (/^(Shift\+)?[=-]$/.test(k)) { due++; return tell({ t: "key", k }); }
  for (let n = 0; due > 0 && n < 25; n++) await wait(10);
  due = 0;
  settle();
  tell({ t: "key", k });
}
// ------------------------------------------------------------ chỉnh thanh bằng phím: hình đổi ngay, ngừng tay mới ghi một bước vào History
let late = null;
function nudge(i, d) {
  if (late && late.i !== i) settle();
  const v = (late ? late.v : +i.value) + d;
  i.value = v;                                                          // khung web tự giữ trong khoảng của thanh
  i.dispatchEvent(new Event("input", { bubbles: true }));
  clearTimeout(late?.timer);
  late = { i, v: Math.min(+i.max, Math.max(+i.min, v)), timer: setTimeout(settle, 450) };
}
/// Chốt số đang chỉnh dở. Gọi trước mọi phím khác và mọi lần bấm chuột, để số đó không rơi sang ảnh khác.
function settle() {
  if (!late) return;
  const { i, v, timer } = late;
  late = null;
  clearTimeout(timer);
  i.value = v;
  i.dispatchEvent(new Event("change", { bubbles: true }));
}
document.addEventListener("pointerdown", settle, true);
/// + và - : thanh thứ i ở cột phải của Develop. Mục Basic vừa được mở ra thì chờ nó hiện.
async function cesNudge(i, d, id) {
  due = Math.max(0, due - 1);
  const find = () => $(`.side .row[data-i="${i}"] input[type=range]`);
  let e = find();
  for (let n = 0; !e && n < 30; n++) { await wait(16); e = find(); }
  if (e && viewed()?.dataset.id == id) nudge(e, d);
}
// Esc trong ô chữ: về như lúc mới bấm vào
document.addEventListener("focusin", e => { if (e.target.matches("input[type=text], textarea")) e.target.dataset.old = e.target.value; });
// chọn xong bằng chuột ở một ô xổ xuống thì trả bàn phím về cho phím tắt
let chose = null;
document.addEventListener("pointerdown", e => { chose = e.target.closest?.("select"); });
document.addEventListener("change", e => { if (e.target === chose && !chose.closest(".dialog")) setTimeout(() => e.target.blur(), 0); });
// kéo thanh xong thì trả bàn phím về cho phím tắt; muốn chỉnh bằng mũi tên thì bấm vào thanh mà không kéo
document.addEventListener("pointerup", e => { const i = e.target; if (i.type === "range" && i.value !== i.dataset.from) setTimeout(() => i.blur(), 0); });
document.addEventListener("pointerdown", e => { if (e.target.type === "range") e.target.dataset.from = e.target.value; });

// Develop: kéo ngang trên tên thanh cũng là kéo thanh. Giữ Shift thì chậm, chính xác (cả khi bấm thẳng vào thanh)
let slip = null;
document.addEventListener("pointerdown", e => {
  const lab = e.target.closest?.(".lrc .side .row > span"), i = lab ? lab.parentElement.querySelector("input[type=range]") : e.shiftKey && e.target.matches?.(".lrc input[type=range]") ? e.target : null;
  if (!i || e.button) return;
  e.preventDefault();
  slip = { i, x: e.clientX, v: +i.value, w: i.clientWidth - 13, moved: false };
}, true);
document.addEventListener("mousedown", e => { if (slip && e.target === slip.i) e.preventDefault(); }, true);
addEventListener("pointermove", e => {
  if (!slip) return;
  const d = e.clientX - slip.x;
  if (!slip.moved && Math.abs(d) < 3) return;
  slip.moved = true; slip.x = e.clientX;
  const { i } = slip, lo = +i.min, hi = +i.max;
  slip.v = Math.min(hi, Math.max(lo, slip.v + d / slip.w * (hi - lo) * (e.shiftKey ? .2 : 1)));
  i.value = slip.v;
  i.dispatchEvent(new Event("input", { bubbles: true }));
});
addEventListener("pointerup", () => { const s = slip; slip = null; if (s?.moved) s.i.dispatchEvent(new Event("change", { bubbles: true })); });
// rê chuột lên thanh rồi lăn chuột để chỉnh, như Lightroom
document.addEventListener("wheel", e => {
  const i = e.target;
  if (!i.matches?.(".lrc .side input[type=range]") || e.ctrlKey || e.metaKey || !e.deltaY) return;
  e.preventDefault();
  nudge(i, -Math.sign(e.deltaY) * 3 * +(i.dataset.n || Math.max(+i.step, 1)));
}, { passive: false });
// màu điểm ảnh dưới con trỏ (phần trăm), và tên vùng của histogram, ở dòng chữ dưới histogram
let probe = 0;
function probed(text) { const h = $(".histo"); if (!h) return; h.classList.toggle("probing", !!text); if (text) $("#probe").textContent = text; }
document.addEventListener("pointermove", e => {
  const z = e.target.closest?.(".bars i");
  if (z) return probed(z.dataset.say);
  if (probe || !$(".histo")) return;
  probe = requestAnimationFrame(() => {
    probe = 0;
    const c = e.target.closest?.(".pane")?.querySelector("canvas"), r = c?.getBoundingClientRect(), x = (e.clientX - r?.left) / r?.width, y = (e.clientY - r?.top) / r?.height;
    if (!c || !e.target.closest?.(".stagebox") || !(x >= 0 && x < 1 && y >= 0 && y < 1)) return probed("");
    const p = c.getContext("2d").getImageData(x * c.width, y * c.height, 1, 1).data;
    probed(["R", "G", "B"].map((n, i) => `${n} ${(p[i] / 2.55).toFixed(1)}`).join("   ") + "  %");
  });
});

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
// dải ảnh: Rust chỉ vẽ các ô trong tầm mắt, ô thứ i nằm ở i * w. Ô đang xem khuất thì cuộn cho nó ra giữa
let filmWait = 0;
function filmPort() { filmWait = 0; const f = $(".film"); if (f) tell({ t: "film", a: f.scrollLeft, c: f.clientWidth }); }
const filmSoon = () => { if (!filmWait) filmWait = requestAnimationFrame(filmPort); };
document.addEventListener("scroll", e => { if (e.target.classList?.contains("film")) filmSoon(); }, true);
function cesFilm(i, w) {
  const f = $(".film");
  if (!f) return;
  if (!f.dataset.seen) { f.dataset.seen = 1; new ResizeObserver(filmSoon).observe(f); }
  if (i * w < f.scrollLeft || (i + 1) * w > f.scrollLeft + f.clientWidth) f.scrollLeft = i * w + w / 2 - f.clientWidth / 2;
  filmSoon();
}
// ------------------------------------------------------------ mép kéo để đổi cỡ: dải ảnh, cột trái, cột phải. Nhấp đúp: về cỡ ban đầu
let sizing = null;
const FIRST = [67, 240, 410];
document.addEventListener("pointerdown", e => {
  const el = e.target.closest?.("[data-size]");
  if (!el || e.button) return;
  e.preventDefault();
  sizing = { k: el.dataset.size, x: e.clientX, y: e.clientY, from: +el.dataset.now, to: +el.dataset.now, wait: false };
});
addEventListener("pointermove", e => {
  if (!sizing) return;
  sizing.to = sizing.from + (sizing.k === "0" ? sizing.y - e.clientY : sizing.k === "1" ? e.clientX - sizing.x : sizing.x - e.clientX);
  if (!sizing.wait) { sizing.wait = true; requestAnimationFrame(() => { if (sizing) { sizing.wait = false; tell({ t: "size", k: sizing.k, a: sizing.to }); cesFit(); } }); }
});
addEventListener("pointerup", () => { if (sizing) { const s = sizing; sizing = null; tell({ t: "size", k: s.k, a: s.to, n: 1 }); setTimeout(cesFit, 60); } });
document.addEventListener("dblclick", e => { const el = e.target.closest?.("[data-size]"); if (el) { tell({ t: "size", k: el.dataset.size, a: FIRST[+el.dataset.size], n: 1 }); setTimeout(cesFit, 60); } });
document.addEventListener("wheel", e => { const f = e.target.closest?.(".film"); if (f && !e.deltaX) { f.scrollLeft += e.deltaY; e.preventDefault(); } }, { passive: false });

// ------------------------------------------------------------ công cụ trên ảnh (crop, ống hút, kẻ đường...) và các ô kéo ở cột phải (đường cong, vòng màu)
// gửi chỗ chuột theo tỉ lệ của ảnh hay của ô, kèm phần vừa nắm (data-h). Kéo thì mỗi 14 ms gửi một lần
let held = null;
const pad = e => e.target.closest?.(".grip, [data-pad]");
function handTell(k, e, el, h) {
  const r = (el.dataset.pad ? el : el.closest(".zoom")).getBoundingClientRect();
  if (!h && e.altKey) h = "!";                                           // Alt: cọ thành tẩy
  tell({ t: "hand", s: el.dataset.pad || "", k, h, n: e.shiftKey + 2 * (e.ctrlKey || e.metaKey), a: (e.clientX - r.left) / r.width, b: (e.clientY - r.top) / r.height, c: r.height });
}
document.addEventListener("pointerdown", e => {
  const el = pad(e);
  if (!el || e.button) return;
  e.preventDefault();
  document.activeElement?.blur?.();
  held = { el, h: e.target.closest("[data-h]")?.dataset.h || "", last: null };
  handTell("down", e, el, held.h);
});
addEventListener("pointermove", e => {
  if (!held) return;
  if (!held.last) setTimeout(() => { if (held?.last) { handTell("move", held.last, held.el, held.h); held.last = null; } }, 14);
  held.last = e;
});
// vòng cỡ cọ đi theo chuột; lăn chuột thì đổi cỡ
document.addEventListener("pointermove", e => {
  const c = e.target.closest?.(".grip")?.querySelector(".ring");
  if (!c) return;
  const r = c.parentElement.getBoundingClientRect();
  Object.assign(c.style, { left: (e.clientX - r.left) / r.width * 100 + "%", top: (e.clientY - r.top) / r.height * 100 + "%", opacity: 1 });
});
document.addEventListener("wheel", e => {
  if (e.ctrlKey || e.metaKey || !e.target.closest?.(".grip")?.querySelector(".ring")) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  tell({ t: "key", k: e.deltaY < 0 ? "]" : "[" });
}, { passive: false });
addEventListener("pointerup", e => { if (held) { const g = held; held = null; handTell("up", e, g.el, g.h); } });
document.addEventListener("dblclick", e => { const el = pad(e); if (el) handTell("twice", e, el, ""); });
document.addEventListener("contextmenu", e => { const el = pad(e); if (el) { e.preventDefault(); handTell("right", e, el, ""); } });

// ------------------------------------------------------------ xem lớn: bấm để xem 100 % đúng chỗ bấm, kéo để dời, Ctrl + lăn để phóng
let drag = null;
document.addEventListener("mousedown", e => { if (e.button === 1 && e.target.closest?.(".zoom")) e.preventDefault(); });   // không để nút giữa bật cuộn tự động
const real = el => Math.max(1.5, +el.dataset.w / el.clientWidth / devicePixelRatio);    // mức phóng để một điểm ảnh bằng một điểm màn hình
document.addEventListener("pointerdown", e => {
  const hit = e.target.closest?.(".zoom");
  if (!hit || !(e.button === 1 || e.button === 0 && !pad(e))) return;     // nút giữa: dời ảnh cả khi đang cầm cọ
  const el = lead(hit);
  if (zoom.el !== el) Object.assign(zoom, { el, s: 1, x: 0, y: 0 });
  drag = { el, hit, x: e.clientX, y: e.clientY, zx: zoom.x, zy: zoom.y, moved: false, mid: e.button === 1 };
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
  if (!d || d.moved || d.mid) return;
  if (zoom.s > 1) return place(d.el, 1, 0, 0, true);
  const [x, y] = spot(d.hit, e.clientX, e.clientY), s = real(d.el);
  place(d.el, s, x - x * s, y - y * s, true);
});
document.addEventListener("wheel", e => {
  const hit = e.target.closest?.(".pane, .loupe")?.querySelector(".zoom"), el = hit && lead(hit);
  if (!el || !(e.ctrlKey || e.metaKey || zoom.s > 1)) return;
  e.preventDefault();
  if (zoom.el !== el) Object.assign(zoom, { el, s: 1, x: 0, y: 0 });
  if (!(e.ctrlKey || e.metaKey)) return place(el, zoom.s, zoom.x - e.deltaX, zoom.y - e.deltaY);
  const [x, y] = spot(hit, e.clientX, e.clientY), s = Math.min(most(el), Math.max(1, zoom.s * Math.exp(-e.deltaY * .0022)));
  place(el, s, x - (x - zoom.x) / zoom.s * s, y - (y - zoom.y) / zoom.s * s);
}, { passive: false });
// ------------------------------------------------------------ Navigator: khung vùng đang xem, bấm hoặc kéo để dời, các mức FIT, FILL, 1:1, 2:1
const viewed = () => { const el = $(".pane .zoom, .loupe .zoom"); return el && lead(el); };
const level = (el, k) => { const b = el.parentElement; return { fit: 1, fill: Math.max(b.clientWidth / el.clientWidth, b.clientHeight / el.clientHeight), one: real(el), two: 2 * real(el) }[k] ?? Math.max(1, +k * real(el)); };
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
  const list = $("#zoomsel");
  if (list) list.value = best ?? ["3", "4", "0.5", "0.25"].find(k => Math.abs(level(el, k) - s) < .02) ?? "";
}
function cesZoom(k) {
  const el = viewed();
  if (!el) return;
  const s = Math.max(1, level(el, k)), w = el.clientWidth, h = el.clientHeight;
  place(el, s, (w - w * s) / 2, (h - h * s) / 2, true);
}
/// Z, Space: vừa khung <-> 100 %, neo ở giữa ảnh. fresh: ảnh lớn vừa được mở, chờ nó hiện rồi mới phóng.
async function cesOne(fresh) {
  for (let n = 0; fresh && !viewed()?.clientWidth && n < 60; n++) await wait(16);
  if (fresh) await wait(80);
  const el = viewed();
  if (el) cesZoom(!fresh && zoom.el === el && zoom.s > 1 ? "fit" : "one");
}
/// Ctrl + / Ctrl - : một nấc, giữ nguyên chỗ đang ở giữa khung.
function cesStep(d) {
  const el = viewed();
  if (!el) return;
  const on = zoom.el === el, s = on ? zoom.s : 1, one = real(el), w = el.clientWidth / 2, h = el.clientHeight / 2;
  const all = [1, level(el, "fill"), one / 4, one / 2, one, 2 * one, 3 * one, 4 * one].filter(v => v >= 1).map(v => Math.min(most(el), v)).sort((a, b) => d * (a - b));
  const to = all.find(v => d * (v - s) > s * .01) ?? s;
  place(el, to, w - (w - (on ? zoom.x : 0)) / s * to, h - (h - (on ? zoom.y : 0)) / s * to, true);
}
/// Khung quanh ảnh vừa rộng ra hay hẹp lại.
function cesFit() { requestAnimationFrame(() => { if (zoom.el?.isConnected && zoom.s > 1) place(zoom.el, zoom.s, zoom.x, zoom.y); cesNav(); const b = $(".stagebox"); if (b) tell({ t: "stage", n: Math.round(Math.max(b.clientWidth, b.clientHeight) * devicePixelRatio) }); }); }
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
addEventListener("resize", () => cesFit());

// ---------- chỉ chỗ: làm sáng một chỗ trên màn hình, thẻ giải thích nằm cạnh đó. sel rỗng: thẻ ở giữa; null: thôi
let spotAt = null, spotTimer = 0;
function cesSpot(sel) {
  spotAt = sel; clearInterval(spotTimer);
  if (sel === null) return;
  const el = () => spotAt && [...document.querySelectorAll(spotAt)].find(e => e.getClientRects().length && !e.closest(".coach"));
  el()?.scrollIntoView({ block: "center", behavior: "instant" });
  const put = () => {
    const s = $("#lit"), c = $("#coach"), e = el();
    if (!s || !c) return;
    const W = innerWidth, H = innerHeight, w = c.offsetWidth, h = c.offsetHeight, r = e?.getBoundingClientRect();
    s.classList.toggle("none", !r);
    if (!r) { c.style.left = (W - w) / 2 + "px"; c.style.top = (H - h) / 2 + "px"; return; }
    const x = Math.max(4, r.left - 5), y = Math.max(4, r.top - 5), x2 = Math.min(W - 4, r.right + 5), y2 = Math.min(H - 4, r.bottom + 5);
    Object.assign(s.style, { left: x + "px", top: y + "px", width: x2 - x + "px", height: y2 - y + "px" });
    // bên nào đủ chỗ thì nằm bên đó: phải, trái, dưới, trên; không bên nào đủ thì đè lên góc dưới của vùng sáng
    const at = x2 + 12 + w < W ? [x2 + 12, y] : x - 12 - w > 0 ? [x - 12 - w, y] : y2 + 12 + h < H ? [x, y2 + 12] : y - 12 - h > 0 ? [x, y - 12 - h] : [x2 - w - 12, y2 - h - 12];
    c.style.left = Math.min(W - w - 8, Math.max(8, at[0])) + "px"; c.style.top = Math.min(H - h - 8, Math.max(8, at[1])) + "px";
  };
  put(); spotTimer = setInterval(put, 120);       // mục vừa mở còn đang giãn ra, cửa sổ đổi cỡ: bám theo
  ($("#coach .main") || $("#coach button"))?.focus();
}

function cesBeep() {
  const a = new AudioContext(), o = a.createOscillator(), g = a.createGain();
  o.frequency.value = 880; g.gain.value = .12; o.connect(g).connect(a.destination); o.start(); o.stop(a.currentTime + .18);
}

// đang phóng to mà ảnh vừa được chỉnh: xin lại bản đủ cỡ
new MutationObserver(() => { const el = zoom.el; if (zoom.s > 1.4 && el?.isConnected && el.dataset.id) tell({ t: "zoom", n: +el.dataset.id }); }).observe(document, { subtree: true, attributes: true, attributeFilter: ["data-ver"] });

/// Các trang in của lượt n đã có mặt và đủ ảnh: báo app mở hộp in.
async function cesPrint(n) {
  const all = () => [...document.querySelectorAll(".paperout img")];
  for (let i = 0; i < 100 && !all()[0]?.src.endsWith("/" + n); i++) await wait(20);
  await Promise.all(all().map(i => i.decode().catch(() => 0)));
  tell({ t: "print" });
}

// ---------- Vectorscope: mật độ màu của khung hình đang hiện, theo Cb, Cr
const SCOPE = { n: 128, full: .56, last: null };
function cesScope(px, w, h) {
  if (px instanceof Uint8Array) SCOPE.last = [px, w, h];
  const c = $("#scope");
  if (!c || !SCOPE.last) return;
  const { n, full } = SCOPE, [d, W, H] = SCOPE.last, k = Math.ceil(Math.max(W, H) / 320), bin = new Float32Array(n * n), cc = (r, g, b) => { const y = .2126 * r + .7152 * g + .0722 * b; return [(b - y) / 1.8556, (r - y) / 1.5748]; };
  for (let y = 0; y < H; y += k) for (let x = 0; x < W; x += k) { const i = (y * W + x) * 4, [cb, cr] = cc(d[i] / 255, d[i + 1] / 255, d[i + 2] / 255), u = Math.floor((cb / full + 1) * n / 2), v = Math.floor((cr / full + 1) * n / 2); if (u >= 0 && v >= 0 && u < n && v < n) bin[v * n + u]++; }
  const some = [...bin].filter(v => v > 0).sort((a, b) => a - b), top = Math.log1p(Math.max(1, some[Math.floor(some.length * .995)] || 1)), img = new ImageData(n, n);
  for (let v = 0; v < n; v++) for (let u = 0; u < n; u++) {
    const cb = ((u + .5) / n * 2 - 1) * full, cr = ((v + .5) / n * 2 - 1) * full, r = .58 + 1.5748 * cr, b = .58 + 1.8556 * cb, g = (.58 - .2126 * r - .0722 * b) / .7152, a = Math.min(1, Math.log1p(bin[v * n + u]) / top) ** .6, o = ((n - 1 - v) * n + u) * 4;
    [r, g, b].forEach((x, j) => img.data[o + j] = 255 * Math.min(1, Math.max(.12, x))); img.data[o + 3] = 255 * a;
  }
  const q = devicePixelRatio, side = c.clientHeight * q; c.width = c.clientWidth * q; c.height = side;
  const g = c.getContext("2d"), R = Math.min(c.width, side) / 2 - 4 * q, X = c.width / 2, Y = side / 2, zoom = c.dataset.near === "true" ? 2 : 1, tmp = new OffscreenCanvas(n, n), ring = r => { g.beginPath(); g.arc(X, Y, r, 0, 7); };
  tmp.getContext("2d").putImageData(img, 0, 0); g.save(); ring(R); g.fillStyle = "#161616"; g.fill(); g.clip(); g.strokeStyle = "#ffffff1a"; g.lineWidth = q;
  for (const t of [.25, .5, .75]) { ring(R * t); g.stroke(); } g.beginPath(); g.moveTo(X - R, Y); g.lineTo(X + R, Y); g.moveTo(X, Y - R); g.lineTo(X, Y + R); g.stroke(); g.drawImage(tmp, X - R * zoom, Y - R * zoom, 2 * R * zoom, 2 * R * zoom);
  const s = 123 * Math.PI / 180; g.strokeStyle = "#ffcea0be"; g.setLineDash([4 * q, 3 * q]); g.beginPath(); g.moveTo(X, Y); g.lineTo(X + Math.cos(s) * R, Y - Math.sin(s) * R); g.stroke(); g.setLineDash([]); g.font = `${10 * q}px sans-serif`; g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = "#ffcea0dc"; g.fillText("da", X + Math.cos(s) * R * .8 - 12 * q, Y - Math.sin(s) * R * .8);
  for (const [t, p] of [["R", [.75, 0, 0]], ["M", [.75, 0, .75]], ["B", [0, 0, .75]], ["C", [0, .75, .75]], ["G", [0, .75, 0]], ["Y", [.75, .75, 0]]]) { const [cb, cr] = cc(...p), x = X + cb * R * zoom / full, y = Y - cr * R * zoom / full, l = Math.max(1, Math.hypot(x - X, y - Y)); g.strokeStyle = "#ffffff78"; g.strokeRect(x - 4 * q, y - 4 * q, 8 * q, 8 * q); g.fillStyle = "#e6e6e6be"; g.fillText(t, x - (x - X) / l * 13 * q, y - (y - Y) / l * 13 * q); }
  g.restore(); g.strokeStyle = "#4a4a4a"; ring(R); g.stroke();
}
window.cesScope = cesScope;
