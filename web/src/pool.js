// Đội thợ chạy AI ở luồng phụ (web/ai). Đồ nghề (mô hình) của việc nào thì tới lúc làm việc đó mới tải, tải một lần, chia cho cả đội.
import { own } from "./own.js";

const SIZE = { "ai/ces_worker_bg.wasm": 2.7e6, "ai/yolox_nano.onnx": 3.7e6, "ai/face_detection_yunet.onnx": 0.3e6, "ai/pose_mediapipe.onnx": 5.6e6, "ai/scene_lite0.onnx": 6.7e6, "ai/tone.bin": 2.9e6, "ai/skin_multiclass.onnx": 8.3e6, "ai/face_landmarks.onnx": 2.4e6 };
const KITS = {
  look: ["ai/yolox_nano.onnx", "ai/face_detection_yunet.onnx", "ai/pose_mediapipe.onnx"],
  tone: ["ai/face_detection_yunet.onnx", "ai/scene_lite0.onnx", "ai/tone.bin"],
  skin: ["ai/yolox_nano.onnx", "ai/face_detection_yunet.onnx", "ai/skin_multiclass.onnx", "ai/face_landmarks.onnx"],
};
const files = new Map(), kits = {}, answers = new Map(), free = [], queue = [];
let team = null, next = 1;

/// Tải nhiều file, tell(phần đã tải 0..1).
async function bytes(names, tell) {
  const news = names.filter(n => !files.has(n)), all = news.reduce((s, n) => s + SIZE[n], 0);
  let got = 0;
  for (const name of news) {
    files.set(name, (async () => {
      const r = await fetch(own(name));
      if (!r.ok) throw new Error(`${name}: ${r.status}`);
      const parts = [], from = r.body.getReader();
      for (;;) {
        const { done, value } = await from.read();
        if (done) break;
        parts.push(value);
        tell(Math.min(1, (got += value.length) / all));
      }
      return new Blob(parts).arrayBuffer();
    })());
  }
  try {
    return await Promise.all(names.map(n => files.get(n)));
  } catch (e) {
    names.forEach(n => files.delete(n));                      // lần sau thử tải lại
    throw e;
  }
}

function ask(w, msg) {
  return new Promise((ok, no) => {
    const id = next++;
    answers.set(id, { ok, no });
    w.postMessage({ ...msg, id });
  });
}

async function start(tell) {
  const [wasm] = await bytes(["ai/ces_worker_bg.wasm"], tell);
  const module = await WebAssembly.compile(wasm);
  const code = URL.createObjectURL(new Blob([await (await fetch(own("ai/look.js"))).text()], { type: "text/javascript" }));
  const n = Math.max(1, Math.min((navigator.deviceMemory ?? 8) <= 4 ? 2 : 4, (navigator.hardwareConcurrency || 2) - 1));
  return Promise.all(Array.from({ length: n }, async () => {
    const w = new Worker(code);
    w.onmessage = ({ data }) => {
      const a = answers.get(data.id);
      answers.delete(data.id);
      data.bad ? a.no(new Error(data.bad)) : a.ok(data.r);
    };
    await new Promise((ok, no) => {
      w.onerror = e => no(new Error(e.message || "không mở được luồng phụ"));
      ask(w, { do: "start", wasm: module }).then(ok, no);
    });
    free.push(w);
    return w;
  }));
}

/// Gọi đủ thợ, phát đồ nghề cho các việc trong `want` ("look", "tone", "skin", cách nhau bằng dấu cách; "" nếu không cần). -> số thợ.
export async function hire(want, tell) {
  team ??= start(tell);
  const all = await team.catch(e => { team = null; throw e; });
  const names = want.split(" ").filter(Boolean);
  await bytes([...new Set(names.flatMap(k => kits[k] ? [] : KITS[k]))], tell);          // tải gộp để thanh tiến trình chạy một lượt
  for (const kit of names) {
    kits[kit] ??= bytes(KITS[kit], tell).then(parts => Promise.all(all.map(w => ask(w, { do: "kit", name: kit, parts }))));
    await kits[kit].catch(e => { delete kits[kit]; throw e; });
  }
  return all.length;
}

/// Giao một việc cho thợ rảnh, hết thợ thì xếp hàng.
async function job(msg) {
  const w = free.pop() ?? await new Promise(ok => queue.push(ok));
  try {
    return await ask(w, msg);
  } finally {
    const wait = queue.shift();
    wait ? wait(w) : free.push(w);
  }
}

/// Chấm một ảnh -> Report::pack.
export const look = (blob, turn) => job({ do: "look", blob, turn });
/// Thiết lập tự động cho một ảnh. edit và kết quả: Edit::pack.
export const tune = (blob, turn, edit, how) => job({ do: "tune", blob, turn, edit, how });
/// Vùng da của một ảnh -> PNG. key: tên để nhớ kết quả giữa các lần mở trang (trình duyệt không cho nhớ thì tìm lại).
export async function skin(key, blob, turn) {
  return await stash(key) ?? stash(key, await job({ do: "skin", blob, turn }));
}
/// FULL AUTO -> { edit, skin }.
export async function full(key, blob, turn, edit) {
  const old = await stash(key);
  if (old) return { edit: await tune(blob, turn, edit, 3), skin: old };
  const r = await job({ do: "full", blob, turn, edit });
  await stash(key, r.skin);
  return r;
}

async function stash(key, blob) {
  try {
    const box = await caches.open("ces-da-1"), at = "https://ces.invalid/" + encodeURIComponent(key);
    if (!blob) return (await box.match(at))?.blob();
    await box.put(at, new Response(blob));
  } catch { /* mở từ file, cửa sổ riêng tư, hết chỗ */ }
  return blob;
}
