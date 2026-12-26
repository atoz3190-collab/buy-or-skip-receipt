# 살까 말까 영수증

**내 돈 쓰기 전, AI 6곳이 1위로 민 이름과 내가 고른 이름을 ‘열감지 영수증’ 한 장으로 정산해 주는 웹 서비스.**

- 공개 URL: https://atoz3190-collab.github.io/buy-or-skip-receipt/
- GitHub: https://github.com/atoz3190-collab/buy-or-skip-receipt
- 출품: GenRank.com 개발·영상 공모전 2027 — 개발 트랙
- 제작: NIAOFFICE
- 데이터 측정 주: **2026-53** (`week_start` 2026-12-27) · 방법론 v7.2 · 출처 **GenRank.com**

---

## 무엇을 하는 서비스인가

1. **5라운드 블라인드 영수증 대결** — 커피, 라면·간편식, 호텔·숙박, 강아지 사료·간식, 쇼핑 앱·오픈마켓 다섯 분야에서 상위 후보 3개의 순위를 가린 채 “내 돈이라면 이걸 산다”는 하나를 고릅니다. 다섯 번 고르면 영수증이 인쇄됩니다.
   - 라운드별: 내 선택 / AI 1위 / 내 선택의 실제 순위(전체 후보 수) / 4주 언급 수 / GenRank 점수 / 측정 주
   - 하단: 5번 중 일치 횟수, **AI 일치율(%)**, 칭호 도장(`AI 단골` · `AI 단골 예비` · `소신파` · `반골` · `반골의 제왕`)
   - **결과 이미지 저장(Canvas PNG 1080×2360)** · **결과 링크 복사(`?p=01210`)** · 영수증 각 줄에서 **GenRank.com 분야/브랜드 원문 직링크**
2. **두 후보 정산 비교 + 전체 분야 색인**
   - `/compare/` — 621개 공개 분야 검색, 상위 후보 두 개를 A/B로 골라 순위·점수·4주 언급 수를 나란히 비교
   - `/c/{key}/` — 공개 분야 621개 정적 페이지(그중 순위가 있는 분야 560개). 순위 목록, 하위 분야, 같은 상위 분야의 다른 지수, 두 후보 정산 패널
   - `/e/{slug}/` — overview API로 수집한 대표 후보 30곳의 상세 페이지. 분야별 순위, 4주 순위 추이, 함께 언급된 이름, 인용 출처, 상위 질문
   - `/about/` — 데이터 출처·측정 주·API 경로·계산 방식·AI 도구 사용 범위

모든 페이지에 측정 주(`2026-53`)와 `출처: GenRank.com`, 해당 GenRank.com 원문 링크가 있습니다.

---

## 수집한 데이터와 API v2

| 항목 | 값 |
|---|---|
| API | `https://www.genrank.com/api/v2` (한국어 인덱스 `language=ko`) |
| 측정 주 | `2026-53` · 주 시작일 `2026-12-27` (일요일 00:00 KST 기준) |
| 주간 측정 | 상태 `completed` · 질문 2,939 / 2,939 완료 |
| 방법론 | v7.2 (API `meta.methodology_version`) |
| AI 패널 | 6곳 — ChatGPT(GPT-6 Luna), 네이버 AI 브리핑, Claude Haiku 5.5, Gemini 3.5 Flash-Lite, 구글 AI 개요, 네이버 AI탭 |
| `/categories` 응답 | 622개 분야, 분야별 상위 3개·점수 |
| 공개 정적 분야 페이지 | **621개** (민감어 필터로 1개 분야, 상위 브랜드 이름 2개는 공개 목록에서 제외) |
| 상세 `overview` 수집 | 대표 후보 **30곳** |
| API 호출 수 | **34회** = 목록 4회 + overview 30회 (요청 간 7초 간격, 일일 한도 100회 중 34회) |

### 사용한 경로

```http
GET /api/v2/runs?language=ko                     # 주간 측정 상태·측정 주·방법론
GET /api/v2/categories?language=ko&limit=1000    # 622개 분야, 상위 3개, 질문·브랜드 수
GET /api/v2/sources?language=ko                  # 이번 주 전체 인용 출처 통계
GET /api/v2/models?language=ko                   # AI 6곳 패널과 가중치
GET /api/v2/entities/{id}/overview?language=ko   # 대표 후보 30곳 상세
```

### 이 서비스가 직접 계산하는 값

- **AI 일치율** = (다섯 라운드 중 내 선택이 해당 분야 GenRank.com 1위와 같았던 횟수) ÷ 5 × 100
- **칭호** = 일치 횟수에 따른 도장 문구(5회 `AI 단골` … 0~1회 `반골의 제왕`)
- **평균 선택 순위** = 다섯 번 고른 이름의 해당 분야 순위 평균
- **두 후보 정산** = 같은 분야·같은 측정 주의 두 후보 점수차. 점수차가 큰 쪽의 3% 이내면 `사실상 동점`으로 표시

