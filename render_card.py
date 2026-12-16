"""릴스 카드(1080x1920) 렌더러. card004.html 디자인을 JSON 데이터로 채운다.

사용법:
  python render_card.py data/No005.json            # 카드 PNG + 캡션 txt
  python render_card.py --overlay data/No005.json  # 영상 합성용(배경 반투명) PNG
출력: out/No00X_주제_릴스카드.png, out/No00X_주제_캡션.txt

JSON 필드:
  no(int), topic(파일명용 주제), badge, title[2줄], sub,
  rows[{text, note?, verdict, color: L|T|C, icon?}]  (L=긍정, T=주의, C=조건부)
  layout: list(기본) | grid(아이콘 타일, cols 2~3) | vs(왼쪽→오른쪽 비교, vs[2], rows[{text?, left, right}])
          | rank(막대 비교, bar 0~100 생략 시 verdict 숫자로 계산) | timeline(verdict=시점) | check(아이콘 체크리스트)
  theme: navy(기본) | paper | pop | dark | mint | red
  steps[3]  (줄바꿈은 \\n), basis(근거), disclaimer, caption
"""
import argparse
import json
import os
from html import escape
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
FONTS = ROOT / "fonts"
SAFE_BOTTOM = 1650  # 릴스 UI(하단 약 300px)에 가리지 않는 경계

# 테마: 색 묶음. bg=카드 단독, bgo=영상 위에 얹을 때(반투명)
THEMES = {
    "navy": dict(bg="radial-gradient(circle at 50% 0%,#24386e 0%,#0f1b3d 55%,#0a1230 100%)",
                 bgo="radial-gradient(circle at 50% 0%,rgba(36,56,110,.62) 0%,rgba(15,27,61,.70) 55%,rgba(10,18,48,.82) 100%)",
                 ink="#fff", hl="#f5c542", sub="#c9d3f0", panel="#fff", pink="#14213d", muted="#6b7591", line="#e3e7f2",
                 pb="none", shadow="none", badge="#f5c542", badgeink="#0f1b3d", acc="#0f1b3d", accink="#f5c542",
                 L="#2f6bff", T="#ff6b5b", C="#f5c542", Cink="#0f1b3d", sbg="rgba(255,255,255,.1)", sbd="#f5c542",
                 sink="#fff", slab="#f5c542", foot="#9aa6c9", tstroke="0"),
    "paper": dict(bg="#fff8ea", bgo="rgba(255,248,234,.90)",
                  ink="#1a1a1a", hl="#e63946", sub="#555", panel="#fff", pink="#1a1a1a", muted="#7a7a7a", line="#efe3c9",
                  pb="4px solid #1a1a1a", shadow="8px 8px 0 #1a1a1a", badge="#1a1a1a", badgeink="#ffd60a",
                  acc="#e63946", accink="#fff", L="#1d70b8", T="#e63946", C="#ffb703", Cink="#1a1a1a",
                  sbg="#fff", sbd="#1a1a1a", sink="#1a1a1a", slab="#e63946", foot="#777", tstroke="0"),
    "pop": dict(bg="#ffd60a", bgo="rgba(255,214,10,.88)",
                ink="#111", hl="#e5383b", sub="#333", panel="#fff", pink="#111", muted="#666", line="#eee",
                pb="5px solid #111", shadow="10px 10px 0 #111", badge="#111", badgeink="#fff",
                acc="#111", accink="#ffd60a", L="#2f6bff", T="#e5383b", C="#111", Cink="#ffd60a",
                sbg="#fff", sbd="#111", sink="#111", slab="#e5383b", foot="#333", tstroke="0"),
    "dark": dict(bg="linear-gradient(160deg,#0b0b12 0%,#1a1033 100%)", bgo="rgba(11,11,18,.82)",
                 ink="#fff", hl="#ff4d8d", sub="#bdbdd0", panel="#17171f", pink="#fff", muted="#a0a0b8", line="#2c2c3a",
                 pb="2px solid #ff4d8d", shadow="0 0 34px rgba(255,77,141,.35)", badge="#ff4d8d", badgeink="#fff",
                 acc="#ff4d8d", accink="#fff", L="#00b3ff", T="#ff4d8d", C="#ffe066", Cink="#111",
                 sbg="#17171f", sbd="#00b3ff", sink="#fff", slab="#00b3ff", foot="#8a8aa0", tstroke="0"),
    "mint": dict(bg="linear-gradient(180deg,#eefaf5 0%,#d3f0e6 100%)", bgo="rgba(233,248,242,.90)",
                 ink="#0b4f40", hl="#ff6b5b", sub="#3f6f63", panel="#fff", pink="#12332b", muted="#6c8a82", line="#dcefe8",
                 pb="none", shadow="0 12px 30px rgba(11,79,64,.16)", badge="#0b4f40", badgeink="#fff",
                 acc="#0b4f40", accink="#fff", L="#14a37f", T="#ff6b5b", C="#ffc145", Cink="#12332b",
                 sbg="#fff", sbd="#14a37f", sink="#12332b", slab="#14a37f", foot="#5d7d75", tstroke="0"),
    "red": dict(bg="radial-gradient(circle at 50% 0%,#ef4444 0%,#c1121f 50%,#7a0010 100%)", bgo="rgba(150,8,20,.84)",
                ink="#fff", hl="#ffd60a", sub="#ffe3e3", panel="#fff", pink="#1a1a1a", muted="#777", line="#f1d9d9",
                pb="none", shadow="0 14px 30px rgba(0,0,0,.25)", badge="#ffd60a", badgeink="#7a0010",
                acc="#c1121f", accink="#ffd60a", L="#1d70b8", T="#e63946", C="#ffd60a", Cink="#1a1a1a",
                sbg="rgba(255,255,255,.12)", sbd="#ffd60a", sink="#fff", slab="#ffd60a", foot="#ffcfcf",
                tstroke="12px #5a0008"),
}
LAYOUTS = ("list", "grid", "vs", "rank", "timeline", "check")

