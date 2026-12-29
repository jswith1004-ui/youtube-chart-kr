# 유튜브 차트 프로 (KR · Global)

한국과 전세계 유튜브 인기 영상·일간 조회·구독자·급상승 순위를 탭마다 최대 100위까지 보는 정적 웹앱입니다. 유튜브 썸네일(`i.ytimg.com`), 좋아요 수, 유튜브 바로 보기 링크, 한국 ⇄ 전세계 전환 토글을 제공합니다.
GitHub Pages 로 무료 공개되며, YouTube Data API v3 를 연결하면 **매시간 정각** 한국·미국 인기 영상(최대 100개)이 자동으로 갱신됩니다.

- 공개 사이트: https://jswith1004-ui.github.io/youtube-chart-kr/
- 저장소: https://github.com/jswith1004-ui/youtube-chart-kr

## 구성

| 파일 | 역할 |
| --- | --- |
| `index.html` | 화면 전체 (HTML/CSS/JS 단일 파일). `data.json` 을 불러오고, 실패하면 내장 2026-12-29 스냅샷으로 표시. SEO 메타·Open Graph·JSON-LD `WebSite` 포함 |
| `data.json` | 한국(top-level) + `global` 섹션 순위 데이터 스냅샷 + 매시간 갱신되는 `videos` 탭 |
| `robots.txt` / `sitemap.xml` | 검색엔진 등록용 (sitemap lastmod 2026-12-29) |
| `scripts/update_youtube.py` | YouTube Data API v3 `mostPopular` KR+US(50개×2페이지=최대 100개) 호출, `statistics.likeCount`→`likes` 저장 → `data.json` 갱신 |
| `.github/workflows/update.yml` | 매시간 정각(`cron: '0 * * * *'`) + 수동 실행(`workflow_dispatch`) 워크플로우 |

## 탭별 데이터

| 탭 | 한국 (`kr`, top-level) | 전세계 (`global.*`) | 갱신 |
| --- | --- | --- | --- |
| 실시간 영상 (`videos`) | Playboard 일간 영상 조회수 순위 90개 | Playboard 전세계 일간 영상 조회수 순위 90개 | API 키 등록 시 매시간 자동 / 스냅샷 2026-12-29 |
| 일간 조회 (`daily`) | Playboard 일간 인기 채널 90개 (일간 조회수 내림차순, 좋아요 수 포함) | Playboard 전세계 일간 인기 채널 90개 | 수동 |
| 구독자 (`subs`) | youtube-rank.com 국내 구독자 TOP 100 | worldtopvideo 세계 구독자 TOP 100 | 수동 |
| 급상승 (`rising`) | youtube-rank.com 국내 최근 7일 구독자 급상승 TOP 100 | youtube-rank.com 해외 최근 7일 급상승 TOP 100 | 수동 |

- 영상 항목 `likes`: YouTube 영상 페이지에서 확인된 좋아요 수(숫자). 확인 불가 항목은 `null`(표시 안 함).
- 채널 항목 `likes`: Playboard 일간 채널 차트의 좋아요 수(`plike`). 구독자·급상승 탭은 `null`.
- 카테고리(`cat`)는 youtube-rank/worldtopvideo 분류와 Playboard 키워드 기반 자동 분류입니다.

## 1) `YOUTUBE_API_KEY` 등록 방법

