"""Phần làm thay của trợ lý. Mỗi việc nhận Job (cửa sổ, câu đã đọc, các ảnh) và trả về một trong:

    "chữ"                      đã làm xong
    Done(chữ, busy, undo)      busy(): còn đang chạy nền, bước kế tiếp phải chờ; undo: hoàn tác được bằng một nút; note(): câu báo khi chạy
                               xong; more: nút thêm [(chữ, hàm)]
    Ask(câu hỏi, nút, hàm)     cần người dùng bấm nút mới làm (xuất, xoá, reset)
    Sorry(chữ)                 không làm được, nói lý do

Trợ lý chỉ bấm hộ những nút có sẵn, nên mọi việc hoàn tác, huỷ như khi người dùng tự bấm. Xuất ảnh luôn phải bấm nút xác nhận."""
from __future__ import annotations

import re
from dataclasses import dataclass

from autoedit.ai.helper import plain
from autoedit.engine import develop as dv
from autoedit.engine import retouch
from autoedit.library import moments
from autoedit.library.catalog import COLOR_NAMES
from autoedit.ui.common.widgets import ItemRole


@dataclass
class Done:
    text: str
    busy: object = None
    undo: bool = False
    note: object = None
    more: tuple = ()


@dataclass
class Ask:
    text: str
    button: str
    run: object


class Sorry(Exception):
    """Không làm được; chữ trong đó nói lý do."""


class Job:
    def __init__(self, main, said):
        self.m, self.said = main, said

    def shown(self):
        m = self.m
        return [m.proxy.index(r, 0).data(ItemRole) for r in range(m.proxy.rowCount())]

    def items(self):
        """Ảnh mà lệnh nhắm tới: "tất cả", "ảnh đã tag", "ảnh 4 sao", còn không thì ảnh đang chọn."""
        m, s = self.m, self.said
        if not m.catalog or not m.model.items:
            raise Sorry("Chưa có ảnh nào đang mở. Bạn mở thư mục ảnh trước nhé (<b>Ctrl+O</b>).")
        if s.tagged:
            got, none = [i for i in m.model.items if i.tag], "Chưa có ảnh nào được Tag. Chọn ảnh rồi bấm <b>T</b> để gắn cờ."
        elif s.all:
            got, none = [i for i in self.shown() if not i.rejected], "Lưới đang không hiện ảnh nào."
        else:
            got, none = m.selected_items() or ([m.current_item()] if m.current_item() else []), "Bạn chọn ảnh trước nhé, hoặc nói \"tất cả ảnh\"."
        if not got:
            raise Sorry(none)
        return got


def count(items):
    return f"{len(items)} ảnh" if len(items) > 1 else f"ảnh <b>{items[0].name}</b>"


def busy_quick(m):
    q = m.quick_dev
    return lambda: q.full_busy() or q.busy("tone") or q.busy("mix")


# ------------------------------------------------------------ bấm nút có sẵn
def press(act, text="Đã mở."):
    def do(j):
        if act in ("rename", "copyto", "caption", "slides", "print", "edit_ext", "ftp_get") and act != "ftp_get":
            j.items()
        later(j.m, j.m.acts[act].trigger)
        return text
    return do


def call(name, text):
    def do(j):
        later(j.m, getattr(j.m, name))
        return text
    return do


def later(m, fn):
    """Mở hộp thoại sau khi câu trả lời đã hiện, để khung trò chuyện không đứng chờ hộp thoại đóng."""
    from PySide6.QtCore import QTimer
    QTimer.singleShot(60, m, lambda: fn())


def go(tab):
    def do(j):
        j.m.go(tab)
        return "Đã mở."
    return do


def tab(j):
    from autoedit.ui import tabs
    t = j.said.flat
    names = {"culling": r"cull|luoi|loc anh", "develop": r"develop|chinh mau|chinh anh", "retouch": r"retouch|da mat", "export": r"export|xuat"}
    key = next((k for k, p in names.items() if re.search(p, t)), None)
    if not key or not tabs.has(key):
        raise Sorry("Bạn muốn mở tab nào: Culling, Develop, Retouch hay Export?")
    j.m.go(key)
    return f"Đã sang tab <b>{tabs.NAMES[key]}</b>."


def prefs(page):
    def do(j):
        later(j.m, lambda: j.m.settings(tab=page))
        return "Đã mở Cài đặt."
    return do


