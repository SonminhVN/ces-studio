"""Cửa sổ Cài đặt (Preferences) và các thiết lập của nó.

    __init__  giá trị mặc định của cfg["prefs"], get()
    window    cửa sổ Cài đặt, mỗi thẻ là một hàm
    ops       áp thiết lập vào app: GPU, giao diện, âm báo, proxy, mở ảnh bằng app ngoài, thông tin hệ thống"""
from __future__ import annotations

DEFAULTS = {
    "splash": True, "start": "last", "ask_exit": True,              # start: last | none
    "snd_import": "none", "snd_tether": "none", "snd_export": "none", "snd_ai": "none",      # none | beep | windows | đường dẫn .wav
    "ext_app": "", "ext_format": "jpg", "ext_bits": 8, "ext_space": "same", "ext_ppi": 300, "ext_name": "{ten}-Edit", "ext_stack": True,
    "name_bad": "_", "name_space": " ", "name_ascii": False,
    "scale": 100, "slider_rows": "roomy", "bg": "#262626", "bg_full": "#000000", "lights_color": "#000000", "lights_dim": 80,
    "film_badges": True, "film_stars": True, "film_tips": True, "thumb_edits": True, "zoom_center": False,
    "hist_rgb": True, "hover_preview": True, "thumb_count": 3000,
    "screen_main": "", "screen_big": "",
    "proxy": "system", "proxy_host": "",                             # system | none | manual
    "ftp_timeout": 30, "ftp_retries": 2,
}


def get(cfg, key):
    return (cfg.get("prefs") or {}).get(key, DEFAULTS[key])
