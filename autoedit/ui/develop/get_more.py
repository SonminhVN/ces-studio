"""Get more: chọn bộ preset miễn phí -> cam kết dùng cá nhân (với bộ có điều kiện đó) -> tải từ trang tác giả và cài.

Danh sách bộ: assets/packs/get_more.json. App không chứa file của các bộ này, chỉ chứa địa chỉ: có "url" thì tải thẳng,
không có thì mở trang tác giả để người dùng tự tải rồi chọn file vừa tải. Preset đã cài mang khoá "pack" để gỡ được."""
from __future__ import annotations

import os
import shutil
import tempfile
import time

from PySide6.QtCore import QObject, Qt, QThreadPool, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from autoedit.engine import lrpreset
from autoedit.library import download
from autoedit.paths import asset, read_json
from autoedit.ui.common.jobs import FnJob, FnSignal
from autoedit.ui.develop.lr_import import safe_name, write_preset

CSS = """
QDialog#getMore { background:#2b2b2b; }
QDialog#getMore QLabel { color:#d8d8d8; }
QLabel#gmHead { color:#ffffff; font-size:18px; font-weight:700; }
QLabel#gmSub { color:#9aa3af; }
QFrame#gmRow { background:#333333; border:1px solid #414141; border-radius:8px; }
QFrame#gmRow:hover { border-color:#5a6f8c; }
QLabel#gmTitle { color:#ffffff; font-size:14px; font-weight:600; }
QLabel#gmOpen { background:#234432; color:#8fdcae; border-radius:4px; padding:2px 7px; font-size:11px; }
QLabel#gmPersonal { background:#4a3a1c; color:#f0c674; border-radius:4px; padding:2px 7px; font-size:11px; }
QPushButton#gmMain { background:#1473e6; color:#ffffff; border:none; border-radius:5px; padding:7px 20px; font-weight:600; }
QPushButton#gmMain:hover { background:#2b86f5; }
QPushButton#gmMain:disabled { background:#3b4654; color:#8a94a0; }
QPushButton#gmLink { background:transparent; border:none; color:#7fb2ff; padding:2px; text-align:left; }
QPushButton#gmLink:hover { text-decoration:underline; }
"""
PLEDGE = "Tôi cam kết chỉ dùng các preset này cho mục đích cá nhân, phi thương mại; không bán, không chia sẻ lại file preset."


class _Bridge(QObject):
    progress = Signal(str, float, float)


def catalog():
    try:
        return read_json(asset("packs/get_more.json"))
    except (OSError, ValueError):
        return []


def installed(tab):
    """{id bộ: [đường dẫn preset]} các bộ đã cài qua Get more."""
    out = {}
    for items in tab._user_presets().values():
        for p in items.values():
            try:
                d = read_json(p)
            except (OSError, ValueError):
                continue
            if isinstance(d, dict) and d.get("pack"):
                out.setdefault(d["pack"], []).append(p)
    return out


def install(tab, pk, paths):
    """Đọc các file đã tải và ghi thành preset của bộ pk -> số preset."""
    found, _bad = lrpreset.scan(paths)
    many, out = len({f.folder for f in found}) > 1, set()
    for f in found:
        f.keep()
        folder = f"{pk['title']} · {f.folder}" if many and f.folder else pk["title"]
        out.add(write_preset(os.path.join(tab.dev_dir(), safe_name(folder, pk["id"])), safe_name(f.name, "Preset"),
                             {"groups": f.groups, "edit": f.edit, "source": f"{pk['title']}, {pk['author']}: {pk['page']}",
                              "license": pk["license"], "pack": pk["id"], "notes": f.notes}))
    return len(out)


def remove(tab, paths):
    for p in paths:
        try:
            os.remove(p)
            if not os.listdir(os.path.dirname(p)):
                os.rmdir(os.path.dirname(p))
        except OSError:
            pass


def _label(text, name="", wrap=True):
    w = QLabel(text)
    w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def _button(text, fn, name=""):
    b = QPushButton(text)
    b.setObjectName(name)
    b.setCursor(Qt.PointingHandCursor)
    b.setAutoDefault(False)
    b.clicked.connect(lambda _=False: fn())
    return b


