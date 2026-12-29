#!/usr/bin/env python3
"""유튜브 차트 프로 (KR) — data.json 갱신 스크립트

YouTube Data API v3 의 mostPopular 차트(대한민국) TOP 10을 가져와
data.json 의 `videos` 탭을 새로 씁니다. 나머지 탭(subs / rising / daily)은
기존 스냅샷 값을 그대로 유지합니다.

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
API_URL = "https://www.googleapis.com/youtube/v3/videos"

# YouTube videoCategoryId → 사이트 탭 카테고리(전체/엔터·쇼츠/음악/뉴스/게임·라이프/광고·브랜드)
CATEGORY_MAP = {
    "10": "음악",          # Music
    "25": "뉴스",          # News & Politics
    "24": "엔터·쇼츠",     # Entertainment
    "23": "엔터·쇼츠",     # Comedy
    "43": "엔터·쇼츠",     # Shorts
    "20": "게임·라이프",   # Gaming
    "17": "게임·라이프",   # Sports
    "22": "게임·라이프",   # People & Blogs
    "26": "게임·라이프",   # Howto & Style
    "27": "게임·라이프",   # Education
    "28": "게임·라이프",   # Science & Technology
    "19": "게임·라이프",   # Travel & Events
    "2": "게임·라이프",    # Autos & Vehicles
    "15": "게임·라이프",   # Pets & Animals
    "1": "엔터·쇼츠",      # Film & Animation
    "42": "엔터·쇼츠",     # Shows
}
DEFAULT_CAT = "게임·라이프"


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


def fetch_most_popular(api_key: str, region: str = "KR", max_results: int = 10) -> list[dict]:
    params = urllib.parse.urlencode({
        "part": "snippet,statistics,contentDetails",
        "chart": "mostPopular",
        "regionCode": region,
        "maxResults": max_results,
        "key": api_key,
    })
    req = urllib.request.Request(
        f"{API_URL}?{params}",
        headers={"Accept": "application/json", "User-Agent": "youtube-chart-kr/1.0"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        payload = json.loads(res.read().decode("utf-8"))
    items = payload.get("items", [])
    if not isinstance(items, list):
        raise ValueError("unexpected API response: items is not a list")
    return items


def build_videos(items: list[dict], prev_videos: list[dict], now_kst: datetime) -> list[dict]:
    prev_by_name = {v.get("name"): v for v in prev_videos if isinstance(v, dict)}
    rows: list[dict] = []
    for i, it in enumerate(items[:10], start=1):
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
            sub_info = f"{channel} · {when} 업로드"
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

        rows.append({
            "rank": i,
            "name": title,
            "cat": cat,
            "subInfo": sub_info,
            "val": fmt_count(views) if views else "-",
            "delta": delta,
            "neutral": neutral,
            "views": views,  # 조회수(숫자) — 사이트에서 조회수 내림차순 정렬에 사용
            "videoId": it.get("id", ""),
            "url": f"https://www.youtube.com/watch?v={it.get('id', '')}" if it.get("id") else "",
        })
    # 사이트 표시 순서: 조회수 높은 순 (동점이면 원래 순서 유지)
    rows.sort(key=lambda r: -int(r.get("views") or 0))
    for i, r in enumerate(rows, start=1):
        r["rank"] = i
    return rows


def main() -> int:
    api_key = (os.environ.get("YOUTUBE_API_KEY") or "").strip()
    if not api_key:
        print("[skip] YOUTUBE_API_KEY secret is not set. data.json was not changed.")
        print("       Add the secret in GitHub: Settings → Secrets and variables → Actions → New repository secret")
        return 0

    if DATA_PATH.exists():
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    else:
        data = {"version": 1, "videos": [], "daily": [], "subs": [], "rising": []}

    prev_videos = data.get("videos") or []
    now_kst = datetime.now(KST).replace(microsecond=0)

    try:
        items = fetch_most_popular(api_key)
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", "replace")[:800]
        except Exception:
            pass
        print(f"[error] YouTube API HTTP {e.code}: {body}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"[error] YouTube API request failed: {e}", file=sys.stderr)
        return 1

    if not items:
        print("[warn] YouTube API returned 0 items; data.json was not changed.")
        return 0

    data["videos"] = build_videos(items, prev_videos, now_kst)
    data["updated_at"] = now_kst.isoformat()
    data["api_updated_at"] = now_kst.isoformat()  # API 갱신 성공 표시(사이트 상단 배지용)
    data.setdefault("version", 1)
    data.setdefault("snapshot_date", now_kst.strftime("%Y-%m-%d"))

    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    top = data["videos"][0] if data["videos"] else {}
    print(f"[ok] data.json updated at {data['updated_at']} — {len(data['videos'])} videos (top: {top.get('name', '-')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
