"""텔레그램 봇으로 완성 파일과 캡션 보내기.

.env 에 TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID 를 넣는다 (코드에 직접 쓰지 않는다).
chat_id 확인:  봇에게 아무 메시지나 보낸 뒤  python telegram_send.py --whoami
"""
import json
import os
import sys

import requests

API = "https://api.telegram.org/bot{token}/{method}"


def _call(method, data=None, files=None, timeout=120):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    r = requests.post(API.format(token=token, method=method), data=data, files=files, timeout=timeout)
    body = r.json()
    if not body.get("ok"):
        raise RuntimeError(f"텔레그램 {method} 실패: {body.get('description')}")
    return body["result"]


def send_message(text):
    chat = os.environ["TELEGRAM_CHAT_ID"]
    # 메시지 한 개는 4096자까지
    for i in range(0, len(text), 4000):
        _call("sendMessage", {"chat_id": chat, "text": text[i:i + 4000], "disable_web_page_preview": "true"})


def send_video(path, caption=""):
    chat = os.environ["TELEGRAM_CHAT_ID"]
    with open(path, "rb") as f:
        _call("sendVideo", {"chat_id": chat, "caption": caption[:1024], "supports_streaming": "true",
                            "width": 1080, "height": 1920}, files={"video": f}, timeout=300)


def send_photo(path, caption=""):
    chat = os.environ["TELEGRAM_CHAT_ID"]
    with open(path, "rb") as f:
        _call("sendPhoto", {"chat_id": chat, "caption": caption[:1024]}, files={"photo": f}, timeout=300)


def send_document(path, caption=""):
    chat = os.environ["TELEGRAM_CHAT_ID"]
    with open(path, "rb") as f:
        _call("sendDocument", {"chat_id": chat, "caption": caption[:1024]}, files={"document": f}, timeout=300)


def send_media_group(paths, caption=""):
    """사진 여러 장(최대 10장)을 한 묶음으로. 캐러셀 10장 보내기용."""
    chat = os.environ["TELEGRAM_CHAT_ID"]
    files, media = {}, []
    try:
        for i, p in enumerate(list(paths)[:10]):
            key = f"p{i}"
            files[key] = open(p, "rb")
            m = {"type": "photo", "media": f"attach://{key}"}
            if i == 0 and caption:
                m["caption"] = caption[:1024]
            media.append(m)
        _call("sendMediaGroup", {"chat_id": chat, "media": json.dumps(media)}, files=files, timeout=300)
    finally:
        for f in files.values():
            f.close()


def whoami():
    """봇에게 온 최근 메시지에서 chat_id를 찾아 출력."""
    for u in _call("getUpdates"):
        msg = u.get("message") or u.get("channel_post") or {}
        chat = msg.get("chat", {})
        if chat:
            print(f"chat_id={chat['id']}  ({chat.get('first_name') or chat.get('title')})")


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
    if "--whoami" in sys.argv:
        whoami()
    elif "--test" in sys.argv:
        send_message("✅ 아는척대행업체 릴스 봇 연결 테스트")
        print("보냄")
    else:
        print(__doc__)
