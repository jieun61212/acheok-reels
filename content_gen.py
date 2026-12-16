"""Claude API로 주제 선정 + 사실 확인 + 카드 JSON 생성.

흐름 (주제 1개당 API 호출 2번):
  1) 조사: 웹 검색(공식 사이트 위주)으로 사실을 확인하고 출처와 함께 메모를 쓴다.
  2) 정리: 조사 메모만 근거로 카드 JSON을 만든다(구조화 출력으로 형식 보장).
백로그(topics.json)에 대기 주제가 부족하면 새 주제를 제안받아 채운다.
"""
import json
from datetime import date
from pathlib import Path

import anthropic

ROOT = Path(__file__).resolve().parent
TOPICS = ROOT / "topics.json"
MODEL = "claude-opus-5-5"
BETAS = ["server-side-fallback-2026-07-01"]  # 안전 분류기가 거절하면 서버가 다른 모델로 이어서 처리

COUPANG_NOTICE = "이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."

# 사실 확인에 쓸 사이트 (하위 도메인 포함)
OFFICIAL_DOMAINS = [
    "nts.go.kr", "law.go.kr", "easylaw.go.kr", "gov.kr", "korea.kr", "moef.go.kr", "nabo.go.kr",
    "bokjiro.go.kr", "fsc.go.kr", "fss.or.kr", "kinfa.or.kr", "ccrs.or.kr", "kostat.go.kr", "kosis.kr",
    "bok.or.kr", "molit.go.kr", "myhome.go.kr", "kca.go.kr", "mfds.go.kr", "motie.go.kr", "energyv.or.kr",
    "scourt.go.kr", "moel.go.kr", "nhis.or.kr", "nps.or.kr", "kosaf.go.kr",
]

AXIS_NAMES = {"money": "돈·제도·생활법률", "tips": "생활꿀팁(쿠팡 연결)", "compare": "비교·심리"}

SYSTEM = """당신은 인스타그램 계정 @acheokagenc(아는척대행업체)의 콘텐츠 작가입니다.
콘셉트: "몰라서 손해 보는 돈·생활 정보". 대상: 20~40대 직장인·자취생·부모 세대에게 보여줄 자녀 세대.
형식: 9:16 세로 인포그래픽 카드 1장을 얹은 10~15초 릴스. 카드는 제목 2줄, 부제 1줄, 번호 목록 7~10행(상황 → 판정 배지), STEP 3칸, 하단 근거·면책 문구로 구성된다.

반드시 지킬 규칙
- 제도·금액·법 조항·통계는 최신 공식 출처(국가법령정보센터, 국세청, 정부24, 찾기쉬운 생활법령정보, 정책브리핑, 통계청, 한국은행, 금융감독원 등)로 확인한다. 확인하지 못한 수치는 쓰지 않는다.
- 연도 기준을 명확히 한다(예: 2026년 귀속, 2027년 1월 시행). 개정 예정과 시행 중인 내용을 섞지 않는다.
- 단정하지 않는다. "상황·계약에 따라 달라질 수 있어요" 같은 면책 문구를 넣는다.
- 의료·투자 권유를 하지 않는다. 실존 인물을 언급하지 않는다.
- 특정 법무법인·변호사·업체를 광고하거나 언급하지 않는다.
- 말투는 친근한 존댓말. 손실 회피, 나와 비교하기, "부모님께 꼭 보여드리세요" 같은 공유 유도 후킹을 쓴다."""

CARD_RULES = """카드 문구 길이 규칙 (화면에 넘치지 않게)
- title: 2줄. 각 줄 공백 포함 12자 이내. 1줄은 상황/주제, 2줄은 궁금증·결과(금색으로 강조됨)
- sub: 22자 이내, 끝에 👇
- badge: 이모지 1개 + 6자 이내 (예: "🧾 세금 환급", "🏠 전월세 상식", "💳 빚·연체", "💸 지원금", "🛒 추천템", "📊 비교")
- rows: 7~10개. text는 16자 이내, note(보조설명)는 26자 이내이고 필요 없으면 빈 문자열, verdict(판정 배지)는 5자 이내
- color: L=파랑(긍정·받을 수 있음·집주인 등), T=코랄(주의·직접 챙겨야 함·세입자 등), C=금색(조건부·주의 환기)
- steps: 3개. 각각 "이모지 + 2줄", 줄바꿈은 \\n, 한 줄 9자 이내 (예: "📸 사진·영상\\n남기기")
- basis: 근거 법령·자료명(공식 명칭), 2줄 이내
- disclaimer: "~에 따라 달라질 수 있어요" 형식 1문장
- topic: 파일명용 짧은 한글, 공백·특수문자 없이 12자 이내

캡션 형식 (줄바꿈 포함 그대로)
1. 후킹 1줄 (이모지 1개)
2. 한 줄 요약
(빈 줄)
3. ✔ 핵심 3줄
(빈 줄)
4. 행동 요령 1~2줄
(빈 줄)
5. 🔖 저장 유도 1줄
6. 💬 질문 1개
(빈 줄)
7. ※ 면책 문구
(빈 줄)
8. 해시태그 3~5개"""

