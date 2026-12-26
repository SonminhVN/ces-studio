// Phần chung của các bài tự thử giao diện máy tính, chạy trong app (trial.rs). Mở app kèm một thư mục có ít nhất 12 ảnh.
let bad = 0;
const say = s => { console.log("CES " + s); dioxus.send(s); };
const ok = (c, s) => { bad += !c; say((c ? "OK   " : "FAIL ") + s); return c; };
const shot = async n => { say("CHỤP " + n); await wait(1500); };
const all = s => [...document.querySelectorAll(s)], button = t => all("button").find(b => b.textContent.trim().startsWith(t) && !b.disabled);
const until = async (f, ms = 60000) => { const z = performance.now() + ms; let v; while (!(v = f()) && performance.now() < z) await wait(ms < 3000 ? 4 : 30); return v; };
const note = () => $(".job span")?.textContent || "", quiet = () => until(() => !$(".job em") && !$(".job i"), 600000);
const key = async (k, o = {}) => { (document.activeElement || document.body).dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true, ...o })); await wait(160); };
const press = async t => { const b = await until(() => button(t), 8000); if (!b) { ok(false, "không thấy nút " + t); return; } b.click(); await wait(250); };
const name = () => $(".filmhead")?.textContent.split("·").pop().trim() || $(".side h3")?.firstChild?.textContent, total = () => +($(".tools .count")?.textContent.match(/(\d+) ảnh/) || [])[1];
const mean = () => { const c = $("#stage"), d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; let s = 0; for (let i = 0; i < d.length; i += 40) s += d[i] + d[i + 1] + d[i + 2]; return s / d.length * 40 / 3; };
const frame = async (ms = 20000) => { const n = $("#stage")?.dataset.n; return until(() => $("#stage")?.dataset.n !== n, ms); };
const still = async () => { await frame(2500); let n, i = 0; do { n = $("#stage")?.dataset.n; await wait(400); } while (n !== $("#stage")?.dataset.n && i++ < 20); };
const row = t => all(".row").find(r => r.querySelector("span").textContent === t);
const pull = async (t, from, to, steps = 12) => { const i = row(t).querySelector("input"), lag = []; for (let k = 1; k <= steps; k++) { const n = $("#stage").dataset.n, z = performance.now(); i.value = from + (to - from) * k / steps; i.dispatchEvent(new Event("input", { bubbles: true })); await until(() => $("#stage").dataset.n !== n, 1500); lag.push(performance.now() - z); } i.dispatchEvent(new Event("change", { bubbles: true })); lag.sort((a, b) => a - b); return Math.round(lag[lag.length >> 1]); };
const cost = async () => (await fetch("/ces/ms/" + Math.random())).text();
const FINDER = t => { const i = $(".tools input[type=search]"); i.value = t; i.dispatchEvent(new Event("input", { bubbles: true })); };
/// Bấm Dựng thử ở tab Export, chờ dung lượng thật (bản ước lượng có dấu ≈).
const built = async () => { await press("Dựng thử"); return until(() => /^[\d,]+ [KMG]B/.test($(".side dl .withbtn span")?.textContent), 60000); };
const loaded = () => all(".cell img").every(i => i.complete && i.naturalWidth);
/// Nhấn một phím ghi như "Ctrl+Shift+E", với đúng ký tự và mã phím mà bàn phím US gửi. -> phím có bị chặn lại (không tới khung web) hay không
const hit = async (t, ms = 160) => {
  const m = t.match(/^((?:Ctrl\+|Alt\+|Shift\+)*)(.+)$/), k = m[2], shift = m[1].includes("Shift"), up = { "`": "~", "-": "_", "=": "+", ",": "<", ".": ">", "/": "?", "\\": "|", 0: ")", 1: "!", 2: "@", 3: "#", 4: "$" };
  const code = /^[A-Z]$/.test(k) ? "Key" + k : /^\d$/.test(k) ? "Digit" + k : { "`": "Backquote", "-": "Minus", "=": "Equal", ",": "Comma", ".": "Period", "/": "Slash", "\\": "Backslash" }[k] || k;
  const sent = /^[A-Z]$/.test(k) ? (shift ? k : k.toLowerCase()) : { Esc: "Escape", Space: " ", Left: "ArrowLeft", Right: "ArrowRight", Up: "ArrowUp", Down: "ArrowDown" }[k] || shift && up[k] || k;
  const e = new KeyboardEvent("keydown", { key: sent, code, ctrlKey: m[1].includes("Ctrl"), altKey: m[1].includes("Alt"), shiftKey: shift, bubbles: true, cancelable: true });
  (document.activeElement || document.body).dispatchEvent(e); if (ms) await wait(ms); return e.defaultPrevented;
};
