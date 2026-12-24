"""Ô preview của Culling: nạp ảnh, zoom, crop, xem bản đã chỉnh, tách ra cửa sổ riêng, cửa sổ xem lớn.

Ảnh hiện theo hai bước: bản JPG nhúng trong file (vài chục ms), rồi bản giải mã đúng cỡ màn hình. Cả hai chạy ở luồng nền."""
from __future__ import annotations

import html
import json
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from autoedit import quiet, sysmem
from autoedit.engine import colorprofile as cp, core, cropai, develop, fastjpeg, smartdn
from autoedit.library import cull, pipeline
from autoedit.ui.common.icons import icon
from autoedit.ui.common.shell import PM_CSS
from autoedit.ui.common.widgets import ItemRole, LoadTask, pil_to_qimage, rgb_to_qimage, u8_to_qimage
from autoedit.ui.culling.big_preview import BigPreview


class FloatPane(QWidget):
    """Cửa sổ riêng chứa ô preview khi bấm "Tách ra"; đóng cửa sổ là gắn lại vào Culling."""

    def __init__(self, main):
        super().__init__(main, Qt.Window)
        self.main = main
        self.setWindowTitle("Preview (Culling)")
        self.setObjectName("cullingPage")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(PM_CSS)
        self.resize(1000, 760)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        main._shortcuts(self)

    def closeEvent(self, e):
        super().closeEvent(e)
        QTimer.singleShot(0, self.main.dock_preview)


