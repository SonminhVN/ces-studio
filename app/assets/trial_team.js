// Bài tự thử Nhận dạng cầu thủ (CES_BAI = đường dẫn file này): thư mục là 24 ảnh của một trận.
const rule = t => all(".rule label").find(l => l.textContent.includes(t)).querySelector("input");
const heads = () => all(".cell .pile").length, cells = () => all(".cell").length;
try {
  await until(() => $(".cell"), 30000); await until(loaded, 60000); await until(() => !$(".job em"), 60000); if (await until(() => $(".ingest"), 1500)) await hit("Esc");
  if (!$("[data-id=sift]").classList.contains("open")) { $("[data-id=sift] .pt").click(); await wait(200); } const n0 = cells(); ok(!rule("cầu thủ").checked, "Nhận dạng cầu thủ mặc định tắt"); rule("cầu thủ").click(); await wait(200); ok($("#each") && $("#tight"), "bật: có Chỉ lấy, Mỗi người, Mức tách"); const z = performance.now(); await press("Lọc 24 ảnh"); ok(await until(() => /^Đã lọc/.test(note()), 200000), `${note()} sau ${((performance.now() - z) / 1000).toFixed(0)} giây`); await wait(500);
  const say1 = all(".kinds .hint").map(e => e.textContent).find(t => /cầu thủ, mỗi/.test(t)) || ""; ok(/^\d+ cầu thủ/.test(say1), say1); ok(heads() > 0 && cells() < n0, `lưới gọn lại: ${n0} -> ${cells()} ô, ${heads()} stack`); await shot("cau_thu");
  const most = $(".kinds .most input"); most.value = "6"; most.dispatchEvent(new Event("change", { bubbles: true })); await wait(400); const kept = () => 24 - all(".filters .seg button").find(b => b.textContent.startsWith("Bị loại")).querySelector("em").textContent; ok(kept() === 6, "chỉ lấy 6: còn " + kept() + " ảnh"); await shot("chi_lay"); const each = $("#each"); most.value = ""; most.dispatchEvent(new Event("change", { bubbles: true })); await wait(300); each.value = "1"; each.dispatchEvent(new Event("change", { bubbles: true })); await wait(400); const k1 = kept(); ok(k1 > 0 && k1 < 24, "mỗi người tối đa 1: còn " + k1 + " ảnh"); each.value = "0"; each.dispatchEvent(new Event("change", { bubbles: true })); await wait(300);
  const h1 = heads(), t = $("#tight"); t.value = "2"; t.dispatchEvent(new Event("change", { bubbles: true })); await wait(1500); ok(/^\d+ cầu thủ/.test(all(".kinds .hint").at(-1).textContent), `Tách kỹ: ${h1} -> ${heads()} stack, không phải quét lại`); rule("cầu thủ").click(); await wait(500); ok(heads() === 0 && cells() === n0, "tắt: các stack tan ra, đủ " + cells() + " ô"); rule("cầu thủ").click(); await wait(500); ok(heads() > 0, "bật lại: stack trở lại ngay");
} catch (e) { ok(false, "lỗi " + e + " " + (e.stack || "").slice(0, 300)); }
say("HỎNG " + bad);
say("XONG");
await new Promise(() => {});