def keys(j):
    later(j.m, j.m.develop_tab.show_shortcuts if j.m.in_edit() else j.m.show_keys)
    return "Đã mở bảng phím tắt."


def tour(j):
    later(j.m, j.m.start_tour)
    return "Bắt đầu nhé."


def news(j):
    later(j.m, lambda: j.m.open_help("Có gì mới trong bản này"))
    return "Đã mở mục <b>Có gì mới</b>."


# ------------------------------------------------------------ nhập, lọc
def live(j):
    act = j.m.act_live
    on = not j.said.off
    if on and not j.m.catalog:
        raise Sorry("Mở thư mục mà máy ảnh đang gửi ảnh vào trước, rồi tôi bật Live Ingest.")
    act.setChecked(on)
    return "Đã bật <b>Live Ingest</b>: ảnh mới vào thư mục là hiện lên lưới." if on else "Đã tắt Live Ingest."


def cull(*want):
    """Tích tiêu chí được nhắc tới rồi Chạy lọc. Không nhắc tiêu chí nào: dùng các ô đang tích."""
    def do(j):
        m = j.m
        j.items()
        m.show_cull_panel()
        p = m.cull_panel
        box = {"subjblur": p.rows["subjblur"][0], "whole": p.k_whole, "eyes": p.k_eyes, "dup": p.k_dup, "face": p.k_face}
        if j.said.off and want:
            box[want[0]].setChecked(False)
            return f"Đã tắt <b>{box[want[0]].text()}</b>."
        for k in want:
            if not box[k].isEnabled():
                raise Sorry(f"Máy này thiếu mô hình AI cho <b>{box[k].text()}</b>.")
            box[k].setChecked(True)
        if want == ("subjblur",) and j.said.num is not None and 5 <= j.said.num <= 95:
            p.rows["subjblur"][2].setValue(int(j.said.num))
        names = [box[k].text() for k in want]
        p.run()
        return Done(f"Đang lọc{' theo <b>' + ', '.join(names) + '</b>' if names else ''}. Kết quả hiện ở cuối panel Lọc hỗ trợ; ảnh không đạt chỉ bị đánh dấu, không bị xoá.",
                    lambda: not p.b_run.isEnabled())
    return do


def players(j):
    m = j.m
    j.items()
    m.show_cull_panel()
    p = m.cull_panel
    if not p.k_players.isEnabled():
        raise Sorry("Máy này thiếu mô hình AI nhận dạng cầu thủ.")
    p.k_players.setChecked(True)
    n = int(j.said.num or 0)
    p.set_pick(n, p.c_each.currentData() or 0, p.k_moment.isChecked())
    p._changed()
    p.run()
    return Done("Đang nhận dạng cầu thủ" + (f" và chọn <b>{n} ảnh</b> đẹp nhất, chia đều cho mọi người" if n else "") + ". Tiến độ ở góc trái trên.", lambda: not p.b_run.isEnabled())


MOMENT_WORDS = (("duel", ("tranh bong", "tranh chap", "va cham", "xoac bong")), ("keeper", ("thu mon", "bat bong", "can pha")), ("joy", ("an mung", "cam xuc", "vui mung")),
                ("ritual", ("doi hinh", "nghi thuc", "bat tay", "chao san")), ("crowd", ("khan gia", "toan canh", "co dong vien")), ("side", ("ben le", "huan luyen vien", "hlv", "trong tai")),
                ("ball", ("co bong", "dan bong", "sut bong", "chuyen bong", "di bong")))


def moment(j):
    """Lọc theo khoảnh khắc. Có số thì chỉ lấy bấy nhiêu ảnh; nhắc tới một loại cảnh thì xong hiện riêng loại đó."""
    m = j.m
    j.items()
    m.show_cull_panel()
    p = m.cull_panel
    if not p.k_moment.isEnabled():
        raise Sorry("Máy này thiếu mô hình AI nhận khoảnh khắc.")
    if j.said.off:
        p.k_moment.setChecked(False)
        return "Đã tắt <b>Ưu tiên khoảnh khắc đẹp</b>."
    p.k_moment.setChecked(True)
    key, n = next((k for k, words in MOMENT_WORDS if any(w in j.said.flat for w in words)), ""), int(j.said.num or 0)
    p.set_moments(0 if key else n)
    p.run()

    def after():
        found = sum(moments.kind(i.analysis) == key for i in m.model.items)
        if found and m.c_show.currentData() != "mm:" + key:
            m.show_moment(key)
        return f"Có <b>{found} ảnh</b> {moments.NAMES[key].lower()}" + (", lưới đang chỉ hiện các ảnh này." if found else ".")
    return Done("Đang xem từng ảnh là khoảnh khắc gì" + (f", rồi chọn <b>{n} ảnh</b> đủ cảnh nhất" if n and not key else "") + ". Tiến độ ở góc trái trên.", lambda: not p.b_run.isEnabled(), note=after if key else None)


