"""Panel "Trợ lý AI (Claude)" của tab Develop: hỏi đáp + tự chỉnh ảnh theo prompt.

Gọi engine/ai_assist.ask trong luồng nền; kết quả về qua tín hiệu Qt. Thay đổi được ghi như một bước
History ("Trợ lý AI") nên Ctrl+Z hoàn tác được như mọi thao tác khác.
"""
from __future__ import annotations

import html
import os
import threading

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QPushButton, QTextBrowser, QToolButton, QVBoxLayout,
                               QWidget)

from autoedit.engine import ai_assist as ai
from autoedit.engine import develop as dv

QUICK = [("Tự chỉnh đẹp", "Hãy tự chỉnh ảnh này cho đẹp và tự nhiên, phù hợp với chủ thể."),
         ("Sáng trong", "Làm ảnh sáng và trong trẻo hơn, giữ chi tiết vùng sáng, màu tươi vừa phải."),
         ("Điện ảnh", "Tạo tông màu điện ảnh (cinematic) nhẹ nhàng, không quá gắt."),
         ("Đen trắng", "Chuyển sang đen trắng có chiều sâu, tương phản đẹp."),
         ("Nhận xét", "Nhận xét ảnh này (bố cục, ánh sáng, màu sắc) và gợi ý cách chỉnh. Chưa cần chỉnh gì.")]
CSS = ("QTextBrowser{background:#1f1f1f;border:1px solid #333;border-radius:4px;color:#d0d0d0;padding:4px}"
       "QPlainTextEdit{background:#1f1f1f;border:1px solid #3a3a3a;border-radius:4px;color:#e0e0e0}"
       "QPushButton#aiChip{padding:2px 7px;border-radius:9px;background:#333;border:1px solid #444;color:#ccc}"
       "QPushButton#aiChip:hover{background:#3d3d3d;color:#fff}"
       "QPushButton#aiSend{background:#1473e6;border:1px solid #2b86f5;color:#fff;font-weight:600;padding:4px 12px}"
       "QPushButton#aiSend:hover{background:#2b86f5}QPushButton#aiSend:disabled{background:#2c3a4d;color:#8a9bb0}")


def ai_cfg(cfg: dict) -> dict:
    a = cfg.setdefault("ai", {})
    for k, v in (("api_key", ""), ("model", ai.DEFAULT_MODEL), ("effort", "medium"), ("auto_apply", True),
                 ("logged_in", False)):
        a.setdefault(k, v)
    return a


