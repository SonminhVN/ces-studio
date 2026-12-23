"""Tethered Capture: ảnh vừa chụp hiện thẳng trong Develop.

App nhận file, không điều khiển máy ảnh: phần mềm của hãng (qua cáp USB) hoặc chính máy ảnh (qua FTP) ghi ảnh vào thư mục, app
đưa ảnh vào danh sách, chỉnh màu theo lựa chọn rồi hiện ảnh mới nhất."""
from __future__ import annotations

import os
import time

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QRadioButton, QToolButton, QVBoxLayout)

from autoedit.ui.common import theme
from autoedit.ui.common.shell import fill_presets
from autoedit.ui.common.theme import icon
from autoedit.ui.culling.big_preview import exif_details
from autoedit.ui.develop.copy_dialog import DEFAULT_SYNC
from autoedit.ui.prefs.ops import play

PREV = "@prev"
SOFT = ("Cắm máy vào máy tính, mở phần mềm chụp của hãng (EOS Utility, NX Tether, Imaging Edge, X Acquire, LUMIX Tether...) rồi đặt nơi "
        "lưu ảnh đúng vào thư mục này. Bấm máy trên thân máy hoặc trong phần mềm của hãng.")
CAM = ("App tự làm máy chủ FTP, máy ảnh cùng mạng Wi-Fi hoặc mạng dây gửi ảnh thẳng vào. Cửa sổ kế tiếp hiện địa chỉ, tên đăng nhập và mật khẩu "
       "để nhập vào máy ảnh.")
FTP = "Máy ảnh gửi ảnh lên một máy chủ FTP khác, app tải về ngay. Máy chủ và thư mục chọn ở cửa sổ kế tiếp."


def fill_look(c, main, now):
    """Ô chọn chỉnh màu cho ảnh mới."""
    fill_presets(c, main, "Không chỉnh")
    c.insertItem(1, "Giống ảnh chụp trước", PREV)
    c.setCurrentIndex(max(0, c.findData(now)))


class TetherDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        c = main.cfg.get("tether") or {}
        self.setWindowTitle("Tethered Capture")
        self.setMinimumWidth(620)
        theme.style_dialog(self)
        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(9)
        g.setColumnStretch(1, 1)
        self.e_name = QLineEdit(time.strftime("Buổi chụp %d-%m-%Y"))
        self.e_name.setToolTip("Ảnh chụp trong buổi được gom vào bộ sưu tập mang tên này")
        g.addWidget(QLabel("Tên buổi chụp"), 0, 0)
        g.addWidget(self.e_name, 0, 1, 1, 2)
        self.r_dir = QRadioButton("Dây USB, qua phần mềm của hãng")
        self.r_cam = QRadioButton("Máy ảnh gửi thẳng vào app qua Wi-Fi")
        self.r_ftp = QRadioButton("Máy chủ FTP có sẵn")
        {"ftp": self.r_ftp, "cam": self.r_cam}.get(c.get("source"), self.r_dir).setChecked(True)
        g.addWidget(QLabel("Nhận ảnh từ"), 1, 0)
        g.addWidget(self.r_dir, 1, 1, 1, 2)
        g.addWidget(self.r_cam, 2, 1, 1, 2)
        g.addWidget(self.r_ftp, 3, 1, 1, 2)
        self.e_dir = QLineEdit(c.get("dir") or (main.catalog.folder if main.catalog else ""))
        self.b_dir = QPushButton("Chọn...")
        self.b_dir.clicked.connect(self._pick)
        self.l_dir = QLabel("Thư mục")
        g.addWidget(self.l_dir, 4, 0)
        g.addWidget(self.e_dir, 4, 1)
        g.addWidget(self.b_dir, 4, 2)
        self.l_note = QLabel()
        self.l_note.setWordWrap(True)
        self.l_note.setStyleSheet("color:#9a9a9a")
        g.addWidget(self.l_note, 5, 1, 1, 2)
        self.c_look = QComboBox()
        fill_look(self.c_look, main, c.get("look", ""))
        g.addWidget(QLabel("Chỉnh màu ảnh mới"), 6, 0)
        g.addWidget(self.c_look, 6, 1, 1, 2)
        self.k_follow = QCheckBox("Tự chuyển sang ảnh vừa chụp")
        self.k_follow.setChecked(c.get("follow", True))
        g.addWidget(self.k_follow, 7, 1, 1, 2)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(12)
        lay.addLayout(g)
        lab = QLabel("App nhận và hiện ảnh. App không bấm máy, không đổi thông số máy và không có live view.")
        lab.setStyleSheet("color:#9a9a9a")
        lay.addWidget(lab)
        bb = QDialogButtonBox()
        self.b_ok = bb.addButton("Bắt đầu", QDialogButtonBox.AcceptRole)
        self.b_ok.setObjectName("primary")
        bb.addButton("Huỷ", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.r_ftp.toggled.connect(self._sync)
        self.r_cam.toggled.connect(self._sync)
        self.e_dir.textChanged.connect(self._sync)
        self._sync()

    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "Thư mục phần mềm của hãng lưu ảnh vào", self.e_dir.text())
        if d:
            self.e_dir.setText(os.path.normpath(d))

    def _sync(self, *_):
        src = self.source()
        for w in (self.l_dir, self.e_dir, self.b_dir):
            w.setVisible(src == "dir")
        self.l_note.setText({"ftp": FTP, "cam": CAM, "dir": SOFT}[src])
        self.b_ok.setEnabled(src != "dir" or os.path.isdir(self.e_dir.text().strip()))

    def source(self):
        return "ftp" if self.r_ftp.isChecked() else "cam" if self.r_cam.isChecked() else "dir"

    def values(self):
        return {"name": self.e_name.text().strip() or time.strftime("Buổi chụp %d-%m-%Y"), "source": self.source(),
                "dir": os.path.normpath(self.e_dir.text().strip() or "."), "look": self.c_look.currentData() or "", "follow": self.k_follow.isChecked()}


