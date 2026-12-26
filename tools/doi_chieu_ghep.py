"""So Photo Merge của bản 2.0 (native/src/merge.rs) với OpenCV ở bản 1.x, trên các tấm giả cắt từ một ảnh thật.

    python3 tools/doi_chieu_ghep.py ảnh.jpg thư_mục_ra [cạnh_dài]        (cần: cd native && cargo build --release --example ghep)"""
import os
import subprocess
import sys
import tempfile
import time

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.engine import core, merge  # noqa: E402

exe = os.path.join(ROOT, "native", "target", "release", "examples", "ghep")
rgb, out = core.load_rgb(sys.argv[1], int(sys.argv[3]) if len(sys.argv) > 3 else 1800), sys.argv[2]
h, w = rgb.shape[:2]


def rust(kind, imgs):
    with tempfile.TemporaryDirectory() as d:
        for i, im in enumerate(imgs):
            u = (np.clip(im, 0, 1) * 255 + .5).astype(np.uint8)
            open(f"{d}/{i}", "wb").write(np.uint32([u.shape[1], u.shape[0]]).tobytes() + u.tobytes())
        r = subprocess.run([exe, kind, f"{d}/ra", *[f"{d}/{i}" for i in range(len(imgs))]], capture_output=True, text=True)
        print("  2.0:", r.stdout.strip(), r.stderr.strip()[-300:])
        if r.returncode:
            return None
        b = open(f"{d}/ra", "rb").read()
        ww, hh = np.frombuffer(b[:8], "<u4")
        return np.frombuffer(b[8:], np.uint8).reshape(hh, ww, 3).astype(np.float32) / 255


def save(name, im):
    cv2.imwrite(os.path.join(out, name), cv2.cvtColor((im * 255 + .5).astype(np.uint8), cv2.COLOR_RGB2BGR))


def fit(a, b):
    """Lệch trung bình của a so với b sau khi tìm chỗ khớp nhất (điểm mốc, phép chiếu, bù sáng)."""
    ga, gb = ((cv2.cvtColor(x, cv2.COLOR_RGB2GRAY) * 255).astype(np.uint8) for x in (a, b))
    orb = cv2.ORB_create(4000)
    (ka, da), (kb, db) = orb.detectAndCompute(ga, None), orb.detectAndCompute(gb, None)
    m = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(da, db)
    pa, pb = np.float32([ka[i.queryIdx].pt for i in m]), np.float32([kb[i.trainIdx].pt for i in m])
    H, ok = cv2.findHomography(pa, pb, cv2.RANSAC, 4)
    q = cv2.perspectiveTransform(pa[None], H)[0]
    e = np.linalg.norm(q - pb, axis=1)[ok[:, 0] > 0]
    return f"{int(ok.sum())} điểm chung, lệch {np.median(e):.2f} px"


print("HDR: 3 tấm -2, 0, +2 EV, lệch tay 5 và 9 điểm ảnh")
lin = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
shot = lambda ev, x, y: (lambda v: np.where(v <= .0031308, v * 12.92, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055))(np.clip(lin * 2. ** ev, 0, 1))[y:h - 12 + y, x:w - 12 + x].astype(np.float32)
imgs = [shot(-2, 5, 3), shot(0, 0, 0), shot(2, 9, 6)]
t = time.time()
a = merge.hdr(imgs)
print(f"  1.x: {a.shape[1]} x {a.shape[0]}, {time.time() - t:.2f} giây")
b = rust("hdr", imgs)
# canh hai kết quả theo góc rồi so
y, x = 9, 9
best = min((float(np.abs(a[12:-12, 12:-12] - np.roll(np.pad(b, ((0, a.shape[0] - b.shape[0]), (0, a.shape[1] - b.shape[1]), (0, 0))), (j, i), (0, 1))[12:-12, 12:-12]).mean()), i, j) for i in range(0, 10) for j in range(0, 7)) if b.shape[0] <= a.shape[0] else None
print("  lệch trung bình", best and round(best[0] * 255, 2), "/255 ở", best and best[1:])
save("hdr_1x.jpg", a), save("hdr_2.jpg", b)

print("Panorama: 4 tấm xoay máy, sáng tối khác nhau")
f = w * .55
shots = []
hh, ww = int(h * .72), int(w * .42)
for k, (yaw, pitch, g) in enumerate([(-.44, .02, 1), (-.15, -.03, .85), (.14, .03, .95), (.42, 0, .8)]):
    K = np.array([[f, 0, ww / 2], [0, f, hh / 2], [0, 0, 1.]])
    ry, rx = cv2.Rodrigues(np.array([0., yaw, 0]))[0], cv2.Rodrigues(np.array([pitch, 0., 0]))[0]
    u, v = np.meshgrid(np.arange(ww), np.arange(hh))
    q = (ry @ rx @ np.linalg.inv(K) @ np.stack([u.ravel(), v.ravel(), np.ones(u.size)])).reshape(3, hh, ww)
    # ảnh gốc coi như dán trên mặt cầu
    lon, lat = np.arctan2(q[0], q[2]), np.arcsin(q[1] / np.linalg.norm(q, axis=0))
    shots.append(np.clip(cv2.remap(rgb, (lon * f + w / 2).astype(np.float32), (lat * f + h / 2).astype(np.float32), cv2.INTER_LINEAR) * g, 0, 1))
t = time.time()
try:
    a = merge.panorama(shots)
    print(f"  1.x: {a.shape[1]} x {a.shape[0]}, {time.time() - t:.2f} giây; so với ảnh gốc: {fit(a, rgb)}")
    save("pano_1x.jpg", a)
except merge.MergeError as e:
    print("  1.x:", e)
b = rust("pano", shots)
if b is not None:
    print("  2.0 so với ảnh gốc:", fit(b, rgb))
    save("pano_2.jpg", b)
