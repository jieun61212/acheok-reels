"""아는척대행업체 새 포맷(8초 릴스 + 캐러셀 10장)의 색·글꼴·그리기 도구.

- 글꼴: fonts/pretendard/ 의 Pretendard (없으면 fonts/noto-sans-kr 로 대체)
- 강조 표기: 문장 안에서 *이렇게* 감싸면 강조색으로 그린다
- 이미지 안 이모지는 금지라서 이모지 글꼴은 쓰지 않는다
"""
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT_DIRS = [ROOT / "fonts" / "pretendard", ROOT / "fonts" / "noto-sans-kr"]

HANDLE = "@acheokagenc"
BRAND = "아는척대행업체"

# 크기
REEL = (1080, 1920)
CARD = (1080, 1350)
# 릴스 안전 영역: 위(계정 이름)·아래(캡션·버튼)는 인스타 화면에 가려진다
REEL_SAFE = (90, 300, 990, 1450)   # 왼쪽, 위, 오른쪽, 아래

# 색
BG = "#F6F3EC"        # 종이색 바탕
BG_DARK = "#15171F"   # 착각 장면 바탕
INK = "#15171F"
SUB = "#6A6E78"
LINE = "#DDD8CC"
WHITE = "#FFFFFF"
RED = "#E5402F"
YELLOW = "#FFD23F"
GREEN = "#17A673"
BLUE = "#2F5BEA"

WEIGHTS = {"black": "Black", "xbold": "ExtraBold", "bold": "Bold", "medium": "Medium"}

EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F900-\U0001F9FF\U00002B00-\U00002BFF️‍]")


@lru_cache(maxsize=None)
def _font_file(weight):
    name = WEIGHTS[weight]
    for d in FONT_DIRS:
        for f in sorted(d.glob("*")):
            if f.suffix.lower() in (".otf", ".ttf") and name.lower() in f.stem.lower():
                return str(f)
    for d in FONT_DIRS:  # 굵기가 딱 맞는 게 없으면 아무 한글 글꼴이나
        for f in sorted(d.glob("*")):
            if f.suffix.lower() in (".otf", ".ttf"):
                return str(f)
    raise FileNotFoundError("fonts/pretendard 에 Pretendard 글꼴이 없습니다 (README 참고)")


@lru_cache(maxsize=None)
def font(weight, size):
    return ImageFont.truetype(_font_file(weight), int(size))


def has_emoji(text):
    return bool(EMOJI_RE.search(text or ""))


# ---------- 강조(*...*)가 들어간 글을 줄바꿈하기 ----------
def _tokens(text):
    """'월급 *240만 원*' → [(단어, 강조여부), ...]. 줄바꿈 기호 \\n 은 ('\\n', False)."""
    out, hot = [], False
    for part in re.split(r"(\*)", text):
        if part == "*":
            hot = not hot
            continue
        for i, line in enumerate(part.split("\n")):
            if i:
                out.append(("\n", False))
            for w in re.split(r"( )", line):
                if w:
                    out.append((w, hot))
    return out


def plain(text):
    return (text or "").replace("*", "")


def _w(f, s):
    return f.getlength(s)


def wrap(text, f, max_w):
    """한국어는 단어(띄어쓰기) 단위로 줄을 바꾼다. 한 단어가 너무 길면 글자 단위로 자른다."""
    lines, cur = [], []

    def cur_w():
        return sum(_w(f, w) for w, _ in cur)

    for w, hot in _tokens(text):
        if w == "\n":
            lines.append(cur)
            cur = []
            continue
        if w == " " and not cur:
            continue
        if cur_w() + _w(f, w) <= max_w:
            cur.append((w, hot))
            continue
        if w == " ":
            continue
        while cur and cur[-1][0] == " ":
            cur.pop()
        if cur:
            lines.append(cur)
        cur = []
        if _w(f, w) > max_w:  # 너무 긴 단어
            buf = ""
            for ch in w:
                if _w(f, buf + ch) > max_w and buf:
                    lines.append([(buf, hot)])
                    buf = ""
                buf += ch
            cur = [(buf, hot)]
        else:
            cur = [(w, hot)]
    while cur and cur[-1][0] == " ":
        cur.pop()
    if cur:
        lines.append(cur)
    return lines


