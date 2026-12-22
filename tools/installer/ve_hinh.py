"""Vẽ 2 hình của trình cài đặt (res/wizard.bmp, res/header.bmp) từ logo và tên app.

Chữ trong hình là điểm ảnh nên đổi APP_NAME / APP_SUB xong phải chạy lại:  python tools/installer/ve_hinh.py [font đậm] [font thường]
Không chỉ font thì tự tìm Inter hoặc Segoe UI trên máy."""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, ROOT)
from autoedit import APP_NAME, APP_SUB  # noqa: E402

DIRS = ("/usr/share/fonts/opentype/inter", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
SS = 4                                  # vẽ to gấp 4 rồi thu lại cho chữ mịn


def font(names, size, given=None):
    for p in [given] if given else [os.path.join(d, n) for d in DIRS for n in names]:
        if os.path.isfile(p):
            return ImageFont.truetype(p, size)
    raise SystemExit("Không thấy font, hãy chỉ đường dẫn: ve_hinh.py <font đậm> <font thường>")


def wrap(d, text, f, width):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if cur and d.textlength(t, font=f) > width:
            lines, cur = lines + [cur], w
        else:
            cur = t
    return lines + [cur]


def paste_logo(im, box):
    logo = Image.open(os.path.join(ROOT, "autoedit", "assets", "club_logo.png")).convert("RGBA")
    logo = logo.crop(logo.getchannel("A").getbbox())
    x0, y0, x1, y1 = box
    k = min((x1 - x0) / logo.width, (y1 - y0) / logo.height)
    logo = logo.resize((round(logo.width * k), round(logo.height * k)), Image.LANCZOS)
    im.paste(logo, ((x0 + x1 - logo.width) // 2, (y0 + y1 - logo.height) // 2), logo)


def wizard(bold, regular):
    w, h = 328, 628
    im = Image.new("RGB", (w * SS, h * SS))
    d = ImageDraw.Draw(im)
    for y in range(h * SS):
        t = y / (h * SS)
        d.line([(0, y), (w * SS, y)], fill=tuple(round(a + (b - a) * t) for a, b in ((44, 22), (44, 21), (48, 26))))
    d.rectangle([0, 0, 6 * SS - 1, h * SS], fill=(20, 115, 230))
    paste_logo(im, (50 * SS, 118 * SS, 278 * SS, 350 * SS))
    cx, y = (w + 6) * SS / 2, 398 * SS
    f = font(("Inter-SemiBold.otf", "seguisb.ttf"), 38 * SS, bold)
    d.text((cx, y), APP_NAME, font=f, fill=(240, 240, 240), anchor="ma")
    f, y = font(("Inter-Regular.otf", "segoeui.ttf"), 19 * SS, regular), y + 66 * SS
    for line in wrap(d, APP_SUB, f, 250 * SS):
        d.text((cx, y), line, font=f, fill=(176, 176, 180), anchor="ma")
        y += 28 * SS
    return im.resize((w, h), Image.LANCZOS)


def header():
    im = Image.new("RGB", (300 * SS, 114 * SS), "white")
    paste_logo(im, (194 * SS, 8 * SS, 290 * SS, 106 * SS))
    return im.resize((300, 114), Image.LANCZOS)


if __name__ == "__main__":
    a = sys.argv[1:] + [None, None]
    wizard(a[0], a[1]).save(os.path.join(HERE, "res", "wizard.bmp"))
    header().save(os.path.join(HERE, "res", "header.bmp"))
    print("Đã vẽ:", APP_NAME, "/", APP_SUB)
