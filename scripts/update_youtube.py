#!/usr/bin/env python3
"""유튜브 차트 프로 (KR + Global) — data.json 갱신 스크립트

YouTube Data API v3 의 mostPopular 차트를
- 한국(regionCode=KR)  → data.json 의 `videos` 탭
- 미국(regionCode=US, 전세계 대표) → data.json 의 `global.videos` 탭
으로 각각 최대 100개(50개 × 2페이지, pageToken)까지 가져와 새로 씁니다.
나머지 탭(subs / rising / daily 및 global 하위 탭)은 기존 스냅샷 값을 그대로 유지합니다.

각 영상에는 statistics.likeCount 를 읽어 `likes`(숫자)에 저장하고,
videoId / url(유튜브 바로 보기) / views(조회수, 정렬 기준)를 함께 기록합니다.

환경변수 YOUTUBE_API_KEY 가 없으면 아무것도 바꾸지 않고 정상 종료(exit 0)합니다.
(→ GitHub Actions 에서 시크릿을 아직 등록하지 않았을 때도 워크플로우가 실패하지 않음)
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data.json"
HISTORY_DIR = ROOT / "data" / "history"
API_URL = "https://www.googleapis.com/youtube/v3/videos"

# 한 번에 최대 50개, 2페이지 → 최대 100개
PAGE_SIZE = 50
MAX_PAGES = 2
MAX_ROWS = PAGE_SIZE * MAX_PAGES

# 지역 코드 → data.json 경로
REGIONS = [
    ("KR", "kr"),   # data["videos"]
    ("US", "global"),  # data["global"]["videos"]
]

# YouTube videoCategoryId → 사이트 탭 카테고리
CATEGORY_MAP = {
    "10": "음악",          # Music
    "25": "뉴스",          # News & Politics
    "24": "엔터",          # Entertainment
    "23": "코미디",        # Comedy
    "43": "엔터",          # Shorts
    "20": "게임",          # Gaming
    "17": "스포츠",        # Sports
    "22": "일상·브이로그",  # People & Blogs
    "26": "뷰티·푸드",      # Howto & Style
    "27": "교육",          # Education
    "28": "과학·기술",      # Science & Technology
    "19": "자동차·여행",    # Travel & Events
    "2": "자동차·여행",     # Autos & Vehicles
    "15": "동물",          # Pets & Animals
    "1": "영화·애니",       # Film & Animation
    "42": "엔터",          # Shows
}
DEFAULT_CAT = "기타"


def fmt_count(n: int) -> str:
    """조회수 숫자를 한국식(만/억) 표기로 변환. 예: 3190000 -> 319만, 103100000 -> 1.03억"""
    if n >= 100_000_000:
        s = f"{n / 100_000_000:.2f}".rstrip("0").rstrip(".")
        return s + "억"
    if n >= 10_000:
        return f"{round(n / 10_000):,}만"
    return f"{n:,}"


def parse_dt(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(KST)


def fetch_most_popular(api_key: str, region: str = "KR", page_token: str | None = None) -> dict:
    params = {
        "part": "snippet,statistics,contentDetails",
        "chart": "mostPopular",
        "regionCode": region,
        "maxResults": PAGE_SIZE,
        "key": api_key,
    }
    if page_token:
        params["pageToken"] = page_token
    req = urllib.request.Request(
        f"{API_URL}?{urllib.parse.urlencode(params)}",
        headers={"Accept": "application/json", "User-Agent": "youtube-chart-kr/3.0"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        payload = json.loads(res.read().decode("utf-8"))
    if not isinstance(payload.get("items", []), list):
        raise ValueError("unexpected API response: items is not a list")
    return payload


def fetch_region_items(api_key: str, region: str, max_pages: int = MAX_PAGES) -> list[dict]:
    """pageToken 으로 최대 2페이지(100개)까지 mostPopular 수집"""
    items: list[dict] = []
    token: str | None = None
    for _ in range(max_pages):
        payload = fetch_most_popular(api_key, region, token)
        page_items = payload.get("items", []) or []
        items.extend(page_items)
        token = payload.get("nextPageToken")
        if not token or not page_items:
            break
    return items[:MAX_ROWS]


def build_videos(items: list[dict], prev_videos: list[dict]) -> list[dict]:
    prev_by_name = {v.get("name"): v for v in prev_videos if isinstance(v, dict)}
    rows: list[dict] = []
    for it in items[:MAX_ROWS]:
        sn = it.get("snippet", {}) or {}
        st = it.get("statistics", {}) or {}
        title = (sn.get("title") or "").strip() or "(제목 없음)"
        channel = (sn.get("channelTitle") or "").strip() or "알 수 없는 채널"
        cat_id = str(sn.get("categoryId") or "")
        cat = CATEGORY_MAP.get(cat_id, DEFAULT_CAT)
        try:
            views = int(st.get("viewCount") or 0)
        except (TypeError, ValueError):
            views = 0
        # 좋아요 수 (statistics.likeCount) — 공개되지 않은 영상은 None
        try:
            likes = int(st.get("likeCount")) if st.get("likeCount") is not None else None
        except (TypeError, ValueError):
            likes = None

        published = sn.get("publishedAt")
        when = ""
        if published:
            try:
                dt = parse_dt(published)
                when = f"{dt.month}/{dt.day}"
            except ValueError:
                when = ""
        is_live = (sn.get("liveBroadcastContent") == "live")
        if is_live:
            sub_info = f"{channel} · {when} LIVE".strip()
        elif when:
            sub_info = f"{channel} · {when} 공개"
        else:
            sub_info = channel

        prev = prev_by_name.get(title)
        if prev and isinstance(prev.get("views"), (int, float)):
            diff = views - int(prev["views"])
            if diff > 0:
                delta, neutral = "▲" + fmt_count(diff), False
            elif diff == 0:
                delta, neutral = "유지", True
            else:
                delta, neutral = "▼" + fmt_count(-diff), True
        else:
            delta, neutral = "NEW", False

        vid = it.get("id", "")
        rows.append({
            "rank": 0,
            "name": title,
            "cat": cat,
            "subInfo": sub_info,
            "val": fmt_count(views) if views else "-",
            "delta": delta,
            "neutral": neutral,
            "views": views,  # 조회수(숫자) — 사이트에서 조회수 내림차순 정렬에 사용
            "totalViews": views,
            "likes": likes,  # statistics.likeCount — 없으면 null
            "videoId": vid,
            "url": f"https://www.youtube.com/watch?v={vid}" if vid else "",
            "source": "YouTube Data API v3 mostPopular",
        })
    # 사이트 표시 순서: 조회수 높은 순 (동점이면 원래 순서 유지)
    rows.sort(key=lambda r: -int(r.get("views") or 0))
    for i, r in enumerate(rows, start=1):
        r["rank"] = i
    return rows


def channel_from_subinfo(row: dict) -> str:
    """subInfo('채널명 · 12/26 공개' / '채널명 · 12/28 LIVE')에서 채널명만 추출."""
    sub = str(row.get("subInfo") or "")
    if " · " in sub:
        return sub.split(" · ", 1)[0].strip()
    return sub.strip()


def build_history_snapshot(data: dict, date: str, updated_at: str) -> dict:
    """그날의 핵심 요약 스냅샷 — KR 상위 영상 30개 + KR 상위 채널 20개 (기존 data.json에서 발췌)."""
    kr_top_videos = []
    for v in (data.get("videos") or [])[:30]:
        if not isinstance(v, dict):
            continue
        likes = v.get("likes")
        kr_top_videos.append({
            "id": str(v.get("videoId") or ""),
            "title": str(v.get("name") or ""),
            "channel": channel_from_subinfo(v),
            "category": str(v.get("cat") or ""),
            "views": int(v.get("views") or 0),
            "likes": int(likes) if isinstance(likes, (int, float)) else None,
        })

    subs_by_name = {
        str(r.get("name") or ""): r
        for r in (data.get("subs") or [])
        if isinstance(r, dict)
    }
    kr_top_channels = []
    for c in (data.get("daily") or [])[:20]:
        if not isinstance(c, dict):
            continue
        name = str(c.get("name") or "")
        subs = c.get("subscribers")
        if not isinstance(subs, (int, float)) or not subs:
            s = subs_by_name.get(name)
            subs = int(s.get("views") or 0) if isinstance(s, dict) else 0
        kr_top_channels.append({
            "name": name,
            "category": str(c.get("cat") or ""),
            "subs": int(subs or 0),
            "dailyViews": int(c.get("views") or 0),
        })

    return {
        "date": date,
        "updated_at": updated_at,
        "kr_top_videos": kr_top_videos,
        "kr_top_channels": kr_top_channels,
    }


def write_history_snapshot(data: dict, now_kst: datetime) -> Path:
    """data/history/{YYYY-MM-DD}.json 저장 + data/history/index.json(날짜 배열) 갱신."""
    date = now_kst.strftime("%Y-%m-%d")
    updated_at = str(data.get("updated_at") or now_kst.isoformat())
    snapshot = build_history_snapshot(data, date, updated_at)
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    path = HISTORY_DIR / f"{date}.json"
    path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    index_path = HISTORY_DIR / "index.json"
    dates: list[str] = []
    if index_path.exists():
        try:
            prev = json.loads(index_path.read_text(encoding="utf-8"))
            if isinstance(prev, list):
                dates = [str(x) for x in prev if isinstance(x, str)]
            elif isinstance(prev, dict) and isinstance(prev.get("dates"), list):
                dates = [str(x) for x in prev["dates"] if isinstance(x, str)]
        except (json.JSONDecodeError, OSError):
            dates = []
    if date not in dates:
        dates.append(date)
    dates = sorted(set(dates))
    index_path.write_text(json.dumps(dates, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[ok] data/history/{date}.json saved "
          f"({len(snapshot['kr_top_videos'])} videos / {len(snapshot['kr_top_channels'])} channels)"
          f" — index.json: {len(dates)} day(s)")
    return path


def main() -> int:
    api_key = (os.environ.get("YOUTUBE_API_KEY") or "").strip()
    if not api_key:
        print("[skip] YOUTUBE_API_KEY secret is not set. data.json was not changed.")
        print("       Add the secret in GitHub: Settings → Secrets and variables → Actions → New repository secret")
        return 0

    if DATA_PATH.exists():
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    else:
        data = {"version": 3, "videos": [], "daily": [], "subs": [], "rising": [], "global": {}}

    now_kst = datetime.now(KST).replace(microsecond=0)
    failed = False
    updated_any = False

    for region, target in REGIONS:
        if target == "global":
            prev_videos = (data.get("global") or {}).get("videos") or []
        else:
            prev_videos = data.get("videos") or []
        try:
            items = fetch_region_items(api_key, region)
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", "replace")[:800]
            except Exception:
                pass
            print(f"[error] YouTube API {region} HTTP {e.code}: {body}", file=sys.stderr)
            failed = True
            continue
        except Exception as e:  # noqa: BLE001
            print(f"[error] YouTube API {region} request failed: {e}", file=sys.stderr)
            failed = True
            continue

        if not items:
            print(f"[warn] YouTube API returned 0 items for {region}; kept previous snapshot.")
            continue

        rows = build_videos(items, prev_videos)
        updated_any = True
        if target == "global":
            data.setdefault("global", {})
            data["global"]["videos"] = rows
        else:
            data["videos"] = rows
        print(f"[ok] {region} → {target}.videos: {len(rows)} items (likes: "
              f"{sum(1 for r in rows if r.get('likes') is not None)})")

    data["updated_at"] = now_kst.isoformat()
    data["api_updated_at"] = now_kst.isoformat()  # API 갱신 성공 표시(사이트 상단 배지용)
    data.setdefault("version", 3)
    data.setdefault("snapshot_date", now_kst.strftime("%Y-%m-%d"))

    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    top = data["videos"][0] if data.get("videos") else {}
    print(f"[ok] data.json updated at {data['updated_at']} — KR {len(data.get('videos', []))} / "
          f"GL {len((data.get('global') or {}).get('videos', []))} videos (top: {top.get('name', '-')})")

    # 성공적으로 갱신된 날에만 일별 실측 스냅샷 누적 (data/history/)
    if updated_any:
        write_history_snapshot(data, now_kst)
    return 1 if failed else 0


def snapshot_from_current_data() -> int:
    """API 키 없이 현재 data.json 기준으로 오늘 스냅샷만 생성 (초기 누적·백필용)."""
    if not DATA_PATH.exists():
        print("[error] data.json not found", file=sys.stderr)
        return 1
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    date_str = str(data.get("snapshot_date") or "")
    updated_at = str(data.get("updated_at") or "")
    try:
        when = parse_dt(updated_at) if updated_at else datetime.now(KST)
    except ValueError:
        when = datetime.now(KST)
    if date_str:
        y, m, d = (int(x) for x in date_str.split("-"))
        when = when.replace(year=y, month=m, day=d)
    write_history_snapshot(data, when.replace(microsecond=0))
    return 0


if __name__ == "__main__":
    if "--snapshot-only" in sys.argv[1:]:
        sys.exit(snapshot_from_current_data())
    sys.exit(main())
