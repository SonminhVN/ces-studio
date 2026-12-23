"""Chạy hàng loạt hoặc theo dõi thư mục (watch) để xử lý ảnh liên tục.

Ví dụ:
  python -m autoedit.app --input "D:/Anh_goc" --output "D:/Anh_xuat" --logo logo.png
  python -m autoedit.app --input in --output out --watch          # chạy liên tục, ảnh mới vào là xử lý
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

from autoedit import paths
from autoedit.engine import colorprofile as cp
from autoedit.engine import core, raw
from autoedit.library import pipeline
from autoedit.library.catalog import read_meta

EXTS = (".jpg", ".jpeg") + raw.EXTS

_W_TARGET = None
_W_CONFIG = None
_W_CAMS = None


def _init_worker(target, config, cams=None):
    global _W_TARGET, _W_CONFIG, _W_CAMS
    _W_TARGET, _W_CONFIG, _W_CAMS = target, config, cams


def _analyze(src):
    try:
        return src, pipeline.analyze_job(src, _W_CONFIG), None
    except Exception as e:  # noqa: BLE001
        return src, None, f"{type(e).__name__}: {e}"


def _work(src, dst, pre=None):
    try:
        c = _W_CONFIG
        crop = None
        if c.get("_cull") or c.get("_auto_crop"):
            a = pre or pipeline.analyze_job(src, c)
            if c.get("_cull") and not a["cull_ok"]:
                return src, {"bo_qua": a["cull_reason"]}, None
            if c.get("_auto_crop"):
                crop = a["auto_crop"]
        cam = cp.camera_matrix(_W_CAMS, read_meta(src).get("camera")) if _W_CAMS else None
        info = pipeline.export_job({"src": src, "dst": dst, "crop": crop, "color": True, "logo": True,
                                    "target": _W_TARGET, "config": c, "cam": cam})
        return src, info, None
    except Exception as e:  # noqa: BLE001
        return src, None, f"{type(e).__name__}: {e}"


def out_path(src, in_dir, out_dir, suffix):
    rel = os.path.relpath(src, in_dir)
    base, _ = os.path.splitext(rel)
    p = os.path.join(out_dir, base + suffix + ".jpg")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def list_images(in_dir, out_dir):
    out_abs = os.path.abspath(out_dir)
    for root, dirs, files in os.walk(in_dir):
        if os.path.abspath(root).startswith(out_abs):
            continue
        dirs[:] = [d for d in dirs if not os.path.abspath(os.path.join(root, d)).startswith(out_abs)]
        for f in sorted(files):
            if f.lower().endswith(EXTS) and not f.startswith("."):
                yield os.path.join(root, f)


class Runner:
    def __init__(self, in_dir, out_dir, ref, config, workers=None, log=print, preset_dir=None):
        self.in_dir, self.out_dir = in_dir, out_dir
        self.config = config
        self.log = log
        os.makedirs(out_dir, exist_ok=True)
        preset_dir = preset_dir or "presets"
        name = config["app"].get("preset") or ""
        pr = cp.load_preset(preset_dir, name) if name else None
        if name and not pr:
            self.log(f"Không tìm thấy preset '{name}' trong {preset_dir}, dùng màu mặc định.")
        self.cams = cp.load_cameras(preset_dir) if config.get("camera_calib", {}).get("enabled", True) else None
        if self.cams and self.cams["cameras"]:
            self.log(f"Bù màu theo máy: chuẩn {self.cams['reference']}, {len(self.cams['cameras'])} máy đã hiệu chỉnh")
        if pr:
            self.log(f"Auto màu theo preset '{name}'")
            self.target = pr
            ref = None
        else:
            self.log("Đang đọc ảnh mẫu..." if ref else "Auto màu theo màu mặc định.")
            self.target = core.build_target(ref, config)
        if ref:
            t = self.target
            self.log(f"  Mẫu: sáng trung vị L={t['L_percentiles'][50]:.1f}, "
                     f"mặt L={t['face_L']:.1f}{'' if t['face_found_in_ref'] else ' (mặc định, không thấy mặt trong mẫu)'}")
        self.workers = workers or max(1, (os.cpu_count() or 2) - 1)
        self.report = os.path.join(out_dir, "_baocao.csv")
        self.stop = False
        self.skipped: set[str] = set()

    def _write_report(self, rows):
        new = not os.path.exists(self.report)
        with open(self.report, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["thoi_gian", "file", "trang_thai", "chi_tiet"])
            for r in rows:
                w.writerow(r)

    def run_batch(self, files, progress=None):
        suffix = self.config["output"].get("suffix", "")
        jobs = [(f, out_path(f, self.in_dir, self.out_dir, suffix)) for f in files]
        if not jobs:
            return 0, 0
        ok = fail = 0
        rows = []
        t0 = time.time()
        with ProcessPoolExecutor(max_workers=self.workers, initializer=_init_worker,
                                 initargs=(self.target, self.config, self.cams)) as ex:
            pre = {}
            cc = self.config["cull"]
            if self.config.get("_cull") and cc.get("dup_enabled") and not cc.get("group_off"):
                pre, jobs, rows = self._dup_pass(ex, jobs)
            futs = [ex.submit(_work, s, d, pre.get(s)) for s, d in jobs]
            for i, fu in enumerate(as_completed(futs), 1):
                src, info, err = fu.result()
                name = os.path.relpath(src, self.in_dir)
                ts = time.strftime("%Y-%m-%d %H:%M:%S")
                if err:
                    fail += 1
                    self.log(f"[{i}/{len(jobs)}] LỖI {name}: {err}")
                    rows.append([ts, name, "loi", err])
                else:
                    ok += 1
                    if "bo_qua" in info:
                        self.skipped.add(src)
                        self.log(f"[{i}/{len(jobs)}] BỎ QUA {name}: {info['bo_qua']}")
                        rows.append([ts, name, "bo_qua", info["bo_qua"]])
                        continue
                    self.log(f"[{i}/{len(jobs)}] OK {name}  ({info.get('t')}s)")
                    rows.append([ts, name, "ok", json.dumps(info, ensure_ascii=False)])
                if progress:
                    progress(i, len(jobs))
                if self.stop:
                    for f in futs:
                        f.cancel()
                    break
        self._write_report(rows)
        self.log(f"Xong {ok} ảnh, lỗi {fail}, {time.time() - t0:.1f}s")
        return ok, fail

    def _dup_pass(self, ex, jobs):
        """Lượt 1 (khi bật lọc ảnh lặp): phân tích tất cả, chia nhóm, chỉ giữ ảnh tốt nhất mỗi nhóm."""
        from types import SimpleNamespace
        from autoedit.library import cull
        res = {}
        for fu in as_completed([ex.submit(_analyze, s) for s, _ in jobs]):
            src, a, err = fu.result()
            if a:
                res[src] = a
        objs = []
        for src, a in res.items():
            m = read_meta(src)
            objs.append(SimpleNamespace(name=os.path.basename(src), path=src, camera=m["camera"], capture=m["capture"],
                                        analysis=a["analysis"], score=a["score"], ok=a["cull_ok"]))
        cc = self.config["cull"]
        keep = max(1, cull.keep_count(cc))
        drop, rows = {}, []
        for g in cull.group_items(objs, cc):
            good = [o for o, _s, _b in cull.group_rank([o for o in g if o.ok], cc)]
            for o in good[keep:]:
                drop[o.path] = f"ảnh lặp (nhóm {len(g)} ảnh, giữ {keep} tấm tốt nhất)"
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        for src, why in drop.items():
            self.skipped.add(src)
            name = os.path.relpath(src, self.in_dir)
            self.log(f"BỎ QUA {name}: {why}")
            rows.append([ts, name, "bo_qua", why])
        return res, [(s, d) for s, d in jobs if s not in drop], rows

    def pending(self):
        suffix = self.config["output"].get("suffix", "")
        res = []
        for f in list_images(self.in_dir, self.out_dir):
            if f in self.skipped:
                continue
            d = out_path(f, self.in_dir, self.out_dir, suffix)
            if not os.path.exists(d) or os.path.getmtime(d) < os.path.getmtime(f):
                res.append(f)
        return res

    def watch(self, interval=3.0):
        self.log(f"Đang theo dõi thư mục: {self.in_dir}  (Ctrl+C để dừng)")
        sizes = {}
        while not self.stop:
            ready = []
            for f in self.pending():
                try:
                    sz = os.path.getsize(f)
                except OSError:
                    continue
                if sizes.get(f) == sz and sz > 0:   # file đã copy xong (kích thước không đổi)
                    ready.append(f)
                sizes[f] = sz
            if ready:
                self.run_batch(ready)
                for f in ready:
                    sizes.pop(f, None)
            time.sleep(interval)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Chỉnh ảnh tự động: sáng, màu, mặt, logo")
    ap.add_argument("--input", "-i", required=True, help="Thư mục ảnh gốc (JPG)")
    ap.add_argument("--output", "-o", required=True, help="Thư mục xuất")
    ap.add_argument("--ref", "-r", help="Ảnh mẫu đạt chuẩn (không ghi: màu mặc định của app)")
    ap.add_argument("--logo", "-l", help="Logo PNG nền trong suốt")
    ap.add_argument("--config", "-c", default=paths.CONFIG_PATH)
    ap.add_argument("--watch", "-w", action="store_true", help="Chạy liên tục, tự xử lý ảnh mới")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--preset", "-p", help="Tên preset màu (trong thư mục presets cạnh config.json)")
    ap.add_argument("--auto-crop", action="store_true", help="Tự động crop bỏ phần thừa")
    ap.add_argument("--cull", action="store_true", help="Tự động bỏ qua ảnh mờ / cháy sáng")
    ap.add_argument("--loc-lap", action="store_true", help="(cùng --cull) gộp ảnh lặp, chỉ giữ ảnh tốt nhất mỗi nhóm")
    ap.add_argument("--loai-khong-mat", action="store_true", help="(cùng --cull) loại ảnh không thấy mặt người")
    ap.add_argument("--mat-net", type=float, metavar="N", help="(cùng --cull) loại ảnh có mặt nét dưới N (0..100)")
    ap.add_argument("--chu-the-net", type=float, metavar="N",
                    help="(cùng --cull) loại ảnh chủ thể nét dưới N (0..100, mặc định theo config; 0 = tắt)")
    a = ap.parse_args(argv)

    cfg = core.load_config(a.config)
    if a.logo:
        cfg["logo"]["path"] = a.logo
    cfg["_auto_crop"], cfg["_cull"] = a.auto_crop, (a.cull or a.loc_lap or a.loai_khong_mat
                                                 or a.mat_net is not None or a.chu_the_net is not None)
    if a.loc_lap:
        cfg["cull"].update(dup_enabled=True, group_off=False)
    if a.loai_khong_mat:
        cfg["cull"]["require_face"] = True
    if a.mat_net is not None:
        cfg["cull"].update(face_blur_on=a.mat_net > 0, face_min=a.mat_net)
    if a.chu_the_net is not None:
        cfg["cull"].update(subj_blur_on=a.chu_the_net > 0, subj_min=a.chu_the_net)
    if a.preset is not None:
        cfg["app"]["preset"] = a.preset
    ref = a.ref or cfg["app"].get("ref") or None
    pdir = os.path.join(os.path.dirname(os.path.abspath(a.config)), "presets")
    r = Runner(a.input, a.output, ref, cfg, a.workers, preset_dir=pdir)
    try:
        if a.watch:
            r.watch()
        else:
            r.run_batch(r.pending())
    except KeyboardInterrupt:
        print("Đã dừng.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
