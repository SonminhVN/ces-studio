// Bài tự thử Smart Deflicker (CES_BAI = đường dẫn file này): thư mục là một loạt 6 ảnh, ảnh thứ hai tối đi, ảnh 4 và 5 có sọc.
const says = () => $(".flick .hint")?.textContent || "";
const pics = () => { const c = $("#stage"), d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; let h = 0; for (let i = 0; i < d.length; i += 52) h = (h * 31 + d[i]) >>> 0; return h; };
const order = async v => { const s = $(".flick select"); s.value = v; s.dispatchEvent(new Event("change", { bubbles: true })); await wait(300); };
const values = () => ["Khử nháy", "Đều sáng"].map(n => +row(n).querySelector("input").value);
try {
  await until(() => $(".cell"), 30000); await until(loaded, 60000); await until(() => !$(".job em"), 60000); if (await until(() => $(".ingest"), 1500)) await hit("Esc");
  await key("Home"); await hit("D"); await until(() => $("#stage")?.dataset.n, 20000); await still(); if (!$("[data-id=detail]").classList.contains("open")) { $("[data-id=detail] .pt").click(); await wait(200); }
  ok(await until(() => /^(Không thấy nháy|Nháy đèn)/.test(says()), 60000), "mở ảnh là tự dò: " + says()); ok(/^Không thấy/.test(says()), "ảnh 1 không nháy"); await hit("Right"); await still(); ok(/tối hơn loạt 0\.[56]/.test(says()), "ảnh 2: " + says()); await shot("nhay");
  const m0 = mean(); await order("burst"); ok(await until(() => /đã khử/.test(note()), 60000), "khử cả loạt: " + note()); await still(); ok(mean() > m0 * 1.12 && values()[0] === 100, `ảnh 2 sáng lên ${m0 | 0} -> ${mean() | 0}, mức ${values()[0]}`); ok(says().startsWith("✓ Đã khử"), says()); await shot("khu_nhay");
  await hit("Home"); await still(); ok(values()[0] === 0, "ảnh không nháy: để nguyên"); const p0 = pics(); $(".flick input[type=checkbox]").click(); await wait(300); await still(); ok(values().join() === "100,60" && /Chỉ cân sáng đều/.test(says()), "bật ô: " + values() + ", " + says()); ok(pics() !== p0, "Đều sáng 60: ảnh đổi"); await pull("Đều sáng", 60, 100, 3); await still(); $(".flick input[type=checkbox]").click(); await wait(300); await still(); ok(pics() === p0, "tắt ô: như ban đầu");
  await hit("Right"); await hit("Right"); await hit("Right"); await still(); ok(/có sọc/.test(says()), "ảnh 4: " + says()); await hit("Ctrl+Z"); await still(); const b = pics(); await pull("Khử nháy", 0, 100, 3); await still(); ok(pics() !== b && says().startsWith("✓"), "kéo thanh Khử nháy: ảnh đổi");
  await hit("G"); await key("Home"); await hit("Ctrl+A"); await hit("Ctrl+Alt+U"); ok(await until(() => /^FULL AUTO: 6/.test(note()), 120000), "FULL AUTO cả loạt: " + note()); await hit("Right"); await hit("D"); await still(); ok(values()[0] === 100, "FULL AUTO tự khử nháy ảnh 2");
  await hit("Ctrl+Alt+X"); await wait(500); $(".side dl .tiny").click(); ok(await until(() => /MB|KB/.test($(".side dl").textContent), 60000), "dựng ảnh xuất");
} catch (e) { ok(false, "lỗi " + e + " " + (e.stack || "").slice(0, 300)); }
say("HỎNG " + bad);
say("XONG");
await new Promise(() => {});
