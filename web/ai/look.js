// Luồng phụ: phần sau của file này được dung.sh nối vào sau mã wasm-bindgen của crate ces_worker.
const STRIP = 256; // đọc ảnh theo từng dải bấy nhiêu dòng, không giữ cả ảnh lớn
const TURN = { // mã xoay EXIF -> ma trận, w và h là cỡ ảnh chưa xoay
  3: (w, h) => [-1, 0, 0, -1, w, h], 6: (w, h) => [0, 1, -1, 0, h, 0], 8: (w, h) => [0, -1, 1, 0, 0, w],
};
let hand;

/// Đưa ảnh vào wasm theo từng dải.
async function feed(blob, turn, job) {
  const pic = await createImageBitmap(blob);
  const [w, h] = turn >= 5 ? [pic.height, pic.width] : [pic.width, pic.height];
  const m = (TURN[turn] || (() => [1, 0, 0, 1, 0, 0]))(pic.width, pic.height);
  const pen = new OffscreenCanvas(w, STRIP).getContext("2d", { willReadFrequently: true });
  hand.begin(w, h, job);
  for (let y = 0; y < h; y += STRIP) {
    pen.setTransform(m[0], m[1], m[2], m[3], m[4], m[5] - y);
    pen.drawImage(pic, 0, 0);
    hand.rows(new Uint8Array(pen.getImageData(0, 0, w, Math.min(STRIP, h - y)).data.buffer));
  }
  pic.close();
}

/// Vùng da thành file PNG: gần như toàn màu đen nên rất gọn, giữ được cho hàng trăm ảnh.
async function area() {
  const [w, h] = hand.skin(), c = new OffscreenCanvas(w, h);
  c.getContext("2d").putImageData(new ImageData(new Uint8ClampedArray(hand.area().buffer), w, h), 0, 0);
  return c.convertToBlob({ type: "image/png" });
}

const DO = {
  start: ({ wasm }) => { wasm_bindgen.initSync({ module: wasm }); hand = new wasm_bindgen.Hand(); },
  kit: ({ name, parts }) => hand["kit_" + name](...parts.map(p => new Uint8Array(p))),
  look: async ({ blob, turn }) => { await feed(blob, turn, "look"); return hand.look(); },
  tune: async ({ blob, turn, edit, how }) => { await feed(blob, turn, "tune"); return hand.tune(edit, how); },
  skin: async ({ blob, turn }) => { await feed(blob, turn, "skin"); return area(); },
  full: async ({ blob, turn, edit }) => { await feed(blob, turn, "full"); return { edit: hand.tune(edit, 3), skin: await area() }; },
};

// Mỗi lúc một việc: các bước của một ảnh không được xen vào ảnh khác.
let line = Promise.resolve();
self.onmessage = ({ data }) => {
  line = line.then(async () => {
    try {
      const r = await DO[data.do](data);
      postMessage({ id: data.id, r }, r?.buffer ? [r.buffer] : []);
    } catch (e) {
      postMessage({ id: data.id, bad: String(e) });
    }
  });
};