CSS = """
*{margin:0;padding:0;box-sizing:border-box}
html{background:transparent}
body{width:1080px;height:var(--H,1920px);font-family:'Noto Sans KR','Noto Sans CJK KR','Noto Color Emoji','Malgun Gothic',sans-serif;background:var(--bg);color:var(--ink);position:relative;overflow:hidden;word-break:keep-all}
.wrap{position:absolute;left:60px;right:60px;top:150px}
.handle{position:absolute;top:70px;left:60px;font-size:28px;color:var(--sub);font-weight:700}
.badge{display:inline-block;background:var(--badge);color:var(--badgeink);font-weight:900;font-size:30px;padding:10px 26px;border-radius:40px}
.no{float:right;color:var(--hl);font-size:28px;font-weight:700;margin-top:12px}
h1{margin-top:26px;font-size:var(--tsz);line-height:1.12;font-weight:900;letter-spacing:-4px;-webkit-text-stroke:var(--tstroke);paint-order:stroke fill;text-shadow:0 6px 0 rgba(0,0,0,.22)}
h1 .g{color:var(--hl);display:inline-block;margin-top:6px}
.sub{margin-top:14px;font-size:38px;color:var(--sub);font-weight:800}
.content{margin-top:calc(var(--s)*38px)}
.panel{background:var(--panel);color:var(--pink);border:var(--pb);box-shadow:var(--shadow);border-radius:30px}
.chip{flex:none;font-size:calc(var(--s)*40px);font-weight:900;padding:8px 20px;border-radius:14px;white-space:nowrap;color:#fff}
.L{background:var(--L)}.T{background:var(--T)}.C{background:var(--C);color:var(--Cink)}
.fL{color:var(--L)}.fT{color:var(--T)}.fC{color:var(--C)}
.num{flex:none;width:calc(var(--s)*64px);height:calc(var(--s)*64px);border-radius:50%;background:var(--acc);color:var(--accink);font-weight:900;font-size:calc(var(--s)*36px);display:flex;align-items:center;justify-content:center}
.t{font-size:calc(var(--s)*52px);font-weight:900;letter-spacing:-2px;line-height:1.18}
.t small,.note{display:block;font-size:calc(var(--s)*27px);color:var(--muted);font-weight:700;margin-top:4px;letter-spacing:-.5px}
body.nonote .t small,body.nonote .note{display:none}
body.nostep .steps{display:none}
/* list */
.list{padding:calc(var(--s)*14px) 28px}
.row{display:flex;align-items:center;gap:18px;padding:calc(var(--s)*18px) 0;border-bottom:2px dashed var(--line)}
.row:last-child{border-bottom:none}.row .t{flex:1}
/* grid */
.grid{display:grid;gap:calc(var(--s)*18px)}
.tile{padding:calc(var(--s)*20px) 14px calc(var(--s)*18px);text-align:center;display:flex;flex-direction:column;align-items:center;justify-content:center;position:relative}
.tile .ic{font-size:calc(var(--s)*84px);line-height:1.1}
.tile .t{margin-top:calc(var(--s)*8px);font-size:calc(var(--s)*46px)}
.tile .note{font-size:calc(var(--s)*25px)}
.tile .chip{margin-top:calc(var(--s)*10px);font-size:calc(var(--s)*36px)}
.tile .tn{position:absolute;top:12px;left:14px;font-size:22px;font-weight:900;color:var(--muted)}
/* vs */
.vshead{display:grid;grid-template-columns:1fr 60px 1fr;margin-bottom:calc(var(--s)*16px);text-align:center}
.vshead div{font-size:calc(var(--s)*38px);font-weight:900;padding:12px;border-radius:18px;color:#fff}
.vshead .x{background:var(--T)}.vshead .o{background:var(--L)}
.vshead span{align-self:center;font-weight:900;font-size:34px;color:var(--hl)}
.vs{padding:calc(var(--s)*14px) 22px}
.vr{padding:calc(var(--s)*12px) 0;border-bottom:2px dashed var(--line)}.vr:last-child{border-bottom:none}
.vr .lab{font-size:calc(var(--s)*32px);font-weight:900;color:var(--muted);margin-bottom:4px}
.vr .cells{display:grid;grid-template-columns:1fr 60px 1fr;align-items:center}
.vr .a,.vr .b{font-size:calc(var(--s)*44px);font-weight:900;letter-spacing:-1px;line-height:1.25;padding:calc(var(--s)*10px) 14px;border-radius:14px}
.vr .a{color:var(--T);background:color-mix(in srgb,var(--T) 12%,transparent)}
.vr .b{color:var(--L);background:color-mix(in srgb,var(--L) 12%,transparent)}
.vr .arr{text-align:center;font-size:34px;font-weight:900;color:var(--hl)}
/* rank */
.rank{padding:calc(var(--s)*18px) 30px}
.rk{padding:calc(var(--s)*13px) 0;border-bottom:2px dashed var(--line)}.rk:last-child{border-bottom:none}
.rk .top{display:flex;align-items:center;gap:18px}.rk .top .t{flex:1}
.bar{margin:calc(var(--s)*10px) 0 0 68px;height:calc(var(--s)*20px);border-radius:12px;background:color-mix(in srgb,var(--pink) 9%,transparent);overflow:hidden}
.bar i{display:block;height:100%;border-radius:12px}
/* timeline */
.tlw{padding:calc(var(--s)*20px) 28px;position:relative}
.tl{display:grid;grid-template-columns:230px 44px 1fr;align-items:center;padding:calc(var(--s)*11px) 0;position:relative}
.tl .when{font-size:calc(var(--s)*38px);font-weight:900;text-align:center;padding:10px 6px;border-radius:14px;color:#fff;line-height:1.15}
.tl .dot{justify-self:center;width:22px;height:22px;border-radius:50%;background:var(--acc);box-shadow:0 0 0 6px color-mix(in srgb,var(--acc) 25%,transparent);z-index:1}
.tlw:before{content:"";position:absolute;left:278px;top:40px;bottom:40px;width:4px;background:var(--line)}
/* check */
.ck{display:flex;align-items:center;gap:16px;padding:calc(var(--s)*14px) 22px;margin-bottom:calc(var(--s)*14px)}
.ck:last-child{margin-bottom:0}
.ck .ic{font-size:calc(var(--s)*60px);flex:none}.ck .t{flex:1}
.ck .t b{font-weight:900}
/* steps & foot */
.steps{margin-top:calc(var(--s)*28px);display:flex;gap:14px}
.s{flex:1;background:var(--sbg);border:3px solid var(--sbd);border-radius:22px;padding:14px 10px;text-align:center;font-size:30px;font-weight:900;line-height:1.3;color:var(--sink)}
.s b{display:block;color:var(--slab);font-size:26px;margin-bottom:4px}
.foot{margin-top:22px;font-size:23px;color:var(--foot);line-height:1.5}
/* 스레드·스토리 */
.more{margin-top:calc(var(--s)*22px);text-align:center;font-size:40px;font-weight:900;color:var(--hl)}
.locked{position:relative;margin-top:calc(var(--s)*18px)}
.locked .blur{filter:blur(14px);opacity:.75;pointer-events:none}
.locked .lockmsg{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;text-align:center}
.locked .lockmsg span{background:var(--acc);color:var(--accink);font-size:46px;font-weight:900;padding:22px 36px;border-radius:26px;box-shadow:0 10px 30px rgba(0,0,0,.35);line-height:1.3}
.cta{margin-top:40px;text-align:center}
.cta span{display:inline-block;background:var(--hl);color:#fff;font-size:44px;font-weight:900;padding:22px 44px;border-radius:60px;box-shadow:0 8px 0 rgba(0,0,0,.25)}
body.story .wrap{top:250px}
body.story .handle{top:180px}
body.threads .wrap{top:110px}
body.threads .handle{top:40px}
"""


