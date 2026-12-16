"""매주 카드 주문 알림을 텔레그램으로 보낸다. (register_reminder.bat이 매주 일요일 오전 9시에 실행)"""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
import telegram_send as tg  # noqa: E402

left = len(list((ROOT / "data" / "queue").glob("*.json")))
topics_left = len(list((ROOT / "data" / "topic_queue").glob("*.json")))
per_day = int(os.environ.get("TOPICS_PER_DAY", "2"))
msg = (
    "📅 일요일 주제 주문 시간이에요!\n\n"
    f"🆕 새 포맷 주제(릴스+캐러셀): {topics_left}개 (하루 {per_day}개 기준 약 {topics_left // max(1, per_day)}일 치)\n"
    f"📦 예전 카드: {left}개\n\n"
    "👉 Claude에게 이렇게 보내세요:\n"
    f"\"다음 주 topic JSON {per_day * 7}개 만들어줘\"\n\n"
    "받은 파일은 data\\topic_queue 폴더에 넣으면 끝!\n"
    "💡 지난주 인사이트에서 저장·공유 많았던 주제를 같이 알려주세요."
)
tg.send_message(msg)
print("알림 보냄:", left, "개 남음")
