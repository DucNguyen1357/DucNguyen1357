#!/usr/bin/env python3
"""Tạo thẻ profile kiểu neofetch (assets/card-dark.svg & assets/card-light.svg).

Chỉ dùng thư viện chuẩn của Python.
- Khi có mạng & GITHUB_TOKEN (trong GitHub Actions): cập nhật số liệu mới và lưu cache.
- Khi offline / lỗi API: tự động dùng cache trong assets/stats.json.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import pathlib
import time
import urllib.error
import urllib.request
from typing import Any

# ── Cấu hình cá nhân (sửa tại đây) ─────────────────────────────────────────
USER = "DucNguyen1357"
CODING_SINCE = 2019

INFO = [
    ("title", "DucNguyen1357@github"),
    ("OS", "Windows · Android · Linux"),
    ("Host", "Game · Newbie Dev · Batch · Python · Freelancer"),
    ("Uptime", "{uptime}"),
    ("Kernel", "Utilities · Frontend · Tools"),
    ("IDE", "VS Code + Claude Code + Google Gemini"),
    ("blank", None),
    ("Lang.Daily", "AutoIT, Python, Batch script"),
    ("Lang.Other", "Java, C#, PHP"),
    ("Hobbies", "Battling with software to understand hardware."),
    ("blank", None),
    ("section", "Contact"),
    ("Email", "contact.ducnguyenwork@gmail.com"),
    ("Web", "ducnguyen.xyz/ducnguyentech"),
    ("blank", None),
    ("section", "GitHub Stats"),
    ("stats1", None),
    ("stats2", None),
    ("loc", None),
]

THEMES: dict[str, dict[str, Any]] = {
    "dark": {
        "bg": "#0d1117", "border": "#30363d", "fg": "#c9d1d9",
        "key": "#ffa657", "val": "#a5d6ff", "dim": "#6e7681",
        "acc": "#d2a8ff", "ok": "#3fb950", "add": "#3fb950",
        "rm": "#f85149", "art_dim": 1.0, "frame": None,
    },
    "light": {
        "bg": "#ffffff", "border": "#d0d7de", "fg": "#24292f",
        "key": "#953800", "val": "#0a3069", "dim": "#8c959f",
        "acc": "#8250df", "ok": "#1a7f37", "add": "#1a7f37",
        "rm": "#cf222e", "art_dim": 1.0, "frame": "#0d1117",
    },
}

# Đường dẫn thư mục
ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
CACHE_STATS = ASSETS / "stats.json"
CACHE_LOC = ASSETS / "loc.json"
AVATAR_JSON = ASSETS / "avatar.json"

# Thông số bố cục SVG
FS, LH, CW = 14.5, 19.5, 8.7  # Cỡ chữ, chiều cao dòng, chiều rộng ký tự
TOP, PAD = 34, 26
INFO_COLS = 60

DEFAULT_STATS = {
    "repos": 0, "contributed": 0, "stars": 0,
    "followers": 0, "commits": 0, "loc_add": 0, "loc_del": 0,
}


# ── Giao tiếp GitHub API ───────────────────────────────────────────────────
def api_request(method: str, url: str, body: dict | None = None) -> tuple[int, Any]:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    data = json.dumps(body).encode("utf-8") if body else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "profile-card-builder")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return resp.status, (json.loads(raw) if raw else None)


def gh_get(path: str) -> Any:
    return api_request("GET", f"https://api.github.com{path}")[1]


def gh_graphql(query: str, **variables: Any) -> dict:
    _, res = api_request("POST", "https://api.github.com/graphql",
                         {"query": query, "variables": variables})
    if res.get("errors"):
        raise RuntimeError(res["errors"])
    return res["data"]


def get_own_repos() -> list[dict]:
    repos, page = [], 1
    while True:
        batch = gh_get(f"/users/{USER}/repos?per_page=100&type=owner&page={page}")
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return repos


def get_contributed_repos() -> tuple[list[str], int]:
    query = """
    query($login: String!, $after: String) {
      user(login: $login) {
        repositoriesContributedTo(
          first: 100, after: $after, includeUserRepositories: false,
          contributionTypes: [COMMIT, PULL_REQUEST, REPOSITORY]
        ) {
          totalCount
          pageInfo { hasNextPage endCursor }
          nodes { nameWithOwner }
        }
      }
    }"""
    names, after, total = [], None, 0
    while True:
        data = gh_graphql(query, login=USER, after=after)["user"]["repositoriesContributedTo"]
        total = data["totalCount"]
        names.extend(node["nameWithOwner"] for node in data["nodes"])
        if not data["pageInfo"]["hasNextPage"]:
            break
        after = data["pageInfo"]["endCursor"]
    return names, total


def update_loc_cache(repo_names: list[str], cache: dict[str, dict[str, int]]) -> dict[str, dict[str, int]]:
    pending = list(repo_names)
    for attempt in range(5):
        still_pending = []
        for name in pending:
            try:
                status, data = api_request("GET", f"https://api.github.com/repos/{name}/stats/contributors")
            except urllib.error.HTTPError as err:
                print(f"  [bỏ qua] {name}: HTTP {err.code}")
                continue
            if status == 202 or not isinstance(data, list):
                still_pending.append(name)
                continue

            me = next(
                (c for c in data if c.get("author") and c["author"]["login"].lower() == USER.lower()),
                None,
            )
            if me:
                cache[name] = {
                    "add": sum(w["a"] for w in me["weeks"]),
                    "del": sum(w["d"] for w in me["weeks"]),
                    "commits": me["total"],
                }
            else:
                cache.pop(name, None)

        pending = still_pending
        if not pending:
            break
        print(f"  đợi GitHub tính {len(pending)} repo (lần {attempt + 1}/5)...")
        time.sleep(15)

    if pending:
        print(f"  giữ nguyên số cache cho {len(pending)} repo chưa sẵn sàng")
    return cache


def load_stats() -> dict[str, int]:
    ASSETS.mkdir(parents=True, exist_ok=True)
    try:
        user = gh_get(f"/users/{USER}")
        repos = get_own_repos()
        own = [r for r in repos if not r.get("fork")]
        contributed, n_contrib = get_contributed_repos()

        repo_names = sorted({r["full_name"] for r in own} | set(contributed))
        loc_cache = json.loads(CACHE_LOC.read_text(encoding="utf-8")) if CACHE_LOC.exists() else {}
        loc_cache = update_loc_cache(repo_names, loc_cache)
        CACHE_LOC.write_text(json.dumps(dict(sorted(loc_cache.items())), indent=1) + "\n", encoding="utf-8")

        stats = {
            "repos": user["public_repos"],
            "contributed": n_contrib,
            "stars": sum(r["stargazers_count"] for r in own),
            "followers": user["followers"],
            "commits": sum(v["commits"] for v in loc_cache.values()),
            "loc_add": sum(v["add"] for v in loc_cache.values()),
            "loc_del": sum(v["del"] for v in loc_cache.values()),
        }
        CACHE_STATS.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
        print("stats: đã lấy trực tiếp từ GitHub", stats)
        return stats
    except Exception as err:  # noqa: BLE001
        if CACHE_STATS.exists():
            stats = json.loads(CACHE_STATS.read_text(encoding="utf-8"))
            print(f"stats: dùng cache ({type(err).__name__}: {err})")
            return stats
        print(f"stats: chưa có cache, dùng số 0 ({type(err).__name__}: {err})")
        return dict(DEFAULT_STATS)


# ── Tiện ích tạo SVG ───────────────────────────────────────────────────────
def esc(text: str) -> str:
    return html.escape(text, quote=False)


def tspan(cls: str, text: str) -> str:
    return f'<tspan class="{cls}">{esc(text)}</tspan>'


def format_field(key: str, value: str | list[tuple[str, str]], width: int) -> str:
    parts = [("val", value)] if isinstance(value, str) else value
    val_len = sum(len(s) for _, s in parts)
    dots = max(width - len(key) - val_len - 3, 1)
    return tspan("key", key) + tspan("dim", ": " + "." * dots + " ") + "".join(tspan(c, s) for c, s in parts)


def format_kv(key: str, value: str | list[tuple[str, str]]) -> str:
    return tspan("dim", ". ") + format_field(key, value, INFO_COLS - 2)


def format_pair(left_item: tuple, right_item: tuple) -> str:
    left_w = (INFO_COLS - 5) // 2
    return (
        tspan("dim", ". ")
        + format_field(*left_item, left_w)
        + tspan("dim", " | ")
        + format_field(*right_item, INFO_COLS - 5 - left_w)
    )


def build_info_lines(stats: dict[str, int], today: dt.date) -> list[str]:
    uptime_str = f"{today.year - CODING_SINCE} years, {today.month - 1} months (since {CODING_SINCE})"
    out = []
    for kind, val in INFO:
        if kind == "title":
            out.append(tspan("acc", val) + tspan("dim", " " + "─" * (INFO_COLS - len(val) - 1)))
        elif kind == "blank":
            out.append("")
        elif kind == "section":
            out.append(tspan("dim", "- ") + tspan("acc", val) + tspan("dim", " " + "─" * (INFO_COLS - len(val) - 3)))
        elif kind == "stats1":
            out.append(format_pair(
                ("Repos", [
                    ("val", str(stats["repos"])), ("dim", " {"),
                    ("key", "Contrib"), ("dim", ": "),
                    ("val", str(stats["contributed"])), ("dim", "}"),
                ]),
                ("Stars", f"{stats['stars']:,}"),
            ))
        elif kind == "stats2":
            out.append(format_pair(
                ("Commits", f"{stats['commits']:,}"),
                ("Followers", f"{stats['followers']:,}"),
            ))
        elif kind == "loc":
            net_loc = stats["loc_add"] - stats["loc_del"]
            out.append(format_kv("Lines of Code", [
                ("val", f"{net_loc:,}"), ("dim", " ( "),
                ("add", f"{stats['loc_add']:,}++"), ("dim", ", "),
                ("rm", f"{stats['loc_del']:,}--"), ("dim", " )"),
            ]))
        else:
            out.append(format_kv(kind, val.format(uptime=uptime_str)))
    return out


def shade_hex(hex_color: str, factor: float) -> str:
    if factor == 1.0:
        return hex_color
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return f"#{int(r * factor):02x}{int(g * factor):02x}{int(b * factor):02x}"


def build_avatar_svg(rows: list, x: float, top: float, dim_factor: float) -> str:
    svg_rows = []
    for i, row in enumerate(rows):
        spans, cur_color, buf = [], None, ""
        for ch, color in row:
            c = shade_hex(color, dim_factor)
            if c != cur_color and buf:
                spans.append(f'<tspan fill="{cur_color}">{esc(buf)}</tspan>')
                buf = ""
            cur_color = c
            buf += ch
        if buf:
            spans.append(f'<tspan fill="{cur_color}">{esc(buf)}</tspan>')
        svg_rows.append(
            f'<text x="{x}" y="{top + i * LH:.1f}" class="art" '
            f'style="animation-delay:{i * 0.04:.2f}s">{"".join(spans)}</text>'
        )
    return "\n".join(svg_rows)


def render_svg(theme_name: str, stats: dict[str, int], rows: list, today: dt.date) -> str:
    c = THEMES[theme_name]
    lines = build_info_lines(stats, today)
    art_cols = len(rows[0]) if rows else 0
    info_x = PAD + art_cols * CW + (28 if art_cols else 0)
    width = int(info_x + INFO_COLS * CW + PAD)
    height = int(TOP + max(len(lines) + 1, len(rows)) * LH)

    info_nodes = [
        f'<text x="{info_x:.0f}" y="{TOP + i * LH:.1f}" class="ln" '
        f'style="animation-delay:{0.3 + i * 0.06:.2f}s">{line}</text>'
        for i, line in enumerate(lines)
    ]
    cur_y = TOP + len(lines) * LH
    cur_delay = 0.3 + len(lines) * 0.06

    frame_svg = ""
    if c.get("frame") and rows:
        fw = art_cols * CW + 20
        fh = len(rows) * LH + 12
        frame_color = c["frame"]
        frame_svg = (
            f'<rect x="{PAD - 10}" y="{TOP - LH + 2:.1f}" width="{fw:.0f}" '
            f'height="{fh:.0f}" rx="8" fill="{frame_color}"/>\n'
        )

    art_svg = build_avatar_svg(rows, PAD, TOP, c["art_dim"])
    info_block = "\n".join(info_nodes)
    prompt_user = USER.lower()

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{esc(USER)} — neofetch-style profile card">
<style>
  text {{ font-family: ui-monospace, SFMono-Regular, 'JetBrains Mono', Consolas, 'Liberation Mono', Menlo, monospace; font-size: {FS}px; fill: {c['fg']}; white-space: pre; }}
  .key {{ fill: {c['key']}; }} .val {{ fill: {c['val']}; }} .dim {{ fill: {c['dim']}; }}
  .acc {{ fill: {c['acc']}; font-weight: 700; }} .ok {{ fill: {c['ok']}; }}
  .add {{ fill: {c['add']}; }} .rm {{ fill: {c['rm']}; }}
  .art {{ font-weight: 700; opacity: 0; animation: fade .5s ease-out forwards; }}
  .ln {{ opacity: 0; animation: in .35s ease-out forwards; }}
  .cur {{ fill: {c['ok']}; animation: blink 1s steps(1) infinite; }}
  @keyframes fade {{ to {{ opacity: 1; }} }}
  @keyframes in {{ from {{ opacity: 0; transform: translateX(-6px); }} to {{ opacity: 1; transform: none; }} }}
  @keyframes blink {{ 50% {{ opacity: 0; }} }}
  @media (prefers-reduced-motion: reduce) {{ .ln, .art {{ animation: none; opacity: 1; }} .cur {{ animation: none; }} }}
</style>
<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="12" fill="{c['bg']}" stroke="{c['border']}"/>
{frame_svg}{art_svg}
{info_block}
<text x="{info_x:.0f}" y="{cur_y:.1f}" class="ln" style="animation-delay:{cur_delay:.2f}s"><tspan class="ok">{esc(prompt_user)}@github</tspan><tspan class="dim">:</tspan><tspan class="val">~</tspan><tspan class="dim">$ </tspan><tspan class="cur">█</tspan><tspan class="dim">   # updated {today.isoformat()}</tspan></text>
</svg>
"""


def main() -> None:
    stats = load_stats()
    rows = json.loads(AVATAR_JSON.read_text(encoding="utf-8")) if AVATAR_JSON.exists() else []
    today = dt.date.today()

    ASSETS.mkdir(parents=True, exist_ok=True)
    for theme in THEMES:
        out_path = ASSETS / f"card-{theme}.svg"
        out_path.write_text(render_svg(theme, stats, rows, today), encoding="utf-8")
        print(f"Đã tạo {out_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
```[cite: 2, 4]