def _font_links():
    links = [f'<link rel="stylesheet" href="{(FONTS / "noto-sans-kr" / f"{w}.css").as_uri()}">'
             for w in (500, 700, 900) if (FONTS / "noto-sans-kr" / f"{w}.css").exists()]
    emoji = FONTS / "NotoColorEmoji.ttf"
    if emoji.exists():
        links.append(f"<style>@font-face{{font-family:'Noto Color Emoji';src:url('{emoji.as_uri()}')}}</style>")
    return "".join(links)


def br(s):
    return escape(s).replace("\n", "<br>")


def _note(r):
    return f'<small>{escape(r["note"])}</small>' if r.get("note") else ""


def _chip(r):
    return f'<div class="chip {r.get("color","L")}">{escape(r["verdict"])}</div>' if r.get("verdict") else ""


def _bar_values(rows):
    """rank 레이아웃 막대 길이(0~100). bar 필드가 없으면 verdict 숫자로 비율 계산."""
    import re
    vals = []
    for r in rows:
        if "bar" in r:
            vals.append(r["bar"]); continue
        m = re.search(r"[\d.,]+", r.get("verdict", ""))
        v = None
        if m:
            try:
                v = float(m.group().replace(",", ""))
                if "억" in r["verdict"]: v *= 10000
            except ValueError:
                v = None
        vals.append(v)
    nums = [v for v, r in zip(vals, rows) if v is not None and "bar" not in r]
    mx = max(nums) if nums else 1
    return [r["bar"] if "bar" in r else (None if v is None else max(6, v / mx * 100)) for v, r in zip(vals, rows)]


