"""topic JSON 하나 → 8초 릴스(MP4) + 캐러셀 10장(PNG) + 캡션.txt + 미리보기.png

사용법 (acheok_reels 폴더에서):
  py kit\\make.py topics\\alba_severance.json
  py kit\\make.py topics\\alba_severance.json --out out\\test

결과: out\\<id>\\ 폴더
  <id>_릴스.mp4          1080x1920, 8초, 무음 (음원은 인스타 업로드 때 추가)
  <id>_캐러셀_01~10.png  1080x1350
  <id>_캡션.txt
  <id>_미리보기.png      릴스 장면 5개 + 캐러셀 10장 한눈에 보기 (경고가 있으면 빨간 글씨로 표시)
글자 넘침·겹침이 있으면 경고를 출력하고 종료 코드 1을 돌려준다.
"""
import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import style as S  # noqa: E402

ROOT = S.ROOT
FPS = 30
DURATION = 8.0
COUPANG = "이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
SLIDE_TYPES = {"cover", "myth", "point", "calc", "todo", "cta", "text"}


# ======================= 검사 =======================
def validate(t):
    """필수 항목·이모지·길이를 검사한다. (오류 목록, 경고 목록)"""
    errs, warns = [], []
    need = ["id", "myth", "truth_sub", "checks_title", "checks", "number", "outro", "cta",
            "carousel", "caption", "hashtags", "sources", "checked_at", "disclaimer"]
    for k in need:
        if not t.get(k):
            errs.append(f"'{k}' 항목이 비어 있어요")
    if errs:
        return errs, warns
    if len(t["checks"]) != 3:
        errs.append("checks 는 3개여야 해요")
    for k in ("value", "label", "basis"):
        if t["number"].get(k) in (None, ""):
            errs.append(f"number.{k} 가 비어 있어요")
    if len(t["carousel"]) != 10:
        errs.append(f"carousel 은 10장이어야 해요 (지금 {len(t['carousel'])}장)")
    for i, s in enumerate(t["carousel"], 1):
        if s.get("type") not in SLIDE_TYPES:
            errs.append(f"캐러셀 {i}장: type 은 {sorted(SLIDE_TYPES)} 중 하나")
    for s in t["sources"]:
        if not (s.get("title") and s.get("url")):
            errs.append("sources 에는 title 과 url 이 모두 있어야 해요")
    try:
        checked = datetime.strptime(t["checked_at"], "%Y-%m-%d").date()
        if (date.today() - checked).days > 30:
            warns.append(f"checked_at({t['checked_at']})이 30일 넘었어요. 금액·기한을 다시 확인하세요")
    except ValueError:
        errs.append("checked_at 은 2026-12-16 형식이어야 해요")
    # 이미지에 들어가는 글에는 이모지 금지
    for label, text in image_texts(t):
        if S.has_emoji(text):
            errs.append(f"이미지 글에 이모지가 있어요: {label} 「{text}」")
    if len(S.plain(t["myth"])) > 22:
        warns.append("myth 가 22자를 넘어요. 1초 안에 읽히게 줄이세요")
    for c in t["checks"]:
        if len(S.plain(c)) > 16:
            warns.append(f"체크 문장이 16자를 넘어요: 「{c}」")
    return errs, warns


def image_texts(t):
    out = [("myth", t.get("myth", "")), ("flip", t.get("flip", "")), ("truth_sub", t.get("truth_sub", "")),
           ("checks_title", t.get("checks_title", "")), ("outro", t.get("outro", "")), ("cta", t.get("cta", "")),
           ("myth_label", t.get("myth_label", ""))]
    out += [("checks", c) for c in t.get("checks", [])]
    n = t.get("number") or {}
    out += [("number", f"{n.get('prefix', '')}{n.get('unit', '')}{n.get('label', '')}{n.get('basis', '')}")]
    for i, s in enumerate(t.get("carousel", []), 1):
        for k, v in s.items():
            vals = v if isinstance(v, list) else [v]
            for x in vals:
                if isinstance(x, list):
                    x = " ".join(map(str, x))
                if isinstance(x, str) and k != "type":
                    out.append((f"캐러셀 {i}장 {k}", x))
    return out