def cull_clear(j):
    j.items()
    j.m.cull_panel.clear()
    return "Đã bỏ mọi dấu loại tự động."


def tag(j):
    its = j.items()
    on = not j.said.off
    j.m._set_tag(its, on)
    return f"Đã {'Tag' if on else 'bỏ Tag'} {count(its)}."


def reject(j):
    its = j.items()
    for i in its:
        i.reject = not j.said.off
    j.m._touch(its)
    return f"Đã đánh dấu loại {count(its)}. Bấm <b>X</b> để lấy lại."


def stars(j):
    n = j.said.stars if j.said.stars is not None else int(j.said.num) if j.said.num is not None and 0 <= j.said.num <= 5 else None
    if n is None:
        raise Sorry("Mấy sao ạ? Ví dụ: \"chấm 4 sao\".")
    its = j.items()
    j.m.select_items(its)
    j.m.set_rating(n)
    return f"Đã chấm {n} sao cho {count(its)}."


def label(j):
    t = j.said.flat
    k = next((k for k, p in ((0, r"\b(xoa|bo)\b"), (1, r"\bdo\b"), (2, r"\bvang\b"), (4, r"\bxanh (duong|lam|bien|nuoc|da troi)\b"), (3, r"\bxanh\b"), (5, r"\btim\b")) if re.search(p, t)), None)
    if k is None:
        raise Sorry("Nhãn màu gì ạ: đỏ, vàng, xanh lá, xanh dương hay tím?")
    its = j.items()
    j.m.select_items(its)
    j.m.set_color(k)
    return f"Đã gắn nhãn <b>{COLOR_NAMES[k]}</b> cho {count(its)}." if k else f"Đã xoá nhãn của {count(its)}."


def select(j):
    m, s = j.m, j.said
    if not m.catalog:
        raise Sorry("Chưa mở thư mục ảnh nào.")
    if re.search(r"\bdao\b", s.flat):
        m.invert_selection()
    elif s.off or re.search(r"\bbo chon\b", s.flat):
        m.view.clearSelection()
        return "Đã bỏ chọn."
    else:
        its = [i for i in j.shown() if i.rating == s.stars] if s.stars else [i for i in j.shown() if i.tag] if s.tagged or "tag" in s.flat else j.shown()
        if not its:
            raise Sorry("Không có ảnh nào như vậy đang hiện trên lưới.")
        m.select_items(its)
    return f"Đang chọn {len(m.selected_items())} ảnh."


def show(j):
    m, t = j.m, j.said.flat
    if j.said.stars:
        for b in m.rc_filter.findChildren(type(m.rc_filter.stars[0])) if hasattr(m.rc_filter, "stars") else ():
            b.setChecked(False)
        its = [i for i in j.shown() if i.rating == j.said.stars]
        m.select_items(its)
        return f"Đã chọn {len(its)} ảnh {j.said.stars} sao. Muốn chỉ hiện nhóm này thì bấm nút <b>{j.said.stars}★</b> trên lưới."
    key = next((k for k, p in (("rejected", r"bi loai|anh loai"), ("good", r"\bdat\b|khong bi loai"), ("notexported", r"chua xuat"), ("exported", r"da xuat"), ("untagged", r"chua tag"),
                               ("tagged", r"\btag\b|co co")) if re.search(p, t)), "all")
    m.go("culling")
    m.c_show.setCurrentIndex(m.c_show.findData(key))
    return f"Lưới đang hiện: <b>{m.c_show.currentText()}</b> ({m.proxy.rowCount()} ảnh)."


