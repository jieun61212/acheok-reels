"""Pixabay 영상 검색·다운로드 + 카드 합성(ffmpeg).

결과 영상: 1080x1920, 30fps, H.264 + 무음 AAC. 배경 영상을 세로로 꽉 채워 흐리게 하고
천천히 줌인한 뒤, 그 위에 반투명 카드를 고정해서 얹는다.
"""
import os
import random
import subprocess
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
VIDEO_DIR = ROOT / "videos"

# 태그에 이런 단어가 있으면 제외 (사람 얼굴이 크게 나오거나 브랜드가 보일 가능성)
BLOCK_TAGS = {
    "woman", "man", "girl", "boy", "people", "person", "face", "portrait", "model", "child",
    "kid", "baby", "lady", "couple", "family", "selfie", "smile", "businessman", "logo", "brand",
}


def ffmpeg_exe():
    """PATH의 ffmpeg, 없으면 imageio-ffmpeg에 들어 있는 ffmpeg."""
    exe = os.environ.get("FFMPEG_PATH")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return "ffmpeg"


def _ok_tags(tags):
    words = [t.strip().lower() for t in tags.split(",")]
    return not any(w in BLOCK_TAGS or any(b in w.split() for b in BLOCK_TAGS) for w in words)


def _get(url, params=None, tries=3, timeout=(10, 120)):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            print(f"  재시도 {i + 1}/{tries}: {type(e).__name__}", file=sys.stderr)
    return None


def fetch_video(queries, key, name, used_ids=(), min_sec=8):
    """검색어 목록을 차례로 검색해 조건에 맞는 영상 1개를 받는다. (경로, 정보) 또는 (None, None)."""
    VIDEO_DIR.mkdir(exist_ok=True)
    for q in queries:
        r = _get("https://pixabay.com/api/videos/", params={
            "key": key, "q": q, "safesearch": "true", "per_page": 30, "video_type": "film"})
        if r is None:
            continue
        hits = [h for h in r.json().get("hits", [])
                if h["id"] not in used_ids and h.get("duration", 0) >= min_sec and _ok_tags(h.get("tags", ""))]
        top = hits[:10]
        random.shuffle(top)  # 매번 같은 영상만 나오지 않게 상위 후보 안에서 섞기
        for h in top:
            v = h["videos"].get("medium") or h["videos"].get("small")
            if not v or not v.get("url"):
                continue
            path = VIDEO_DIR / f"{name}_{h['id']}.mp4"
            if not path.exists():
                data = _get(v["url"])
                if data is None:
                    continue
                path.write_bytes(data.content)
            info = {"id": h["id"], "query": q, "tags": h.get("tags", ""), "page": h.get("pageURL"),
                    "duration": h.get("duration")}
            return path, info
    return None, None


def compose(bg_video, card_png, out_mp4, seconds=14, zoom=0.06):
    """배경 영상(없으면 남색 단색) + 반투명 카드 → 세로 릴스 MP4."""
    fps = 30
    frames = seconds * fps
    if bg_video:
        bg_in = ["-stream_loop", "-1", "-i", str(bg_video)]
        bg_chain = ("[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                    "boxblur=10:2,eq=brightness=-0.05:saturation=0.9,fps=30,setsar=1[bg]")
    else:
        bg_in = ["-f", "lavfi", "-i", f"color=c=0x0f1b3d:s=1080x1920:r={fps}"]
        bg_chain = "[0:v]setsar=1[bg]"
    # 배경만 천천히 확대(1.00 → 1.00+zoom)하고 가운데를 잘라 낸다. 카드는 고정(글자가 잘리지 않게).
    zoom_chain = (f"[bg]scale=w='2*trunc(1080*(1+{zoom}*n/{frames})/2)':h='2*trunc(1920*(1+{zoom}*n/{frames})/2)'"
                  f":eval=frame,crop=1080:1920[bgz]")
    filt = f"{bg_chain};{zoom_chain};[bgz][1:v]overlay=0:0:format=auto,format=yuv420p[v]"
    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", *bg_in, "-loop", "1", "-i", str(card_png),
           "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
           "-filter_complex", filt, "-map", "[v]", "-map", "2:a",
           "-t", str(seconds), "-r", str(fps), "-c:v", "libx264", "-preset", "medium", "-crf", "21",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out_mp4)]
    subprocess.run(cmd, check=True)
    return out_mp4
