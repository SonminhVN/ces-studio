// Bài tự thử màn hình đăng nhập. CES_BAI=vao. Hỏi máy chủ thật bằng một mã không có, nên cần mạng.
try {
  const i = await until(() => $(".login input"), 20000); ok(i && !$("header"), "chưa có quyền: chỉ thấy màn hình đăng nhập"); await wait(600); await shot("dang_nhap"); ok($(".login .main").disabled, "chưa gõ mã: nút Đăng nhập mờ");
  i.value = "KHONG-CO-0000"; i.dispatchEvent(new Event("input", { bubbles: true })); await wait(200); $(".login .main").click(); await until(() => $(".login .say.bad"), 40000); const t = $(".login .say").textContent; ok($(".login .say.bad") && !$("header"), "mã không có: " + t); ok(!t.startsWith("Không nối được"), "máy chủ có trả lời"); await shot("bi_tu_choi");
} catch (e) { ok(false, "lỗi " + e + " " + (e.stack || "").slice(0, 300)); }
say("HỎNG " + bad);
say("XONG");
await new Promise(() => {});
