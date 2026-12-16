"""매일 아침 루틴: 주제 3개 선정 → 사실 확인·카드 작성(Claude) → Pixabay 배경 영상 → 합성 → 텔레그램 전송.

사용법:
  python daily.py                       # 전체 루틴 (Windows 작업 스케줄러가 매일 실행)
  python daily.py --dry-run             # 텔레그램으로 보내지 않고 out 폴더에만 저장
  python daily.py --json data/No005.json --dry-run   # Claude 없이 기존 카드 JSON으로 영상만 테스트
  python daily.py -n 1                  # 주제 1개만
  python daily.py --topic topics/weekly_holiday_pay.json --dry-run   # 새 포맷(8초 릴스+캐러셀 10장) 테스트

새 포맷(topic JSON):
  data/topic_queue 에 topic JSON이 있으면 그날은 새 포맷으로 TOPICS_PER_DAY개(기본 2)를 만들고,
  쓴 파일은 data/topic_done 으로 옮긴다. topic_queue 가 비어 있으면 예전 카드(data/queue)를 쓴다.

카드 데이터를 어디서 가져올지 (--source):
  queue  : data/queue 폴더에 미리 만들어 둔 카드 JSON을 이름순으로 n개 꺼내 쓴다 (무료, 기본값)
  claude : Claude API로 매일 주제를 고르고 조사해서 만든다 (.env에 ANTHROPIC_API_KEY 필요, 유료)
"""
import argparse
import json
import os
import sys
import traceback
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

import render_card  # noqa: E402
import video  # noqa: E402

DATA = ROOT / "data"
QUEUE = DATA / "queue"
DONE = DATA / "done"
TOPIC_QUEUE = DATA / "topic_queue"   # 새 포맷 topic JSON 대기열
TOPIC_DONE = DATA / "topic_done"
QUEUE_WARN = 6  # 남은 카드가 이보다 적으면 채워 달라고 알린다
OUT = ROOT / "out"
LOG = ROOT / "logs"


def summary_text(card, vinfo, warnings):
    lines = [f"📌 No.{card['no']:03d} {' '.join(card['title'])}"]
    checks = list(card.get("review_notes", [])) + list(warnings)
    if checks:
        lines += ["", "⚠️ 올리기 전 확인할 것"] + [f"- {c}" for c in checks]
    if card.get("sources"):
        lines += ["", "🔎 출처"] + [f"- {s['title']}: {s['url']}" for s in card["sources"]]
    if vinfo:
        lines += ["", f"🎞 배경 영상: Pixabay {vinfo['page']} (검색어: {vinfo['query']})"]
    else:
        lines += ["", "🎞 배경 영상을 못 찾아 단색 배경으로 만들었습니다"]
    return "\n".join(lines)


def produce(page, card, key, used_video_ids):
    """카드 1장 → 릴스 MP4. (mp4 경로, 영상 정보, 경고) 반환."""
    card_png, warnings = render_card.render(page, card, overlay=False)   # 카드 단독 이미지(보관·게시용)
    overlay_png, _ = render_card.render(page, card, overlay=True)         # 영상 합성용
    base = render_card.base_name(card)
    (OUT / f"{base}_캡션.txt").write_text(card["caption"].strip() + "\n", encoding="utf-8")
    queries = card.get("video_queries") or ["calm landscape", "city night", "nature background"]
    vpath, vinfo = (None, None)
    if key:
        vpath, vinfo = video.fetch_video(queries, key, base, used_video_ids)
    if vinfo:
        used_video_ids.add(vinfo["id"])
    mp4 = OUT / f"{base}_릴스.mp4"
    video.compose(vpath, overlay_png, mp4)
    overlay_png.unlink(missing_ok=True)
    print(f"[영상] {mp4.name} ({mp4.stat().st_size / 1e6:.1f}MB)")
    # 스레드(1080x1350)·스토리(1080x1920) 이미지 + 스레드 글
    extras = {"threads": render_card.render_extra(page, card, "threads"),
              "story": render_card.render_extra(page, card, "story"),
              "threads_text": render_card.threads_text(card)}
    (OUT / f"{base}_스레드글.txt").write_text(extras["threads_text"] + "\n", encoding="utf-8")
    return mp4, card_png, vinfo, warnings, extras


