"""Yêu cầu trọn gói (ai/wish.py) -> kế hoạch cho người dùng xem, rồi các bước để trợ lý chạy lần lượt.

Bước nào cũng bấm hộ nút có sẵn: Chạy lọc, FULL AUTO, khối Da người... nên huỷ, hoàn tác như khi người dùng tự làm, và các ô trong app hiện
đúng những gì đã đặt. Xuất ảnh vẫn phải bấm nút xác nhận."""
from __future__ import annotations

from autoedit.engine import develop as dv
from autoedit.engine import retouch, skintone
from autoedit.ui.helper.acts import Ask, Done, Job, Sorry, _export, busy_quick

MORE = "Muốn đổi thì nói thêm, ví dụ \"50 tấm thôi\", \"mỗi người 2 tấm\", \"không cần trắng da\"."


def pool(m):
    return [i for i in m.model.items if not i.reject]


def number(m, w):
    """Số ảnh muốn lấy, 0 là không giới hạn."""
    return w.count or (max(1, round(len(pool(m)) * w.share)) if w.share else 0)


def _join(v):
    return v[0] if len(v) == 1 else ", ".join(v[:-1]) + " và " + v[-1]


def show(m, w):
    """Kế hoạch, dạng các dòng đánh số."""
    if not m.catalog or not m.model.items:
        raise Sorry("Chưa có ảnh nào đang mở. Bạn mở thư mục ảnh trước nhé (<b>Ctrl+O</b>).")
    n, all_, out = number(m, w), len(pool(m)), []
    if w.picks():
        bad = ["mờ", "quá sáng hoặc quá tối"] + ["người bị cắt đầu, cắt chân"] * m.cull_panel.k_whole.isEnabled() + ["nhắm mắt"] * ("eyes" in w.need) + ["không thấy mặt"] * ("face" in w.need)
        out.append(f"Lọc <b>{all_} ảnh</b>: bỏ ảnh {_join(bad)}" + ("; ảnh trùng chỉ giữ tấm đẹp nhất" if "dup" in w.need or n and not w.per else "") + ".")
        if n or w.per:
            who = m.cull_panel.k_players.isEnabled()
            out.append((f"Chọn <b>{n} ảnh</b> đẹp nhất" if n else "Chọn ảnh đẹp nhất của từng người") + (f", mỗi người tối đa <b>{w.per} tấm</b>" if w.per and who else ", chia đều cho mọi người" if who else "")
                       + (", ưu tiên khoảnh khắc đẹp (tranh bóng, ăn mừng, biểu cảm)" if w.moment else "") + ".")
    if w.edit:
        skin = "" if w.skin == 0 else f", trắng da mức {w.skin or int(skintone.AUTO['skin_amt'])}"
        out.append("FULL AUTO riêng từng ảnh: sáng theo da, cân màu" + skin + (", mịn da" if w.smooth else "") + (", làm trắng răng" if w.teeth else "") + (", khử nhiễu ảnh nào bị nhiễu" if w.clean else "") + ".")
        if w.unburnt:
            out.append("Soi lại từng ảnh: tấm nào cháy sáng thì hạ vùng sáng xuống tới khi hết.")
    if w.tag:
        out.append("Gắn Tag các ảnh đã chọn.")
    out.append("Xong thì hỏi bạn rồi xuất." if w.out else "Để ảnh đã chọn trên lưới cho bạn xem lại, không tự xuất.")
    return "Tôi hiểu thế này:<br>" + "<br>".join(f"<b>{i}.</b> {t}" for i, t in enumerate(out, 1)) + f"<br><span style='color:#9a9a9a'>{MORE}</span>"


def steps(m, w):
    """Các bước chạy lần lượt; mỗi bước là hàm không tham số, trả về như trong acts.py."""
    out = []
    if w.picks():
        out.append(lambda: _cull(m, w))
    if w.edit:
        out += [lambda: _edit(m, w), lambda: _finish(m, w)]
        if w.unburnt:
            out.append(lambda: _unburn(m, w))
    return [*out, lambda: _end(m, w)]


def kept(m, w):
    """Ảnh mà các bước sau làm: vừa chọn xong, hoặc ảnh người dùng nhắm tới nếu không có bước chọn."""
    if w.picks():
        its = [i for i in m.model.items if i.analysis and not i.rejected]
        if not its:
            raise Sorry("Không ảnh nào qua được bước lọc, nên tôi dừng ở đây. Bạn nới tiêu chí ở panel <b>Lọc hỗ trợ</b> rồi thử lại nhé.")
        return its
    from autoedit.ai.helper import Said
    return Job(m, Said(w.text)).items()