def sort(j):
    m, t = j.m, j.said.flat
    if re.search(r"dao|moi nhat|nguoc", t):
        m.k_reverse.setChecked(not m.k_reverse.isChecked() if "dao" in t else True)
        return "Đã đảo thứ tự." if "dao" in t else "Ảnh mới nhất đang ở trên cùng."
    key = "name" if "ten" in t else "score" if re.search(r"diem|dep|chat luong", t) else "capture"
    m.c_sort.setCurrentIndex(m.c_sort.findData(key))
    return f"Đã xếp theo <b>{m.c_sort.currentText()}</b>."


def thumbs(j):
    d = -1 if j.said.up < 0 or re.search(r"thu nho|to qua", j.said.flat) else 1
    s = j.m.sl_size
    s.setValue(s.value() + d * 40)
    return "Đã đổi cỡ ô ảnh."


def delete(j):
    j.items()
    n = sum(1 for i in j.m.model.items if i.rejected)
    if not n:
        raise Sorry("Không có ảnh nào đang bị loại.")
    later(j.m, j.m.delete_rejected)
    return f"Có {n} ảnh bị loại. App đang hỏi bạn xác nhận, xoá xong ảnh nằm trong Thùng rác."


def big(j):
    j.items()
    later(j.m, j.m.toggle_big_preview)
    return "Đã mở cửa sổ xem lớn. <b>Z</b> để xem 100 %."


# ------------------------------------------------------------ chỉnh ảnh
def full(j):
    its = j.items()
    j.m.quick_dev.full_auto(its)
    return Done(f"Đang chạy <b>FULL AUTO</b> cho {count(its)}. Xong tôi báo, không tự xuất.", busy_quick(j.m), True)


def tone(j):
    its = j.items()
    j.m.quick_dev.run_tone(its, "AI Auto Tone", manual=True)
    return Done(f"Đang chạy <b>AI Auto Tone</b> cho {count(its)}.", busy_quick(j.m), True)


def mix(j):
    its = j.items()
    j.m.quick_dev._run("mix", its, "Color Mixer Auto", manual=True)
    return Done(f"Đang tự cân màu ở <b>Color Mixer</b> cho {count(its)}.", busy_quick(j.m), True)


def _write(j, its, what, change):
    """Ghi thiết lập cho nhiều ảnh, hoàn tác được. change(thiết lập cũ) -> các khoá đổi."""
    m = j.m
    m.quick_dev._snapshot(its, what)
    with m.taste.hand(its):
        for i in its:
            m.develop_tab._ensure_history(i)
            i.edit = dv.clean({**(i.edit or {}), **change(i.edit or {})})
    m.develop_tab._push_history(its, what)
    m.quick_dev._commit(its, f"{what} cho {len(its)} ảnh")


def skin(j):
    from autoedit.engine import skintone
    its, s = j.items(), j.said
    if s.off:
        _write(j, its, "Tắt trắng da", lambda e: {"skin_amt": 0.0})
        return Done(f"Đã tắt trắng da cho {count(its)}.", None, True)
    level = min(max(abs(s.num), 0), 100) if s.num is not None else None
    look = "beauty" if "beauty" in s.flat else "bright" if "trang sang" in s.flat else None

    def change(e):
        now = dv.get(e, "skin_amt")
        amt = level if level is not None else min(100.0, now + 25 * s.much) if now > 0 else skintone.AUTO["skin_amt"] * (2 if s.much > 1 else 1)
        return {"skin_amt": float(amt), **({"skin_look": look} if look else {})}
    _write(j, its, "Trắng da", change)
    return Done(f"Đã làm trắng da cho {count(its)}, mức <b>{dv.get(its[0].edit, 'skin_amt'):.0f}</b>. Các thanh Mức, Sáng, Hồng, Đậm nằm ở khối Da người.", None, True)


def teeth(j):
    its, s = j.items(), j.said
    if s.off:
        _write(j, its, "Tắt làm trắng răng", lambda e: {"rt_teeth": 0.0})
        return Done(f"Đã tắt làm trắng răng cho {count(its)}.", None, True)

    def change(e):
        now = dv.get(e, "rt_teeth")
        amt = min(max(abs(s.num), 0), 100) if s.num is not None else min(100.0, now + 25 * s.much) if now > 0 else retouch.START["rt_teeth"]
        return {"rt_teeth": float(amt)}
    _write(j, its, "Làm trắng răng", change)
    return Done(f"Đã làm trắng răng cho {count(its)}, mức <b>{dv.get(its[0].edit, 'rt_teeth'):.0f}</b>. Người ngậm miệng thì không đổi gì. Chỉnh thêm ở tab Retouch, mục Làm trắng răng.", None, True)


