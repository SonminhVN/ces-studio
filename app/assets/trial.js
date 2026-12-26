// Bài tự thử, chạy trong app (trial.rs). Bấm, kéo như người dùng rồi so kết quả.
let bad = 0;
const say = s => { console.log("CES " + s); dioxus.send(s); };
const ok = (c, s) => { bad += !c; say((c ? "OK   " : "FAIL ") + s); return c; };
const shot = async n => { say("CHỤP " + n); await wait(2600); };
const all = s => [...document.querySelectorAll(s)], button = t => all("button").find(b => b.textContent.trim().startsWith(t));
const until = async (f, ms = 60000) => { const z = performance.now() + ms; let v; while (!(v = f()) && performance.now() < z) await wait(ms < 2000 ? 4 : 40); return v; };
const note = () => $(".job")?.textContent || "", idle = () => until(() => !$(".job i"), 180000);
const press = async (t, n = 0) => { const b = await until(() => button(t), 8000); if (!b) { ok(false, "không thấy nút " + t); return; } b.click(); await wait(350); };
const mean = () => { const c = $("#stage"), d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; let s = 0; for (let i = 0; i < d.length; i += 40) s += d[i] + d[i + 1] + d[i + 2]; return s / d.length * 40 / 3; };
const frame = async (ms = 20000) => { const n = $("#stage")?.dataset.n; return until(() => $("#stage")?.dataset.n !== n, ms); };
const still = async () => { await frame(2500); let n, i = 0; do { n = $("#stage")?.dataset.n; await wait(500); } while (n !== $("#stage")?.dataset.n && i++ < 20); };

const cost = async () => (await fetch("/ces/ms/" + Math.random())).text();
const pull = async (name, part, steps = 12) => {          // kéo một thanh bằng sự kiện như ngón tay thật
  const d = all(".dial").find(d => d.querySelector("span").textContent === name), r = d.querySelector(".track").getBoundingClientRect();
  const fire = (t, x) => d.dispatchEvent(new PointerEvent(t, { bubbles: true, pointerId: 7, clientX: x, clientY: r.top + 9 }));
  const x = r.left + r.width / 2, lag = [];
  fire("pointerdown", x); fire("pointermove", x + 6 * Math.sign(part));
  for (let i = 1; i <= steps; i++) { const n = $("#stage").dataset.n, t = performance.now(); fire("pointermove", x + 6 * Math.sign(part) + r.width * part * i / steps); await until(() => $("#stage").dataset.n !== n, 1500); lag.push(performance.now() - t); }
  fire("pointerup", x);
  lag.sort((a, b) => a - b);
  return Math.round(lag[lag.length >> 1]);
};