def fit(text, weight, max_w, max_h, size, min_size, gap=1.22, max_lines=None):
    """상자(max_w x max_h)에 들어가는 가장 큰 글자 크기를 찾는다. (글꼴, 줄들, 줄높이, 넘침여부)
    max_lines 를 주면 그 줄 수 안에 들어갈 때까지 먼저 글자를 줄여 본다 (최소 크기까지)."""
    s = size
    while True:
        f = font(weight, s)
        lines = wrap(text, f, max_w)
        lh = int(s * gap)
        widest = max((sum(_w(f, w) for w, _ in ln) for ln in lines), default=0)
        ok_lines = max_lines is None or len(lines) <= max_lines
        if (lh * len(lines) <= max_h and widest <= max_w and ok_lines) or s <= min_size:
            over = lh * len(lines) > max_h or widest > max_w
            return f, lines, lh, over
        s = max(min_size, int(s * 0.93))


class Canvas:
    """이미지 + 넘침 경고 기록."""

    def __init__(self, size, bg, name=""):
        self.img = Image.new("RGB", size, bg)
        self.d = ImageDraw.Draw(self.img)
        self.name = name
        self.warnings = []

    def text(self, box, text, weight="bold", size=60, min_size=None, color=INK, hot=RED,
             align="left", valign="top", gap=1.22, max_lines=None):
        """box=(x, y, w, h) 안에 글을 맞춰 그린다. 실제로 그린 영역 (x0, y0, x1, y1)을 돌려준다."""
        if not text:
            return (box[0], box[1], box[0], box[1])
        x, y, w, h = box
        min_size = min_size or max(24, int(size * 0.6))
        f, lines, lh, over = fit(text, weight, w, h, size, min_size, gap, max_lines)
        if over:
            self.warnings.append(f"{self.name}: 글자 넘침 「{plain(text)[:20]}」 (글을 줄이세요)")
        total = lh * len(lines)
        ty = y + (h - total) // 2 if valign == "middle" else (y + h - total if valign == "bottom" else y)
        asc = f.getmetrics()[0]
        x0s = []
        for i, ln in enumerate(lines):
            lw = sum(_w(f, t) for t, _ in ln)
            lx = x + (w - lw) / 2 if align == "center" else (x + w - lw if align == "right" else x)
            x0s.append((lx, lw))
            cx = lx
            base_y = ty + i * lh + (lh - f.size) // 2
            for t, is_hot in ln:
                self.d.text((cx, base_y), t, font=f, fill=hot if is_hot else color)
                cx += _w(f, t)
        _ = asc
        left = min((a for a, _ in x0s), default=x)
        right = max((a + b for a, b in x0s), default=x)
        return (int(left), ty, int(right), ty + total)

    def pill(self, xy, text, weight="xbold", size=34, fg=WHITE, bg=INK, pad=(26, 12), radius=None):
        f = font(weight, size)
        tw = _w(f, text)
        x, y = xy
        w, h = tw + pad[0] * 2, size + pad[1] * 2
        self.d.rounded_rectangle((x, y, x + w, y + h), radius=radius or h // 2, fill=bg)
        self.d.text((x + pad[0], y + pad[1] - size * 0.08), text, font=f, fill=fg)
        return (x, y, x + w, y + h)

    def check_overlap(self, a, b, label):
        if a[1] < b[3] and b[1] < a[3] and a[0] < b[2] and b[0] < a[2]:
            self.warnings.append(f"{self.name}: 겹침 ({label})")


def draw_x(d, cx, cy, size, width, color=RED):
    """빨간 X 표시."""
    h = size / 2
    for (x1, y1, x2, y2) in ((cx - h, cy - h, cx + h, cy + h), (cx - h, cy + h, cx + h, cy - h)):
        d.line((x1, y1, x2, y2), fill=color, width=int(width))
        for px, py in ((x1, y1), (x2, y2)):
            r = width / 2
            d.ellipse((px - r, py - r, px + r, py + r), fill=color)


def draw_check(d, cx, cy, r, color=GREEN):
    """초록 원 안에 체크 표시."""
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color)
    w = max(6, int(r * 0.26))
    pts = [(cx - r * 0.45, cy + r * 0.02), (cx - r * 0.12, cy + r * 0.34), (cx + r * 0.48, cy - r * 0.3)]
    d.line(pts, fill=WHITE, width=w, joint="curve")
    for px, py in (pts[0], pts[-1]):
        d.ellipse((px - w / 2, py - w / 2, px + w / 2, py + w / 2), fill=WHITE)


def ease_out(t):
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def ease_back(t):
    t = min(1.0, max(0.0, t))
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2
