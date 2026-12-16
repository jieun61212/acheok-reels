# 아는척대행업체 매일 릴스 루틴

## 업데이트 (압축 풀기 없이)
- `update.bat` 더블클릭 → GitHub에서 최신 버전을 받아 프로그램 파일만 바꿔요 (.env, data, out은 그대로)
- 매일 07:00 실행 때도 먼저 자동으로 업데이트해요 (logs\update.log)
- Claude가 `incoming_topics/`에 올린 새 주제는 업데이트할 때 `data\topic_queue`로 자동으로 들어가요

## 새 포맷 (2026-12~): 주제 1개 = 8초 릴스 + 캐러셀 10장
- 규칙: `CLAUDE.md` · 예시: `topics\alba_severance.json` · 빈 양식: `topics\_template.json`
- 하나 만들어 보기: `py kit\make.py topics\alba_severance.json` → `out\알바퇴직금\` (미리보기.png로 확인)
- 매일 자동: topic JSON을 `data\topic_queue`에 넣으면 07:00에 텔레그램으로 릴스·캐러셀·캡션이 온다
- 처음 한 번: `py -m pip install pillow`


## 두 가지 방식

| | 무료 방식 (기본) | API 방식 |
|---|---|---|
| 카드 문구 작성 | 일주일에 한 번 Claude(구독)에게 `PROMPT_for_Claude.md`로 요청해 `data/queue`에 쌓아 둠 | 매일 아침 Claude API가 자동 작성 |
| 영상 합성·텔레그램 전송 | 매일 아침 자동 | 매일 아침 자동 |
| 비용 | 무료 (Claude 구독 안에서) | API 사용량만큼 |
| 설정 | `.env`에 `CARD_SOURCE=queue` | `.env`에 `CARD_SOURCE=claude` + `ANTHROPIC_API_KEY` |

무료 방식에서는 매일 아침 `data/queue`에서 이름순으로 3개를 꺼내 영상으로 만들어 보내고, 다 쓴 카드는 `data/done`으로 옮깁니다. 남은 카드가 6개보다 적으면 텔레그램으로 알려 줍니다.

## API 방식에서 매일 아침 하는 일

1. **주제 3개 선정**: `topics.json` 백로그에서 축 비율(돈·제도 50%, 생활꿀팁 30%, 비교 20%)에 맞춰 고릅니다. 대기 주제가 6개보다 적으면 Claude가 새 주제 10개를 제안해 채웁니다.
2. **사실 확인 + 카드 작성**: Claude가 공식 사이트(국세청, 법령정보센터, 정부24, 통계청 등)만 검색해서 확인한 내용으로 카드 문구·캡션·근거를 씁니다.
3. **배경 영상**: Pixabay에서 사람·로고가 없는 풍경 영상을 받습니다.
4. **합성**: 흐리게 처리하고 천천히 줌인하는 배경 위에 카드를 얹어 14초 세로 영상(1080×1920)을 만듭니다.
5. **텔레그램 전송**: 주제마다 메시지 3개를 보냅니다.
   - 영상
   - 캡션 (길게 눌러 복사)
   - 올리기 전 확인할 것 + 출처

결과물은 `out/` 폴더에도 저장됩니다. 파일은 `No00X_주제_릴스.mp4`, `_릴스카드.png`, `_캡션.txt`, `_조사메모.md`입니다.

## 처음 한 번 설치 (Windows)

1. 이 폴더를 바탕화면 등에 둡니다.
2. `setup_windows.bat`을 더블클릭합니다. 패키지와 크롬(chromium)이 설치되고 `.env` 파일이 만들어집니다.
3. `.env`를 메모장으로 열어 값을 넣습니다.
   - `PIXABAY_API_KEY`: Pixabay 키
   - `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`: 아래 "텔레그램 봇 만들기" 참고
   - (API 방식만) Claude: `ant auth login`으로 로그인하거나 Claude Console에서 발급받은 API 키를 `ANTHROPIC_API_KEY`에 넣습니다.
4. 테스트 실행 (명령 프롬프트에서 이 폴더로 이동한 뒤):
   - `python telegram_send.py --test`: 텔레그램 연결 확인
   - `python daily.py -n 1 --dry-run`: 카드 1개만 영상으로 만들고 전송은 하지 않음
   - `python daily.py -n 1`: 카드 1개를 영상으로 만들어 텔레그램으로 전송
   - `python` 대신 `py`로 실행되는 PC라면 명령어의 `python`을 `py`로 바꾸세요. `.bat` 파일은 알아서 맞춥니다.
5. `register_task.bat`을 더블클릭하면 **매일 오전 7시** 자동 실행이 등록됩니다. 시간을 바꾸려면 파일 안의 `07:00`을 고치거나 작업 스케줄러에서 수정하세요.

> 예약 시각에 PC가 켜져 있고 절전 모드가 아니어야 합니다. 놓친 날은 `run_daily.bat`을 직접 더블클릭하면 됩니다.

## 텔레그램 봇 만들기

1. 텔레그램에서 **@BotFather**를 검색해 대화를 시작하고 `/newbot`을 보냅니다.
2. 봇 이름과 아이디(끝이 `bot`)를 정하면 토큰이 나옵니다. 이 토큰을 `.env`의 `TELEGRAM_BOT_TOKEN`에 넣습니다.
3. 만든 봇과 대화를 열고 아무 메시지나 보냅니다.
4. `python telegram_send.py --whoami`를 실행하면 `chat_id=숫자`가 나옵니다. 이 숫자를 `TELEGRAM_CHAT_ID`에 넣습니다.

토큰과 키는 채팅이나 메일에 붙여넣지 말고 `.env`에만 보관하세요.

## 자주 하는 작업

| 하고 싶은 것 | 방법 |
|---|---|
| 주제 직접 추가 | `topics.json`에 `{"title": "...", "axis": "money", "status": "pending"}` 추가 (axis: money / tips / compare) |
| 카드 문구 고쳐서 다시 만들기 | `data/No00X.json` 수정 → `python daily.py --json data/No00X.json` |
| 카드 이미지만 다시 | `python render_card.py data/No00X.json` |
| 하루 개수 변경 | `run_daily.bat` 마지막 줄을 `python daily.py -n 2 ...`처럼 수정 |
| 실행 기록 보기 | `logs/daily.log` |

## 비용 참고

- 주제 1개당 Claude API를 2번 호출하고(조사, 카드 작성), 조사 때 웹 검색을 최대 10번 씁니다.
- 실제 금액은 첫 실행 후 Claude Console의 사용량 화면에서 확인하세요.
- Pixabay와 텔레그램은 무료입니다.

## 규칙 (content_gen.py에 들어 있음)

- 확인하지 못한 수치는 쓰지 않습니다. 불확실한 점은 텔레그램 "올리기 전 확인할 것"에 표시됩니다.
- 생활꿀팁(tips) 주제는 캡션에 쿠팡 파트너스 고지 문구를 자동으로 붙입니다.
- 법무법인·변호사 언급이 나오면 확인 항목으로 경고합니다.
- 폰트: Noto Sans KR, Noto Color Emoji를 `fonts/`에 넣어 두었습니다(둘 다 OFL 라이선스).