try {
  say("MÁY " + navigator.userAgent);
  { const b = await until(() => $(".top, .brand")?.getBoundingClientRect()); say(`     khung web ${innerWidth} x ${innerHeight}, màn hình ${screen.width} x ${screen.height}, x${devicePixelRatio}, chừa trên ${getComputedStyle($(".app")).paddingTop}, thanh đầu ở ${Math.round(b.top)}, đáy app ở ${Math.round($(".app").getBoundingClientRect().bottom)}, đáy bấm được ${!!document.elementFromPoint(innerWidth / 2, screen.height - (/iPhone/.test(navigator.userAgent) ? 4 : screen.height - innerHeight + 4))}, 100vh ${(() => { const d = document.createElement("div"); d.style.cssText = "position:fixed;height:100vh"; document.body.append(d); const h = d.offsetHeight; d.remove(); return h; })()}`); }
  if (all(".cell").length) {                               // lần mở thứ hai: công việc cũ phải còn
    await wait(1200);
    ok(all(".cell").length === 7 && all(".edited").length === 7 && all(".mark").length >= 1 && all(".stars").length >= 1, `mở lại app: còn ${all(".cell").length} ảnh, ${all(".edited").length} đã chỉnh, Tag và sao còn`);
    await shot("mo_lai");
  } else {
    await until(() => $(".hello img")?.naturalWidth); await shot("mo");
    let t = performance.now(); await press("Dùng ảnh mẫu"); await until(() => all(".cell").length === 5); ok(all(".cell").length === 5, `5 ảnh mẫu: ${Math.round((performance.now() - t) / 5)} ms mỗi ảnh`); await idle();
    const c = document.createElement("canvas"); c.width = 6000; c.height = 4000; const x = c.getContext("2d"), pic = new Image(); pic.src = "/ces/o/soi.png"; await pic.decode();
    const g = x.createLinearGradient(0, 0, 6000, 4000); g.addColorStop(0, "#d9a066"); g.addColorStop(1, "#3b5d8f"); x.fillStyle = g; x.fillRect(0, 0, 6000, 4000); for (let i = 0; i < 24; i++) x.drawImage(pic, (i % 6) * 1000, (i >> 2) * 640, 900, 900);
    const blob = (type, q) => new Promise(r => c.toBlob(r, type, q)), big = await blob("image/jpeg", .92);
    t = performance.now(); await send([new File([big], "to_24MP.jpg")]); await until(() => all(".cell").length === 6); ok(all(".cell").length === 6, `ảnh 24 MP, ${(big.size / 1e6).toFixed(1)} MB: nhận và mở ${Math.round(performance.now() - t)} ms`);
    c.width = 900; c.height = 1300; x.fillStyle = "#8a5"; x.fillRect(0, 0, 900, 1300); x.drawImage(pic, 0, 200, 900, 900);
    await send([new File([await blob("image/png")], "dung.png"), new File(["không phải ảnh"], "hong.jpg"), new File([big], "to_24MP.jpg")]); await until(() => all(".cell").length === 7); await until(() => /không đọc được/.test(note()), 5000);
    ok(all(".cell").length === 7 && /1 file không đọc được/.test(note()), "PNG mở được, file hỏng được báo, ảnh có rồi thì bỏ qua: " + note());
    await until(() => all(".cell img").every(i => i.complete && i.naturalWidth)); await shot("luoi");
    ok(all(".cell").every(e => { const i = e.querySelector("img"), b = e.getBoundingClientRect(); return Math.abs(b.width / b.height - i.naturalWidth / i.naturalHeight) < .12 * i.naturalWidth / i.naturalHeight; }), "lưới giữ đúng tỉ lệ từng ảnh");
    ok(document.documentElement.scrollWidth <= innerWidth, "không tràn ngang");

    t = performance.now(); $(".bar .auto").click(); await until(() => /^FULL AUTO: \d/.test(note()), 400000); ok(all(".edited").length === 7, `FULL AUTO: ${Math.round((performance.now() - t) / 7)} ms mỗi ảnh. ${note()}`); await wait(700); await until(() => !$(".job.soft") && !$(".job.note"), 300000); ok(!$(".job.soft"), `tìm da ở nền xong cho cả 7 ảnh sau ${Math.round((performance.now() - t) / 7)} ms mỗi ảnh`); await shot("full_auto");
    t = performance.now(); $(".bar .auto").click(); await wait(300); await until(() => /^FULL AUTO: \d/.test(note()), 400000); say(`     bấm lại: ${Math.round((performance.now() - t) / 7)} ms mỗi ảnh`);
    await press("Lọc"); ok($(".sheet"), "tấm Lọc mở"); await shot("loc"); t = performance.now(); await press("Lọc 7 ảnh"); await until(() => /^Đã lọc 7/.test(note()), 400000); ok(/^Đã lọc 7/.test(note()), `lọc: ${Math.round((performance.now() - t) / 7)} ms mỗi ảnh. ${note()}`);

    all(".cell").find(c => !c.className.includes("out")).click(); await until(() => $("#reel")); await wait(1500); await shot("xem");
    const name = () => $(".two b").textContent, first = name(), r = $("#reel"); r.scrollTo({ left: r.scrollLeft + r.clientWidth, behavior: "smooth" }); await until(() => name() !== first, 4000); ok(name() !== first, "lướt sang ảnh kế: " + first + " -> " + name());
    await wait(600); await press("Tag"); $(".five button:nth-child(4)").click(); await wait(300); ok($(".yes.on") && all(".five .on").length === 4, "Tag và 4 sao");
    const z = $(".zoom[data-id]"); doubled(all(".zoom").find(e => { const b = e.getBoundingClientRect(); return b.left >= -2 && b.right <= innerWidth + 2; }) || z, innerWidth / 2, innerHeight / 3); t = performance.now(); await until(() => all(".zoom img").some(i => i.src.includes("/f/") && i.complete && i.naturalWidth), 60000); ok(all(".zoom img").some(i => i.src.includes("/f/") && i.naturalWidth), `phóng to: bản đủ cỡ sau ${Math.round(performance.now() - t)} ms`); await shot("phong_to"); unzoom();

    await press("Chỉnh"); await until(() => $("#stage")?.dataset.n); await still(); await shot("chinh"); await press("Sáng"); await wait(400);
    let m = mean(), lag = await pull("Exposure", .12); await still(); let m2 = mean(); const out = () => all(".dial").find(d => d.querySelector("span").textContent === "Exposure").querySelector("output").textContent; ok(m2 > m + 8, `kéo Exposure: ${out()}, sáng ${m.toFixed(1)} -> ${m2.toFixed(1)}, mỗi khung ${lag} ms, riêng dựng ${await cost()} ms`); await shot("sang");
    { const t = performance.now(); for (let i = 0; i < 5; i++) await (await fetch("/ces/s/0")).arrayBuffer(); say(`     lấy một khung: ${Math.round((performance.now() - t) / 5)} ms`); }
    tell({ t: "before", n: 1 }); await until(() => $(".badge"), 3000); await still(); const m0 = mean(); ok($(".badge") && Math.abs(m0 - m2) > 3, "giữ để xem ảnh gốc"); tell({ t: "before", n: 0 }); await still();
    $('[aria-label="Lùi một bước"]').click(); await still(); ok(Math.abs(mean() - m) < 1.5, `lùi một bước về như trước (${mean().toFixed(1)})`); $('[aria-label="Tới một bước"]').click(); await still(); ok(Math.abs(mean() - m2) < 1.5, "tới một bước");
    await press("Da"); lag = await pull("Trắng da", .4); await still(); ok(true, `kéo Trắng da: mỗi khung ${lag} ms, riêng dựng ${await cost()} ms`); await shot("da"); await press("Mixer"); await shot("mixer");
    await press("Retouch"); await until(() => $(".faces") && !/Đang tìm/.test($(".faces").textContent), 60000); ok(/khuôn mặt/.test($(".faces").textContent), "Retouch: " + $(".faces").textContent); m = mean(); await press("Kỹ"); await still(); ok(all(".dial").length === 11 && +all(".dial input")[0].value === 100, `áp mức Retouch: sáng ${m.toFixed(1)} -> ${mean().toFixed(1)}`); await shot("retouch"); await press("Bỏ retouch"); await still();
    await press("Preset"); m = mean(); await press("Tươi sáng"); await still(); ok(Math.abs(mean() - m) > .3, `áp preset: sáng ${m.toFixed(2)} -> ${mean().toFixed(2)}, ${$(".job")?.textContent}`); await shot("preset"); await press("Da"); ok(+all(".dial input")[0].value > 50, "preset giữ nguyên trắng da");
    ok(cesBack(), "nút lùi được nhận"); await until(() => $("#reel"), 4000); ok($("#reel"), "nút lùi: về xem ảnh"); await wait(300); cesBack(); await until(() => $(".wall"), 4000); await wait(500); ok($(".wall") && !cesBack(), "nút lùi: về lưới, lùi nữa thì ra khỏi app");

    all(".cell")[1].dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true })); await wait(300); all(".cell")[2].click(); await wait(300); ok(all(".picked").length === 2, "giữ để chọn nhiều ảnh"); await shot("chon"); await press("Thêm"); await press("Về app"); ok($(".legal")?.textContent.includes("Apache License"), "mục giấy phép"); await shot("giay_phep"); $(".veil").click(); await wait(300);
    await press("Xuất"); await shot("xuat"); t = performance.now(); await press("Lưu vào thư viện"); await until(() => /^Đã lưu/.test(note()), 200000); ok(/^Đã lưu 2 \/ 2/.test(note()), `xuất: ${Math.round((performance.now() - t) / 2)} ms mỗi ảnh. ${note()}`); await press("Xong");
    const at = all(".cell").findIndex(e => Math.abs(e.style.getPropertyValue("--r") - 1.5) < .001); all(".cell")[at < 0 ? 0 : at].dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true })); await wait(300); await press("Xuất"); await press("Cỡ gốc"); t = performance.now(); await press("Lưu vào thư viện"); await until(() => /^Đã lưu/.test(note()), 200000); ok(/^Đã lưu 1 \/ 1/.test(note()), `xuất cỡ gốc: ${Math.round(performance.now() - t)} ms. ${note()}`); await wait(1500);
    if (/Android|iPhone/.test(navigator.userAgent)) { await press("Xuất"); await press("Lưu rồi chia sẻ"); await until(() => /^Đã lưu/.test(note()), 60000); await wait(1200); ok(/^Đã lưu 1 \/ 1/.test(note()), "lưu rồi chia sẻ: " + note()); await shot("chia_se"); }
  }
} catch (e) { ok(false, "lỗi " + e + " " + (e.stack || "").slice(0, 300)); }
say("HỎNG " + bad);
say("XONG");
await new Promise(() => {});
