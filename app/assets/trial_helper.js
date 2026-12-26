// Bài tự thử trợ lý, Learn, sách hướng dẫn, Cài đặt (CES_BAI = đường dẫn file này): thư mục là 24 ảnh của một trận.
const wins = () => all(".helper .said:not(.mine):not(.dots)"), last = () => wins().at(-1), words = () => last()?.querySelector("div")?.textContent || "";
const field = () => $(".helper > input"), type = (el, v) => { el.value = v; el.dispatchEvent(new Event("input", { bubbles: true })); };
async function ask(t, ms = 6000) {
  const n = wins().length; type(field(), t); field().dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
  await until(() => wins().length > n, ms); await wait(250); return words();
}
const idle = () => until(() => !$(".helper .dots"), 240000), click = t => { const b = [...last().querySelectorAll("button")].find(b => b.textContent.startsWith(t)); b?.click(); return !!b; };
const kept = () => shotsLeft(), shotsLeft = () => 24 - +(all(".filters .seg button").find(b => b.textContent.startsWith("Bị loại"))?.querySelector("em")?.textContent || 0);
try {
  await until(() => $(".cell"), 30000); await until(loaded, 60000); await until(() => !$(".job em"), 60000); if (await until(() => $(".ingest"), 1500)) await hit("Esc");
  // trợ lý
  await hit("F2"); ok(await until(() => $(".helper .wolf") && wins().length === 1, 4000), "F2 mở trợ lý, có lời chào"); await shot("tro_ly");
  await hit("Ctrl+A"); field().focus(); let t = await ask("tăng sáng 0.3 tất cả ảnh"); ok(/Exposure.*\+0\.30.*24 ảnh/.test(t), t); ok(click("Hoàn tác"), "có nút Hoàn tác"); await wait(300); ok(/hoàn tác/i.test(words()), words());
  t = await ask("làm sao để xuất ảnh"); ok(last().querySelectorAll("button").length > 0 && t.length > 30, "hỏi cách làm: " + t.slice(0, 70));
  t = await ask("khử nháy đèn là gì"); ok(/nháy/i.test(t), "hỏi là gì: " + t.slice(0, 70));
  t = await ask("cầu thủ chọn ở đâu"); ok(await until(() => $("#lit") && !$(".helper"), 4000), "hỏi ở đâu: chỉ tận nơi, trợ lý thu lại"); await wait(500); ok(!$("#lit").classList.contains("none"), "vùng sáng đúng chỗ"); await shot("chi_cho"); await hit("Enter"); ok(await until(() => $(".helper") && !$("#lit"), 3000), "xem xong thì trợ lý mở lại");
  t = await ask("xuất ảnh đã tag"); ok(/Chưa có ảnh nào được Tag/.test(t), t.slice(0, 60)); t = await ask("gắn tag tất cả ảnh"); ok(/Đã Tag 24 ảnh/.test(t), t); t = await ask("xuất ảnh đã tag"); ok(/Xuất 24 ảnh/.test(t) && !$(".job i"), "xuất phải hỏi: " + t.slice(0, 90)); ok(click("Thôi"), "bấm Thôi thì không xuất"); await wait(400); ok(!/Đã xuất/.test(note()), "không tự xuất"); t = await ask("bỏ tag tất cả ảnh"); const had = wins().length; ok(/Ý bạn/.test(t) && click("Tag"), "câu mơ hồ thì hỏi lại: " + [...last().querySelectorAll("button")].map(b => b.textContent).join(", ")); await until(() => wins().length > had, 4000); await wait(300); ok(/bỏ Tag 24/.test(words()), "chọn đúng ý thì làm: " + words()); t = await ask("bỏ tag tất cả ảnh"); ok(/bỏ Tag 24/.test(t), "lần sau nhớ luôn: " + t);
  t = await ask("con mèo nhà tôi hôm nay ăn gì"); ok(/chưa hiểu|Ý bạn/.test(t), "ngoài phạm vi: " + t.slice(0, 60));
  t = await ask("lọc 6 tấm đẹp nhất, mỗi người 2 tấm, chỉnh màu, da trắng, không cháy sáng"); ok(/1\..*2\..*3\./s.test(t) && /6 ảnh/.test(t), "đưa kế hoạch: " + t.slice(0, 160)); await shot("ke_hoach");
  t = await ask("8 tấm thôi"); ok(/8 ảnh/.test(t), "sửa kế hoạch: " + t.slice(0, 120)); const z = performance.now(); ok(click("Làm luôn"), "bấm Làm luôn"); await until(() => /Xong hết|dừng ở đây/.test(words()), 400000); await wait(300);
  ok(/Xong hết/.test(words()), `${words().slice(0, 130)} sau ${((performance.now() - z) / 1000).toFixed(0)} giây`); ok(all(".cell.on, .cell.now").length > 0 && kept() <= 8, "còn " + kept() + " ảnh, đang chọn sẵn"); await shot("xong_ke_hoach"); ok(!/Đã xuất/.test(note()), "kế hoạch không tự xuất");
  field().dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })); ok(await until(() => !$(".helper"), 2000), "Esc đóng trợ lý");
  // mắt nhắm
  const rule = r => $(`[data-rule=${r}] input`); ok(rule("eyes") && !rule("eyes").checked, "Nhắm mắt: có tiêu chí, mặc định tắt"); rule("eyes").click(); await wait(300); const go = all("[data-id=sift] button.wide").find(b => /^Lọc \d/.test(b.textContent)); go?.click(); await until(() => !$(".job i"), 200000); await wait(400); ok(all(".rule.sub2").length === 2, "bật thì có Xét mắt nhắm, Bỏ qua mặt đang biểu cảm: " + note()); rule("eyes").click(); await wait(300);
  // Learn: mọi bài, mọi chỗ trợ lý chỉ đều có thật
  const names = () => all(".lesson b").map(b => b.textContent), miss = []; $(".burger").click(); await wait(250); $("[data-act=learn] .line").click(); await until(() => $(".lesson"), 3000); await shot("learn"); const list = names(); ok(list.length === 7, "Learn có " + (list.length - 1) + " bài");
  for (const [i, n] of list.entries()) {
    all(".lesson")[i].click(); await until(() => $("#lit"), 3000);
    for (let k = 0; k < 90 && $("#coach"); k++) { await wait(380); if ($("#lit").classList.contains("none")) miss.push(n + ": " + $("#coach b").textContent); if (i === 1 && k === 5) await shot("bai_develop"); await hit("Enter"); await wait(60); }
    await until(() => $(".lesson"), 3000);
  }
  ok(!miss.length, "chỗ không thấy: " + (miss.join("; ") || "không có")); ok(all(".lesson em").every(e => /đã xem/.test(e.textContent)), "bài nào xem hết thì có dấu đã xem"); await hit("Esc");
  // sách
  await hit("F1"); ok(await until(() => $(".book article"), 3000), "F1 mở sách hướng dẫn"); type($(".book nav input"), "lightroom"); await wait(250); ok(all(".book nav .line").length > 0 && all(".book nav .line").length < 12, "tìm lightroom: " + all(".book nav .line").length + " mục"); all(".book nav .line").find(b => /Preset Lightroom/.test(b.textContent)).click(); await wait(250); ok(/xmp/.test($(".book article").textContent), "mở đúng mục"); await shot("sach"); await hit("Esc");
  // cài đặt
  await hit("Ctrl+,"); ok(await until(() => $(".prefs"), 3000), "Ctrl+, mở Cài đặt"); const sides = [];
  for (const b of all(".prefs .seg button")) { b.click(); await wait(300); await shot("cai_" + sides.length); sides.push(all(".prefs .field").length); } ok(sides.every(n => n > 2), "mỗi thẻ có mục: " + sides.join(" "));
  all(".prefs .seg button")[2].click(); await wait(200); const pick = (l, v) => { const s = $(`.prefs [aria-label="${l}"]`); s.value = v; s.dispatchEvent(new Event("change", { bubbles: true })); }; const w0 = innerWidth; pick("Cỡ giao diện", "125"); await wait(600); ok(innerWidth < w0, `cỡ 125 %: ${w0} -> ${innerWidth}`); pick("Cỡ giao diện", "100"); await wait(500); ok(innerWidth === w0, "về 100 %");
  pick("Nền quanh ảnh", "#808080"); await wait(200); ok(getComputedStyle(document.documentElement).getPropertyValue("--ground").trim() === "#808080", "đổi nền quanh ảnh"); pick("Nền quanh ảnh", ""); await hit("Esc");
  await hit("Ctrl+F11"); ok(await until(() => /màn hình thứ hai/.test(note()), 6000), "cửa sổ thứ hai: " + note()); await wait(1200); await shot("man_hai"); await key?.("ArrowRight"); await wait(800); await hit("Ctrl+F11"); await wait(900);
  $(".burger").click(); await wait(250); ok(!$("[data-act=second] .on"), "đóng cửa sổ thứ hai"); $("[data-act=about] .line").click(); ok(await until(() => $(".legal"), 3000), "Về CES Studio có giấy phép"); await hit("Esc");
} catch (e) { ok(false, "lỗi " + e + " " + (e.stack || "").slice(0, 300)); }
say("HỎNG " + bad);
say("XONG");
await new Promise(() => {});
