"""Câu nói của danh nhân ở màn hình khởi động: mỗi lần mở app một câu, hết vòng mới lặp lại.

Chỉ thêm câu có nguồn rõ ràng (ghi ở cột 3). Nhiều câu lan truyền trên mạng gán nhầm tác giả."""
from __future__ import annotations

import json
import random

TAGLINE = "Nơi khoảnh khắc hoá huyền thoại,\nmỗi khung hình khắc một trang sử."

QUOTES = (
    ("Dân cường thì quốc thịnh.", "Hồ Chí Minh", "Lời kêu gọi toàn dân tập thể dục, 1946"),
    ("Không có việc gì khó, chỉ sợ lòng không bền.", "Hồ Chí Minh", "Thơ tặng thanh niên xung phong, 1951"),
    ("Chữ tâm kia mới bằng ba chữ tài.", "Nguyễn Du", "Truyện Kiều"),
    ("Đã mang tiếng ở trong trời đất, phải có danh gì với núi sông.", "Nguyễn Công Trứ", "Đi thi tự vịnh"),
    ("Đem đại nghĩa để thắng hung tàn, lấy chí nhân để thay cường bạo.", "Nguyễn Trãi", "Bình Ngô đại cáo"),
    ("Hành trình ngàn dặm bắt đầu từ một bước chân.", "Lão Tử", "Đạo Đức Kinh, chương 64"),
    ("Biết người là trí, biết mình là sáng.", "Lão Tử", "Đạo Đức Kinh, chương 33"),
    ("Biết mà học không bằng thích mà học, thích mà học không bằng vui mà học.", "Khổng Tử", "Luận Ngữ, Ung Dã"),
    ("Tinh thần minh mẫn trong thân thể tráng kiện.", "Juvenal", "Satires X"),
    ("Điều quan trọng trong đời không phải là chiến thắng, mà là đã chiến đấu hết mình.", "Pierre de Coubertin", "Diễn văn Olympic London, 1908"),
    ("Thể thao có sức mạnh thay đổi thế giới.", "Nelson Mandela", "Giải Laureus, 2000"),
    ("Leo hết một ngọn đồi lớn, ta mới thấy còn bao nhiêu ngọn đồi khác để leo.", "Nelson Mandela", "Long Walk to Freedom"),
    ("Nhà vô địch được tạo nên từ thứ nằm sâu bên trong họ: khát khao, giấc mơ, tầm nhìn.", "Muhammad Ali", "The Greatest, 1975"),
    ("Tôi chấp nhận được thất bại. Tôi không chấp nhận được việc không thử.", "Michael Jordan", "I Can't Accept Not Trying, 1994"),
    ("Tài năng thắng trận đấu, đồng đội và trí tuệ thắng chức vô địch.", "Michael Jordan", "I Can't Accept Not Trying, 1994"),
    ("Chơi bóng rất đơn giản, nhưng chơi thứ bóng đá đơn giản mới là khó nhất.", "Johan Cruyff", "câu nói nổi tiếng của ông"),
    ("Áp lực là một đặc ân.", "Billie Jean King", "Pressure Is a Privilege, 2008"),
    ("Bạn bỏ lỡ 100 % những cú sút bạn không thực hiện.", "Wayne Gretzky", "phỏng vấn The Hockey News, 1983"),
    ("Không ai có giới hạn.", "Eliud Kipchoge", "marathon dưới 2 giờ, Vienna 2019"),
    ("Chụp ảnh là đặt cái đầu, con mắt và trái tim trên cùng một đường ngắm.", "Henri Cartier-Bresson", "The Mind's Eye"),
    ("Nếu ảnh của bạn chưa đủ tốt, là vì bạn chưa đủ gần.", "Robert Capa", "Magnum Photos"),
    ("Âm bản là bản nhạc, còn bản in là buổi trình diễn.", "Ansel Adams", "The Print"),
    ("Máy ảnh là thứ dạy người ta cách nhìn khi không có máy ảnh.", "Dorothea Lange", "Los Angeles Times, 1978"),
    ("Chỉ nhìn rõ được bằng trái tim. Điều cốt yếu thì mắt thường không thấy.", "Antoine de Saint-Exupéry", "Hoàng tử bé"),
    ("Đời như đi xe đạp: muốn giữ thăng bằng thì phải tiếp tục tiến lên.", "Albert Einstein", "thư gửi con trai Eduard, 1930"),
    ("Thiên tài là một phần trăm cảm hứng và chín mươi chín phần trăm mồ hôi.", "Thomas Edison", "Harper's Monthly, 1932"),
    ("Điều gì không giết được ta sẽ khiến ta mạnh hơn.", "Friedrich Nietzsche", "Hoàng hôn của những thần tượng"),
)


def pick(config_path):
    """-> ((câu, tác giả), danh sách số thứ tự đã hiện để lưu lại). Đọc thẳng config vì lúc này app chưa nạp xong."""
    try:
        with open(config_path, encoding="utf-8") as f:
            seen = [i for i in json.load(f)["app"]["quotes_seen"] if isinstance(i, int)]
    except (OSError, ValueError, KeyError, TypeError):
        seen = []
    left = [i for i in range(len(QUOTES)) if i not in seen]
    if not left:                                     # hết vòng: bắt đầu lại, tránh lặp ngay câu vừa hiện
        left, seen = [i for i in range(len(QUOTES)) if i != seen[-1]], []
    n = random.choice(left)
    return QUOTES[n][:2], seen + [n]