class TetherBar(QFrame):
    """Thanh dưới ảnh ở Develop: tên buổi, số ảnh, thông số ảnh vừa chụp, chỉnh màu, dừng."""

    def __init__(self, tether):
        super().__init__()
        self.setObjectName("tetherBar")
        self.setStyleSheet("#tetherBar{background:#232323;border-top:1px solid #141414}"
                           "#tetherBar QLabel#shot{color:#f0f0f0;font-size:15px;font-weight:600}")
        s, h = tether, QHBoxLayout(self)
        h.setContentsMargins(12, 7, 8, 7)
        h.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.l_name, self.l_last = QLabel(), QLabel()
        self.l_last.setStyleSheet("color:#9a9a9a")
        col.addWidget(self.l_name)
        col.addWidget(self.l_last)
        h.addLayout(col)
        h.addStretch(1)
        self.l_shot = QLabel("Chờ ảnh đầu tiên")
        self.l_shot.setObjectName("shot")
        h.addWidget(self.l_shot)
        h.addStretch(1)
        lab = QLabel("Ảnh mới")
        lab.setStyleSheet("color:#9a9a9a")
        h.addWidget(lab)
        self.c_look = QComboBox()
        self.c_look.setMinimumContentsLength(18)
        self.c_look.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.c_look.setToolTip("Chỉnh màu tự áp cho ảnh mới. “Giống ảnh chụp trước”: chép mọi chỉnh sửa của tấm chụp ngay trước, không chép crop")
        fill_look(self.c_look, s.main, s.o["look"])
        self.c_look.activated.connect(lambda _i: s.set(look=self.c_look.currentData() or ""))
        h.addWidget(self.c_look)
        self.k_follow = QCheckBox("Tự xem")
        self.k_follow.setToolTip("Ảnh vừa chụp hiện lên ngay. Đang kéo thanh hoặc crop dở thì app chờ bạn xong")
        self.k_follow.setChecked(s.o["follow"])
        self.k_follow.toggled.connect(lambda on: s.set(follow=on))
        h.addWidget(self.k_follow)
        b = QPushButton("Dừng")
        b.setToolTip("Kết thúc buổi chụp. Ảnh đã nhận giữ nguyên trong thư mục")
        b.clicked.connect(s.main.stop_tether)
        h.addWidget(b)
        b = QToolButton()
        b.setIcon(icon("close", 12, "#9a9a9a", "#ffffff"))
        b.setAutoRaise(True)
        b.setToolTip("Ẩn thanh này (Ctrl+T). Vẫn nhận ảnh")
        b.clicked.connect(self.hide)
        h.addWidget(b)


