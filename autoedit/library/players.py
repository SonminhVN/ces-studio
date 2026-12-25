"""Gom ảnh theo cầu thủ và chọn ra N ảnh đẹp nhất, chia đều cho mọi người. Mô tả từng người lấy từ ai/players.py.

Cách gom:
  1. Hai ảnh chụp liền nhau (cùng máy, cách dưới GAP giây): nối người giống nhau nhất ở hai ảnh thành một "loạt" (_links). Phần này
     rất chắc vì người chưa kịp chạy đi đâu, đèn cũng chưa đổi.
  2. Ghép các loạt giống nhau (_merge). So trung bình của cả loạt nên bớt nhiễu hơn nhiều so với so từng ảnh. Hai loạt cùng có mặt
     trong một ảnh thì chắc chắn là hai người khác nhau, không bao giờ ghép.
  3. Mỗi ảnh về với người chính của nó: to, gần giữa, nét, và trọn người trong khung (whole). Ảnh chỉ có người bị cắt ở mép thì không của ai.

Độ giống gồm bộ đồ và mặt. Mặt chỉ được tính khi cả hai bên đều thấy mặt; thấy rõ mà khác nhau thì trừ điểm, để hai người cùng đội
không bị gom chung. Người quay lưng, mặt nhoè thì app vẫn có thể lẫn với đồng đội."""
from __future__ import annotations

import numpy as np

from autoedit import paths
from autoedit.ai.players import SIZES
from autoedit.library.cull import lead

GAP = 1.6                      # giây: hai ảnh cách nhau dưới mức này là chụp liền nhau
JOIN = 1.2                     # ghép hai loạt khi giống hơn mức này (đơn vị: độ lệch chuẩn so với hai người bất kỳ trong bộ ảnh)

# nối người ở hai ảnh liền nhau: hồi quy trên 298 cặp đã gán nhãn của một trận: giống nhau, chênh chiều cao, trùng khung, lệch ngang, chênh cỡ
SAME, FACE_GAIN, FACE_MOST = .33, 9.0, (-2.5, 3.0)       # mặt giống hơn SAME thì cộng điểm, kém hơn thì trừ; mỗi 0,1 là 0,9 điểm; giới hạn
TEAM, TEAM_COST = .55, (12.0, 4.0)      # màu áo giống dưới mức này: khác đội, trừ điểm (mỗi 0,1 là 1,2 điểm), nhiều nhất 4
LINK, NEED = np.float32([2.98, .46, 2.15, .69, .38]), 4.6
REGULAR = 3                    # cầu thủ có từ bấy nhiêu ảnh mới được một phần riêng khi chọn N ảnh; ít hơn thì gộp vào phần "còn lại"
FEW = 40                       # bộ ảnh ít người thì trung bình của nó chưa đáng tin: pha thêm số đo sẵn như thể có thêm bấy nhiêu người
USUAL = paths.model("players_usual.npz")                # số đo sẵn đó: trung bình, độ lệch từng kênh; độ giống thường gặp


class Shot:
    """Một ảnh để gom. people: kết quả của ai.players.look. fine: lúc phân tích đã thấy chủ thể trọn trong khung (kể cả đứng sát mép dưới)."""
    def __init__(self, name, when, camera, people, fine=False):
        self.name, self.when, self.camera, self.fine = name, when or 0.0, camera or "?", fine
        self.boxes, self.sharp, self.kit, self.face, self.clear = (people[k] for k in ("box", "sharp", "kit", "face", "clear"))

    def main(self, whole=False):
        """Số thứ tự của người chính, None nếu không có ai. whole: chỉ tính người nằm trọn trong khung hình."""
        return lead(self.boxes, self.sharp, whole)


def _unit(a):
    return a / (np.linalg.norm(a, axis=-1, keepdims=True) + 1e-6)


def _prepare(marks):
    """Chuẩn hoá các mô tả. -> [mảng (n, d) cho từng mô tả], tích vô hướng của hai dòng là độ giống của hai người."""
    usual, out, at = np.load(USUAL), [], 0
    for k, size in enumerate(SIZES):
        a = marks[:, at:at + size].astype(np.float32)
        at += size
        if k > 1:                                  # mạng nơ-ron: mỗi kênh có thang riêng
            share = len(a) / (len(a) + FEW)
            middle, spread = (share * now + (1 - share) * usual[n][k - 2] for n, now in (("mean", a.mean(0)), ("std", a.std(0))))
            a = (a - middle) / (spread + 1e-4)
        out.append(_unit(a))
    return out


