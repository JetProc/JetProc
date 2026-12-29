#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import re
import sys
from html import escape
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import profile_art as art

API_ROOT = "https://api.github.com"
START_MARKER = "<!-- merged-contributions:start -->"
END_MARKER = "<!-- merged-contributions:end -->"
PROFILE = {"word": "JETPROC", "name": "Soonjae Kwoun", "role": "Product / Frontend Engineer"}

# Reviewed classifications are explicit: a repository can contain both code and docs PRs.
# Open PRs in this catalog are NOT published until the API confirms merged_at.
# Add a category here after reviewing a newly discovered contribution; unknown PRs
# are reported, not silently classified or mixed with team/educational projects.
# Both dicts are in display order, most important first: place new entries by impact, not date.
CATEGORIES = {"web": "Web Libraries", "document": "Document Tools", "ai": "AI & Backend", "docs": "Docs"}
CONTRIBUTIONS = {
    "https://github.com/radix-ui/primitives/pull/4461": (
        "web", "RovingFocusGroup에서 방향키 연속 입력 시 포커스가 잘못 이동하는 문제 수정"
    ),
    "https://github.com/toss/es-toolkit/pull/1726": (
        "web", "isNumber 판별 기준을 다른 타입 가드와 일치하도록 수정"
    ),
    "https://github.com/toss/react-simplikit/pull/473": (
        "web", "useLongPress의 unmount 이후 콜백 실행 방지 및 회귀 테스트 추가"
    ),
    "https://github.com/TanStack/query/pull/10885": (
        "web", "Svelte createQuery의 query별 persister 타입 추론 보완"
    ),
    "https://github.com/lodash/lodash/pull/6213": (
        "web", "배열로 감싼 prototype 경로의 omit, unset 회귀 테스트 추가"
    ),
    "https://github.com/akan-team/akanjs/pull/15": (
        "web", "무한 스크롤 중복 요청 수정"
    ),
    "https://github.com/akan-team/akanjs/pull/16": (
        "web", "파일 미리보기 URL 경로 오류 수정"
    ),
    "https://github.com/chrisryugj/kordoc/pull/483": (
        "document", "HWPX 생성 시 마크다운의 HTML 문자 참조가 그대로 출력되는 문제 수정"
    ),
    "https://github.com/chrisryugj/kordoc/pull/480": (
        "document", "양식을 다시 채울 때 천 단위 쉼표 뒤에 이전 금액이 남는 문제 수정"
    ),
    "https://github.com/chrisryugj/kordoc/pull/482": (
        "document", "엑셀 명단으로 양식을 채울 때 링크와 금액에 마크다운 기호가 섞이는 문제 수정"
    ),
    "https://github.com/pblsketch/ieumoffice/pull/1175": (
        "document", "스프레드시트 내부 링크 클릭 시 대상 셀이 선택되지 않는 문제 수정"
    ),
    "https://github.com/hanyeol/model-compose/pull/200": (
        "ai", "모델 메모리 확보 대기가 예정보다 일찍 타임아웃되는 문제 수정"
    ),
    "https://github.com/hanyeol/model-compose/pull/201": (
        "ai", "FAISS 벡터 저장소의 설치 및 실행 오류 수정"
    ),
    "https://github.com/hanyeol/model-compose/pull/202": (
        "ai", "Qwen-VL, InternVL 모델 실행에 필요한 torchvision 설치 누락 수정"
    ),
    "https://github.com/hanyeol/model-compose/pull/182": (
        "ai", "FFmpeg 버전별 옵션 차이로 인한 프레임 추출 실패 수정"
    ),
    "https://github.com/hanyeol/model-compose/pull/183": (
        "ai", "HTTP 트리거와 콜백의 422 오류 및 쿼리 파라미터 처리 수정"
    ),
    "https://github.com/reactjs/ko.react.dev/pull/1525": (
        "docs", "테스트 도구 지원 중단 안내 한국어 번역"
    ),
    "https://github.com/lodash/lodash/pull/6196": (
        "docs", "기여 가이드 링크 오류 수정"
    ),
    "https://github.com/toss/overlay-kit/pull/229": (
        "docs", "컨텍스트 접근을 위한 OverlayProvider 배치 안내 보완"
    ),
}


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    try:
        value = int(raw) if raw else default
        return value if value > 0 else default
    except ValueError:
        return default


def split_csv(value: str | None) -> set[str]:
    return {part.strip().lower() for part in (value or "").split(",") if part.strip()}