def denoise(j):
    from autoedit.engine import smartdn
    its = j.items()
    if j.said.off:
        _write(j, its, "Tắt Smart Denoise", lambda e: {"sd_amt": 0.0})
        return Done(f"Đã tắt Smart Denoise cho {count(its)}.", None, True)
    got = {i.path: smartdn.advise(i.path) for i in its[:200]}
    noisy = [i for i in its if got.get(i.path, {}).get("sd_amt")]
    if not noisy:
        return f"Tôi đo thử {count(its)}: ảnh sạch, không cần khử nhiễu."
    m = j.m
    m.quick_dev._snapshot(noisy, "Smart Denoise")
    for i in noisy:
        i.edit = dv.clean({**(i.edit or {}), **got[i.path]})
    m.develop_tab._push_history(noisy, "Smart Denoise")
    m.quick_dev._commit(noisy, f"Smart Denoise cho {len(noisy)} ảnh")
    return Done(f"Đang khử nhiễu {count(noisy)} ở nền. Tiến độ ở góc trái trên, bạn cứ làm việc khác.", None, True)


def flicker(j):
    j.items()
    j.m.flicker_scan()
    return Done("Đang dò nháy đèn cả thư mục. Ảnh bị nháy sẽ hiện ở bộ lọc <b>Bị nháy đèn</b>.", lambda: j.m.flicker.busy())


# tên thanh (không dấu) -> khoá, mức mỗi lần "tăng" không kèm số
SLIDERS = (("exposure", r"\b(exposure|phoi sang|do sang|sang|toi)\b", .33), ("contrast", r"\b(contrast|tuong phan)\b", 10), ("highlights", r"\b(highlights?|vung sang)\b", 15),
           ("shadows", r"\b(shadows?|vung toi|bong toi)\b", 15), ("whites", r"\b(whites?|diem trang)\b", 10), ("blacks", r"\b(blacks?|diem den)\b", 10),
           ("vibrance", r"\b(vibrance)\b", 10), ("saturation", r"\b(saturation|bao hoa|dam mau|do dam|ruc|nhat)\b", 10), ("temp", r"\b(temp|do am|nhiet do mau|am|lanh|vang|xanh)\b", 8),
           ("tint", r"\b(tint|hong)\b", 6), ("clarity", r"\b(clarity)\b", 10), ("texture", r"\b(texture|van)\b", 10), ("dehaze", r"\b(dehaze|suong|mu|trong)\b", 10),
           ("vig_amount", r"\b(vignette|toi goc)\b", 15), ("sharp_amount", r"\b(sharpening|sharpen|do net|net)\b", 15))
FIRST = ("highlights", "shadows", "vig_amount", "contrast", "whites", "blacks", "vibrance", "saturation", "clarity", "texture", "dehaze", "sharp_amount", "tint", "temp", "exposure")
LESS = {"exposure": r"\btoi\b", "temp": r"\b(lanh|xanh)\b", "saturation": r"\bnhat\b"}
NAMES = {"exposure": "Exposure", "vig_amount": "Vignette", "sharp_amount": "Sharpening"}


def slider(j):
    s, t = j.said, j.said.flat
    known = {k: (p, d) for k, p, d in SLIDERS if k in dv.DEFAULTS}
    key = next((k for k in FIRST if k in known and re.search(known[k][0], t)), None)
    if key is None:
        raise Sorry("Bạn muốn kéo thanh nào? Ví dụ: \"tăng sáng 0.5\", \"giảm tương phản 10\", \"highlights -30\".")
    dark = key in LESS and re.search(LESS[key], t) is not None
    sign = s.up or 1
    if dark:                                  # "tối hơn" là giảm sáng, "giảm tối" là tăng sáng, "tối quá" cũng là tăng
        sign = 1 if re.search(r"\bqua\b", t) or s.up < 0 and not re.search(r"toi (hon|di)|lanh hon", t) else -1
    elif re.search(r"\bqua\b", t) and not s.up:
        sign = -1                             # "sáng quá", "vàng quá"
    lo, hi = (-5, 5) if key == "exposure" else (-100, 100)
    if key == "sharp_amount":
        lo, hi = 0, 150
    n = s.num
    if n is not None and key == "exposure" and abs(n) > 5:
        n = n / 100 * 2                       # "tăng sáng 20" (%): 100 % là 2 EV
    step = known[key][1] * s.much
    its = j.items()

    def change(e):
        now = float(dv.get(e, key))
        v = n if n is not None and s.to else now + (n if s.signed else sign * abs(n)) if n is not None else now + sign * step
        return {key: round(min(max(v, lo), hi), 2 if key == "exposure" else 0)}
    before = float(dv.get(its[0].edit, key))
    name = NAMES.get(key, key.capitalize())
    _write(j, its, f"{name} (trợ lý)", change)
    after = float(dv.get(its[0].edit, key))
    f = (lambda v: f"{v:+.2f}") if key == "exposure" else (lambda v: f"{v:+.0f}")
    if after == before:
        return f"<b>{name}</b> đang ở mức tới hạn rồi ({f(before)})."
    return Done(f"<b>{name}</b> {f(before)} → <b>{f(after)}</b> cho {count(its)}.", None, True)


