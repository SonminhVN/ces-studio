// Luồng phụ: phần sau của file này được dung.sh nối vào sau mã wasm-bindgen của crate ces_worker.
const STRIP = 256; // đọc ảnh theo từng dải bấy nhiêu dòng, không giữ cả ảnh lớn
const TURN = { // mã xoay EXIF -> ma trận, w và h là cỡ ảnh chưa xoay
  3: (w, h) => [-1, 0, 0, -1, w, h], 6: (w, h) => [0, 1, -1, 0, h, 0], 8: (w, h) => [0, -1, 1, 0, 0, w],
};
let judge;

async function look(blob, turn) {
  const pic = await createImageBitmap(blob);
  const [w, h] = turn >= 5 ? [pic.height, pic.width] : [pic.width, pic.height];
  const m = (TURN[turn] || (() => [1, 0, 0, 1, 0, 0]))(pic.width, pic.height);
  const pen = new OffscreenCanvas(w, STRIP).getContext("2d", { willReadFrequently: true });
  judge.begin(w, h);
  for (let y = 0; y < h; y += STRIP) {
    pen.setTransform(m[0], m[1], m[2], m[3], m[4], m[5] - y);
    pen.drawImage(pic, 0, 0);
    judge.rows(new Uint8Array(pen.getImageData(0, 0, w, Math.min(STRIP, h - y)).data.buffer));
  }
  pic.close();
  return judge.done();
}

self.onmessage = async ({ data }) => {
  try {
    if (data.parts) {
      const [wasm, ...nets] = data.parts;
      wasm_bindgen.initSync({ module: wasm });
      judge = new wasm_bindgen.Judge(...nets.map(n => new Uint8Array(n)));
      return postMessage({ ready: true });
    }
    const r = await look(data.blob, data.turn);
    postMessage({ id: data.id, r }, [r.buffer]);
  } catch (e) {
    postMessage({ id: data.id, bad: String(e) });
  }
};