def build_content(d):
    lay = d.get("layout", "list")
    rows = d["rows"]
    if lay == "grid":
        cols = d.get("cols") or (3 if len(rows) >= 9 else 2)
        tiles = "".join(
            f'<div class="tile panel"><span class="tn">{i}</span><div class="ic">{escape(r.get("icon",""))}</div>'
            f'<div class="t">{escape(r["text"])}</div>'
            + (f'<div class="note">{escape(r["note"])}</div>' if r.get("note") and cols <= 2 else "")
            + _chip(r) + '</div>' for i, r in enumerate(rows, 1))
        return f'<div class="grid" style="grid-template-columns:repeat({cols},1fr)">{tiles}</div>'
    if lay == "vs":
        a, b = d.get("vs", ["이렇게 하면 ✕", "이렇게 하세요 ○"])
        body = "".join(
            '<div class="vr">' + (f'<div class="lab">{escape(r["text"])}</div>' if r.get("text") else "")
            + f'<div class="cells"><div class="a">{escape(r["left"])}</div><div class="arr">▶</div>'
              f'<div class="b">{escape(r["right"])}</div></div></div>' for r in rows)
        return (f'<div class="vshead"><div class="x">{escape(a)}</div><span>VS</span><div class="o">{escape(b)}</div></div>'
                f'<div class="vs panel">{body}</div>')
    if lay == "rank":
        bars = _bar_values(rows)
        body = "".join(
            f'<div class="rk"><div class="top"><div class="num">{i}</div><div class="t">{escape(r["text"])}{_note(r)}</div>{_chip(r)}</div>'
            + (f'<div class="bar"><i class="{r.get("color","L")}" style="width:{w:.0f}%"></i></div>' if w is not None and r.get("bar", 1) is not False else "")
            + '</div>' for i, (r, w) in enumerate(zip(rows, bars), 1))
        return f'<div class="rank panel">{body}</div>'
    if lay == "timeline":
        body = "".join(
            f'<div class="tl"><div class="when {r.get("color","L")}">{br(r["verdict"])}</div><div class="dot"></div>'
            f'<div class="t">{escape(r["text"])}{_note(r)}</div></div>' for r in rows)
        return f'<div class="tlw panel">{body}</div>'
    if lay == "check":
        body = "".join(
            f'<div class="ck panel"><div class="num">{i}</div><div class="ic">{escape(r.get("icon",""))}</div>'
            f'<div class="t">{escape(r["text"])} <b class="f{r.get("color","L")}">→ {escape(r["verdict"])}</b>{_note(r)}</div></div>'
            for i, r in enumerate(rows, 1))
        return f'<div>{body}</div>'
    body = "".join(
        f'<div class="row"><div class="num">{i}</div><div class="t">{escape(r["text"])}{_note(r)}</div>{_chip(r)}</div>'
        for i, r in enumerate(rows, 1))
    return f'<div class="list panel">{body}</div>'