1. [Google Cloud Console](https://console.cloud.google.com/) 에서 프로젝트 생성 → **API 및 서비스 → 라이브러리** 에서 **YouTube Data API v3** 사용 설정
2. **사용자 인증 정보 → 사용자 인증 정보 만들기 → API 키** 로 키 발급 (가능하면 키 제한에서 YouTube Data API v3 만 허용)
3. GitHub 저장소 → **Settings → Secrets and variables → Actions → New repository secret**
   - Name: `YOUTUBE_API_KEY`
   - Secret: 발급한 API 키
4. **Actions 탭 → Update YouTube Chart Data → Run workflow** 로 한 번 수동 실행해 동작 확인

> 시크릿이 없어도 워크플로우는 실패하지 않고 `[skip] YOUTUBE_API_KEY secret is not set` 만 출력한 뒤 종료합니다.
> 그동안 사이트는 `data.json` 의 최근 스냅샷(6시간 전 값 등 마지막 성공 시점)을 그대로 보여 줍니다.

### API 쿼터 참고
- `videos.list` 1회 호출은 약 1 unit, YouTube Data API 기본 일일 쿼터는 10,000 units 이라 매시간 호출(24회/일)로 충분합니다.

## 2) 수익화 코드 삽입 위치

### 쿠팡 파트너스
- `index.html` 안의 `renderAdBanner()` 함수(약 650줄 부근)에서 배너 문구·버튼을 수정합니다.
- 버튼을 실제 링크로 바꾸려면 `<button ... data-ad="1">추천 장비 보러가기</button>` 를 아래처럼 교체:
  ```html
  <a class="ad-btn" href="https://link.coupang.com/a/내_파트너스_링크" target="_blank" rel="noopener sponsored" style="display:flex;align-items:center;justify-content:center;text-decoration:none;">추천 장비 보러가기</a>
  ```
- **필수 고지 문구**는 이미 배너 안에 들어 있습니다: "이 사이트는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받을 수 있습니다." (하단 '광고·제휴 고지' 박스에도 동일 문구 수록)
- 쿠팡 파트너스는 대가성 문구를 누락하면 제재 대상이므로 문구를 지우지 마세요.

### Google AdSense
- `index.html` 의 `</head>` 바로 앞에 AdSense 스크립트를 추가:
  ```html
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-XXXXXXXXXXXX" crossorigin="anonymous"></script>
  ```
- 광고를 넣을 자리는 두 곳:
  1. 순위표 5위 아래 배너 — `renderAdBanner()` 안 `.ad-banner` 영역을 AdSense `<ins class="adsbygoogle">` 코드로 교체하거나 그 아래에 추가
  2. 페이지 하단(`biz-card` 아래) — `<ins class="adsbygoogle" style="display:block" data-ad-client="ca-pub-XXXXXXXXXXXX" data-ad-slot="1234567890" data-ad-format="auto" data-full-width-responsive="true"></ins>` + `<script>(adsbygoogle = window.adsbygoogle || []).push({});</script>`
- `ads.txt` 를 저장소 루트에 추가(`google.com, pub-XXXXXXXXXXXX, DIRECT, f08c47fec0942fa0`)하면 AdSense 승인·수익 확인에 도움이 됩니다.

## 3) 로컬에서 미리보기

```bash
cd youtube-chart-kr
python3 -m http.server 8000
# 브라우저에서 http://localhost:8000 열기
```

`data.json` 만 수정한 뒤 `scripts/update_youtube.py` 단독 실행:

```bash
YOUTUBE_API_KEY=발급받은_키 python3 scripts/update_youtube.py
```

## 4) 데이터 출처 및 주의
- 인기 영상: YouTube Data API v3 (대한민국 mostPopular 차트)
- `videos` 항목 필드: `views`(숫자 조회수, 정렬 기준), `totalViews`(누적 조회수), `likes`(좋아요 수 또는 null), `videoId`, `url`(실제 유튜브 영상 링크), `val`(화면 표시용 조회수), `rank`, `source`
- 썸네일은 `videoId`/`url` 로부터 `https://i.ytimg.com/vi/{ID}/mqdefault.jpg` 를 생성해 표시합니다. (앱 미니앱에는 외부 `<img>` 를 넣지 않음)
- 구독자·일간 조회·급상승: youtube-rank.com, playboard.co, kurve.gg, virev.ai 공개 집계 스냅샷 (2026-12-27~29 확인 시점)
- 비공식 스냅샷 수치는 참고용이며, 실시간 정확한 수치는 각 원본 서비스에서 확인하세요.