def _scale(marks, usual):
    """(trung bình, độ lệch) của độ giống giữa hai người bất kỳ, cho từng mô tả."""
    n, out = len(marks[0]), []
    pick = np.random.default_rng(0).permutation(n)[:1200]
    for m, (mean, spread) in zip(marks, np.load(USUAL)[usual]):
        s = (m[pick] @ m[pick].T)[np.triu_indices(len(pick), 1)]
        share = n / (n + FEW) if len(s) > 1 else 0
        out.append((share * float(s.mean() if len(s) else 0) + (1 - share) * mean, share * float(s.std() if len(s) else 0) + (1 - share) * spread + 1e-4))
    return out


def _alike(a, b, scale):
    """Độ giống giữa mọi cặp của hai nhóm, trung bình trên các mô tả. 0 = như hai người bất kỳ."""
    return np.mean([(x @ y.T - mean) / spread for x, y, (mean, spread) in zip(a, b, scale)], 0)


def _by_face(a, b):
    """Điểm cộng, trừ theo mặt; 0 khi một bên không thấy mặt (dòng toàn số 0)."""
    s = np.clip((a @ b.T - SAME) * FACE_GAIN, *FACE_MOST)
    return s * a.any(1)[:, None] * b.any(1)[None]


def _other_team(a, b):
    """Điểm trừ khi màu áo khác hẳn nhau. a, b: mô tả màu áo (căn bậc hai của phân bố nên tích vô hướng là độ trùng, 0..1)."""
    return np.clip((TEAM - a @ b.T) * TEAM_COST[0], 0, TEAM_COST[1])


def _overlap(a, b):
    """Phần trùng nhau của khung người ở hai ảnh (hai mảng (n, 4), (m, 4))."""
    x0, y0 = np.maximum(a[:, None, 0], b[None, :, 0]), np.maximum(a[:, None, 1], b[None, :, 1])
    x1 = np.minimum((a[:, 0] + a[:, 2])[:, None], (b[:, 0] + b[:, 2])[None])
    y1 = np.minimum((a[:, 1] + a[:, 3])[:, None], (b[:, 1] + b[:, 3])[None])
    both = np.clip(x1 - x0, 0, None) * np.clip(y1 - y0, 0, None)
    return both / ((a[:, 2] * a[:, 3])[:, None] + (b[:, 2] * b[:, 3])[None] - both + 1e-9)


def _links(shots, first, marks, faces):
    """Loạt của từng người (số thứ tự chung) -> mảng nhãn loạt."""
    label, last, scale = np.arange(first[-1]), {}, _scale(marks, "person")
    for i in sorted(range(len(shots)), key=lambda i: (shots[i].camera, shots[i].when, shots[i].name)):
        j = last.get(shots[i].camera)
        last[shots[i].camera] = i
        if j is None or shots[i].when - shots[j].when > GAP or not len(shots[i].boxes) or not len(shots[j].boxes):
            continue
        a, b = slice(first[j], first[j + 1]), slice(first[i], first[i + 1])
        old, new = shots[j].boxes[:, None], shots[i].boxes[None]
        tall, mid = np.log(old[..., 3] / new[..., 3]), old[..., 0] + old[..., 2] / 2 - new[..., 0] - new[..., 2] / 2
        size = tall + np.log(old[..., 2] / new[..., 2])
        s = (LINK[0] * _alike([m[a] for m in marks], [m[b] for m in marks], scale) - LINK[1] * np.abs(tall)
             + _by_face(faces[a], faces[b]) - _other_team(marks[0][a], marks[0][b]) + LINK[2] * _overlap(shots[j].boxes, shots[i].boxes) - LINK[3] * np.abs(mid) - LINK[4] * np.abs(size))
        while s.max() > NEED:
            p, q = np.unravel_index(np.argmax(s), s.shape)
            label[first[i] + q] = label[first[j] + p]
            s[p], s[:, q] = -99, -99
    return np.unique(label, return_inverse=True)[1]