# ======================= 캐러셀 =======================
def _frame(c, i, total, dark=False):
    sub = "#9DA2AE" if dark else S.SUB
    c.d.text((64, 58), S.HANDLE, font=S.font("bold", 30), fill=sub)
    pg = f"{i} / {total}"
    f = S.font("bold", 30)
    c.d.text((1080 - 64 - f.getlength(pg), 58), pg, font=f, fill=sub)


def _basis(c, text, dark=False):
    if text:
        c.text((64, 1350 - 150, 952, 96), text, "medium", 28, 22, "#9DA2AE" if dark else S.SUB, S.SUB,
               valign="bottom", gap=1.35)


def slide(t, s, i, total):
    typ = s["type"]
    dark = typ in ("cover", "cta")
    c = S.Canvas(S.CARD, S.BG_DARK if dark else S.BG, f"캐러셀 {i}장")
    _frame(c, i, total, dark)
    hot_dark = S.YELLOW
    if typ == "cover":
        if s.get("kicker"):
            c.pill((64, 190), s["kicker"], "xbold", 36, S.INK, S.YELLOW)
        title = c.text((64, 310, 952, 600), s["title"], "black", 128, 80, S.WHITE, hot_dark, valign="middle", gap=1.18)
        sub = c.text((64, 960, 952, 130), s.get("sub", ""), "bold", 48, 34, "#C9CCD3", hot_dark)
        c.check_overlap(title, sub, "제목·부제")
        f = S.font("xbold", 36)
        nxt = s.get("next", "넘겨서 확인하기  >")
        c.d.text((1080 - 64 - f.getlength(nxt), 1350 - 110), nxt, font=f, fill=S.YELLOW)
    elif typ == "myth":
        m = c.text((64, 230, 952, 330), "“" + S.plain(s["myth"]) + "”", "xbold", 84, 52, S.SUB, S.SUB,
                   align="center", valign="middle")
        # 착각 문장 위에 빨간 취소선 (글은 읽히게)
        lh = (m[3] - m[1])
        nl = max(1, round(lh / (84 * 1.22)))
        for k in range(nl):
            ly = m[1] + lh * (k + 0.5) / nl
            c.d.line((m[0] - 10, ly, m[2] + 10, ly), fill=S.RED, width=9)
        v = c.text((64, 600, 952, 230), s.get("verdict", "틀렸어요"), "black", 170, 110, S.RED, S.RED,
                   align="center", valign="middle")
        b = c.text((64, 880, 952, 260), s.get("body", ""), "bold", 60, 40, S.INK, S.RED, align="center")
        c.check_overlap(m, v, "착각·판정")
        c.check_overlap(v, b, "판정·설명")
        _basis(c, s.get("basis"))
    elif typ in ("point", "text"):
        y = 180
        if s.get("kicker"):
            c.pill((64, y), s["kicker"], "xbold", 34, S.WHITE, S.INK)
            y += 100
        ttl = c.text((64, y, 952, 260), s["title"], "black", 86, 56, S.INK, S.RED, gap=1.2)
        if typ == "point" and s.get("big"):
            room = 1350 - 200 - ttl[3] - (230 if s.get("body") else 0)
            big = c.text((64, ttl[3] + 30, 952, max(200, room)), s["big"], "black", 210, 96, S.RED, S.INK,
                         align="center", valign="middle", gap=1.1, max_lines=1)
            c.check_overlap(ttl, big, "제목·큰 숫자")
            body_top = big[3] + 30
        else:
            body_top = ttl[3] + 40
        if s.get("body"):
            room = 1350 - 170 - body_top
            b = c.text((64, body_top, 952, room), s["body"], "bold", 52, 34, S.INK, S.RED,
                       align="center" if typ == "point" else "left")
            if room < 60:
                c.warnings.append(f"{c.name}: 설명 들어갈 자리가 부족해요")
            _ = b
        _basis(c, s.get("basis"))
    elif typ == "calc":
        ttl = c.text((64, 180, 952, 170), s["title"], "black", 84, 56, S.INK, S.RED)
        y = ttl[3] + 50
        rows = s.get("rows", [])
        rh = 112
        for lab, val in rows:
            c.d.line((64, y, 1016, y), fill=S.LINE, width=3)
            lb = c.text((64, y + 18, 430, rh - 30), lab, "medium", 40, 28, S.SUB, S.SUB, valign="middle")
            vb = c.text((500, y + 18, 516, rh - 30), val, "xbold", 46, 28, S.INK, S.RED, align="right",
                        valign="middle")
            c.check_overlap(lb, vb, f"계산표 「{lab}」")
            y += rh
        c.d.line((64, y, 1016, y), fill=S.LINE, width=3)
        y += 40
        box_h = 1350 - 180 - y
        if box_h < 180:
            c.warnings.append(f"{c.name}: 계산 결과 칸이 좁아요 (표 줄 수를 줄이세요)")
        box_h = min(box_h, 300)
        c.d.rounded_rectangle((64, y, 1016, y + box_h), radius=36, fill=S.YELLOW)
        if s.get("result_label"):
            c.text((104, y + 26, 872, 60), s["result_label"], "bold", 38, 28, S.INK, S.INK, align="center")
            c.text((104, y + 86, 872, box_h - 110), s["result"], "black", 110, 60, S.INK, S.RED,
                   align="center", valign="middle")
        else:
            c.text((104, y + 20, 872, box_h - 40), s["result"], "black", 110, 60, S.INK, S.RED,
                   align="center", valign="middle")
        _basis(c, s.get("basis"))
    elif typ == "todo":
        ttl = c.text((64, 180, 952, 200), s["title"], "black", 86, 56, S.INK, S.RED)
        items = s.get("items", [])
        y = ttl[3] + 50
        room = 1350 - 190 - y
        step = min(260, room // max(1, len(items)))
        for k, it in enumerate(items, 1):
            c.d.rounded_rectangle((64, y, 1016, y + step - 24), radius=30, fill=S.WHITE)
            r = 40
            cy = y + (step - 24) / 2
            c.d.ellipse((104, cy - r, 104 + 2 * r, cy + r), fill=S.INK)
            f = S.font("black", 44)
            num = str(k)
            c.d.text((104 + r - f.getlength(num) / 2, cy - 27), num, font=f, fill=S.WHITE)
            c.text((220, y + 14, 770, step - 52), it, "xbold", 50, 32, S.INK, S.RED, valign="middle")
            y += step
        _basis(c, s.get("basis"))
    elif typ == "cta":
        ttl = c.text((64, 250, 952, 470), s["title"], "black", 104, 64, S.WHITE, hot_dark, valign="middle")
        b = c.text((64, ttl[3] + 40, 952, 220), s.get("body", ""), "bold", 48, 34, "#C9CCD3", hot_dark)
        c.check_overlap(ttl, b, "제목·설명")
        y = max(b[3] + 70, 1000)
        p1 = c.pill((64, y), s.get("save", "저장하기"), "black", 44, S.INK, S.YELLOW, pad=(40, 22))
        c.pill((p1[2] + 24, y), s.get("tag", "친구 태그하기"), "black", 44, S.INK, S.WHITE, pad=(40, 22))
        f = S.font("black", 46)
        c.d.text((64, 1350 - 130), S.HANDLE, font=f, fill=S.YELLOW)
        f2 = S.font("bold", 32)
        c.d.text((64 + f.getlength(S.HANDLE) + 20, 1350 - 118), S.BRAND, font=f2, fill="#9DA2AE")
    return c


# ======================= 릴스 =======================
def _layer(size, draw_fn, bg=(0, 0, 0, 0)):
    """투명 레이어에 그려서 (이미지, 경고) 반환."""
    c = S.Canvas(size, S.BG, "릴스")
    c.img = Image.new("RGBA", size, bg)
    c.d = ImageDraw.Draw(c.img)
    draw_fn(c)
    return c.img, c.warnings


def _alpha(layer, k):
    if k >= 1:
        return layer
    out = layer.copy()
    out.putalpha(out.getchannel("A").point(lambda v: int(v * max(0.0, k))))
    return out


def _paste(base, layer, x=0, y=0, k=1.0, scale=1.0, center=None):
    if k <= 0:
        return
    lay = _alpha(layer, k)
    if scale != 1.0:
        w, h = lay.size
        lay = lay.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
    if center:
        x, y = int(center[0] - lay.size[0] / 2), int(center[1] - lay.size[1] / 2)
    base.alpha_composite(lay, (int(x), int(y)))


def _fmt_number(n, v):
    dec = int(n.get("decimals", 0))
    s = f"{v:,.{dec}f}" if dec else f"{int(round(v)):,}"
    return f"{n.get('prefix', '')}{s}{n.get('unit', '')}"


class Reel:
    def __init__(self, t):
        self.t = t
        self.warnings = []
        L, T, R, B = S.REEL_SAFE
        W = R - L
        self.L, self.T, self.W, self.B = L, T, W, B
        size = S.REEL
        n = t["number"]

        # 장면 1: 착각
        def s1(c):
            c.pill((L, T + 40), t.get("myth_label", "다들 이렇게 알아요"), "xbold", 50, S.INK, S.YELLOW, pad=(32, 16))
            self.myth_box = c.text((L, 500, W, 520), "“" + S.plain(t["myth"]) + "”", "black", 124, 72,
                                   S.WHITE, S.WHITE, align="center", valign="bottom", gap=1.18)
        self.l_myth, w1 = _layer(size, s1)

        def sx(c):
            # X는 글을 가리지 않게 문장 아래에 크게 그린다
            m = self.myth_box
            self.x_center = (540, m[3] + 230)
            S.draw_x(c.d, self.x_center[0], self.x_center[1], 300, 42)
        self.l_x, _ = _layer(size, sx)
        cx, cy = self.x_center
        self.l_x = self.l_x.crop((cx - 220, cy - 220, cx + 220, cy + 220))  # X 부분만 잘라 제자리에서 커졌다 작아지게

        # 장면 2: 뒤집기
        def s2a(c):
            self.flip_box = c.text((L, 560, W, 330), t.get("flip", "틀렸어요"), "black", 230, 150, S.RED, S.RED,
                                   align="center", valign="middle")
        self.l_flip, w2 = _layer(size, s2a)

        def s2b(c):
            b = c.text((L, 960, W, 420), t["truth_sub"], "xbold", 74, 50, S.INK, S.RED, align="center")
            c.check_overlap(self.flip_box, b, "틀렸어요·설명")
        self.l_truth, w3 = _layer(size, s2b)

        # 장면 3: 체크 3개
        def s3t(c):
            self.ct_box = c.text((L, T + 60, W, 200), t["checks_title"], "black", 104, 64, S.INK, S.RED,
                                 align="center", valign="middle")
        self.l_ctitle, w4 = _layer(size, s3t)
        self.l_checks = []
        top = 620
        for k, txt in enumerate(t["checks"]):
            y = top + k * 270

            def s3(c, y=y, txt=txt):
                c.d.rounded_rectangle((L, y, L + W, y + 230), radius=46, fill=S.WHITE)
                S.draw_check(c.d, L + 100, y + 115, 56)
                c.text((L + 196, y + 20, W - 236, 190), txt, "xbold", 74, 50, S.INK, S.RED, valign="middle",
                       max_lines=1)
            lay, w = _layer(size, s3)
            self.l_checks.append(lay)
            self.warnings += w
        # 장면 4: 숫자
        def s4(c):
            self.lab_box = c.text((L, T + 120, W, 300), n["label"], "xbold", 80, 50, S.INK, S.RED,
                                  align="center", valign="middle")
            c.text((L, 1180, W, 250), n["basis"], "medium", 42, 30, S.SUB, S.SUB, align="center")
        self.l_numbg, w5 = _layer(size, s4)
        # 숫자 최대 길이에 맞는 글자 크기를 미리 정한다
        widest = _fmt_number(n, float(n["value"]))
        f, lines, lh, over = S.fit(widest, "black", W, 360, 210, 90, 1.1, max_lines=1)
        if over or len(lines) > 1:
            self.warnings.append("릴스 숫자: 너무 길어요 (단위를 줄이세요)")
        self.num_font = f
        # 장면 5: 마무리
        def s5(c):
            o = c.text((L, 560, W, 460), t["outro"], "black", 108, 70, S.INK, S.RED, align="center",
                       valign="middle", gap=1.2)
            f = S.font("black", 52)
            cta = t["cta"]
            tw = f.getlength(cta)
            if tw > W - 80:
                c.warnings.append("릴스 마무리: cta 문장이 너무 길어요")
            x = (1080 - tw - 80) / 2
            y = max(o[3] + 70, 1090)
            c.d.rounded_rectangle((x, y, x + tw + 80, y + 120), radius=60, fill=S.INK)
            c.d.text((x + 40, y + 28), cta, font=f, fill=S.YELLOW)
            f2 = S.font("bold", 40)
            c.d.text(((1080 - f2.getlength(S.HANDLE)) / 2, y + 170), S.HANDLE, font=f2, fill=S.SUB)
        self.l_outro, w6 = _layer(size, s5)
        for w in (w1, w2, w3, w4, w5, w6):
            self.warnings += w

    def frame(self, t):
        n = self.t["number"]
        dark = t < 1.0
        img = Image.new("RGBA", S.REEL, S.BG_DARK if dark else S.BG)
        if t < 1.0:                                  # 0~1초: 착각 + 빨간 X
            _paste(img, self.l_myth, k=S.ease_out(t / 0.15))
            if t >= 0.3:
                p = (t - 0.3) / 0.25
                _paste(img, self.l_x, k=S.ease_out(p * 2), scale=1.6 - 0.6 * S.ease_back(p),
                       center=self.x_center)
        elif t < 2.0:                                # 1~2초: 틀렸어요
            if t < 1.12:                             # 아래에서 종이색이 올라오는 전환
                img = Image.new("RGBA", S.REEL, S.BG_DARK)
                h = int(1920 * S.ease_out((t - 1.0) / 0.12))
                img.paste(Image.new("RGBA", (1080, h), S.BG), (0, 1920 - h))
            p = (t - 1.05) / 0.3
            if p > 0:
                _paste(img, self.l_flip, k=min(1, p * 2), scale=0.55 + 0.45 * S.ease_back(p), center=(540, 960))
            _paste(img, self.l_truth, k=S.ease_out((t - 1.3) / 0.25), y=int(30 * (1 - S.ease_out((t - 1.3) / 0.25))))
        elif t < 5.0:                                # 2~5초: 체크 3개
            _paste(img, self.l_ctitle, k=S.ease_out((t - 2.0) / 0.2))
            for k, lay in enumerate(self.l_checks):
                p = S.ease_out((t - (2.15 + k * 0.6)) / 0.3)
                if p > 0:
                    _paste(img, lay, x=int(140 * (1 - p)), k=p)
        elif t < 6.5:                                # 5~6.5초: 숫자 카운트업
            _paste(img, self.l_numbg, k=S.ease_out((t - 5.0) / 0.15))
            v = float(n["value"]) * S.ease_out((t - 5.05) / 1.05)
            s = _fmt_number(n, v)
            d = ImageDraw.Draw(img)
            f = self.num_font
            d.text(((1080 - f.getlength(s)) / 2, 960 - f.size * 0.62), s, font=f, fill=S.RED)
        else:                                        # 6.5~8초: 마무리
            _paste(img, self.l_outro, k=S.ease_out((t - 6.5) / 0.25))
        return img.convert("RGB")


def write_mp4(reel, path):
    import imageio_ffmpeg
    w = imageio_ffmpeg.write_frames(
        str(path), S.REEL, fps=FPS, codec="libx264", pix_fmt_in="rgb24", pix_fmt_out="yuv420p",
        macro_block_size=8, ffmpeg_log_level="error",
        output_params=["-crf", "20", "-preset", "medium", "-movflags", "+faststart"])
    w.send(None)
    for i in range(int(DURATION * FPS)):
        w.send(reel.frame(i / FPS).tobytes())
    w.close()


# ======================= 캡션 =======================
def caption(t):
    c = t["caption"]
    out = [c["hook"], ""]
    out += [f"✔ {x}" for x in c.get("lines", [])]
    if c.get("more"):
        out += ["", c["more"]]
    out += [""]
    if c.get("save"):
        out.append(f"🔖 {c['save']}")
    if c.get("ask"):
        out.append(f"💬 {c['ask']}")
    if c.get("tag"):
        out.append(f"👥 {c['tag']}")
    pubs = ", ".join(dict.fromkeys(s.get("publisher") or s["title"] for s in t["sources"]))
    out += ["", f"📎 기준: {pubs} ({t['checked_at']} 확인)", f"※ {t['disclaimer']}"]
    if t.get("coupang"):
        out += ["", COUPANG]
    out += ["", " ".join(h if h.startswith("#") else "#" + h for h in t["hashtags"])]
    return "\n".join(out).strip() + "\n"


# ======================= 미리보기 =======================
PREVIEW_TIMES = [(0.8, "0.8초 착각"), (1.8, "1.8초 뒤집기"), (4.6, "4.6초 체크"), (6.3, "6.3초 숫자"),
                 (7.8, "7.8초 마무리")]


def preview(reel, slides, warnings, path, title):
    tw, th = 216, 384
    cw, ch = 216, 270
    pad = 24
    W = pad + 5 * (max(tw, cw) + pad)
    head = 70
    warn_lines = warnings[:12]
    H = head + th + 50 + 2 * (ch + 40) + 40 + (40 + 34 * len(warn_lines) if warn_lines else 0)
    img = Image.new("RGB", (W, H), "#2A2D36")
    d = ImageDraw.Draw(img)
    d.text((pad, 18), f"{title} · 미리보기", font=S.font("xbold", 30), fill=S.WHITE)
    for i, (t, lab) in enumerate(PREVIEW_TIMES):
        x = pad + i * (tw + pad)
        img.paste(reel.frame(t).resize((tw, th), Image.LANCZOS), (x, head))
        d.text((x, head + th + 8), lab, font=S.font("bold", 22), fill="#C9CCD3")
    y0 = head + th + 50
    for i, c in enumerate(slides):
        r, k = divmod(i, 5)
        x, y = pad + k * (cw + pad), y0 + r * (ch + 40)
        img.paste(c.img.resize((cw, ch), Image.LANCZOS), (x, y))
        d.text((x, y + ch + 6), f"캐러셀 {i + 1}", font=S.font("bold", 22), fill="#C9CCD3")
    if warn_lines:
        y = y0 + 2 * (ch + 40) + 30
        d.text((pad, y), f"경고 {len(warnings)}개", font=S.font("xbold", 28), fill="#FF6B5E")
        for j, w in enumerate(warn_lines):
            d.text((pad, y + 40 + j * 34), "- " + w, font=S.font("medium", 24), fill="#FF9B90")
    img.save(path)


# ======================= 실행 =======================
def make(topic, out_root=None, video=True):
    """topic(경로 또는 dict) → 결과 파일. 반환: dict(mp4, slides, caption, caption_text, preview, warnings, dir)"""
    if not isinstance(topic, dict):
        topic = json.loads(Path(topic).read_text(encoding="utf-8"))
    errs, warns = validate(topic)
    if errs:
        raise ValueError("topic JSON 오류:\n- " + "\n- ".join(errs))
    out = Path(out_root or ROOT / "out") / topic["id"]
    out.mkdir(parents=True, exist_ok=True)
    base = out / topic["id"]
    warnings = list(warns)

    slides, paths = [], []
    for i, s in enumerate(topic["carousel"], 1):
        c = slide(topic, s, i, len(topic["carousel"]))
        p = Path(f"{base}_캐러셀_{i:02d}.png")
        c.img.save(p)
        slides.append(c)
        paths.append(p)
        warnings += c.warnings

    reel = Reel(topic)
    warnings += reel.warnings
    mp4 = Path(f"{base}_릴스.mp4")
    if video:
        write_mp4(reel, mp4)

    cap = caption(topic)
    cap_path = Path(f"{base}_캡션.txt")
    cap_path.write_text(cap, encoding="utf-8")
    pv = Path(f"{base}_미리보기.png")
    preview(reel, slides, warnings, pv, topic["id"])
    return {"dir": out, "mp4": mp4 if video else None, "slides": paths, "caption": cap_path,
            "caption_text": cap, "preview": pv, "warnings": warnings}


def main():
    ap = argparse.ArgumentParser(description="topic JSON → 릴스 + 캐러셀 10장 + 캡션")
    ap.add_argument("topic", nargs="+", help="topics\\주제.json")
    ap.add_argument("--out", help="결과 폴더 (기본: out)")
    ap.add_argument("--no-video", action="store_true", help="영상 없이 이미지만 (빠른 확인용)")
    args = ap.parse_args()
    bad = 0
    for p in args.topic:
        try:
            r = make(p, args.out, video=not args.no_video)
        except ValueError as e:
            print(f"[실패] {p}\n{e}", file=sys.stderr)
            bad += 1
            continue
        print(f"[완료] {r['dir']}")
        if r["mp4"]:
            print(f"  릴스: {r['mp4'].name} ({r['mp4'].stat().st_size / 1e6:.1f}MB)")
        print(f"  캐러셀 {len(r['slides'])}장, 캡션, 미리보기: {r['preview'].name}")
        for w in r["warnings"]:
            print(f"  [경고] {w}")
        bad += bool(r["warnings"])
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