이 값들은 본 서비스의 계산이며 GenRank.com의 점수·발표가 아닙니다. 순위·점수·언급 수·질문·출처는 API 응답 원문을 바꾸지 않고 표시합니다. 점수는 같은 분야·같은 측정 주 안에서만 비교합니다.

---

## 로컬 실행

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1) 데이터 수집 (환경 변수 GENRANK_API_KEY 필요; 셸·파일·로그에 키를 출력하지 않음)
export GENRANK_API_KEY='...'        # 본인만 알고 있는 키
python3 scripts/fetch_genrank.py

# 2) 정적 사이트 생성 (dist/)
python3 scripts/build_site.py

# 3) 미리보기
python3 -m http.server 8000 -d dist
# http://localhost:8000/
```

- `scripts/fetch_genrank.py`는 이미 받은 파일이 있으면 건너뜁니다. 최신 주간 목록을 강제로 다시 받으려면 `python3 scripts/fetch_genrank.py --lists`.
- `scripts/build_site.py`의 OG 이미지 생성에는 한글 글꼴이 필요합니다. 로컬은 Noto CJK 글꼴이 설치돼 있으면 되고, GitHub Actions에서는 `fonts-noto-cjk`를 설치합니다.
- OG 공유 카드(1200×630)는 페이지마다 1장씩 `assets/og/`에 생성됩니다.

### 폴더 구조

```
scripts/fetch_genrank.py     # API 수집 → data/genrank_snapshot.json, data/call_log.json
scripts/build_site.py        # 스냅샷 → dist/ 정적 HTML·CSS·JS·OG PNG·sitemap
web/style.css                # 종이 영수증·편집 인쇄물 스타일
web/app.js                   # 5라운드 대결, 결과 링크, Canvas PNG, 인쇄 애니메이션
web/compare.js               # 두 후보 정산 패널, /compare/ 검색
.github/workflows/refresh-data.yml  # 매주 일요일 04:00 KST 자동 갱신·발행
dist/                        # GitHub Pages 배포 산출물 (커밋됨)
data/                        # 수집 원본·스냅샷 (로컬 전용, .gitignore)
screenshots/                 # 실제 배포 화면 육안 검수 캡처
DEMO_SCRIPT.md               # 30~45초 시연 영상 대본 + 제출 폼 초안
```

---

## 개인정보·키 보호

- API 키는 `GENRANK_API_KEY` 환경 변수로만 읽고, **출력·인코딩·파일 저장·커밋·프론트엔드 포함을 하지 않습니다.** 저장소 전체에서 키 접두사 패턴 0건을 확인한 뒤 푸시합니다.
- 저장소·화면·README에 개인 신상 정보와 배제 어휘를 넣지 않았습니다. `scripts/build_site.py`는 수집 원본에서 해당 어휘가 들어간 분야·이름을 공개 목록에서 덜어 냅니다(필터 목록은 저장소 grep 오탐을 막기 위해 base64로 보관).
- `data/`는 커밋하지 않습니다. 공개 저장소에는 정적 산출물(`dist/`)과 생성 스크립트만 들어갑니다.
- 결과 링크는 선택값 다섯 자리(`?p=01210`)만 URL에 담고 서버에 저장하지 않습니다.

---

## 주간 자동 갱신

`.github/workflows/refresh-data.yml`은 매주 일요일 04:00 KST (`0 19 * * 6` UTC)에 실행됩니다.

1. 저장소 시크릿 `GENRANK_API_KEY`로 `python3 scripts/fetch_genrank.py --lists` 실행 (34회 호출)
2. `python3 scripts/build_site.py`로 정적 페이지·OG 이미지·sitemap 재생성
3. `peaceiris/actions-gh-pages@v4`로 `dist/`를 `gh-pages` 브랜치에 발행

저장소 Settings → Secrets and variables → Actions에 `GENRANK_API_KEY`를 등록해야 자동 갱신이 동작합니다.

---

## AI 도구 사용 범위 (투명 기재)

- 아이디어 정리, 코드 구조 초안, 화면 문구, 디자인 검수에 **Pickle AI 비서**의 도움을 받았습니다.
- GenRank.com 순위·점수·언급 수·질문·출처는 **100% API 응답 원문**입니다. AI가 지어낸 수치나 후보는 없습니다.
- 공유 카드 이미지(1200×630)는 생성형 이미지 모델이 아니라 Python Pillow 코드로 그렸습니다.
- 웹폰트: Noto Serif KR, IBM Plex Sans KR, IBM Plex Mono (Google Fonts 무료 웹폰트).

---

## 출처·라이선스·면책

- **Source: GenRank.com** — GenRank.com Data(공개 순위·점수·API 응답)는 GenRank.com 이용약관 제3조에 따라 출처를 표기해 활용합니다.
- 수치를 변형·재가중하지 않았고, GenRank.com이 이 서비스를 보증·후원한다고 주장하지 않습니다.
- 이 서비스는 GenRank.com의 공식 서비스가 아닌 **GenRank.com 개발·영상 공모전 2027 출품작**입니다.
- API 문서: https://www.genrank.com/api/v2/docs.md
