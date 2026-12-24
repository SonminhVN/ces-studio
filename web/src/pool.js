// Đội luồng phụ chạy AI (web/ai). Mỗi luồng một ảnh; mô hình tải một lần, dùng chung cho cả đội.
import { own } from "./own.js";

const FILES = [["ai/ces_worker_bg.wasm", 2.6e6], ["ai/yolox_nano.onnx", 3.7e6], ["ai/face_detection_yunet.onnx", 0.3e6], ["ai/pose_mediapipe.onnx", 5.6e6]];
let hired = null, next = 1;
const free = [], queue = [], jobs = new Map();

async function bytes(name, tell) {
  const r = await fetch(own(name));
  if (!r.ok) throw new Error(`${name}: ${r.status}`);
  const parts = [], from = r.body.getReader();
  for (;;) {
    const { done, value } = await from.read();
    if (done) break;
    parts.push(value);
    tell(value.length);
  }
  return new Blob(parts).arrayBuffer();
}

function give() {
  while (free.length && queue.length) {
    const w = free.pop(), job = queue.shift();
    jobs.set(job.id, job);
    w.postMessage({ id: job.id, blob: job.blob, turn: job.turn });
  }
}

/// Tải AI và gọi đủ người. tell(phần đã tải 0..1). -> số luồng.
export function hire(tell) {
  hired ??= (async () => {
    const all = FILES.reduce((s, f) => s + f[1], 0);
    let got = 0;
    const step = n => tell(Math.min(1, (got += n) / all));
    const [wasm, ...nets] = await Promise.all(FILES.map(f => bytes(f[0], step)));
    const parts = [await WebAssembly.compile(wasm), ...nets];
    const code = URL.createObjectURL(new Blob([await (await fetch(own("ai/look.js"))).text()], { type: "text/javascript" }));
    const small = (navigator.deviceMemory ?? 8) <= 4;
    const n = Math.max(1, Math.min(small ? 2 : 4, (navigator.hardwareConcurrency || 2) - 1));
    await Promise.all(Array.from({ length: n }, () => new Promise((ok, no) => {
      const w = new Worker(code);
      w.onerror = e => no(new Error(e.message || "không mở được luồng phụ"));
      w.onmessage = ({ data }) => {
        if (data.ready) { free.push(w); return ok(); }
        const job = jobs.get(data.id);
        if (!job) return no(new Error(data.bad));
        jobs.delete(data.id);
        free.push(w);
        data.bad ? job.no(new Error(data.bad)) : job.ok(data.r);
        give();
      };
      w.postMessage({ parts });
    })));
    return n;
  })();
  hired.catch(() => { hired = null; });
  return hired;
}

/// Chấm một ảnh -> Float32Array (Report::pack).
export function look(blob, turn) {
  return new Promise((ok, no) => {
    queue.push({ id: next++, blob, turn, ok, no });
    give();
  });
}