CARD_SCHEMA = {
    "type": "object",
    "properties": {
        "topic": {"type": "string"},
        "badge": {"type": "string"},
        "title": {"type": "array", "items": {"type": "string"}},
        "sub": {"type": "string"},
        "rows": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "note": {"type": "string"},
                "verdict": {"type": "string"},
                "color": {"type": "string", "enum": ["L", "T", "C"]},
            },
            "required": ["text", "note", "verdict", "color"],
            "additionalProperties": False,
        }},
        "steps": {"type": "array", "items": {"type": "string"}},
        "basis": {"type": "string"},
        "disclaimer": {"type": "string"},
        "caption": {"type": "string"},
        "video_queries": {"type": "array", "items": {"type": "string"}},
        "sources": {"type": "array", "items": {
            "type": "object",
            "properties": {"title": {"type": "string"}, "url": {"type": "string"}},
            "required": ["title", "url"],
            "additionalProperties": False,
        }},
        "review_notes": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["topic", "badge", "title", "sub", "rows", "steps", "basis", "disclaimer", "caption",
                 "video_queries", "sources", "review_notes"],
    "additionalProperties": False,
}

TOPIC_SCHEMA = {
    "type": "object",
    "properties": {"topics": {"type": "array", "items": {
        "type": "object",
        "properties": {"title": {"type": "string"},
                       "axis": {"type": "string", "enum": ["money", "tips", "compare"]}},
        "required": ["title", "axis"],
        "additionalProperties": False,
    }}},
    "required": ["topics"],
    "additionalProperties": False,
}


def _client():
    return anthropic.Anthropic()  # ANTHROPIC_API_KEY 또는 `ant auth login` 프로필을 사용


def _text(resp):
    return "".join(b.text for b in resp.content if b.type == "text")


def _check(resp, what):
    if resp.stop_reason == "refusal":
        raise RuntimeError(f"{what}: 모델이 요청을 거절했습니다")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError(f"{what}: 응답이 길이 제한에 걸려 잘렸습니다")


def _structured(client, prompt, schema, what, effort="medium"):
    resp = client.beta.messages.create(
        model=MODEL, max_tokens=16000, betas=BETAS, fallbacks="default",
        system=SYSTEM, output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": prompt}],
    )
    _check(resp, what)
    return json.loads(_text(resp))


# ---------- 주제 백로그 ----------

def load_topics():
    return json.loads(TOPICS.read_text(encoding="utf-8"))


def save_topics(data):
    TOPICS.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def refill_topics(client, data, min_pending=6, count=10):
    pending = [t for t in data["topics"] if t["status"] == "pending"]
    if len(pending) >= min_pending:
        return 0
    used = "\n".join(f"- {t['title']}" for t in data["topics"])
    prompt = (f"오늘은 {date.today():%Y-%m-%d}입니다. 다음 달까지 시의성이 있는 새 릴스 주제 {count}개를 제안하세요.\n"
              f"축 비율: money(돈·제도·생활법률) 50%, tips(생활꿀팁, 쿠팡 상품과 연결 가능) 30%, "
              f"compare(연령별 평균·습관 비교 등 도달용) 20%.\n"
              f"제목은 후킹이 있는 한 문장(25자 이내). 아래 기존 주제와 겹치지 않게 하세요.\n{used}")
    new = _structured(client, prompt, TOPIC_SCHEMA, "주제 제안")["topics"]
    for t in new[:count]:
        data["topics"].append({"title": t["title"], "axis": t["axis"], "status": "pending"})
    return len(new[:count])


def pick_topics(data, n=3):
    """축 비율(ratio)에서 가장 많이 모자란 축부터 하나씩 고른다."""
    ratio = data["ratio"]
    done = [t for t in data["topics"] if t["status"] == "done"]
    counts = {a: sum(1 for t in done if t["axis"] == a) for a in ratio}
    picked = []
    for _ in range(n):
        total = sum(counts.values()) + 1
        for axis in sorted(ratio, key=lambda a: counts[a] / total - ratio[a]):
            cand = next((t for t in data["topics"] if t["status"] == "pending" and t["axis"] == axis
                         and t not in picked), None)
            if cand:
                picked.append(cand)
                counts[axis] += 1
                break
    return picked


# ---------- 카드 생성 ----------