class Tether(QObject):
    """Một buổi chụp đang chạy. main.tether là đối tượng này, None khi không chụp."""

    def __init__(self, main, o):
        super().__init__(main)
        self.main, self.o, self.n = main, o, 0
        self.last = main.current_item()        # ảnh "trước" của tấm đầu tiên: ảnh đang xem khi bắt đầu
        self.want = None                       # ảnh mới đang chờ hiện (người dùng còn đang kéo dở)
        self.t_show = QTimer(self)
        self.t_show.setInterval(150)
        self.t_show.timeout.connect(self._show)
        self.bar = TetherBar(self)
        main.develop_tab.center.layout().addWidget(self.bar)
        self._labels()

    def set(self, **kw):
        self.o.update(kw)
        self.main.cfg["tether"] = {k: self.o[k] for k in ("source", "dir", "look", "follow")}
        self.main.save_cfg()

    def toggle_bar(self):
        self.bar.setVisible(not self.bar.isVisible())

    def _labels(self):
        self.bar.l_name.setText(f"{self.o['name']} · {self.n} ảnh")
        it = self.last if self.n else None
        self.bar.l_last.setText(it.name if it else {"ftp": "Nhận từ máy chủ FTP", "cam": "Máy ảnh gửi qua Wi-Fi"}.get(self.o["source"], self.o["dir"]))
        if it:
            ex = exif_details(it.path)
            shot = [ex.get("shutter"), ex.get("aperture"), f"ISO {ex['iso']}" if ex.get("iso") else ""]
            self.bar.l_shot.setText("    ".join(x for x in shot if x) or "Ảnh không có thông số chụp")

    def arrived(self, items):
        """Ảnh mới đã vào danh sách: chỉnh màu, gom vào bộ của buổi chụp, hiện tấm mới nhất."""
        if not items:
            return
        m, t = self.main, self.main.develop_tab
        items = sorted(items, key=lambda i: (i.capture, i.seq))
        look, src = self.o["look"], self.last
        if look == PREV:
            if src is not None and src.edit:
                t._apply_to(items, src.edit, None, DEFAULT_SYNC, f"Giống ảnh trước ({src.name})")
        elif look:
            t.apply_dev_preset(look, items)
        self.last = items[-1]
        self.n += len(items)
        play(m.pref("snd_tether"))
        m.add_to_collection(self.o["name"], items)
        self._labels()
        if self.o["follow"]:
            self.want = items[-1]
            self._show()

    def _show(self):
        busy = QApplication.mouseButtons() != Qt.NoButton or QApplication.activeModalWidget() is not None or (
            self.main.in_edit() and self.main.develop_tab.tool is not None)
        if busy:
            self.t_show.start()
            return
        self.t_show.stop()
        it, self.want = self.want, None
        if it is not None:
            self.main._reselect(it)

    def close(self):
        self.t_show.stop()
        self.bar.parentWidget().layout().removeWidget(self.bar)
        self.bar.hide()
        self.bar.deleteLater()
        self.deleteLater()


class TetherMixin:
    """Cho cửa sổ chính."""
    tether = None

    def start_tether(self):
        d = TetherDialog(self)
        if d.exec():
            self.run_tether(d.values())

    def run_tether(self, o):
        self.stop_tether()
        was = (self.act_live.isChecked(), self.ftp_in is not None, self.cam_ftp is not None)
        if o["source"] == "ftp":
            if self.ftp_in is None:
                self.receive_ftp()
            if self.ftp_in is None:                 # bấm Huỷ ở cửa sổ máy chủ
                return
        elif o["source"] == "cam":
            if self.cam_ftp is None and not self.start_cam_ftp():
                self.open_cam_ftp()                 # cổng bận, chưa có thư mục: sửa ở cửa sổ này
                return
            self.open_cam_ftp()
        elif self.catalog and os.path.normcase(os.path.abspath(o["dir"])) == os.path.normcase(os.path.abspath(self.catalog.folder)):
            self.act_live.setChecked(True)
        else:
            self.open_folder(o["dir"])              # mở thư mục cũng bật Live Ingest
        self.tether = Tether(self, o)
        self.tether.set()
        self.tether.was = was
        self.tabs.setCurrentWidget(self.develop_tab)
        self.log(f"Tethered Capture: bắt đầu “{o['name']}”")

    def stop_tether(self):
        t, self.tether = self.tether, None
        if t is None:
            return
        live, ftp, cam = t.was
        if t.o["source"] == "ftp" and not ftp:
            self.stop_ftp_in()
        if t.o["source"] == "cam" and not cam:
            self.stop_cam_ftp()
        if not live and self.act_live.isChecked():
            self.act_live.setChecked(False)
        self.log(f"Tethered Capture: đã dừng “{t.o['name']}”, nhận {t.n} ảnh")
        t.close()