class LoginDialog(QDialog):
    """Đăng nhập Claude gọn nhất: (1) mở trang lấy key, (2) copy key -> app tự dán, tự kiểm tra, tự lưu.
    Kiểm tra bằng cách liệt kê mô hình: miễn phí, không tốn credit."""
    checked = Signal(int, object)        # (lượt, None = đạt | chuỗi lỗi)

    def __init__(self, parent, cfg, reason=""):
        super().__init__(parent)
        self.cfg = cfg
        self.seq = 0
        self.ok_key = None
        self.setWindowTitle("Đăng nhập Claude")
        self.setMinimumWidth(500)
        self.setStyleSheet(CSS)
        a = ai_cfg(cfg)
        lay = QVBoxLayout(self)
        lay.setSpacing(8)
        head = QLabel("<b style='font-size:15px'>Đăng nhập Claude</b><br>"
                      "<span style='color:#9a9a9a'>Chỉ cần làm 1 lần trên mỗi máy.</span>")
        lay.addWidget(head)
        if reason:
            r = QLabel(reason)
            r.setStyleSheet("color:#e0a060")
            r.setWordWrap(True)
            lay.addWidget(r)
        b_open = QPushButton("1.  Mở trang lấy key  ↗")
        b_open.setObjectName("aiSend")
        b_open.setToolTip(f"{ai.CONSOLE_URL}/keys/api-keys — đăng nhập (hoặc tạo tài khoản), bấm Create Key rồi Copy")
        b_open.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(f"{ai.CONSOLE_URL}/keys/api-keys")))
        lay.addWidget(b_open)
        lay.addWidget(muted("   Trên trang đó: đăng nhập → Create Key → Copy. Quay lại đây, app tự nhận key."))
        row = QHBoxLayout()
        self.e_key = QLineEdit(a.get("api_key") or "")
        self.e_key.setEchoMode(QLineEdit.Password)
        self.e_key.setPlaceholderText("2.  Dán key vào đây (sk-ant-...)")
        self.e_key.textChanged.connect(self._key_changed)
        row.addWidget(self.e_key, 1)
        b_paste = QPushButton("Dán")
        b_paste.clicked.connect(self._paste)
        row.addWidget(b_paste)
        lay.addLayout(row)
        self.l_state = QLabel("")
        self.l_state.setWordWrap(True)
        lay.addWidget(self.l_state)
        btns = QHBoxLayout()
        self.b_logout = QPushButton("Đăng xuất")
        self.b_logout.setToolTip("Xoá key đã lưu trên máy này")
        self.b_logout.clicked.connect(self._logout)
        self.b_logout.setVisible(bool(a.get("api_key")))
        btns.addWidget(self.b_logout)
        btns.addStretch(1)
        self.b_ok = QPushButton("Đăng nhập")
        self.b_ok.setDefault(True)
        self.b_ok.clicked.connect(self._check)
        b_close = QPushButton("Đóng")
        b_close.clicked.connect(self.reject)
        btns.addWidget(b_close)
        btns.addWidget(self.b_ok)
        lay.addLayout(btns)
        # tuỳ chọn ít dùng: thu gọn
        t = QToolButton()
        t.setText("▸ Tuỳ chọn")
        t.setCheckable(True)
        t.setStyleSheet("QToolButton{border:none;color:#9a9a9a}")
        lay.addWidget(t)
        opt = QWidget()
        form = QFormLayout(opt)
        form.setContentsMargins(14, 0, 0, 0)
        self.c_model = QComboBox()
        for mid, label in ai.MODELS:
            self.c_model.addItem(label, mid)
        self.c_model.setCurrentIndex(max(0, self.c_model.findData(a.get("model"))))
        form.addRow("Mô hình:", self.c_model)
        self.c_effort = QComboBox()
        for k, txt in (("low", "Nhanh (low)"), ("medium", "Cân bằng (medium)"), ("high", "Kỹ hơn (high)")):
            self.c_effort.addItem(txt, k)
        self.c_effort.setCurrentIndex(max(0, self.c_effort.findData(a.get("effort"))))
        form.addRow("Mức suy nghĩ:", self.c_effort)
        form.addRow(muted("Tài khoản Claude Console tính phí theo lượng dùng, tách riêng với gói claude.ai. "
                          "Mỗi lần hỏi gửi 1 ảnh thu nhỏ ~1280 px + thông số chỉnh. Key lưu trong config.json "
                          "của máy này: đừng chia sẻ file đó. Máy đã chạy “ant auth login” hoặc có biến "
                          "ANTHROPIC_API_KEY thì không cần key: bấm Đăng nhập với ô trống."))
        opt.setVisible(False)
        t.toggled.connect(lambda on: (opt.setVisible(on), t.setText(("▾" if on else "▸") + " Tuỳ chọn"),
                                      self.adjustSize()))
        lay.addWidget(opt)
        if not ai.sdk_available():
            self._state("Chưa cài thư viện “anthropic” — chạy lại Chay_Giao_Dien.bat hoặc: pip install anthropic",
                        "#e06c6c")
        self.checked.connect(self._checked)

    # ---- tự nhận key từ clipboard khi người dùng quay lại cửa sổ
    def event(self, e):
        if e.type() == QEvent.WindowActivate and not self.e_key.text().strip():
            QTimer.singleShot(0, lambda: self._paste(auto=True))
        return super().event(e)

    def _paste(self, auto=False):
        txt = (QGuiApplication.clipboard().text() or "").strip()
        if ai.looks_like_key(txt):
            self.e_key.setText(txt)          # -> _key_changed tự kiểm tra
        elif not auto:
            self._state("Clipboard chưa có key (key bắt đầu bằng sk-ant-). Hãy bấm Copy trên trang key.", "#e0a060")

    def _key_changed(self, txt):
        if ai.looks_like_key(txt):
            self._check()

    def _state(self, text, color="#9a9a9a"):
        self.l_state.setText(text)
        self.l_state.setStyleSheet(f"color:{color}")

    def _check(self):
        key = self.e_key.text().strip()
        if key and not ai.looks_like_key(key):
            self._state("Key không đúng dạng (phải bắt đầu bằng sk-ant-).", "#e06c6c")
            return
        self.seq += 1
        seq = self.seq
        self.b_ok.setEnabled(False)
        self._state("Đang kiểm tra…")

        def work():
            try:
                ai.check_key(key)
                res = None
            except ai.AiError as e:
                res = str(e)
            except Exception as e:  # noqa: BLE001
                res = f"{type(e).__name__}: {e}"
            try:
                self.checked.emit(seq, res)
            except RuntimeError:     # hộp đã đóng
                pass
        threading.Thread(target=work, daemon=True).start()

    def _checked(self, seq, err):
        if seq != self.seq:
            return
        self.b_ok.setEnabled(True)
        if err:
            self._state(err, "#e06c6c")
            return
        self.ok_key = self.e_key.text().strip()
        self.save()
        self._state("✓ Đã đăng nhập", "#7fd17f")
        QTimer.singleShot(500, self.accept)

    def _logout(self):
        ai_cfg(self.cfg)["api_key"] = ""
        self.e_key.clear()
        self.b_logout.setVisible(False)
        self._state("Đã đăng xuất (đã xoá key trên máy này).")

    def save(self):
        a = ai_cfg(self.cfg)
        if self.ok_key is not None:
            a["api_key"] = self.ok_key
            a["logged_in"] = True
        a["model"] = self.c_model.currentData()
        a["effort"] = self.c_effort.currentData()