def _merge(marks, faces, series, photo, join):
    """Ghép dần hai nhóm giống nhau nhất tới khi không còn cặp nào hơn `join`. -> nhãn nhóm của từng loạt."""
    n = int(series.max()) + 1
    middle = []
    for m in (*marks, faces):
        s = np.zeros((n, m.shape[1]), np.float32)
        np.add.at(s, series, m)
        middle.append(_unit(s))
    face = middle.pop()
    total = (_alike(middle, middle, _scale(middle, "series")) + _by_face(face, face) - _other_team(middle[0], middle[0])).astype(np.float32)       # tổng độ giống giữa các loạt của hai nhóm; chia cho số cặp ra trung bình
    seen = np.zeros((n, int(photo.max()) + 1), np.float32)
    seen[series, photo] = 1
    total[(seen @ seen.T) > 0] = -1e6                        # cùng có mặt trong một ảnh
    count, group, live = np.ones(n, np.float32), np.arange(n), np.ones(n, bool)
    score = total.copy()
    best = score.argmax(1)
    while True:
        value = np.where(live, score[np.arange(n), best], -9e9)
        a = int(value.argmax())
        if value[a] <= join:
            return np.unique(group, return_inverse=True)[1]
        b = int(best[a])
        total[a] += total[b]
        total[:, a] = total[a]
        count[a] += count[b]
        group[group == b] = a
        live[b] = False
        total[a, a] = -1e6
        score[a] = np.where(live, total[a] / (count[a] * count), -9e9)
        score[:, a] = score[a]
        score[:, b] = score[b] = -9e9
        old = live & ((best == a) | (best == b))
        old[a] = True
        best[old] = score[old].argmax(1)
        higher = live & (score[:, a] > score[np.arange(n), best])
        best[higher] = a


def gather(shots, join=JOIN, whole=False):
    """-> nhóm của từng ảnh: số thứ tự cầu thủ (0 = nhiều ảnh nhất), None = ảnh không có ai đủ lớn (whole: hoặc không ai nằm trọn trong khung).
    Người bị cắt ở mép vẫn được dùng để nối các ảnh chụp liền nhau."""
    first = np.concatenate([[0], np.cumsum([len(s.boxes) for s in shots])]).astype(int)
    if not first[-1]:
        return [None] * len(shots)
    marks = _prepare(np.concatenate([s.kit for s in shots]))
    faces = np.concatenate([s.face * s.clear[:, None] for s in shots]).astype(np.float32)          # mặt rõ hơn thì nặng hơn khi lấy trung bình
    photo = np.repeat(np.arange(len(shots)), np.diff(first))
    series = _links(shots, first, marks, _unit(faces) * (faces != 0))
    who = _merge(marks, faces, series, photo, join)[series]
    front = [s.main(whole and not s.fine) for s in shots]
    main = [None if k is None else int(who[first[i] + k]) for i, k in enumerate(front)]
    order = sorted({m for m in main if m is not None}, key=lambda m: (-main.count(m), main.index(m)))
    rank = {m: k for k, m in enumerate(order)}
    return [None if m is None else rank[m] for m in main]


def spread(line, when, gap):
    """Tách một dãy ảnh (đẹp đứng trước) làm hai: mỗi pha một tấm, và các tấm chụp cách tấm đã có dưới `gap` giây."""
    fresh, spare = [], []
    for it in line:
        (spare if any(abs(when(it) - when(o)) < gap for o in fresh) else fresh).append(it)
    return fresh, spare


def pick(groups, most, when, gap=1.0, each=0, free=()):
    """Chọn `most` ảnh, chia đều cho các nhóm: lần lượt mỗi nhóm một tấm đẹp nhất còn lại. Tấm chụp cách tấm đã lấy của nhóm dưới `gap`
    giây (cùng một pha) để sau cùng. groups: các nhóm, trong nhóm ảnh đẹp đứng trước; when(ảnh): giờ chụp.
    each: mỗi nhóm không quá bấy nhiêu tấm (0: không giới hạn); lấy tới mức đó mà vẫn thiếu thì dùng tới ảnh trong `free` (ảnh không thuộc về
    ai), vẫn thiếu nữa mới cho mỗi nhóm thêm tấm. most 0: chỉ theo `each`. -> danh sách ảnh."""
    queues = [fresh + spare for fresh, spare in (spread(g, when, gap) for g in groups)]
    chosen, turn = [], 0
    if not most:
        return [i for q in queues for i in q[:each]] + list(free) if each else []
    while len(chosen) < most and any(turn < len(q) for q in queues):
        if each and turn == each:
            chosen += list(free)[:most - len(chosen)]
        for q in queues:
            if turn < len(q) and len(chosen) < most:
                chosen.append(q[turn])
        turn += 1
    if len(chosen) < most and (not each or turn <= each):
        chosen += [i for i in free if i not in chosen][:most - len(chosen)]
    return chosen