def wb(j):
    its, q = j.items(), j.m.quick_dev
    j.m.select_items(its)
    i = q.c_wb.findData("asshot" if re.search(r"nhu luc chup|goc|bo", j.said.flat) else "auto")
    if i < 0:
        raise Sorry("Mở Develop → Basic để chỉnh cân bằng trắng nhé.")
    q.c_wb.setCurrentIndex(i)
    q._wb_chosen(i)
    return Done(f"Đã đặt cân bằng trắng <b>{q.c_wb.currentText()}</b> cho {count(its)}.", None, True)


def bw(j):
    its = j.items()
    on = not (j.said.off or re.search(r"\b(sang|ve|lai) mau\b|co mau", j.said.flat))
    _write(j, its, "Đen trắng" if on else "Ảnh màu", lambda e: {"bw": on})
    return Done(f"Đã chuyển {count(its)} sang {'đen trắng' if on else 'ảnh màu'}.", None, True)


def presets(m):
    """Tên preset đang có trong ô chọn của Quick Develop."""
    c = m.quick_dev.c_preset
    return [c.itemText(i).strip() for i in range(c.count()) if c.itemData(i)]


def preset(j):
    names = presets(j.m)
    ask = " " + " ".join(w for w in re.sub(r"\b(ap|dung|chon|doi|preset|mau|cho|anh|nay|tat ca|cac|cai|giup|toi|minh|voi|di)\b", " ", j.said.flat).split()) + " "
    short = {n: n.rsplit(" · ", 1)[-1] for n in names}                # "Có sẵn · Màu · Mát" -> "Mát"
    score = {n: sum(len(w) for w in set(plain(s).split()) if f" {w} " in ask) / max(4, len(plain(s).replace(" ", ""))) for n, s in short.items()}
    best = max(score, key=score.get, default=None)
    if best is None or score[best] < .55:
        near = [n for n in sorted(score, key=score.get, reverse=True)[:4]]
        raise Sorry("Bạn muốn preset nào? Ví dụ: " + ", ".join(f"\"áp preset {short[n]}\"" for n in near) + ".")
    its = j.items()
    i = next(i for i in range(j.m.quick_dev.c_preset.count()) if j.m.quick_dev.c_preset.itemText(i).strip() == best)
    j.m.quick_dev._snapshot(its, "preset")
    j.m.develop_tab.apply_dev_preset(j.m.quick_dev.c_preset.itemData(i), its)
    return Done(f"Đã áp preset <b>{short[best]}</b> cho {count(its)}.", None, True)


def undo(j):
    m = j.m
    if m.in_edit():
        m.develop_tab.undo()
    elif m.quick_dev.undo_stack:
        m.quick_dev.undo()
    else:
        raise Sorry("Chưa có bước nào để hoàn tác.")
    return "Đã hoàn tác một bước."


def reset(j):
    its = j.items()

    def run():
        _write(j, its, "Reset", lambda e: {k: dv.DEFAULTS[k] for k in e if k in dv.DEFAULTS and k not in dv.OVERRIDES})
        return Done(f"Đã xoá hết chỉnh sửa của {count(its)}.", None, True)
    return Ask(f"Xoá hết chỉnh sửa của {count(its)}? Ảnh gốc không đổi, và vẫn hoàn tác được.", "Xoá chỉnh sửa", run)