class GetMoreDialog(QDialog):
    def __init__(self, tab):
        super().__init__(tab)
        self.tab, self.main = tab, tab.main
        self.setObjectName("getMore")
        self.setStyleSheet(CSS)
        self.setWindowTitle("Get more — thêm preset miễn phí")
        self.resize(660, 600)
        self.packs, self.have = catalog(), installed(tab)
        self.checks, self.rows, self.stopped, self.busy = {}, {}, False, set()
        self.sig, self.bridge, self.pool = FnSignal(), _Bridge(), QThreadPool()
        self.pool.setMaxThreadCount(2)
        self.sig.done.connect(self._fetched)
        self.bridge.progress.connect(self._progress)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 14)
        v.setSpacing(10)
        self.l_head, self.l_sub = _label("", "gmHead"), _label("", "gmSub")
        v.addWidget(self.l_head)
        v.addWidget(self.l_sub)
        self.pages = QStackedWidget()
        v.addWidget(self.pages, 1)
        self.pages.addWidget(self._scroll(self._choose_page()))
        self.terms, self.work = QWidget(), QWidget()
        self.pages.addWidget(self._scroll(self.terms))
        self.pages.addWidget(self._scroll(self.work))
        h = QHBoxLayout()
        self.b_back = _button("Quay lại", lambda: self._go(0))
        self.b_cancel = _button("Huỷ", self.reject)
        self.b_next = _button("Next", self._next, "gmMain")
        h.addWidget(self.b_back)
        h.addStretch(1)
        h.addWidget(self.b_cancel)
        h.addWidget(self.b_next)
        v.addLayout(h)
        self._go(0)

    @staticmethod
    def _scroll(w):
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setStyleSheet("QScrollArea{background:transparent}")
        sc.setWidget(w)
        w.setStyleSheet("")
        return sc

    # ------------------------------------------------------------ trang 1: chọn bộ
    def _choose_page(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 6, 0)
        v.setSpacing(8)
        for pk in self.packs:
            row = QFrame()
            row.setObjectName("gmRow")
            h = QHBoxLayout(row)
            h.setContentsMargins(12, 10, 12, 10)
            h.setSpacing(12)
            k = self.checks[pk["id"]] = QCheckBox()
            k.toggled.connect(self._buttons)
            h.addWidget(k, 0, Qt.AlignTop)
            mid = QVBoxLayout()
            mid.setSpacing(3)
            top = QHBoxLayout()
            top.addWidget(_label(pk["title"], "gmTitle", False))
            top.addWidget(_label(pk["tag"], "gmPersonal" if pk["personal"] else "gmOpen", False))
            top.addStretch(1)
            mid.addLayout(top)
            mid.addWidget(_label(pk["desc"]))
            mid.addWidget(_label(f"{pk['count']} preset · {pk['author']} · {pk['license']}", "gmSub"))
            h.addLayout(mid, 1)
            right = QVBoxLayout()
            right.addWidget(_button("Trang tác giả ↗", lambda pk=pk: self._open(pk["page"]), "gmLink"), 0, Qt.AlignRight)
            b = _button("", lambda pk=pk: self._remove(pk))
            right.addWidget(b, 0, Qt.AlignRight)
            h.addLayout(right)
            v.addWidget(row)
            self.rows[pk["id"]] = b
        v.addStretch(1)
        self._mark_installed()
        return w

    def _mark_installed(self):
        for pk in self.packs:
            n = len(self.have.get(pk["id"], ()))
            self.rows[pk["id"]].setText(f"Gỡ ({n} preset)")
            self.rows[pk["id"]].setVisible(n > 0)
            k = self.checks[pk["id"]]
            k.setEnabled(not n)
            k.setToolTip("Đã cài. Bấm Gỡ nếu muốn cài lại." if n else "")

    def _remove(self, pk):
        remove(self.tab, self.have.pop(pk["id"], []))
        self.tab.presets_changed()
        self.main.log(f"Đã gỡ bộ preset {pk['title']}")
        self._mark_installed()

    def chosen(self):
        return [pk for pk in self.packs if self.checks[pk["id"]].isChecked() and self.checks[pk["id"]].isEnabled()]

    # ------------------------------------------------------------ trang 2: cam kết
    def _terms_page(self):
        v = self._fresh(self.terms)
        for pk in self.chosen():
            if pk["personal"]:
                v.addWidget(_label(f"<b>{pk['title']}</b>, {pk['author']}<br>{pk['license']}. "
                                   f"<a style='color:#7fb2ff' href='{pk['page']}'>Xem điều khoản trên trang tác giả</a>"))
        for t in ("Bạn được dùng preset để chỉnh ảnh của mình, không dùng cho việc có thu tiền (chụp thuê, bán ảnh, quảng cáo).",
                  "Không bán, không đăng lại, không gửi file preset cho người khác. Ai cần thì tự tải ở trang tác giả.",
                  "File được tải thẳng từ trang tác giả về máy bạn. Muốn dùng cho việc thương mại, hãy mua giấy phép của tác giả."):
            v.addWidget(_label("•  " + t))
        v.addSpacing(8)
        self.k_pledge = QCheckBox()
        lab = _label(PLEDGE)
        lab.mousePressEvent = lambda _e: self.k_pledge.toggle()
        h = QHBoxLayout()
        h.addWidget(self.k_pledge, 0, Qt.AlignTop)
        h.addWidget(lab, 1)
        v.addLayout(h)
        v.addStretch(1)
        self.k_pledge.toggled.connect(self._buttons)
        for w in self.terms.findChildren(QLabel):
            w.setOpenExternalLinks(True)

    # ------------------------------------------------------------ trang 3: tải và cài
    def _work_page(self):
        v = self._fresh(self.work)
        self.jobs = {}
        for pk in self.chosen():
            row = QFrame()
            row.setObjectName("gmRow")
            g = QVBoxLayout(row)
            g.setContentsMargins(12, 10, 12, 10)
            g.addWidget(_label(pk["title"], "gmTitle"))
            st, bar = _label("Đang chờ…"), QProgressBar()
            bar.setTextVisible(False)
            bar.setFixedHeight(5)
            g.addWidget(st)
            g.addWidget(bar)
            alt = QWidget()
            h = QHBoxLayout(alt)
            h.setContentsMargins(0, 2, 0, 0)
            h.addWidget(_button("1. Mở trang tải ↗", lambda pk=pk: self._open(pk["page"])))
            h.addWidget(_button("2. Chọn file đã tải...", lambda pk=pk: self._pick(pk)))
            h.addStretch(1)
            g.addWidget(alt)
            v.addWidget(row)
            self.jobs[pk["id"]] = {"pk": pk, "st": st, "bar": bar, "alt": alt, "n": 0}
            if pk["url"]:
                alt.hide()
                self._download(pk)
            else:
                bar.hide()
                st.setText("Trang này không cho app tải thẳng. Bấm 1 để tải bản miễn phí ở trang tác giả, rồi bấm 2 và chọn file vừa tải.")
        v.addStretch(1)

    def _download(self, pk):
        d = tempfile.mkdtemp(prefix="ces_preset_")
        dest, last = os.path.join(d, pk["id"] + ".zip"), [0.0]

        def progress(n, total):
            if time.monotonic() - last[0] > .1 or n == total:
                last[0] = time.monotonic()
                self.bridge.progress.emit(pk["id"], n, total)

        def fn():
            try:
                if download.fetch(pk["url"], dest, progress, lambda: self.stopped):
                    return ("ok", d, dest)
                res = ("stop", "", "")
            except Exception as e:  # noqa: BLE001  (mạng, đĩa, trang lỗi: báo và cho chọn file tải tay)
                res = ("err", "", download.why(e))
            shutil.rmtree(d, ignore_errors=True)
            return res
        self.busy.add(pk["id"])
        self.pool.start(FnJob(0, fn, self.sig, pk["id"]))

    def _progress(self, pid, n, total):
        j = self.jobs.get(pid)
        if j and not self.stopped:
            j["bar"].setRange(0, 1000 if total else 0)
            j["bar"].setValue(int(1000 * n / total) if total else 0)
            j["st"].setText(f"Đang tải {n / 1e6:.1f}" + (f" / {total / 1e6:.1f}" if total else "") + " MB")

    def _fetched(self, _gen, res, pid):
        self.busy.discard(pid)
        kind, d, x = res if isinstance(res, tuple) else ("err", "", str(res).split("\n")[0])
        if kind == "ok" and not self.stopped:
            self._install(self.jobs[pid], [x])
        elif kind == "err" and not self.stopped:
            self._fail(self.jobs[pid], f"Không tải được: {x}. Bạn có thể tải ở trang tác giả rồi chọn file vừa tải.")
        if d:
            shutil.rmtree(d, ignore_errors=True)
        self._buttons()

    def _install(self, j, paths):
        try:
            j["n"] = install(self.tab, j["pk"], paths)
        except OSError as e:
            return self._fail(j, f"Không ghi được preset: {e}")
        if not j["n"]:
            return self._fail(j, "File này không có preset Lightroom nào đọc được.")
        j["bar"].hide()
        j["alt"].hide()
        j["st"].setText(f"✓ Đã cài {j['n']} preset vào panel Presets")
        j["st"].setStyleSheet("color:#8fdcae")
        self.tab.presets_changed()
        self.main.log(f"Get more: đã cài {j['pk']['title']}, {j['n']} preset")
        self._buttons()

    def _fail(self, j, text):
        j["bar"].hide()
        j["alt"].show()
        j["st"].setText(text)

    def _pick(self, pk):
        dl = os.path.join(os.path.expanduser("~"), "Downloads")
        paths, _ = QFileDialog.getOpenFileNames(self, f"Chọn file của bộ {pk['title']}", dl if os.path.isdir(dl) else "",
                                                "Preset Lightroom (*.zip *.xmp *.lrtemplate *.dng);;Tất cả (*.*)")
        if paths:
            self._install(self.jobs[pk["id"]], paths)

    # ------------------------------------------------------------ chuyển trang
    @staticmethod
    def _fresh(w):
        """Dựng lại nội dung của một trang -> layout trống."""
        if w.layout() is not None:
            QWidget().setLayout(w.layout())
            for c in w.findChildren(QWidget, options=Qt.FindDirectChildrenOnly):
                c.deleteLater()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 6, 0)
        v.setSpacing(9)
        return v

    def _go(self, i):
        self.pages.setCurrentIndex(i)
        head, sub = (("Chọn bộ preset", "Tích các bộ muốn cài. File được tải từ trang của tác giả."),
                     ("Cam kết sử dụng", "Các bộ sau miễn phí với điều kiện chỉ dùng cá nhân, phi thương mại."),
                     ("Tải và cài", "Cài xong, preset nằm trong panel Presets, mỗi bộ một nhóm."))[i]
        self.l_head.setText(head)
        self.l_sub.setText(sub)
        self.b_back.setVisible(i == 1)
        self._buttons()

    def _buttons(self, *_):
        i = self.pages.currentIndex()
        self.b_next.setText(("Next", "Đồng ý và cài", "Xong")[i])
        self.b_cancel.setVisible(i < 2 or bool(self.busy))
        self.b_next.setEnabled(bool(self.chosen()) if i == 0 else self.k_pledge.isChecked() if i == 1 else not self.busy)

    def _next(self):
        i = self.pages.currentIndex()
        if i == 0 and any(pk["personal"] for pk in self.chosen()):
            self._terms_page()
            self._go(1)
        elif i < 2:
            if i == 1:
                ok = self.main.cfg["app"].setdefault("personal_ok", {})
                ok.update({pk["id"]: time.strftime("%Y-%m-%d %H:%M") for pk in self.chosen() if pk["personal"]})
                self.main.save_cfg()
            self._go(2)
            self._work_page()
            self._buttons()
        else:
            self.accept()

    @staticmethod
    def _open(url):
        QDesktopServices.openUrl(QUrl(url))

    def done(self, r):
        self.stopped = True
        self.pool.waitForDone(3000)
        super().done(r)
