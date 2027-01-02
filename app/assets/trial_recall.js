// Bài tự thử nhớ tiêu chí lọc (CES_BAI = đường dẫn file này). Chạy bốn lần với cùng một kho: thư mục A, lại A (phải y như lúc đóng), thư mục B chưa lọc lần nào
// (dùng các ô tích gần nhất, phần cầu thủ tắt), lại A. Dòng KQ của ba lần mở A phải giống nhau. Lần thứ năm không kèm thư mục: hình sói, rồi đổi A, B, A trong một lần mở app.
const rule = t => all(".rule label").find(l => l.textContent.includes(t))?.querySelector("input"), seg = t => all(".filters .seg button").find(b => b.textContent.startsWith(t)), n = t => +seg(t).querySelector("em").textContent;
const names = async t => { seg(t).click(); await wait(400); return all(".cell .foot").map(e => e.textContent.trim()); };
const kq = async () => { const r = JSON.stringify({ tick: all(".rule input").map(i => +i.checked).join(""), most: $(".kinds .most input")?.value, bo: n("Bị loại"), con: n("Chưa xem"), ten: (await names("Bị loại")).join() }); seg("Tất cả").click(); await wait(300); return r; };
const go = async t => { if ($(".cell")) { await hit("Ctrl+W"); await until(() => $(".hello"), 5000); } (await until(() => all(".recent button").find(b => b.textContent.trim().startsWith(t)), 5000)).click(); await until(() => $(".cell"), 20000); await quiet(); if (await until(() => $(".ingest"), 800)) await hit("Esc"); if (!$("[data-id=sift]").classList.contains("open")) $("[data-id=sift] .pt").click(); await wait(1500); };
const solo = async () => {
  const w = $(".hello .wolf"); await until(() => w.complete && w.naturalWidth); const r = w.getBoundingClientRect(); ok(r.height > 200 && Math.abs(r.width / r.height - w.naturalWidth / w.naturalHeight) < .02, `hình sói ở màn hình chào: ${Math.round(r.width)} x ${Math.round(r.height)}`); await shot("chao");
  await go("A"); const b = $("button.wolf").getBoundingClientRect(); ok(b.width === 34 && b.height === 34, `nút trợ lý: ${b.width} x ${b.height}`); await hit("F2", 900); { const i = $(".helper .talk .wolf"), r = i?.getBoundingClientRect(); ok(r && r.height === 150 && Math.abs(r.width / r.height - i.naturalWidth / i.naturalHeight) < .02, `hình sói trong trợ lý: ${Math.round(r?.width)} x ${Math.round(r?.height)}`); } await shot("tro_ly"); await hit("Esc", 400); if ($(".helper")) $("button.wolf").click(); await wait(300);
  const a1 = await kq(); await go("B"); rule("Không có mặt").click(); rule("Nhắm mắt").click(); await wait(300); await go("A"); ok(await kq() === a1, "A, B (đổi ô tích), A: y như trước");
  rule("Nhắm mắt").click(); await wait(300); const a2 = await kq(); ok(a2 !== a1, "bỏ một ô ở A: kết quả đổi"); await go("A"); ok(await kq() === a2, "đóng rồi mở lại A ngay: giữ ô vừa đổi"); rule("Nhắm mắt").click(); await wait(300); ok(await kq() === a1, "tích lại: về như đầu");
};
try {
  if (await until(() => $(".hello .wolf") && !$(".cell"), 1500)) await solo(); else {
  await until(() => $(".cell"), 30000); await until(loaded, 60000); await quiet(); if (await until(() => $(".ingest"), 1500)) await hit("Esc");
  if (!$("[data-id=sift]").classList.contains("open")) { $("[data-id=sift] .pt").click(); await wait(300); }
  const dir = $(".folder").textContent.trim(), fresh = n("Bị loại") === 0;
  if (dir === "B") {
    ok(rule("Nhắm mắt").checked && rule("Trùng").checked && !rule("Không có mặt").checked, "thư mục mới: dùng các ô tích vừa dùng gần nhất"); ok(!rule("cầu thủ").checked, "thư mục mới: Nhận dạng cầu thủ tắt");
    // đang hiện Chưa xem: đánh dấu xong thì ảnh rời khỏi dãy, phải đi tiếp từ chỗ của nó
    const list = await names("Chưa xem"), at = t => list.findIndex(x => x.includes(t)), here = () => at(name()); ok(list.length > 9, `Chưa xem: ${list.length} ảnh`);
    all(".cell")[2].click(); await wait(200); await hit("T"); await hit("Right"); ok(here() === 3, `lưới: Tag ảnh 3 rồi →: ảnh ${here() + 1}`);
    await hit("Space"); await until(() => $(".loupe"), 4000); await hit("T"); ok(here() === 4, `xem lớn: T ở ảnh 4, sang ảnh ${here() + 1}`); await hit("X"); ok(here() === 5, `X ở ảnh 5, sang ảnh ${here() + 1}`);
    await hit("T"); await hit("Left"); ok(here() === 1, `T ở ảnh 6, sang ảnh 7; ← về ảnh ${here() + 1} (ảnh 3 tới 6 đã rời dãy)`);
    await hit("End"); const end = here(); await hit("T"); ok(end === list.length - 1 && here() === end - 1, `T ở ảnh cuối: về ảnh liền trước, ${here() + 1}`);
    await hit("Home"); ok(here() === 0, "Home: ảnh đầu"); await hit("3"); ok(here() === 1, "chấm sao (ảnh vẫn ở trong dãy): sang ảnh kế");
  } else {
    if (fresh) {
      for (const t of ["Nhắm mắt", "Trùng", "cầu thủ"]) { ok(!rule(t).checked, t + ": mặc định tắt"); rule(t).click(); await wait(200); }
      await press(`Lọc ${total()} ảnh`); await until(() => /^Đã lọc/.test(note()), 200000); const most = $(".kinds .most input"); most.value = "6"; most.dispatchEvent(new Event("change", { bubbles: true })); await wait(600);
    } else await until(() => all(".kinds .hint").some(e => /cầu thủ, mỗi/.test(e.textContent)), 8000);
    await wait(800);
    say("KQ " + JSON.stringify({ tick: all(".rule input").map(i => +i.checked).join(""), most: $(".kinds .most input")?.value, bo: n("Bị loại"), con: n("Chưa xem"), stack: all(".cell .pile").length, ten: (await names("Bị loại")).join() }));
    await shot("loc_" + Date.now() % 1e6); seg("Tất cả").click();
  }
  await wait(3500); // đợi ghi sổ
  }
} catch (e) { ok(false, "lỗi " + e + " " + (e.stack || "").slice(0, 300)); }
say("HỎNG " + bad);
say("XONG");
await new Promise(() => {});