def sync(j):
    m = j.m
    its = j.items()
    ref = m.current_item()
    if len(its) < 2 or ref not in its:
        raise Sorry("Chọn ảnh mẫu trước, giữ <b>Ctrl</b> bấm chọn thêm các ảnh kia, rồi bảo tôi lại nhé.")
    later(m, m.develop_tab.quick_sync)
    return "Đã mở Quick Sync: chọn những mục muốn chép rồi bấm Synchronize."


def before(j):
    m = j.m
    if m.in_edit():
        m.develop_tab.b_before.toggle()
        return "Đã bật tắt xem ảnh gốc (phím <b>\\</b>)."
    m.go("culling")
    m.b_edit.toggle()
    return "Ô xem đang hiện " + ("bản đã chỉnh." if m.b_edit.isChecked() else "ảnh gốc.")


def tool(name):
    def do(j):
        its = j.items()
        m = j.m
        if name == "crop" and re.search(r"\b(xoa|bo) crop\b", j.said.flat):
            m.select_items(its)
            m.clear_crop()
            return f"Đã bỏ crop của {count(its)}."
        m.go("develop")
        later(m, lambda: m.develop_tab.set_tool(name))
        return {"crop": "Đã mở khung crop. Kéo góc để đổi cỡ, kéo ngoài khung để xoay, <b>Enter</b> là xong.", "spot": "Đã bật Spot Removal: nhấp vào vết cần xoá.",
                "shape": "Đã mở Nắn dáng: chọn người rồi kéo các thanh."}[name]
    return do


def mask(j):
    j.items()
    m, t = j.m, j.said.flat
    kind = next((k for k, p in (("background", r"\bnen\b|hau canh|phong nen"), ("sky", r"\btroi\b"), ("skin", r"\bda\b"), ("teeth", r"\brang\b"), ("person", r"\bnguoi\b"), ("subject", r"chu the")) if re.search(p, t)), None)
    m.go("develop")

    def run():
        m.develop_tab.set_tool("mask")
        if kind:
            m.develop_tab.new_mask(kind)
    later(m, run)
    names = {"background": "nền", "sky": "bầu trời", "skin": "da", "teeth": "răng", "person": "người", "subject": "chủ thể"}
    return f"Đang tạo mask <b>{names[kind]}</b>. AI tìm vùng xong thì kéo các thanh trong ngăn Masking." if kind else "Đã mở Masking. Chọn Chủ thể, Nền, Da, Răng, Bầu trời hoặc tự tô."


def merge(j):
    if len(j.items()) < 2:
        raise Sorry("Chọn ít nhất 2 ảnh để ghép nhé.")
    kind = "pano" if re.search(r"pano|toan canh", j.said.flat) else "hdr"
    later(j.m, lambda: j.m.photo_merge(kind))
    return "Đã mở cửa sổ ghép ảnh."


# ------------------------------------------------------------ xuất: luôn phải bấm nút
def _export(j, its):
    n = [i for i in its if not i.rejected]
    if not n:
        raise Sorry("Các ảnh này đều đang bị loại nên không xuất.")

    def run():
        later(j.m, lambda: j.m.export_items(n, force=True))
        return f"Đang xuất {count(n)}. Tiến độ ở góc trái trên."
    es = j.m.export_settings()
    size = f", cạnh dài {es['resize_w']} px" if es.get("resize_on") and es.get("resize_mode") == "long" else ", cỡ gốc" if not es.get("resize_on") else ""
    return Ask(f"Xuất {count(n)} theo thiết lập lần trước ({es['format'].upper()}{size})?", f"Xuất {len(n)} ảnh", run)


def export(j):
    return _export(j, j.items())


def export_tag(j):
    j.said.tagged, j.said.all = True, False
    return _export(j, j.items())


def logo(j):
    m = j.m
    if j.said.off or re.search(r"\b(gan|bat|them|chen)\b", j.said.flat):
        m.k_logo.setChecked(not j.said.off)
        return "Đã tắt gắn logo khi xuất." if j.said.off else "Đã bật <b>Gắn logo</b>: ảnh xuất ra sẽ có logo. Đổi hình, vị trí ở tab Export → Watermarking."
    later(m, lambda: m.open_export(show="watermark"))
    return "Đã mở mục Watermarking, bấm <b>Sửa...</b> để đổi hình, vị trí, cỡ."
