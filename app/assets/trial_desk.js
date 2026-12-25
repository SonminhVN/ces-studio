// Bài tự thử của giao diện máy tính, chạy trong app (trial.rs). Mở app kèm một thư mục có ít nhất 12 ảnh.
let bad = 0;
const say = s => { console.log("CES " + s); dioxus.send(s); };
const ok = (c, s) => { bad += !c; say((c ? "OK   " : "FAIL ") + s); return c; };
const shot = async n => { say("CHỤP " + n); await wait(1500); };
const all = s => [...document.querySelectorAll(s)], button = t => all("button").find(b => b.textContent.trim().startsWith(t) && !b.disabled);
const until = async (f, ms = 60000) => { const z = performance.now() + ms; let v; while (!(v = f()) && performance.now() < z) await wait(ms < 3000 ? 4 : 30); return v; };
const note = () => $(".job span")?.textContent || "", quiet = () => until(() => !$(".job em") && !$(".job i"), 600000);
const key = async (k, o = {}) => { (document.activeElement || document.body).dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true, ...o })); await wait(160); };
const press = async t => { const b = await until(() => button(t), 8000); if (!b) { ok(false, "không thấy nút " + t); return; } b.click(); await wait(250); };
const name = () => $(".side h3")?.firstChild?.textContent, total = () => +($(".tools .count")?.textContent.match(/(\d+) ảnh/) || [])[1];
const mean = () => { const c = $("#stage"), d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; let s = 0; for (let i = 0; i < d.length; i += 40) s += d[i] + d[i + 1] + d[i + 2]; return s / d.length * 40 / 3; };
const frame = async (ms = 20000) => { const n = $("#stage")?.dataset.n; return until(() => $("#stage")?.dataset.n !== n, ms); };
const still = async () => { await frame(2500); let n, i = 0; do { n = $("#stage")?.dataset.n; await wait(400); } while (n !== $("#stage")?.dataset.n && i++ < 20); };
const row = t => all(".row").find(r => r.querySelector("span").textContent === t);
const pull = async (t, from, to, steps = 12) => { const i = row(t).querySelector("input"), lag = []; for (let k = 1; k <= steps; k++) { const n = $("#stage").dataset.n, z = performance.now(); i.value = from + (to - from) * k / steps; i.dispatchEvent(new Event("input", { bubbles: true })); await until(() => $("#stage").dataset.n !== n, 1500); lag.push(performance.now() - z); } i.dispatchEvent(new Event("change", { bubbles: true })); lag.sort((a, b) => a - b); return Math.round(lag[lag.length >> 1]); };
const cost = async () => (await fetch("/ces/ms/" + Math.random())).text();
const loaded = () => all(".cell img").every(i => i.complete && i.naturalWidth);

