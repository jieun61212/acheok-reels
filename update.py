"""acheok_reels 최신 버전 받기 (update.bat 이 실행). 파이썬 기본 기능만 사용.

순서: GitHub 최신 버전 확인 → 같으면 끝 → ZIP 내려받기 → 프로그램 파일만 교체(바뀌는 파일은 backup 폴더에 보관)
      → incoming_topics 의 새 주제는 data/topic_queue 에 추가 → 필요하면 패키지 설치 → 버전 기록
절대 건드리지 않는 것: .env, data, out, logs, videos, today, backup 폴더

.env 설정
  GITHUB_REPO=소유자/저장소이름        (예: jieun61212/acheok-reels)
  GITHUB_TOKEN=                         (비공개 저장소일 때만. 읽기 권한 토큰)
"""
import hashlib
import io
import json
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

BASE = Path(__file__).resolve().parent
PROTECTED = (".env", "data/", "out/", "logs/", "videos/", "today/", "backup/", ".git/", "__pycache__/",
             ".update_version")
INCOMING = "incoming_topics/"   # 저장소의 이 폴더에 올린 주제는 대기열로 들어간다
API = "https://api.github.com/repos/{repo}"


class UpdateError(RuntimeError):
    pass


def read_env():
    out = {}
    f = BASE / ".env"
    if f.is_file():
        for line in f.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip().upper()] = v.strip().strip('"').strip("'")
    return out


def ssl_contexts():
    """윈도우 인증서 확인(truststore) → certifi → 파이썬 기본. 확인을 끄는 방법은 쓰지 않는다."""
    out = []
    for mod in ("truststore", "pip._vendor.truststore"):
        try:
            ts = __import__(mod, fromlist=["SSLContext"])
            out.append(ts.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
            break
        except Exception:  # noqa: BLE001
            continue
    try:
        import certifi
        out.append(ssl.create_default_context(cafile=certifi.where()))
    except Exception:  # noqa: BLE001
        pass
    out.append(ssl.create_default_context())
    return out


def http_get(url, token, accept):
    last = None
    for ctx in ssl_contexts():
        req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "acheok-updater",
                                                   "X-GitHub-Api-Version": "2022-11-28"})
        if token:  # 내려받기 주소로 넘어갈 때는 토큰을 보내지 않는다
            req.add_unredirected_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404):
                raise UpdateError(
                    f"GitHub 저장소에 접근하지 못했어요 ({e.code}). .env 의 GITHUB_REPO 이름을 확인하고, "
                    "비공개 저장소라면 GITHUB_TOKEN 이 이 저장소를 읽을 수 있는지 확인하세요.") from None
            raise UpdateError(f"GitHub 오류 {e.code}") from None
        except urllib.error.URLError as e:
            if not isinstance(e.reason, ssl.SSLError):
                raise UpdateError(f"인터넷 연결을 확인하세요 ({e.reason})") from None
            last = e
    raise UpdateError(f"보안 연결(SSL)을 확인하지 못했어요. 백신의 'HTTPS 검사'를 잠시 끄고 다시 해 보세요. ({last})")


def protected(rel):
    return any(rel == p or rel.startswith(p) for p in PROTECTED)


def file_hash(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else ""


def main():
    quiet = "--quiet" in sys.argv
    env = read_env()
    repo = env.get("GITHUB_REPO", "").strip() or "jieun61212/acheok-reels"
    token = env.get("GITHUB_TOKEN", "").strip()
    branch = env.get("GITHUB_BRANCH", "main").strip() or "main"
    if not repo:
        raise UpdateError(".env 에 GITHUB_REPO=소유자/저장소이름 을 넣어 주세요")

    info = json.loads(http_get(f"{API.format(repo=repo)}/commits/{branch}", token, "application/vnd.github+json"))
    sha = info["sha"]
    ver_file = BASE / ".update_version"
    if ver_file.is_file() and ver_file.read_text().strip() == sha:
        print("이미 최신 버전이에요.")
        return
    msg = info.get("commit", {}).get("message", "").splitlines()[0] if info.get("commit") else ""
    print(f"새 버전을 받는 중... ({sha[:7]} {msg})")
    data = http_get(f"{API.format(repo=repo)}/zipball/{sha}", token, "application/vnd.github+json")

    req_before = file_hash(BASE / "requirements.txt")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = BASE / "backup" / stamp
    changed, added_topics = [], []
    queue = BASE / "data" / "topic_queue"
    done = BASE / "data" / "topic_done"
    queue.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for item in z.infolist():
            if item.is_dir():
                continue
            parts = PurePosixPath(item.filename).parts[1:]  # 맨 위 폴더(저장소이름-커밋) 빼기
            if not parts or ".." in parts:
                continue
            rel = "/".join(parts)
            body = z.read(item)
            if rel.startswith(INCOMING):
                name = parts[-1]
                if name.endswith(".json") and not (queue / name).exists() and not (done / name).exists():
                    (queue / name).write_bytes(body)
                    added_topics.append(name)
                continue
            if protected(rel):
                continue
            dest = BASE.joinpath(*parts)
            if dest.is_file() and dest.read_bytes() == body:
                continue
            if dest.is_file():
                bk = backup.joinpath(*parts)
                bk.parent.mkdir(parents=True, exist_ok=True)
                bk.write_bytes(dest.read_bytes())
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(body)
            changed.append(rel)

    if file_hash(BASE / "requirements.txt") != req_before:
        print("필요한 패키지를 설치하는 중...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(BASE / "requirements.txt")])
    ver_file.write_text(sha)

    print(f"업데이트 완료: 바뀐 파일 {len(changed)}개, 새 주제 {len(added_topics)}개")
    if not quiet:
        for c in changed:
            print("  - " + c)
        for t in added_topics:
            print("  + 주제 대기열: " + t)
        if changed:
            print(f"(바뀌기 전 파일은 backup\\{stamp} 에 보관했어요)")


if __name__ == "__main__":
    try:
        main()
    except UpdateError as e:
        print(f"업데이트 실패: {e}")
        sys.exit(1)