def logged_in(cfg) -> bool:
    """Có cách đăng nhập chưa: key đã lưu, biến môi trường, hoặc đã đăng nhập thành công không cần key."""
    a = ai_cfg(cfg)
    return bool(a.get("api_key") or os.environ.get("ANTHROPIC_API_KEY") or a.get("logged_in"))


def muted(text):
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setStyleSheet("color:#8a8a8a;font-size:11px")
    return lab


class _Bridge(QObject):
    done = Signal(int, object)      # (lượt, kết quả dict hoặc chuỗi lỗi)


class AiAssistant(QWidget):
    """Thân panel. `tab` là DevelopTab (lấy ảnh preview, ghi thông số, History)."""

    def __init__(self, tab):
        super().__init__()
        self.tab = tab
        self.history: dict[str, list] = {}   # đường dẫn ảnh -> [(yêu cầu, json trả lời)]
        self.pending = None                  # kết quả chưa áp dụng (khi tắt Tự áp dụng)
        self.turn = 0                        # tăng mỗi lần hỏi; kết quả lượt cũ bị bỏ qua
        self.busy = False
        self.bridge = _Bridge()
        self.bridge.done.connect(self._done)
        self.setStyleSheet(CSS)
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 0, 4, 0)
        v.setSpacing(5)
        self.b_login = QPushButton("🔑  Đăng nhập Claude để dùng trợ lý")
        self.b_login.setObjectName("aiSend")
        self.b_login.setCursor(Qt.PointingHandCursor)
        self.b_login.clicked.connect(lambda: self.settings())
        v.addWidget(self.b_login)
        self.retry = None                    # yêu cầu đang chờ đăng nhập xong thì gửi lại
        self.log = QTextBrowser()
        self.log.setOpenExternalLinks(True)
        self.log.setMinimumHeight(150)
        v.addWidget(self.log)
        chips = QGridLayout()
        chips.setSpacing(4)
        for i, (label, prompt) in enumerate(QUICK):
            b = QPushButton(label)
            b.setObjectName("aiChip")
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(prompt)
            b.clicked.connect(lambda _=False, p=prompt: self.send(p))
            chips.addWidget(b, i // 3, i % 3)
        v.addLayout(chips)
        self.edit = QPlainTextEdit()
        self.edit.setPlaceholderText("Nhập yêu cầu, ví dụ: “làm nền tối hơn, da sáng hồng tự nhiên” (Ctrl+Enter để gửi)")
        self.edit.setFixedHeight(58)
        v.addWidget(self.edit)
        for k in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(k), self.edit, activated=lambda: self.send(), context=Qt.WidgetShortcut)
        row = QHBoxLayout()
        self.k_auto = QCheckBox("Tự áp dụng")
        self.k_auto.setToolTip("Bật: thông số Claude đề xuất được áp ngay (Ctrl+Z để hoàn tác).\n"
                               "Tắt: chỉ hiện đề xuất, bấm “Áp dụng” nếu muốn dùng.")
        self.k_auto.setChecked(bool(ai_cfg(self.tab.main.cfg).get("auto_apply", True)))
        self.k_auto.toggled.connect(self._auto_toggled)
        row.addWidget(self.k_auto)
        row.addStretch(1)
        self.b_apply = QPushButton("Áp dụng")
        self.b_apply.setEnabled(False)
        self.b_apply.clicked.connect(self.apply_pending)
        row.addWidget(self.b_apply)
        self.b_send = QPushButton("Gửi")
        self.b_send.setObjectName("aiSend")
        self.b_send.clicked.connect(lambda: self.send())
        row.addWidget(self.b_send)
        v.addLayout(row)
        self.status = QLabel("")
        self.status.setStyleSheet("color:#8f8f8f")
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        self._intro()

    # ------------------------------------------------------------ hiển thị
    def _intro(self):
        a = ai_cfg(self.tab.main.cfg)
        model = dict(ai.MODELS).get(a.get("model"), a.get("model"))
        on = logged_in(self.tab.main.cfg)
        self.b_login.setVisible(not on)
        login = "đã đăng nhập" if on else "chưa đăng nhập"
        self.log.setHtml(f"<p style='color:#9a9a9a'>Hỏi Claude cách chỉnh ảnh đang xem, hoặc nhờ tự chỉnh theo "
                         f"mô tả. Mô hình: <b>{html.escape(model.split(' —')[0])}</b> · {login}.</p>")
        self.status.setText("")

    def _append(self, who, text, color):
        body = html.escape(text).replace("\n", "<br>")
        self.log.append(f"<p style='margin:4px 0'><b style='color:{color}'>{who}:</b> {body}</p>")
        sb = self.log.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _changes_text(self, res):
        """Mô tả các thông số thực sự đổi so với ảnh hiện tại ("" nếu không đổi gì)."""
        e = (self.tab.item.edit if self.tab.item is not None else None) or {}
        parts = [("Đen trắng: " + ("bật" if v else "tắt")) if k == "bw" else self.tab._label(k, v)
                 for k, v in ai.to_updates(res).items() if dv.get(e, k) != v]
        return "Thay đổi: " + ", ".join(parts) if parts else ""

    def item_changed(self):
        """Đổi ảnh: bỏ đề xuất chưa áp dụng (nó dành cho ảnh trước)."""
        self.pending = None
        self.b_apply.setEnabled(False)

    def _auto_toggled(self, on):
        ai_cfg(self.tab.main.cfg)["auto_apply"] = bool(on)
        self.tab.main.save_cfg()

    # ------------------------------------------------------------ hành động
    def settings(self, reason=""):
        d = LoginDialog(self, self.tab.main.cfg, reason)
        ok = d.exec() == QDialog.Accepted
        d.save()                              # mô hình / mức suy nghĩ lưu cả khi bấm Đóng
        self.tab.main.save_cfg()
        self._intro_keep_log()
        retry, self.retry = self.retry, None
        if ok and retry:
            self.send(retry)
        return ok

    def _intro_keep_log(self):
        self.b_login.setVisible(not logged_in(self.tab.main.cfg))

    def send(self, prompt=None):
        tab = self.tab
        prompt = (prompt if prompt is not None else self.edit.toPlainText()).strip()
        if self.busy or not prompt:
            return
        if not logged_in(tab.main.cfg):      # chưa đăng nhập: mở hộp đăng nhập, xong thì tự gửi tiếp
            self.retry = prompt
            self.settings()
            return
        rgb = tab.last.get("out")
        if tab.item is None or rgb is None:
            self.status.setText("Chưa có ảnh để gửi — mở một ảnh trong Develop trước.")
            return
        if prompt == self.edit.toPlainText().strip():
            self.edit.clear()
        it = tab.item
        a = ai_cfg(tab.main.cfg)
        self.turn += 1
        turn, self.busy = self.turn, True
        self.b_send.setEnabled(False)
        self._append("Bạn", prompt, "#7fb2ff")
        model = a.get("model") or ai.DEFAULT_MODEL
        self.status.setText(f"Đang hỏi {dict(ai.MODELS).get(model, model).split(' —')[0]}…")
        info = f"{os.path.basename(it.path)}, {it.width}x{it.height}px"
        hist = list(self.history.get(it.path, []))
        edit = dict(it.edit or {})
        kw = dict(api_key=a.get("api_key") or "", model=model, effort=a.get("effort") or "medium",
                  history=hist, info=info)

        def work():
            try:
                res = ai.ask(rgb, edit, prompt, **kw)
                res["path"], res["prompt"] = it.path, prompt
            except ai.AiError as e:
                res = (str(e), e.kind, prompt)
            except Exception as e:           # lỗi lạ: báo lên thay vì làm treo panel
                res = f"Lỗi không mong đợi: {type(e).__name__}: {e}"
            self.bridge.done.emit(turn, res)

        threading.Thread(target=work, daemon=True).start()

    def _done(self, turn, res):
        if turn != self.turn:
            return
        self.busy = False
        self.b_send.setEnabled(True)
        if isinstance(res, tuple):           # AiError: (thông báo, loại, yêu cầu)
            msg, kind, prompt = res
            if kind == "auth":                 # key sai / hết hạn / chưa đăng nhập: mở hộp, xong tự gửi lại
                ai_cfg(self.tab.main.cfg)["logged_in"] = False
                self.status.setText("")
                self.retry = prompt
                self.settings(msg + " Đăng nhập lại để tiếp tục.")
                return
            res = msg
        if isinstance(res, str):
            self._append("Lỗi", res, "#e06c6c")
            self.status.setText("")
            return
        self.history.setdefault(res["path"], []).append((res["prompt"], res["raw"]))
        self._append("Claude", res["advice"] or "(không có lời khuyên)", "#c9a3ff")
        changes = self._changes_text(res)
        self.status.setText(f"Mô hình: {res.get('model', '')}")
        if not changes:
            return
        same = self.tab.item is not None and self.tab.item.path == res["path"]
        if self.k_auto.isChecked() and same:
            self._apply(res)
            self._append("Đã áp dụng", changes, "#7fd17f")
        else:
            self.pending = res if same else None
            self.b_apply.setEnabled(self.pending is not None)
            self._append("Đề xuất", changes + (" — bấm “Áp dụng” để dùng." if same else
                                               " (ảnh đã đổi, không áp dụng)"), "#d9a441")

    def apply_pending(self):
        res, self.pending = self.pending, None
        self.b_apply.setEnabled(False)
        if res and self.tab.item is not None and self.tab.item.path == res["path"]:
            txt = self._changes_text(res)
            self._apply(res)
            self._append("Đã áp dụng", txt or "(không có gì khác)", "#7fd17f")

    def _apply(self, res):
        tab = self.tab
        up = ai.to_updates(res)
        items = tab.targets()
        tab._write(items, up)
        tab._load_controls()
        tab._commit(items, "Trợ lý AI: " + (res["prompt"][:40] + ("…" if len(res["prompt"]) > 40 else "")))


def make_panel(tab):
    """Panel gập được đặt đầu cột phải của Develop."""
    p = tab._panel("Trợ lý AI (Claude)", expanded=False)
    tab.ai = AiAssistant(tab)
    b = QToolButton()
    b.setText("⚙")
    b.setAutoRaise(True)
    b.setToolTip("Đăng nhập Claude, chọn mô hình")
    b.setStyleSheet("QToolButton{color:#bdbdbd;background:transparent;border:none;padding:0 2px;font-size:15px}"
                    "QToolButton:hover{color:#ffffff}")
    b.clicked.connect(tab.ai.settings)
    p.extra.addWidget(b)
    p.add(tab.ai)
    return p

