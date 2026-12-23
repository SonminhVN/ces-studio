"""Đổi tên, chuyển ảnh sang thư mục khác. RAW, JPG, .xmp cùng tên và thiết kế, bản khử nhiễu của ảnh luôn đi theo."""
from __future__ import annotations

import contextlib
import errno
import os
import shutil
from dataclasses import dataclass, field

from autoedit import disk
from autoedit.engine import photocache, raw
from autoedit.library import copier, ingest
from autoedit.library.catalog import JPG, Catalog

FILES = JPG + tuple(raw.EXTS) + (".xmp",)


@dataclass
class Move:
    items: list                                    # ảnh trong catalog thuộc nhóm (thường một; hiện cả RAW lẫn JPG thì hai)
    stem: str                                      # tên mới, không đuôi
    files: list = field(default_factory=list)      # [(đường dẫn cũ, đường dẫn mới)]
    error: str = ""
    old: list = field(default_factory=list)        # tên gốc của files, khi nhóm đang ở tên tạm

    @property
    def changed(self):
        return any(a != b for a, b in self.files)


class Planner:
    """Liệt kê thư mục một lần rồi tính tên mới cho mọi mẫu tên người dùng gõ (xem trước tức thì)."""

    def __init__(self, cat):
        self.cat, self.dirs, self.twins = cat, {}, {}
        for it in cat.items:
            self.twins.setdefault(os.path.splitext(it.path)[0].lower(), []).append(it)

    def _dir(self, folder):
        """-> (mọi tên file viết thường, {tên không đuôi: [ảnh, .xmp]}, {tên file ảnh: [(nơi cất thứ mấy, bản khử nhiễu)]})"""
        if folder not in self.dirs:
            names, group, clean = set(), {}, {}
            with contextlib.suppress(OSError):
                for e in os.scandir(folder):
                    names.add(e.name.lower())
                    stem, ext = os.path.splitext(e.name.lower())
                    if ext in FILES:
                        group.setdefault(stem, []).append(e.path)
            for k, root in enumerate(photocache.places(folder)):
                with contextlib.suppress(OSError):
                    for e in os.scandir(root):
                        clean.setdefault(e.name.rsplit(".", 2)[0].lower(), []).append((k, e.path))      # ảnh.jpg.<mã>.jpg
            self.dirs[folder] = names, group, clean
        return self.dirs[folder]

    def plan(self, items, o):
        """-> [Move] theo thứ tự ảnh đưa vào. o: {"rename": mẫu tên, "start": số bắt đầu} như khi Ingest."""
        groups = self._groups(items)
        going = {p.lower() for _it, _d, files in groups for p in files}
        moves, taken = [], set()
        for i, (it, folder, files) in enumerate(groups):
            names = self._dir(folder)[0]
            stem = os.path.splitext(os.path.basename(it.path))[0]
            want = ingest.new_stem(ingest.Shot(folder, stem, time=it.capture, camera=it.camera), {**o, "rename_on": True}, i, len(groups))
            k = 0
            while True:                                # tên đã có ảnh khác giữ: thêm _1, _2...
                new = f"{want}_{k}" if k else want
                outs = [os.path.join(folder, new + os.path.splitext(p)[1]) for p in files]
                keys = {p.lower() for p in outs}
                if not keys & taken and not any(os.path.basename(p) in names and p not in going for p in keys):
                    break
                k += 1
            taken |= keys
            moves.append(self._move(it, files, outs, folder, folder, new))
        return moves

    def plan_move(self, items, dest):
        """-> [Move] chuyển ảnh sang thư mục dest, giữ tên. Tên đã có ở đó thì thêm _1, _2... (không đè ảnh nào)."""
        names = {n.lower() for n in os.listdir(dest)} if os.path.isdir(dest) else set()
        moves = []
        for it, folder, files in self._groups(items):
            if os.path.normcase(folder) == os.path.normcase(dest):
                continue                               # đã nằm sẵn ở đó
            stem, k = os.path.splitext(os.path.basename(it.path))[0], 0
            while True:
                new = f"{stem}_{k}" if k else stem
                outs = [os.path.join(dest, new + os.path.splitext(p)[1]) for p in files]
                keys = {os.path.basename(p).lower() for p in outs}
                if not keys & names:
                    break
                k += 1
            names |= keys
            moves.append(self._move(it, files, outs, folder, dest, new))
        return moves

    def _groups(self, items):
        """[(ảnh, thư mục, mọi file cùng tên)], mỗi tên một nhóm."""
        seen, out = set(), []
        for it in items:
            base = os.path.splitext(it.path)[0]
            if base.lower() not in seen:
                seen.add(base.lower())
                folder, stem = os.path.split(base)
                out.append((it, folder, sorted(self._dir(folder)[1].get(stem.lower(), [])) or [it.path]))
        return out

    def _move(self, it, files, outs, folder, dest, new):
        """Nhóm file của một ảnh, kèm thiết kế và bản khử nhiễu app cất trong .autoedit."""
        base = os.path.splitext(it.path)[0]
        stem = os.path.basename(base)
        m = Move(self.twins.get(base.lower(), [it]), new, list(zip(files, outs)))
        apd = os.path.join(folder, ".autoedit", "edit", stem + ".apd")
        if os.path.isfile(apd):
            m.files.append((apd, os.path.join(dest, ".autoedit", "edit", new + ".apd")))
        for p in files:
            for k, c in self._dir(folder)[2].get(os.path.basename(p).lower(), []):
                m.files.append((c, os.path.join(photocache.places(dest)[k], new + os.path.basename(c)[len(stem):])))
        return m