def _cull(m, w):
    m.show_cull_panel()
    p, n = m.cull_panel, number(m, w)
    p.k_clip.setChecked(True)
    for box, on in ((p.rows["subjblur"][0], True), (p.k_whole, True), (p.k_eyes, True), (p.rows["eyes"][0], "eyes" in w.need), (p.k_face, "face" in w.need), (p.k_dup, "dup" in w.need or bool(n and not w.per))):
        if box.isEnabled():
            box.setChecked(on)
    if n or w.per:
        p.k_players.setChecked(p.k_players.isEnabled())
        p.set_pick(n, w.per or 0, bool(w.moment))
    p._changed()
    p.run()
    return Done(f"Đang lọc {len(pool(m))} ảnh. Ảnh chưa xem lần nào thì AI phải xem trước, tiến độ ở góc trái trên.", lambda: not p.b_run.isEnabled(), note=lambda: _picked(m, w, n))


def _picked(m, w, n):
    its, st = kept(m, w), m.__dict__.get("cull_stats") or {}
    text = f"Còn <b>{len(its)} ảnh</b>"
    if st.get("people"):
        text += f", của {st['people']} người, nhiều nhất {st['each']} tấm một người"
    if n and len(its) < n:
        text += f". Chỉ bấy nhiêu ảnh đạt, ít hơn {n} tấm bạn muốn"
    elif w.per and st.get("each", 0) > w.per:
        text += f". Không đủ người để giữ mức {w.per} tấm, nên tôi lấy thêm cho đủ {n}"
    return text + "."


def _edit(m, w):
    its = kept(m, w)
    m.quick_dev.full_auto(its)
    return Done(f"Đang FULL AUTO {len(its)} ảnh.", busy_quick(m), True, note=lambda: f"Đã chỉnh {len(its)} ảnh.")


def _finish(m, w):
    """Phần FULL AUTO không làm theo ý riêng: mức trắng da, mịn da, răng."""
    change = {}
    if w.skin is not None:
        change["skin_amt"] = float(w.skin)
    if w.smooth:
        change.update({k: v for k, v in retouch.START.items() if k != "rt_teeth"})
    if w.teeth:
        change["rt_teeth"] = retouch.START["rt_teeth"]
    its = [i for i in kept(m, w) if change and any(dv.get(i.edit, k) != v for k, v in change.items())]
    for it in its:
        it.edit = dv.clean({**(it.edit or {}), **change})
    if its:
        m.develop_tab._push_history(its, "Trợ lý: da")
        m.quick_dev._commit(its, f"Da cho {len(its)} ảnh")
    return Done("")


def _unburn(m, w):
    its = kept(m, w)
    was = {i.path: dict(i.edit or {}) for i in its}
    m.quick_dev.run_unburn(its)

    def note():
        n = sum(was[i.path] != (i.edit or {}) for i in its)
        return f"Soi xong {len(its)} ảnh: " + (f"{n} ảnh bị cháy sáng, đã hạ xuống." if n else "không ảnh nào bị cháy thêm.")
    return Done("Đang soi vùng cháy sáng từng ảnh.", lambda: m.quick_dev.busy("burn"), True, note=note)


def _end(m, w):
    its = kept(m, w)
    if w.picks():
        m.go("culling")
        m.c_show.setCurrentIndex(m.c_show.findData("good"))
        m.set_all_stacks(True)                       # ảnh cùng người nằm chồng một ô: trải ra cho thấy đủ
        m.view.setCurrentIndex(m.proxy.index(0, 0))         # khung xem chuyển sang ảnh đã chọn, không đứng lại ở một tấm bị loại
        m.select_items(its)
    if w.tag:
        for i in its:
            i.tag = True
            m.model.changed(i.path)
        m.update_status()
    did = f"{'Đã chọn' if w.picks() else 'Đã chỉnh'} và " * bool(w.tag) + f"gắn Tag {len(its)} ảnh. " * bool(w.tag)
    if w.out:
        from autoedit.ai.helper import Said
        job = Job(m, Said("tất cả"))
        r = _export(job, its)
        return Ask(did + r.text, r.button, r.run)
    text = did + (f"Xong hết. Lưới đang hiện đúng <b>{len(its)} ảnh</b> đó và chọn sẵn cả. Bạn lướt lại một lượt, tấm nào chưa ưng thì bấm <b>X</b>." if w.picks() else "Xong hết.")
    more = [] if w.tag else [("Gắn Tag", lambda: _tag(m, its))]
    return Done(text, undo=bool(w.edit), more=[*more, ("Xuất...", lambda: _export(Job(m, None), its))])


def _tag(m, its):
    for i in its:
        i.tag = True
        m.model.changed(i.path)
    m.update_status()
    return Done(f"Đã gắn Tag {len(its)} ảnh.", more=[("Xuất...", lambda: _export(Job(m, None), its))])
