// Bài tự thử Smart Denoise, vùng cháy, phục hồi nét sau crop (CES_BAI = đường dẫn file này). Ảnh đầu tiên phải là ảnh ISO cao.
const part = async id => { if (!$(`[data-id=${id}]`).classList.contains("open")) { $(`[data-id=${id}] .pt`).click(); await wait(200); } };
/// Độ sần: chênh lệch giữa hai điểm liền nhau ở vùng tối.
const rough = () => { const c = $("#stage"), d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; let s = 0, n = 0; for (let i = 0; i < d.length - 8; i += 4) { const a = d[i] + d[i + 1] + d[i + 2], b = d[i + 4] + d[i + 5] + d[i + 6]; if (a < 240 && Math.abs(a - b) < 60) { s += Math.abs(a - b); n++; } } return s / n; };
const says = () => $(".side .smart .hint")?.textContent || "";
const hand = async (el, a, b, h) => { const ev = (t, x, y, to = el) => to.dispatchEvent(new PointerEvent(t, { bubbles: true, cancelable: true, clientX: x, clientY: y, button: 0, pointerId: 1 })); ev("pointerdown", a[0], a[1]); for (let i = 1; i <= 8; i++) { ev("pointermove", a[0] + (b[0] - a[0]) * i / 8, a[1] + (b[1] - a[1]) * i / 8, window); await wait(25); } ev("pointerup", b[0], b[1], window); await wait(300); };
try {
  await until(() => $(".cell"), 30000); await until(loaded, 60000); await until(() => !$(".job em"), 60000); if (await until(() => $(".ingest"), 1500)) await hit("Esc");
  await key("Home"); await hit("D"); await until(() => $("#stage")?.dataset.n, 20000); await still(); await part("detail"); const r0 = rough(), z = performance.now(); await press("Smart Denoise"); ok(await until(() => says().startsWith("✓"), 90000), `khử nhiễu xong sau ${((performance.now() - z) / 1000).toFixed(1)} giây: ${says()}`); await still(); const r1 = rough(); ok(r1 < r0 * .8, `ảnh bớt sần ${r0.toFixed(2)} -> ${r1.toFixed(2)}`); await shot("khu");
  await pull("Mức khử", 80, 0, 6); await still(); ok(Math.abs(rough() - r0) < r0 * .03, "Mức khử 0: như ảnh gốc"); await pull("Mức khử", 0, 90, 6); await still(); ok(rough() < r1 * 1.02, `Mức khử 90: ${rough().toFixed(2)}, không phải chạy lại AI`); const a = rough(); await pull("Vân mịn", 35, 100, 4); await still(); ok(rough() > a * 1.03, "Vân mịn 100: hạt mịn trở lại"); await hit("Ctrl+Z"); await still();
  // vùng cháy
  const m0 = mean(); await pull("Vùng cháy (AI)", 0, 90, 3); await until(() => $(".job em"), 5000); await until(() => !$(".job em"), 60000); await still(); ok(Math.abs(mean() - m0) > .05, `vùng cháy: độ sáng ${m0.toFixed(1)} -> ${mean().toFixed(1)}`); await shot("chay_sang");
  // phục hồi nét sau crop
  await hit("R"); await until(() => $(".grip.cut"), 15000); ok(/Đang tắt/.test($(".toolbox").textContent), "Crop: có mục Phục hồi nét, đang tắt"); await pull("Độ mạnh AI", 0, 70, 3); const g = $(".grip.cut").getBoundingClientRect(), h = $(".grip.cut .h.br").getBoundingClientRect(); await hand($(".grip.cut .h.br"), [h.x + h.width / 2, h.y + h.height / 2], [g.x + g.width * .45, g.y + g.height * .45]); await shot("crop_net"); await hit("Enter"); await wait(900); await until(() => !$(".job em"), 90000); await still(); await hit("R"); await wait(400); const t = $(".toolbox").textContent; ok(/✓ Đã phục hồi nét/.test(t), (t.match(/✓[^.]*\./) || t.match(/Khung[^.]*\./) || ["?"])[0]); await hit("Enter"); await still(); await shot("net");
  // xuất: ảnh to thêm
  await hit("Ctrl+Alt+X"); await wait(500); const px = $(".side dl").textContent.match(/(\d+) × (\d+) px/); ok(+px[1] > 2500, `ảnh xuất ${px[0]}`); ok(await built(), "dựng thử: " + $(".side dl").textContent.slice(0, 160));
  // FULL AUTO tự đặt mức
  await hit("G"); await key("End"); await hit("Ctrl+Alt+U"); await until(() => /^FULL AUTO: 1/.test(note()), 60000); await hit("D"); await still(); ok(+row("Mức khử").querySelector("input").value === 0, "FULL AUTO: ảnh ISO thấp không khử nhiễu"); await hit("Home"); await hit("Right"); await hit("Ctrl+Alt+U"); await until(() => /^FULL AUTO: 1/.test(note()), 60000); await still(); const lv = +row("Mức khử").querySelector("input").value; ok(lv >= 60, "FULL AUTO: ảnh ISO cao khử nhiễu mức " + lv); await hit("G"); await wait(1200); await until(() => $(".job em"), 5000); if (button("Dừng")) { button("Dừng").click(); await until(() => !$(".job em"), 20000); ok(!$(".job em"), "bấm Dừng: thôi chạy"); }
} catch (e) { ok(false, "lỗi " + e + " " + (e.stack || "").slice(0, 300)); }
say("HỎNG " + bad);
say("XONG");
await new Promise(() => {});