class PreviewMixin:
    """Trộn vào MainWindow."""

    def set_preview_pane(self, on):
        if self.float_win is not None and self.float_win.isVisible():
            if not on:
                self.float_win.close()
            return
        self.preview_pane.setVisible(on)
        if on and not self.split.moved:
            self.split.fit()
        if not on:
            self.view.setVisible(True)
        self.cfg["app"]["preview_pane"] = bool(on)

    def toggle_big_preview(self):
        """Space: mở / đóng cửa sổ xem ảnh lớn kiểu Preview của Photo Mechanic."""
        if self.big is not None and self.big.isVisible():
            self.big.close()
            return
        if self.big is None:
            self.big = BigPreview(self)
        self.preview_host.removeWidget(self.preview)
        self.big.attach()
        self.put_on_screen(self.big, self.pref("screen_big"))
        if self.cfg["app"].get("big_maximized", True) and QApplication.platformName() != "offscreen":
            self.big.showMaximized()
        else:
            self.big.show()
        self.big.raise_()
        self.big.activateWindow()
        self.preview.setFocus()

    def close_big_preview(self):
        if self.big is None or self.preview.parent() is self.preview_pane:
            return
        if self.big.isVisible():
            self.big.hide()
        self.big.detach()
        self.preview_host.insertWidget(1, self.preview, 1)
        self.preview.show()
        self.activateWindow()
        self.view.setFocus()

    def focus_caption(self):
        """Ctrl+I: đặt con trỏ vào ô caption dưới ảnh (ô này đang khuất thì mở cửa sổ Caption)."""
        if self.big_open() or not self.caption_bar.isVisible():
            self.edit_caption()
        else:
            self.caption_bar.edit.setFocus()

    def big_open(self):
        return self.big is not None and self.big.isVisible()

    # ------------------------------------------------------------ zoom 100%
    def toggle_zoom(self):
        self.preview.set_zoom(0 if self.preview.zoom else 1.0)

    def on_zoom(self, z):
        it = self.current_item()
        if z and it and not self.show_edited:
            self.request_full(it.path)

    def request_full(self, path):
        key = ("full", path)
        if key in self.preview_cache:
            self.preview.set_zoom_pix(self.preview_cache[key])
            return
        if key in self._ploading:
            return
        self._ploading.add(key)

        def load(p=path):
            return pil_to_qimage(core.fast_load(p, None)), "full"
        self.fast_pool.start(LoadTask(json.dumps(key), path, None, self.psig, fn=load))

    # ------------------------------------------------------------ ô preview: tách ra / thu gọn
    def pop_preview(self):
        if self.float_win is not None and self.float_win.isVisible():
            self.float_win.close()
            return
        if self.float_win is None:
            self.float_win = FloatPane(self)
        self.preview_pane.setParent(None)
        self.float_win.lay.addWidget(self.preview_pane)
        self.preview_pane.show()
        self.float_win.show()
        self.b_pop.setText("Gắn lại")
        self.b_pop.setIcon(icon("dock", 16, "#d0d0d0"))
        if not self.act_pane.isChecked():
            self.act_pane.setChecked(True)

    def dock_preview(self):
        self.preview_pane.setParent(None)
        self.split.insertWidget(1, self.preview_pane)
        self.preview_pane.setVisible(self.act_pane.isChecked())
        self.b_pop.setText("Tách ra")
        self.b_pop.setIcon(icon("popout", 16, "#d0d0d0"))
        self.split.moved = False
        self.split.fit()

    # ------------------------------------------------------------ preview
    def current_item(self):
        return self.catalog.by_path.get(self.current_path) if (self.catalog and self.current_path) else None

    def on_current_changed(self, cur, _prev):
        it = cur.data(ItemRole) if cur.isValid() else None
        old = self.current_item()
        if old is not None and old is not it:
            self.preview.exit_crop(apply=True)       # đang kéo khung crop: áp cho ảnh cũ, như LrC
            self.prev_path = old.path
        self.current_path = it.path if it else None
        self.reexport_stale(it)
        self._unpin(it)
        self.develop_tab.load_item(it)
        if self.in_retouch():
            self.retouch_tab.ensure().load_item(it)
        if getattr(self, "_in_em", False):
            self.edit_module.load_item(it)
        self.refresh_preview()
        if self.big_open():
            self.big.refresh()
        quiet.touch()
        self._near_wait.start()

    def _load_near(self):
        """Dừng lại ở một ảnh: nạp sẵn ảnh kế tiếp / trước đó."""
        row = self.view.currentIndex().row()
        for d in (1, -1, 2):
            idx = self.proxy.index(row + d, 0) if row >= 0 else None
            if idx is not None and idx.isValid():
                self.request_preview(idx.data(ItemRole).path, prefetch=True)

    def preview_side(self):
        """Cạnh dài ảnh xem trước: vừa đủ nét cho khung đang hiện (cửa sổ xem lớn đang mở thì theo màn hình)."""
        scr = self.screen().availableGeometry() if self.screen() else None
        screen = min(2560, max(scr.width(), scr.height())) if scr else 2048
        pane = max(self.preview.width(), self.preview.height()) * self.preview.devicePixelRatioF()
        return max(1000, int(screen if self.big_open() else min(screen, pane)))

    def request_preview(self, path, prefetch=False):
        """Ảnh đã nạp, hoặc None và nạp ở luồng nền. Ảnh đã nạp mà nhỏ hơn khung hiện tại vẫn trả về, và nạp lại bản nét hơn."""
        key, side = ("orig", path), self.preview_side()
        have = self.preview_cache.get(key)
        if have is not None:
            it = self.catalog.by_path.get(path) if self.catalog else None
            full = max(it.width, it.height) if it and it.width else 0
            if max(have.width(), have.height()) >= min(side, full or side) * .95 or key in self._ploading:
                return have
        elif key in self._ploading:
            return None
        self._ploading.add(key)
        fkey = ("fast", path)
        if have is None and not prefetch and fkey not in self.preview_cache and fkey not in self._ploading:
            # pha 1 (kiểu Photo Mechanic): ảnh preview JPEG nhúng sẵn trong file máy ảnh, đọc ~15 ms
            self._ploading.add(fkey)
            self.fast_pool.start(LoadTask(json.dumps(fkey), path, None, self.psig, fn=lambda p=path: self._fast_preview(p)))
        # pha 2: giải mã DCT thu nhỏ đúng cỡ màn hình
        self.preview_pool.start(LoadTask(json.dumps(key), path, None, self.psig, fn=lambda: self._big_view(path, side, prefetch)),
                                0 if prefetch else 1)
        return have

    def _big_view(self, path, side, prefetch):
        """Chạy ở luồng nền. Người dùng đã lật qua ảnh này thì bỏ, để ảnh đang xem khỏi phải chờ."""
        if path != self.current_path and (not prefetch or quiet.busy()):
            return None, "skip"
        u8 = core.load_u8(path, side)
        return u8_to_qimage(core.resize_long(u8, side)), None

    @staticmethod
    def _fast_preview(path):
        im = fastjpeg.embedded_preview(path, min_side=900)
        if im is None:
            return None, "none"
        return pil_to_qimage(im), "embedded"

    def on_preview_loaded(self, key, qimg, extra):
        """Luồng nền nạp xong một ảnh. Khoá cho biết loại: fast (JPG nhúng), orig, full (100 %), edit (bản đã chỉnh)."""
        k = tuple(json.loads(key))
        self._ploading.discard(k)
        if k[0] == "full":
            if qimg is not None:
                pm = QPixmap.fromImage(qimg)
                for old in [x for x in self.preview_cache if x[0] == "full"]:
                    self.preview_cache.pop(old)
                self.preview_cache[k] = pm
                if k[1] == self.current_path and self.preview.zoom and not self.show_edited:
                    self.preview.set_zoom_pix(pm)
            return
        if k[0] == "fast":
            if qimg is not None and ("orig", k[1]) not in self.preview_cache:
                self.preview_cache[k] = QPixmap.fromImage(qimg)
                if k[1] == self.current_path and not self.show_edited:
                    self.show_preview()
            return
        if qimg is None:
            if extra == "skip":
                if k[1] == self.current_path and k not in self.preview_cache:      # vừa quay lại đúng ảnh này
                    self.request_preview(k[1])
            elif k[1] == self.current_path:
                self.preview.set_message(f"Không đọc được ảnh: {extra}")
            return
        self.preview_cache[k] = QPixmap.fromImage(qimg)
        if k[0] == "orig":
            self.preview_cache.pop(("fast", k[1]), None)
        while len(self.preview_cache) > 24:
            self.preview_cache.popitem(last=False)
        sysmem.trim(self.preview_cache, sysmem.share(.02, 70, 400), lambda p: p.width() * p.height() * 4)
        if k[1] == self.current_path and k[0] == ("edit" if self.show_edited else "orig"):
            self.show_preview()

    def show_preview(self):
        """Hiện ảnh hiện tại từ cache: bản đã chỉnh, bản gốc, hoặc bản nhanh trong lúc chờ."""
        it = self.current_item()
        if not it:
            self.preview.set_message("Chọn một ảnh để xem")
            return
        if self.show_edited:
            pm = self.preview_cache.get(("edit", it.path, self._edit_sig(it)))
            if pm is None:
                return
            self.preview.full_size = None
            self.preview.set_image(pm, edited=True)
        else:
            pm = self.preview_cache.get(("orig", it.path)) or self.preview_cache.get(("fast", it.path))
            if pm is None:
                return
            fw, fh = it.width or pm.width(), it.height or pm.height()
            if (fw > fh) != (pm.width() > pm.height()):
                fw, fh = fh, fw
            self.preview.full_size = (fw, fh)
            self.preview.set_image(pm, crop=it.crop, key=it.path)
            if self.preview.zoom:
                fpm = self.preview_cache.get(("full", it.path))
                if fpm is not None:
                    self.preview.set_zoom_pix(fpm)
                else:
                    self.preview.zpix = None
                    self.request_full(it.path)
        self.update_info()
        if self.big_open():
            self.big.refresh_state()

    def _edit_sig(self, it):
        return json.dumps([self.effective(), it.crop, it.edit, cp.target_key(self.cfg, self.preset_dir),
                           self.cfg["logo"], self.cam_of(it), smartdn.key(develop.effective(it.edit), it.path),
                           cropai.key(develop.effective(it.edit), it.path, it.crop)])

    def refresh_preview(self):
        self.thumbs.edited.settings_changed()
        it = self.current_item()
        if not it:
            self.preview.set_message("Chọn một ảnh để xem")
            self.info.setText("")
            return
        if self.show_edited:
            sig = self._edit_sig(it)
            key = ("edit", it.path, sig)
            if key in self.preview_cache:
                self.show_preview()
                return
            make = self.photo_fn(it, min(self.preview_side(), 2000), sharp=False)
            self.preview.set_message("Đang tạo bản xem trước đã chỉnh...")
            self.preview_pool.start(LoadTask(json.dumps(list(key)), it.path, None, self.psig, fn=lambda: (make(), None)))
        else:
            if self.request_preview(it.path) is not None:
                self.show_preview()
            else:
                self.preview.set_message("Đang tải...")
        self.update_info()

    def photo_fn(self, it, side, edited=True, sharp=True):
        """Hàm (chạy ở luồng nền) trả QImage cạnh dài khoảng side px: bản đã chỉnh, crop, gắn logo; edited=False: ảnh gốc.
        sharp: ảnh crop hẹp thì đọc lớn hơn để phần còn lại vẫn đủ nét."""
        path = it.path
        if not edited:
            return lambda: pil_to_qimage(core.fast_load(path, side))
        opts = self.effective()
        auto = self.item_auto(it)
        target = self.target_for(it) if auto else None
        cfg = json.loads(json.dumps(self.cfg))
        cfg["output"]["max_long_edge"] = 0
        crop, logo = it.crop, self.item_logo(it, opts)
        edit, cam = dict(it.edit or {}), self.cam_of(it)
        long = max(it.width, it.height, 1)
        if crop and sharp:
            side = round(side / max(.05, min(1.0, max(crop[2] * it.width, crop[3] * it.height) / long)))
        side = min(side, long) if long > 1 else side
        sc = side / long
        light = not develop.effective(edit) and not (auto and target)          # đã chỉnh: ảnh RAW phải dựng từ bản giải mã, đúng thứ AI đã đo và sẽ xuất

        def make():
            out = pipeline.render(pipeline.load(path, side, edit, light=light), edit, auto, target, cfg, crop, nr_scale=sc,
                                  px_scale=sc, seed=pipeline.seed_of(path), logo=logo, cam=cam, path=path)
            return rgb_to_qimage(out)
        return make

    def toggle_edited(self, on):
        self.show_edited = on
        if on and self.preview.crop_mode:
            self.preview.exit_crop(apply=False)
        self.refresh_preview()

    def update_info(self):
        """Dòng thông tin dưới ô preview: thông số chụp, điểm lọc, trạng thái."""
        it = self.current_item()
        if not it:
            self.info.setText("")
            return
        t = datetime.fromtimestamp(it.capture).strftime("%d/%m/%Y %H:%M:%S.%f")[:-4] if it.capture else "?"
        esc = html.escape
        cam = esc(it.camera or "không rõ máy")
        if self.cam_of(it) is not None:
            cam += " <span style='color:#81c784'>(đã bù màu máy)</span>"
        parts = [f"<b>{esc(it.name)}</b>  ·  {cam}  ·  {t}  ·  {it.width}x{it.height}"]
        if it.analysis:
            a = it.analysis
            line = (f"{cull.describe(a) or 'cần phân tích lại'} · mặt {a.get('n_faces', 0)} · "
                    f"sáng trung vị {a['L_median']:.0f} · cháy {a['clip_hi'] * 100:.1f}% · điểm {it.score}")
            if a.get("people"):
                line += f" · người {len(a['people'])}"
            if it.extra.get("group_n"):
                line += " · " + ", ".join(cull.group_text(it.extra))
            parts.append(line)
        st = {"new": "chưa phân tích", "analyzing": "đang phân tích", "ready": "sẵn sàng", "exporting": "đang xuất",
              "exported": "đã xuất", "error": "lỗi"}.get(it.status, it.status)
        line = f"Trạng thái: {st}"
        if it.rejected:
            line += f" · <span style='color:#ef5350'>LOẠI: {esc(it.cull_reason) if it.auto_reject else 'thủ công'}</span>"
        elif it.cull_ok is False:
            line += f" · <span style='color:#ffb74d'>Cảnh báo: {esc(it.cull_reason)}</span>"
        if it.export_path:
            line += f" · {esc(it.export_path)}"
        if it.extra.get("stale"):
            line += " · <span style='color:#ffb74d'>↻ đã sửa sau khi xuất, bấm xuất để có file mới</span>"
        if it.ftp:
            line += f" · FTP: {it.ftp}"
        if it.message:
            line += f" · {esc(it.message)}"
        parts.append(line)
        self.info.setText("<br>".join(parts))

    # ------------------------------------------------------------ crop
    def toggle_crop(self):
        if self.preview.crop_mode:
            self.preview.exit_crop(apply=True)
            return
        if self.show_edited:
            self.b_edit.setChecked(False)
        if self.current_item():
            self.preview.enter_crop()
        self.b_crop.setChecked(self.preview.crop_mode)

    def on_crop_applied(self, crop):
        it = self.current_item()
        if self._set_crops([(it, crop)] if it else []):
            self.log(f"Crop {it.name}: " + ("bỏ crop" if not crop else f"{crop[2] * 100:.0f}% x {crop[3] * 100:.0f}%"))

    def _set_crops(self, pairs):
        """[(ảnh, khung)] -> số ảnh thật sự đổi. Không tự xuất: ảnh đã xuất được gắn dấu ↻."""
        pairs = [(it, c) for it, c in pairs if it.crop != c]
        for it, c in pairs:
            it.crop = c
        if pairs:
            self.mark_stale([it for it, _c in pairs])
            self._touch([it for it, _c in pairs])
        return len(pairs)

    def clear_crop(self):
        if self.preview.crop_mode:
            self.preview.exit_crop(apply=False)
        self.preview.crop = None
        self.preview.update()
        self.on_crop_applied(None)