def request_json(url: str, token: str | None = None) -> dict[str, Any]:
    # Never forward a token to a URL supplied by an unexpected API response.
    if not url.startswith(f"{API_ROOT}/"):
        raise RuntimeError("Refusing a non-GitHub API URL.")
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "JetProc-profile-readme-updater",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with urlopen(Request(url, headers=headers), timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raise RuntimeError(f"GitHub API request failed: HTTP {error.code}") from error
    except URLError as error:
        raise RuntimeError(f"GitHub API request failed: {error.reason}") from error
    if not isinstance(payload, dict):
        raise RuntimeError("Unexpected GitHub API response shape.")
    return payload


def search_merged_pull_requests(
    username: str,
    excluded_owners: set[str],
    fetch_limit: int,
    token: str | None,
    excluded_repos: set[str] | None = None,
) -> list[dict[str, Any]]:
    exclusions = " ".join(f"-user:{owner}" for owner in sorted(excluded_owners))
    repo_exclusions = " ".join(f"-repo:{repo}" for repo in sorted(excluded_repos or set()))
    query = f"is:pr is:merged author:{username} archived:false {exclusions} {repo_exclusions}".strip()
    params = urlencode({"q": query, "sort": "updated", "order": "desc", "per_page": min(fetch_limit, 100)})
    payload = request_json(f"{API_ROOT}/search/issues?{params}", token)
    items = payload.get("items")
    if payload.get("incomplete_results") or not isinstance(items, list):
        raise RuntimeError("Incomplete contribution search; preserving README.")
    # Do not silently drop older reviewed rows when the one-page search becomes full.
    if payload.get("total_count", len(items)) > len(items):
        raise RuntimeError("Contribution search needs pagination; preserving README.")
    return items


def load_pull_request_details(item: dict[str, Any], token: str | None) -> dict[str, Any] | None:
    api_url = (item.get("pull_request") or {}).get("url")
    return request_json(api_url, token) if api_url else None


def normalize_pull_requests(
    items: list[dict[str, Any]],
    username: str,
    excluded_owners: set[str],
    max_items: int,
    token: str | None,
    excluded_repos: set[str] | None = None,
) -> list[dict[str, str]]:
    seen_urls: set[str] = set()
    rows: list[dict[str, str]] = []
    for item in items:
        details = load_pull_request_details(item, token)
        if not details or not details.get("merged_at"):
            continue
        if (details.get("user") or {}).get("login", "").lower() != username.lower():
            continue
        repo = ((details.get("base") or {}).get("repo") or {})
        full_name = repo.get("full_name")
        repo_url = repo.get("html_url")
        if not full_name or not repo_url:
            continue
        owner = full_name.split("/", 1)[0].lower()
        if owner == username.lower() or owner in excluded_owners:
            continue
        if full_name.lower() in (excluded_repos or set()) or repo.get("private") or repo.get("archived"):
            continue
        url = details.get("html_url")
        if not url or url in seen_urls:
            continue
        reviewed = CONTRIBUTIONS.get(url)
        if not reviewed:
            print(f"Unclassified contribution, review before publishing: {url}", file=sys.stderr)
            continue
        category, summary = reviewed
        seen_urls.add(url)
        rows.append({
            "merged_at": details["merged_at"], "repo": full_name, "repo_url": repo_url,
            "number": str(details.get("number") or item.get("number") or ""),
            "title": details.get("title") or item.get("title") or "Merged pull request",
            "url": url, "category": category, "summary": summary,
            "stars": repo.get("stargazers_count") or 0, "avatar": (repo.get("owner") or {}).get("avatar_url") or "",
        })
    rows.sort(key=lambda row: (row["merged_at"], row["url"]), reverse=True)
    return rows[:max_items]


def group_by_repo(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    repos: dict[str, dict[str, Any]] = {}
    for row in rows:
        repo = repos.setdefault(row["repo"], {
            "name": row["repo"], "url": row["repo_url"], "stars": row["stars"], "avatar": row["avatar"],
            "categories": [], "rows": [],
        })
        repo["categories"].append(row["category"])
        repo["rows"].append(row)
    return sorted(repos.values(), key=lambda repo: (-repo["stars"], repo["name"]))


def asset_name(repo_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", repo_name.lower()).strip("-")


def picture(name: str, alt: str, width: str) -> str:
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{name}-dark.svg">'
            f'<img src="assets/{name}-light.svg" width="{width}" alt="{escape(alt)}"></picture>')


def render_rows(rows: list[dict[str, Any]], username: str = "JetProc") -> str:
    repos = group_by_repo(rows)
    lines = []
    for index, row in enumerate(art.logo_rows(repos)):
        width = f"{100 * art.ROW_WIDTHS[index > 0] / art.WIDTH:.1f}%"
        lines.append("".join(
            f'<a href="{repo["url"]}/pulls?q=is%3Apr+is%3Amerged+author%3A{username}" title="{escape(art.display_name(repo["name"]))}: {len(repo["rows"])} merged PR{"s" if len(repo["rows"]) > 1 else ""}">'
            + picture("oss-" + asset_name(repo["name"]), f'{repo["name"]}, 스타 {art.format_stars(repo["stars"])}, 병합된 PR {len(repo["rows"])}개', width)
            + "</a>" for repo, _ in row))
    return ('<p align="center">\n' + "<br>\n".join(lines) + "<br>\n"
            + picture("oss-legend", "점 하나는 병합된 PR 하나", str(art.LEGEND_WIDTH)) + "\n</p>\n\n<details>\n"
            "<summary>See more</summary>\n<br>\n\n" + render_table(rows) + "\n\n</details>")


def render_table(rows: list[dict[str, Any]]) -> str:
    """One table, so columns line up across categories. Raw HTML because Markdown tables have no colspan."""
    position = {url: index for index, url in enumerate(CONTRIBUTIONS)}
    lines = ["<table>"]
    for category, title in CATEGORIES.items():
        members = sorted((row for row in rows if row["category"] == category), key=lambda row: position[row["url"]])
        if members:
            lines.append(f'<tr><th colspan="2" align="left">{escape(title)}</th></tr>')
        lines += [f'<tr><td><a href="{row["repo_url"]}">{escape(art.display_name(row["repo"]))}</a></td>'
                  f'<td>{escape(row["summary"])} <a href="{row["url"]}">#{row["number"]}</a></td></tr>' for row in members]
    return "\n".join(lines + ["</table>"])


def fetch_bytes(url: str) -> bytes:
    if not url.startswith(("https://github.com/", "https://avatars.githubusercontent.com/")):
        raise RuntimeError("Refusing an unexpected asset URL.")
    try:
        with urlopen(Request(url, headers={"User-Agent": "JetProc-profile-readme-updater"}), timeout=20) as response:
            return response.read()
    except (HTTPError, URLError) as error:
        raise RuntimeError(f"Asset request failed: {error}") from error


def build_assets(rows: list[dict[str, Any]], username: str, assets: Path) -> dict[Path, str]:
    """Return every generated SVG so nothing is written unless all of them could be drawn."""
    total, days = art.parse_contributions(fetch_bytes(f"https://github.com/users/{username}/contributions").decode("utf-8"))
    files = {assets / f"header-{theme}.svg": art.contribution_lettering(total, days, theme=theme, **PROFILE) for theme in art.THEMES}
    files |= {assets / f"oss-legend-{theme}.svg": art.dot_legend(theme) for theme in art.THEMES}
    for index, row in enumerate(art.logo_rows(group_by_repo(rows))):
        height = art.row_height(row)
        for repo, offset in row:
            cached = assets / "avatars" / asset_name(repo["name"].split("/")[0])
            if not cached.exists():
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.write_bytes(fetch_bytes(repo["avatar"] + ("&" if "?" in repo["avatar"] else "?") + "s=160"))
            for theme in art.THEMES:
                files[assets / f'oss-{asset_name(repo["name"])}-{theme}.svg'] = art.repository_logo(
                    repo, offset, art.ROW_WIDTHS[index > 0], height, cached.read_bytes(), theme)
    return files


def replace_marker_block(readme: str, rendered: str) -> str:
    if readme.count(START_MARKER) != 1 or readme.count(END_MARKER) != 1:
        raise RuntimeError("README must contain exactly one contribution marker pair.")
    start = readme.index(START_MARKER)
    end = readme.index(END_MARKER)
    if start >= end:
        raise RuntimeError("Contribution markers are out of order.")
    # Slicing preserves all surrounding content and treats backslashes literally.
    return readme[:start] + f"{START_MARKER}\n{rendered}\n{END_MARKER}" + readme[end + len(END_MARKER):]


def main() -> int:
    username = os.environ.get("GITHUB_USERNAME")
    if not username:
        raise RuntimeError("GITHUB_USERNAME is required.")
    path = Path(os.environ.get("README_PATH", "README.md"))
    readme = path.read_text(encoding="utf-8")
    replace_marker_block(readme, "")  # Validate boundaries before requesting data.
    max_items = env_int("MAX_ITEMS", 12)
    excluded_owners = split_csv(os.environ.get("EXCLUDED_OWNERS")) | {username.lower()}
    excluded_repos = split_csv(os.environ.get("EXCLUDED_REPOS"))
    token = os.environ.get("CONTRIBUTIONS_TOKEN") or os.environ.get("GITHUB_TOKEN")
    items = search_merged_pull_requests(
        username, excluded_owners, env_int("FETCH_LIMIT", max(max_items * 4, 40)), token, excluded_repos
    )
    rows = normalize_pull_requests(items, username, excluded_owners, max_items, token, excluded_repos)
    if not rows:
        raise RuntimeError("No verified categorized contributions; preserving README.")
    updated = replace_marker_block(readme, render_rows(rows, username))
    for file, content in build_assets(rows, username, path.parent / "assets").items():
        file.write_text(content, encoding="utf-8")
    if updated != readme:
        path.write_text(updated, encoding="utf-8")
    print(f"Verified {len(rows)} merged contribution(s) in {path}.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(error, file=sys.stderr)
        raise SystemExit(1)
