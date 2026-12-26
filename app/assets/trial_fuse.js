// Bài tự thử Photo Merge (CES_BAI = đường dẫn file này): thư mục có B1-3 (cùng khung, khác phơi sáng) và P1-6 (3 góc x 2 phơi sáng).
const cells = () => all(".cell"), named = n => cells().find(c => c.textContent.includes(n));
const pickOnly = async names => { for (const [i, n] of names.entries()) { named(n).dispatchEvent(new MouseEvent("mousedown", { bubbles: true, button: 0, ctrlKey: i > 0 })); named(n).dispatchEvent(new MouseEvent("click", { bubbles: true, button: 0, ctrlKey: i > 0 })); await wait(60); } };
const seenBox = () => $(".fuse .scene img")?.naturalWidth > 100 && !$(".fuse .scene.busy");
const set = (label, v) => { const s = $(`.fuse select[aria-label="${label}"]`); s.value = v; s.dispatchEvent(new Event("change", { bubbles: true })); };
try {
  await until(() => $(".cell"), 30000); await until(loaded, 60000); await until(() => !$(".job em"), 60000); if (await until(() => $(".ingest"), 1500)) await hit("Esc");
  await pickOnly(["B1"]); await hit("Ctrl+H"); ok(!$(".fuse") && /2 ảnh/.test(note()), "một ảnh thì không mở: " + note());
  await pickOnly(["B1", "B2", "B3"]); await hit("Ctrl+H"); ok(await until(seenBox, 20000), "HDR: có bản xem trước " + $(".fuse .scene img")?.naturalWidth); await shot("hdr"); set("Khử bóng ma", "2"); await wait(150); ok(await until(seenBox, 20000), "đổi khử bóng ma: xem trước lại"); button("Ghép", $(".fuse"))?.click(); [...all(".fuse footer button")].at(-1)?.click(); ok(await until(() => /^Đã ghép HDR/.test(note()), 60000), note()); ok(await until(() => named("B1-HDR"), 5000), "ảnh ghép hiện trong lưới"); await shot("hdr_xong");
  await pickOnly(["P1", "P2", "P3", "P4", "P5", "P6"]); $(".burger").click(); await wait(200); const m = all("button").find(b => /^HDR Panorama/.test(b.textContent.trim())); ok(m, "menu có HDR Panorama"); m.click(); ok(await until(seenBox, 30000), "HDR Panorama: tự đoán được số tấm mỗi bộ, xem trước " + $(".fuse .scene img")?.naturalWidth + "x" + $(".fuse .scene img")?.naturalHeight + ($(".fuse [role=alert]")?.textContent || "")); await shot("hdr_pano"); [...all(".fuse footer button")].at(-1).click(); ok(await until(() => /^Đã ghép HDR Pano/.test(note()), 90000), note());
  await pickOnly(["P1", "P3", "P5"]); await hit("D"); await wait(400); await hit("Ctrl+M"); ok(await until(seenBox, 30000), "Develop, Ctrl+M: Panorama"); set("Kiểu chiếu", "1"); await wait(150); ok(await until(seenBox, 30000), "chiếu phẳng"); await shot("pano"); [...all(".fuse footer button")].at(-1).click(); ok(await until(() => /^Đã ghép Panorama/.test(note()), 60000), note()); await hit("G"); await wait(400);
  await pickOnly(["B1", "P1"]); await hit("Ctrl+H"); ok(await until(() => $(".fuse [role=alert]"), 20000) && [...all(".fuse footer button")].at(-1).disabled, "hai ảnh khác khung hình: " + $(".fuse [role=alert]")?.textContent); await hit("Esc"); ok(!$(".fuse"), "Esc đóng hộp");
} catch (e) { ok(false, "lỗi " + e + " " + (e.stack || "").slice(0, 300)); }
say("HỎNG " + bad);
say("XONG");
await new Promise(() => {});