try {
  const t0 = performance.now();
  say("MÁY " + navigator.userAgent);
  await until(() => $(".cell"), 30000); say(`     thấy lưới sau ${Math.round(performance.now() - t0)} ms, ${total()} ảnh`);
  await until(loaded, 60000); say(`     đủ hình trong tầm mắt sau ${Math.round(performance.now() - t0)} ms`);
  const n = total(), count = i => +all(".rail .line em")[i].textContent, again = count(4) > 0;      // 4: Đã chỉnh, 7: ba sao trở lên
  if (again) {
    ok(count(4) >= 4 && count(7) >= 1, `mở lại thư mục: ${count(4)} ảnh đã chỉnh, ${count(7)} ảnh có sao`); all(".rail .line")[4].click(); await wait(400); all(".cell")[0].click(); await wait(200); await key("d"); await still(); ok(all(".rail .line").some(l => l.textContent === "Lần trước") && !all(".row output").every(o => o.textContent === "0"), "chỉnh sửa lần trước còn nguyên trên các thanh");
    ok(/^[1-9]\d* ảnh/.test(all(".side .line em")[0].textContent), "thói quen AI đã học còn: " + all(".side .line em")[0].textContent); await shot("mo_lai");
  } else {
    ok(n >= 12, `${n} ảnh trong thư mục`); await shot("luoi");
    ok(all(".cell").length < Math.min(n + 1, 160), `lưới chỉ vẽ ${all(".cell").length} ô`);
    const g = $("#grid"); g.scrollTop = g.scrollHeight; await wait(400); const t1 = performance.now(); await until(() => all(".cell").length && loaded(), 60000); ok(loaded(), `cuộn tới cuối: đủ hình sau ${Math.round(performance.now() - t1)} ms`);
    g.scrollTop = 0; await wait(300);
    await until(() => !/ 0 \//.test($(".job em")?.textContent), 60000); say(`     đọc xong giờ chụp của cả thư mục sau ${Math.round(performance.now() - t0)} ms`); if (n <= 200) await quiet(); say(`     ${n > 200 ? "chưa chờ hết ảnh nhỏ," : "mọi ảnh nhỏ xong"} sau ${Math.round(performance.now() - t0)} ms từ lúc mở`);
    ok(document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight, "không tràn khung");
    const a = name(); await key("ArrowRight"); const b = name(); await key("ArrowDown"); ok(a !== b && b !== name(), `phím mũi tên: ${a} -> ${b} -> ${name()}`); await key("Home"); ok(name() === a, "Home về ảnh đầu");
    await key("t"); ok($(".cell.now.tag"), "T: Tag"); await key("3"); await key("7"); ok($(".cell.now .foot em")?.textContent === "★★★" && $(".cell.now .dot"), "3: ba sao, 7: nhãn màu"); await key("ArrowRight"); await key("x"); ok($(".cell.now.reject"), "X: loại"); await key("x"); ok(!$(".cell.now.reject"), "X lần nữa: lấy lại");
    await key("Home"); all(".cell")[3].dispatchEvent(new MouseEvent("click", { bubbles: true, shiftKey: true })); await wait(200); ok(all(".cell.picked").length === 4 && /^4 ảnh/.test($(".bar .count").textContent), "Shift + bấm: chọn dải 4 ảnh");
    let t = performance.now(); await key("U", { ctrlKey: true, shiftKey: true }); await until(() => /^FULL AUTO: 4/.test(note()), 200000); ok(all(".cell.picked .foot b").length === 4, `FULL AUTO: ${Math.round((performance.now() - t) / 4)} ms mỗi ảnh`); await wait(700); await until(() => !/tìm da/.test($(".job em")?.textContent || ""), 200000); say(`     cả tìm da: ${Math.round((performance.now() - t) / 4)} ms mỗi ảnh`); await until(loaded); await shot("full_auto");
    await key("Home"); await key("c", { ctrlKey: true }); await key("End"); await key("v", { ctrlKey: true }); await wait(500); ok($(".cell.now .foot b"), "chép, dán thiết lập");
    await key("Home"); await key(" "); await until(() => all(".loupe .zoom img").length >= 2, 8000); ok(all(".loupe .zoom img").some(i => i.src.includes("/v/")), "Space: xem lớn"); await wait(400); await shot("xem");
    const el = $(".loupe .zoom"), r = el.getBoundingClientRect(), at = (k, x, y) => (k === "pointerdown" ? el : window).dispatchEvent(new PointerEvent(k, { bubbles: true, cancelable: true, clientX: x, clientY: y, button: 0 }));
    at("pointerdown", r.left + r.width * .3, r.top + r.height * .4); at("pointerup", r.left + r.width * .3, r.top + r.height * .4); t = performance.now(); await wait(300); const z = zoom.s; await until(() => all(".loupe .zoom img").some(i => i.src.includes("/f/") && i.complete && i.naturalWidth), 30000);
    const r2 = el.getBoundingClientRect(); ok(z > 1.4 && Math.abs(r2.left + r2.width * .3 - r.left - r.width * .3) < 3, `bấm để xem 100 %: phóng ${z.toFixed(2)} lần đúng chỗ bấm, đủ nét sau ${Math.round(performance.now() - t)} ms`); await shot("phong_to"); at("pointerdown", 400, 300); at("pointerup", 400, 300); await wait(300); ok(zoom.s === 1, "bấm lần nữa: thu về");
    const v0 = name(); await key("t"); await wait(200); ok(name() !== v0, "đang xem lớn, T xong sang ảnh kế"); t = performance.now(); for (let i = 0; i < 6; i++) { const m = name(); await key("ArrowRight"); await until(() => all(".loupe .zoom img").some(i => i.src.includes("/v/") && i.complete && i.naturalWidth), 5000); } say(`     lướt 6 ảnh: ${Math.round((performance.now() - t) / 6 - 160)} ms mỗi ảnh tới lúc nét`);
    await key("Home"); await key("d"); await until(() => $("#stage")?.dataset.n, 20000); await still(); await shot("chinh"); let m = mean(); const e0 = +row("Exposure").querySelector("input").value, lag = await pull("Exposure", e0, e0 + 1); await still(); let m2 = mean(); ok(m2 > m + 6, `kéo Exposure: sáng ${m.toFixed(1)} -> ${m2.toFixed(1)}, mỗi khung ${lag} ms, riêng dựng ${await cost()} ms`);
    await key("\\"); await still(); ok($(".badge") && Math.abs(mean() - m2) > 2, "phím \\: ảnh gốc"); await key("\\"); await still(); await key("z", { ctrlKey: true }); await still(); ok(Math.abs(mean() - m) < 1.5, "Ctrl+Z"); await key("y", { ctrlKey: true }); await still(); ok(Math.abs(mean() - m2) < 1.5, "Ctrl+Y");
    row("Contrast").querySelector("output").click(); const box = await until(() => row("Contrast").querySelector(".num"), 2000); if (ok(box, "bấm vào số để gõ")) { box.value = "25"; box.dispatchEvent(new Event("change", { bubbles: true })); await still(); ok(row("Contrast").querySelector("output").textContent === "+25", "gõ 25"); }
    row("Contrast").querySelector("span").dispatchEvent(new MouseEvent("dblclick", { bubbles: true })); await still(); ok(row("Contrast").querySelector("output").textContent === "0", "nhấp đúp vào tên: về 0");
    const past = all(".rail .line").length; const s = row("Shadows").querySelector("input"); s.focus(); ok(past > 10, "History có các bước"); s.blur(); await press("Tươi sáng"); await still(); ok(+row("Mức").querySelector("input").value > 0, "preset giữ trắng da"); await shot("preset"); await key("g");
    await key("a", { ctrlKey: true }); ok($(".bar .count").textContent.startsWith(n + " ảnh"), "Ctrl+A: chọn hết"); await key("Home"); all(".cell")[2].dispatchEvent(new MouseEvent("click", { bubbles: true, shiftKey: true })); await wait(200);
    await key("e", { ctrlKey: true }); ok($(".dialog"), "Ctrl+E: hộp xuất"); await shot("xuat"); t = performance.now(); all(".dialog footer .main")[0].click(); await until(() => /^Đã xuất/.test(note()), 120000); ok(/^Đã xuất 3 \/ 3/.test(note()), `xuất: ${Math.round((performance.now() - t) / 3)} ms mỗi ảnh. ${note()}`);
    // Retouch
    const face = all(".cell").find(c => c.textContent.includes("CHAN_DUNG"));
    if (face) {
      face.click(); await wait(200); await press("Retouch"); await until(() => /khuôn mặt/.test($(".faces")?.textContent) && !/Đang tìm/.test($(".faces").textContent), 30000); ok(/^[1-9]\d* khuôn mặt/.test($(".faces").textContent), "Retouch: " + $(".faces").textContent);
      await still(); const pic = () => $("#stage").getContext("2d").getImageData(0, 0, $("#stage").width, $("#stage").height).data, gap = (a, b) => { let s = 0, n = 0; for (let i = 0; i < a.length; i += 4) { const d = Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]); s += d; n += d > 6; } return [s / a.length, n / a.length * 4]; };
      const p0 = pic(); await press("Kỹ"); await still(); const p1 = pic(), g1 = gap(p0, p1); ok(g1[1] > .005 && g1[1] < .4, `mức Kỹ: đổi ${(g1[1] * 100).toFixed(1)} % ảnh, chỉ trên da. ${$(".faces").textContent}`); await shot("retouch");
      await press("Trước / sau"); await still(); ok(gap(p0, pic())[0] < .2, "Trước / sau: về đúng ảnh chưa retouch"); await press("Trước / sau"); await still();
      const lag2 = await pull("Đều màu da", 60, 100, 8); await still(); ok(gap(p1, pic())[0] > .01, `kéo Đều màu da: mỗi khung ${lag2} ms`); await key("o"); await still(); await shot("vung_da"); await key("o"); await still();
      await key("ArrowRight"); await key("ArrowLeft"); await still(); await press("Bỏ retouch"); await still(); ok(gap(p0, pic())[0] < .2, "bỏ retouch: ảnh như cũ"); await press("Tự nhiên"); await still(); await key("g");
    }
    // thói quen: chạy Auto, kéo lại, sang ảnh khác, ảnh sau phải được cộng
    const learned = () => +(all(".side .line em").map(e => e.textContent.match(/^(\d+) ảnh/)).find(Boolean) || [])[1], expo = () => +row("Exposure").querySelector("input").value;
    await key("Home"); await key("ArrowRight"); await key("d"); await still(); const k0 = learned(); await press("Auto Tone"); await until(() => /^AI Auto Tone: 1/.test(note()), 30000); await still(); const b0 = expo(); await pull("Exposure", b0, b0 + .4, 4); await still(); ok(learned() === k0, "chưa rời ảnh: chưa học"); await key("ArrowRight"); await wait(300); ok(learned() === k0 + 1, `sang ảnh khác: đã học ${learned()} ảnh. ${note()}`);
    await key("ArrowLeft"); await still(); await press("Bỏ chỉnh"); await still(); await key("ArrowRight"); await wait(300); ok(learned() === k0 + 1, "bỏ chỉnh: không học nhầm"); await key("ArrowLeft"); await still(); await press("Auto Tone"); await wait(300); await until(() => /^AI Auto Tone: 1/.test(note()), 30000); await still(); ok(expo() > b0 + .04, `chạy lại: Exposure ${b0} -> ${expo()} (người dùng muốn ${(b0 + .4).toFixed(2)})`); await press("Thói quen AI"); await shot("thoi_quen"); await key("Escape"); await key("g"); await key("Home");
    if (n <= 80) { t = performance.now(); await press("Lọc "); await until(() => /^Đã lọc/.test(note()), 400000); ok(/^Đã lọc/.test(note()), `lọc: ${Math.round((performance.now() - t) / n)} ms mỗi ảnh. ${note()}`); await shot("loc"); await press("Bị loại"); ok(all(".cell").every(c => c.className.includes("reject")), "xem riêng ảnh bị loại"); await press("Tất cả"); }
    await wait(1200);
  }
} catch (e) { ok(false, "lỗi " + e + " " + (e.stack || "").slice(0, 300)); }
say("HỎNG " + bad);
say("XONG");
await new Promise(() => {});