def topic_summary(t, warnings):
    lines = [f"📌 {t['id']} (기준 확인일 {t['checked_at']})"]
    checks = list(t.get("review_notes", [])) + list(warnings)
    if checks:
        lines += ["", "⚠️ 올리기 전 확인할 것"] + [f"- {c}" for c in checks]
    lines += ["", "🔎 출처"] + [f"- {s['title']}: {s['url']}" for s in t["sources"]]
    lines += ["", "🎵 릴스는 무음이에요. 인스타 업로드 때 음원을 추가하세요"]
    return "\n".join(lines)


def run_topics(paths, send, move):
    """새 포맷: topic JSON → 8초 릴스 + 캐러셀 10장 + 캡션 → 텔레그램."""
    import zipfile
    sys.path.insert(0, str(ROOT / "kit"))
    import make as kit  # kit/make.py
    if send:
        import telegram_send as tg
    done = 0
    for p in paths:
        p = Path(p)
        try:
            r = kit.make(p, OUT)
            t = json.loads(p.read_text(encoding="utf-8"))
            print(f"[새 포맷] {t['id']} 완료 · 경고 {len(r['warnings'])}개")
            if send:
                tg.send_video(r["mp4"], f"🎬 {t['id']} 릴스 8초 (무음 · 음원은 인스타에서 추가)")
                tg.send_message(r["caption_text"].strip())
                tg.send_media_group(r["slides"], f"🖼 {t['id']} 캐러셀 10장 (순서대로 올리세요)")
                zpath = r["dir"] / f"{t['id']}_캐러셀_원본.zip"
                with zipfile.ZipFile(zpath, "w") as z:
                    for i, sp in enumerate(r["slides"], 1):
                        z.write(sp, f"{i:02d}.png")  # 휴대폰에서 풀어도 깨지지 않게 영문 이름
                tg.send_document(zpath, "🗂 캐러셀 원본 화질 (텔레그램 사진은 압축돼요)")
                tg.send_message(topic_summary(t, r["warnings"]))
            if move:
                p.replace(TOPIC_DONE / p.name)
            done += 1
        except Exception as e:  # 한 건이 실패해도 나머지는 계속
            traceback.print_exc()
            if send:
                tg.send_message(f"❌ 「{p.stem}」 제작 실패: {type(e).__name__}: {e}")
    left = len(list(TOPIC_QUEUE.glob("*.json")))
    msg = f"오늘 새 포맷 {done}개 완료 ({date.today()}) · 남은 주제 {left}개"
    print(msg)
    if send and done:
        tg.send_message(f"✅ {msg}. 릴스와 캐러셀을 저장해서 인스타에 올리면 됩니다.")
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=3, help="만들 주제 수")
    ap.add_argument("--dry-run", action="store_true", help="텔레그램 전송 생략")
    ap.add_argument("--json", nargs="*", help="이 카드 JSON들로 영상만 만들기")
    ap.add_argument("--topic", nargs="*", help="새 포맷: 이 topic JSON들로 릴스+캐러셀 만들기 (대기열에서 옮기지 않음)")
    ap.add_argument("--source", choices=["queue", "claude"], default=os.environ.get("CARD_SOURCE", "queue"),
                    help="카드 데이터 출처 (기본: queue)")
    args = ap.parse_args()

    for d in (DATA, QUEUE, DONE, TOPIC_QUEUE, TOPIC_DONE):
        d.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    LOG.mkdir(exist_ok=True)
    key = os.environ.get("PIXABAY_API_KEY")
    send = not args.dry_run
    if send:
        import telegram_send as tg
        if not (os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID")):
            sys.exit(".env에 TELEGRAM_BOT_TOKEN과 TELEGRAM_CHAT_ID가 필요합니다 (--dry-run으로 테스트 가능)")

    # 0) 새 포맷: --topic 으로 직접 주거나, data/topic_queue 에 있으면 그것부터
    if args.topic:
        run_topics(args.topic, send, move=False)
        return
    if not args.json and args.source == "queue":
        topic_files = sorted(TOPIC_QUEUE.glob("*.json"))
        if topic_files:
            run_topics(topic_files[:int(os.environ.get("TOPICS_PER_DAY", "2"))], send, move=True)
            return

    # 1) 오늘의 카드 데이터 (예전 포맷)
    topics_data = None
    queue_files = {}
    if args.json:
        jobs = [(None, json.loads(Path(p).read_text(encoding="utf-8")), None) for p in args.json]
    elif args.source == "queue":
        jobs = []
        for p in sorted(QUEUE.glob("*.json"))[:args.n]:
            try:
                card = json.loads(p.read_text(encoding="utf-8"))
                jobs.append((None, card, None))
                queue_files[id(card)] = p
            except json.JSONDecodeError as e:
                jobs.append(({"title": p.name}, None, f"JSON 형식 오류: {e}"))
        if not jobs:
            msg = "📭 data/queue 폴더에 카드가 없습니다. Claude에게 카드 JSON을 만들어 달라고 해서 채워 주세요."
            print(msg)
            if send:
                tg.send_message(msg)
            return
    else:
        import content_gen
        topics_data, jobs = content_gen.generate_today(args.n)

    # 2) 카드 → 영상 → 전송
    used_ids, done = set(), 0
    with sync_playwright() as pw:
        browser = render_card.launch(pw)
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        for topic, card, err in jobs:
            title = topic["title"] if topic else card.get("topic")
            if err:
                msg = f"❌ 「{title}」 카드 생성 실패: {err}"
                print(msg, file=sys.stderr)
                if send:
                    tg.send_message(msg)
                continue
            try:
                notes = card.pop("research_notes", None)
                base = render_card.base_name(card)
                (DATA / f"No{card['no']:03d}.json").write_text(
                    json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
                if notes:
                    (OUT / f"{base}_조사메모.md").write_text(notes, encoding="utf-8")
                mp4, card_png, vinfo, warnings, extras = produce(page, card, key, used_ids)
                if send:
                    no = f"No.{card['no']:03d}"
                    tg.send_video(mp4, f"🎬 {no} 릴스 · {' '.join(card['title'])}")
                    tg.send_message(card["caption"].strip())
                    tg.send_photo(extras["story"], f"📱 {no} 스토리용")
                    tg.send_photo(extras["threads"], f"🧵 {no} 스레드용 (아래 글과 함께 올리세요)")
                    tg.send_message(extras["threads_text"])
                    tg.send_message(summary_text(card, vinfo, warnings))
                if topic is not None:
                    topic["status"], topic["no"], topic["made"] = "done", card["no"], f"{date.today()}"
                if id(card) in queue_files:  # 다 쓴 카드는 done 폴더로 옮긴다
                    src = queue_files[id(card)]
                    src.replace(DONE / src.name)
                done += 1
            except Exception as e:  # 한 건이 실패해도 나머지는 계속
                traceback.print_exc()
                if send:
                    tg.send_message(f"❌ 「{title}」 영상 제작 실패: {type(e).__name__}: {e}")
        browser.close()

    if topics_data is not None:
        import content_gen
        content_gen.save_topics(topics_data)
    msg = f"오늘 릴스 {done}개 완료 ({date.today()})"
    if args.source == "queue" and not args.json:
        left = len(list(QUEUE.glob("*.json")))
        msg += f" · 남은 카드 {left}개"
        if left < QUEUE_WARN:
            msg += "\n📝 카드가 얼마 안 남았어요. Claude에게 PROMPT_for_Claude.md 내용으로 새 카드를 요청하세요."
    print(msg)
    if send and done:
        tg.send_message(f"✅ {msg}. 위 영상을 저장해서 인스타에 올리면 됩니다.")


if __name__ == "__main__":
    main()