def research(client, topic):
    """웹 검색으로 사실 확인 메모를 만든다."""
    prompt = (f"오늘은 {date.today():%Y-%m-%d}입니다. 릴스 카드 주제: 「{topic['title']}」 "
              f"(축: {AXIS_NAMES[topic['axis']]}).\n"
              "카드 목록 7~10행에 들어갈 항목을 정하고, 각 항목의 사실을 공식 출처로 확인하세요.\n"
              "결과는 항목별로 [확인된 사실 / 기준 연도·시행일 / 출처 제목 / 출처 URL]을 적은 메모로 정리하고, "
              "확인하지 못했거나 출처끼리 다른 내용은 '확인 필요'로 따로 적으세요. "
              "tips 축이면 상품 카테고리(특정 브랜드명 제외)와 고르는 기준을 정리하세요.")
    messages = [{"role": "user", "content": prompt}]
    tools = [{"type": "web_search_20260318", "name": "web_search", "max_uses": 10,
              "allowed_domains": OFFICIAL_DOMAINS}]
    for _ in range(5):  # 서버 도구가 길어지면 pause_turn으로 멈추므로 이어서 요청
        resp = client.beta.messages.create(
            model=MODEL, max_tokens=16000, betas=BETAS, fallbacks="default", system=SYSTEM,
            output_config={"effort": "high"}, tools=tools, messages=messages,
        )
        if resp.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": resp.content})
            continue
        _check(resp, "조사")
        return _text(resp)
    raise RuntimeError("조사: 너무 여러 번 멈춰서 중단했습니다")


def make_card(client, topic, notes, no):
    prompt = (f"아래 조사 메모만 근거로 No.{no:03d} 릴스 카드 데이터를 만드세요. 메모에 없는 수치는 쓰지 마세요.\n"
              f"주제: 「{topic['title']}」 (축: {AXIS_NAMES[topic['axis']]})\n\n{CARD_RULES}\n\n"
              "video_queries: Pixabay에서 배경 영상을 찾을 영어 검색어 3개. 사람·로고가 안 나오는 풍경·사물 위주 "
              "(예: 'snowy forest', 'city night lights', 'coins table').\n"
              "sources: 메모에 있는 출처 중 실제로 쓴 것만.\n"
              "review_notes: 운영자가 올리기 전에 확인할 점(메모의 '확인 필요' 항목 포함). 없으면 빈 배열.\n\n"
              f"=== 조사 메모 ===\n{notes}")
    card = _structured(client, prompt, CARD_SCHEMA, "카드 작성", effort="medium")
    card["no"] = no
    card["axis"] = topic["axis"]
    return postprocess(card)


def postprocess(card):
    """형식 규칙을 코드로 한 번 더 확인한다."""
    notes = card.setdefault("review_notes", [])
    card["title"] = (card["title"] + ["", ""])[:2]
    card["steps"] = (card["steps"] + ["", "", ""])[:3]
    if not 7 <= len(card["rows"]) <= 10:
        notes.append(f"목록이 {len(card['rows'])}행입니다(권장 7~10행)")
        card["rows"] = card["rows"][:10]
    for i, line in enumerate(card["title"], 1):
        if len(line) > 13:
            notes.append(f"제목 {i}줄이 깁니다({len(line)}자): {line}")
    if card.get("axis") == "tips" and COUPANG_NOTICE not in card["caption"]:
        card["caption"] = card["caption"].rstrip() + "\n\n" + COUPANG_NOTICE
    text = json.dumps(card, ensure_ascii=False)
    if "법무법인" in text or "변호사" in text:
        notes.append("법무법인·변호사 언급이 있습니다. 개인 계정 규칙상 삭제하세요")
    for r in card["rows"]:
        if r["note"] == "":
            r.pop("note")
    return card


def generate_today(n=3, start_no=None):
    """오늘 만들 주제 n개를 골라 카드 데이터를 만든다. [(topic, card | None, error | None)]."""
    client = _client()
    data = load_topics()
    added = refill_topics(client, data)
    if added:
        print(f"[주제] 새 주제 {added}개를 백로그에 추가")
        save_topics(data)
    picked = pick_topics(data, n)
    used_nos = [t.get("no", 0) for t in data["topics"]]
    no = start_no or max(used_nos + [0]) + 1
    results = []
    for topic in picked:
        print(f"[주제] No.{no:03d} {topic['title']} ({topic['axis']})")
        try:
            notes = research(client, topic)
            card = make_card(client, topic, notes, no)
            card["research_notes"] = notes
            results.append((topic, card, None))
            no += 1
        except (anthropic.APIError, RuntimeError, json.JSONDecodeError) as e:
            results.append((topic, None, f"{type(e).__name__}: {e}"))
    return data, results