def _mv(a, b):
    """Đổi tên; khác ổ đĩa thì chép xong, đủ dung lượng mới xoá bản cũ."""
    os.makedirs(os.path.dirname(b), exist_ok=True)
    try:
        disk.rename(a, b)
    except OSError as e:
        if e.errno != errno.EXDEV and getattr(e, "winerror", 0) != 17:
            raise
        tmp = b + ".part"
        try:
            shutil.copy2(a, tmp)
            if os.path.getsize(tmp) != os.path.getsize(a):
                raise OSError(f"chép chưa đủ: {os.path.basename(a)}") from e
            disk.replace(tmp, b)
        except OSError:
            with contextlib.suppress(OSError):
                os.remove(tmp)
            raise
        disk.remove(a)


def _apply(files):
    """Đổi tên cả nhóm; một file không đổi được thì trả các file trước đó về tên cũ."""
    done = []
    try:
        for a, b in files:
            if a != b:
                _mv(a, b)
                done.append((a, b))
    except OSError:
        for a, b in reversed(done):
            _mv(b, a)
        raise


def run(moves, progress=lambda i, n: True):
    """Đổi tên lần lượt. Nhóm cần tên mà nhóm khác còn giữ thì chờ nhóm đó đổi trước; giữ tên của nhau thì qua tên tạm.
    progress(i, n) trả False: dừng, các nhóm chưa tới lượt giữ tên cũ. -> các Move đã đổi."""
    todo, done, n = [m for m in moves if m.changed], [], 0
    total = len(todo)

    def free(m):
        own = {os.path.normcase(a) for a, _b in m.files}
        return not any(os.path.exists(b) and os.path.normcase(b) not in own for _a, b in m.files)
    while todo:
        ready = [m for m in todo if free(m)]
        if not ready:                              # vòng tròn: a -> b, b -> a. Dời một nhóm sang tên tạm
            m = todo[0]
            tmp = [(a, f"{os.path.splitext(a)[0]}.doi-ten{os.path.splitext(a)[1]}") for a, _b in m.files]
            try:
                _apply(tmp)
                m.old = [a for a, _b in m.files]
                m.files = [(t, b) for (_a, t), (_a2, b) in zip(tmp, m.files)]
            except OSError as e:
                m.error = str(e)
                todo.remove(m)
                n += 1
            continue
        for m in ready:
            if progress(n, total) is False:
                for x in todo:                     # nhóm đang ở tên tạm: trả về tên cũ nếu tên cũ còn trống
                    if x.old and not any(os.path.exists(p) for p in x.old):
                        _apply([(a, p) for (a, _b), p in zip(x.files, x.old)])
                return done
            todo.remove(m)
            n += 1
            try:
                _apply(m.files)
                done.append(m)
            except OSError as e:
                m.error = str(e)
                if m.old:
                    _apply([(a, p) for (a, _b), p in zip(m.files, m.old) if not os.path.exists(p)])
    return done


def undo(done):
    """[Move] đưa mọi file về tên và chỗ cũ."""
    return [Move(m.items, "", back) for m in done
            if (back := [(b, a) for (_t, b), a in zip(m.files, m.old or [f[0] for f in m.files]) if os.path.exists(b)])]


def finish(cat, done, back=False):
    """Ghi tên mới vào catalog; ảnh ra khỏi thư mục đang mở thì mang sao, cờ, chỉnh màu sang catalog của thư mục mới.
    back: hoàn tác, ảnh đã sang thư mục khác quay về catalog này. -> {đường dẫn cũ: đường dẫn mới}"""
    pairs, out = {}, {}
    if back:
        for m in done:
            for it in m.items:
                if it.path not in cat.by_path:
                    away = it.path
                    cat.items.append(it)
                    cat.by_path[away] = it
    for m in done:
        for (a, b), old in zip(m.files, m.old or [f[0] for f in m.files]):
            pairs[old] = b
    for old, new in pairs.items():
        it = cat.by_path.pop(old, None)
        if it is not None:
            it.path, it.name = new, os.path.relpath(new, cat.folder)
            if not copier.inside(new, cat.folder):
                out.setdefault(os.path.dirname(new), []).append(it)
    for folder, items in out.items():
        gone = {id(i) for i in items}
        cat.items = [i for i in cat.items if id(i) not in gone]
        there = Catalog(folder)
        for it in items:
            there._seq += 1
            it.name, it.seq = os.path.basename(it.path), there._seq
            there.items.append(it)
        there.save()
    cat.by_path = {it.path: it for it in cat.items}
    cat.ignored = {pairs.get(p, p) for p in cat.ignored}
    cat.dirty = True
    return pairs