SHOW = {"threads": 5, "story": 3}   # 스레드·스토리에서 보여줄 항목 수(나머지는 '릴스에서')


def _subset(d, start, n):
    rows = d["rows"][start:start + n]
    return dict(d, rows=rows)


def build_html(d, scale=1.0, overlay=False, notes=True, steps_on=True, mode="reel"):
    th = THEMES.get(d.get("theme", "navy"), THEMES["navy"])
    vars_ = ";".join(f"--{k}:{v}" for k, v in th.items() if k not in ("bg", "bgo"))
    tl = max(len(t) for t in d["title"])
    tsz = 112 if tl <= 9 else 104 if tl <= 10 else 96 if tl <= 11 else 88
    vars_ += f";--bg:{th['bgo'] if overlay else th['bg']};--s:{scale};--tsz:{tsz}px"
    steps = "".join(f'<div class="s"><b>STEP {i}</b>{br(s)}</div>' for i, s in enumerate(d["steps"], start=1))
    foot = f'※ 근거: {br(d["basis"])}<br>※ {escape(d["disclaimer"])}'
    l1, l2 = d["title"]
    total = len(d["rows"])
    if mode == "threads":
        n = SHOW["threads"] + (1 if d.get("layout") == "grid" and (d.get("cols") or 2) == 3 else 0)
        if d.get("layout") == "vs":
            n = 4
        rest = total - n
        body = f'<div class="content">{build_content(_subset(d, 0, n))}</div>'
        if rest > 0:
            body += f'<div class="more">+ {rest}개 더 · 전체는 릴스에서 👉</div>'
        body += f'<div class="foot">※ {escape(d["disclaimer"])}</div>'
        vars_ += ";--H:1350px"
    elif mode == "story":
        n = SHOW["story"]
        hidden = d["rows"][n:n + 2]
        body = f'<div class="content">{build_content(_subset(d, 0, n))}</div>'
        if hidden:
            body += (f'<div class="locked"><div class="blur">{build_content(dict(d, rows=hidden))}</div>'
                     f'<div class="lockmsg"><span>🔒 나머지 {total - n}개는<br>릴스에서 공개</span></div></div>')
        body += '<div class="cta"><span>지금 릴스 보러 가기 👇</span></div>'
    else:
        body = f'<div class="content">{build_content(d)}</div><div class="steps">{steps}</div><div class="foot">{foot}</div>'
    cls = f"{'' if notes else 'nonote'} {'' if steps_on else 'nostep'} {mode}"
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{_font_links()}<style>{CSS}</style></head>
<body class="{cls}" style="{vars_}">
<div class="handle">@acheokagenc · 아는척대행업체</div>
<div class="wrap">
<span class="badge">{escape(d["badge"])}</span><span class="no">No.{d["no"]:03d}</span>
<h1>{escape(l1)}<br><span class="g">{escape(l2)}</span></h1>
<div class="sub">{escape(d["sub"])}</div>
{body}
</div></body></html>"""


def base_name(d):
    return f'No{d["no"]:03d}_{d["topic"]}'


def render(page, d, overlay=False):
    """카드를 렌더링하고 (PNG 경로, 경고 목록)을 돌려준다."""
    OUT.mkdir(exist_ok=True)
    tmp = OUT / "_card.html"
    # 핵심 내용(본문+STEP)이 y 1650을 넘으면 본문 간격·글자를 조금씩 줄인다.
    # 글자가 잘 보이도록: 공간이 남으면 키우고, 넘치면 보조설명을 먼저 빼고, 그래도 넘치면 조금만 줄인다.
    # 본문 글자를 최우선: 보조설명 → STEP 칸 순서로 빼고, 그래도 넘칠 때만 글자를 줄인다.
    tries = ([(sc, True, True) for sc in (1.15, 1.0)] + [(sc, False, True) for sc in (1.15, 1.0)]
             + [(sc, False, False) for sc in (1.15, 1.0, 0.92, 0.85, 0.78)])
    for scale, notes, steps_on in tries:
        tmp.write_text(build_html(d, scale, overlay, notes, steps_on), encoding="utf-8")
        page.goto(tmp.as_uri())
        page.wait_for_load_state("networkidle")
        page.evaluate("document.fonts.ready")
        bottom, foot = page.evaluate(
            "[(document.body.classList.contains('nostep')?'.content':'.steps'),'.foot']"
            ".map(s=>document.querySelector(s).getBoundingClientRect().bottom)")
        if bottom <= SAFE_BOTTOM:
            break
    suffix = "_overlay" if overlay else "_릴스카드"
    png = OUT / f"{base_name(d)}{suffix}.png"
    page.screenshot(path=str(png), omit_background=overlay)
    tmp.unlink(missing_ok=True)
    warnings = []
    if bottom > SAFE_BOTTOM:
        warnings.append(f"핵심 내용이 안전 영역을 넘음(y={bottom:.0f}). 행이나 보조설명을 줄이세요")
    if foot > 1890:
        warnings.append(f"근거 문구가 화면 밖(y={foot:.0f})")
    print(f"[카드] {png.name} ({d.get('layout','list')}/{d.get('theme','navy')}, STEP 끝 y={bottom:.0f}, 배율 {scale}{'' if notes else ', 보조설명 생략'}{'' if steps_on else ', STEP 생략'})")
    return png, warnings


def render_extra(page, d, mode):
    """스레드(1080x1350)·스토리(1080x1920) 이미지. 경로를 돌려준다."""
    OUT.mkdir(exist_ok=True)
    H, limit = (1350, 1300) if mode == "threads" else (1920, 1640)  # 스토리 하단은 답장창 자리
    page.set_viewport_size({"width": 1080, "height": H})
    tmp = OUT / "_extra.html"
    for scale in (1.15, 1.0, 0.92, 0.85, 0.78, 0.7):
        tmp.write_text(build_html(d, scale, False, notes=False, mode=mode), encoding="utf-8")
        page.goto(tmp.as_uri())
        page.wait_for_load_state("networkidle")
        page.evaluate("document.fonts.ready")
        bottom = page.evaluate("Math.max(...[...document.querySelectorAll('.wrap > *')].map(e=>e.getBoundingClientRect().bottom))")
        if bottom <= limit:
            break
    png = OUT / f"{base_name(d)}_{'스레드' if mode == 'threads' else '스토리'}.png"
    page.screenshot(path=str(png))
    tmp.unlink(missing_ok=True)
    page.set_viewport_size({"width": 1080, "height": 1920})
    print(f"[{mode}] {png.name} (끝 y={bottom:.0f}, 배율 {scale})")
    return png


def threads_text(d):
    """릴스 캡션을 스레드용 짧은 글(500자 이내)로 바꾼다."""
    lines = [l.strip() for l in d["caption"].splitlines()]
    hook = lines[0] if lines else " ".join(d["title"])
    checks = [l for l in lines if l.startswith("✔")]
    ask = next((l[1:].strip() for l in lines if l.startswith("💬")), "")
    coupang = next((l for l in lines if "쿠팡 파트너스" in l), "")
    parts = [hook, "\n".join(checks), (ask + " 💬") if ask else "",
             "전체 리스트는 릴스에 정리해 뒀어요 👉 @acheokagenc", f"※ {d['disclaimer']}", coupang]
    text = "\n\n".join(p for p in parts if p)
    while len(text) > 500 and checks:
        checks.pop()
        parts[1] = "\n".join(checks)
        text = "\n\n".join(p for p in parts if p)
    return text


def launch(pw):
    exe = os.environ.get("CHROMIUM_PATH")
    return pw.chromium.launch(executable_path=exe) if exe else pw.chromium.launch()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--overlay", action="store_true", help="영상 합성용 반투명 배경 PNG")
    args = ap.parse_args()
    files = args.files or sorted(str(p) for p in (ROOT / "data").glob("No*.json"))
    with sync_playwright() as pw:
        browser = launch(pw)
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        for f in files:
            d = json.loads(Path(f).read_text(encoding="utf-8"))
            _, warns = render(page, d, args.overlay)
            for w in warns:
                print("  ⚠", w)
            (OUT / f"{base_name(d)}_캡션.txt").write_text(d["caption"].strip() + "\n", encoding="utf-8")
        browser.close()


if __name__ == "__main__":
    main()
