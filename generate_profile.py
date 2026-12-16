import base64
import json
import os
import subprocess
import urllib.request
from datetime import datetime, timezone

USERNAME = os.environ.get("GH_USERNAME", "emadcode")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    login
    bio
    avatarUrl
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    pullRequests { totalCount }
    issues { totalCount }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
            weekday
          }
        }
      }
    }
  }
}
"""


def fetch_graphql():
    if GITHUB_TOKEN:
        payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=payload,
            headers={
                "Authorization": f"Bearer {GITHUB_TOKEN}",
                "Content-Type": "application/json",
                "User-Agent": "emadcode-profile-generator",
            },
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))["data"]["user"]
    out = subprocess.check_output(
        ["gh", "api", "graphql", "-F", f"login={USERNAME}", "-f", f"query={GRAPHQL_QUERY}"],
        text=True,
        encoding="utf-8",
    )
    return json.loads(out)["data"]["user"]


def fetch_avatar_data_uri(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
            ctype = resp.headers.get("Content-Type", "image/jpeg").split(";")[0].strip()
            b64 = base64.b64encode(raw).decode("ascii")
            return f"data:{ctype};base64,{b64}"
    except Exception:
        return ""


def compute_streak(weeks):
    days = [d for w in weeks for d in w.get("contributionDays", [])]
    days.sort(key=lambda x: x["date"])
    if not days:
        return 0, set()
    streak = 0
    streak_dates = set()
    idx = len(days) - 1
    if days[idx]["contributionCount"] == 0 and idx > 0 and days[idx - 1]["contributionCount"] > 0:
        idx -= 1
    while idx >= 0 and days[idx]["contributionCount"] > 0:
        streak += 1
        streak_dates.add(days[idx]["date"])
        idx -= 1
    # Also find the busiest month/week window to highlight like the video
    best_week_idx = max(range(len(weeks)), key=lambda i: sum(d.get("contributionCount", 0) for d in weeks[i].get("contributionDays", [])), default=-1)
    return streak, best_week_idx


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def render_tech_icon(key, x, y):
    """Crisp SVG vector icons matching the video's top tech row."""
    if key == "JavaScript":
        return (
            f'<rect x="{x}" y="{y}" width="38" height="38" rx="4" fill="#f7df1e"/>'
            f'<text x="{x+34}" y="{y+33}" text-anchor="end" fill="#000" font-family="ui-monospace,monospace" font-size="16" font-weight="900">JS</text>'
        )
    if key == "TypeScript":
        return (
            f'<rect x="{x}" y="{y}" width="38" height="38" rx="4" fill="#3178c6"/>'
            f'<text x="{x+34}" y="{y+33}" text-anchor="end" fill="#fff" font-family="ui-monospace,monospace" font-size="16" font-weight="900">TS</text>'
        )
    if key == "React":
        cx, cy = x + 19, y + 19
        return (
            f'<ellipse cx="{cx}" cy="{cy}" rx="17" ry="7" fill="none" stroke="#61dafb" stroke-width="2"/>'
            f'<ellipse cx="{cx}" cy="{cy}" rx="17" ry="7" fill="none" stroke="#61dafb" stroke-width="2" transform="rotate(60 {cx} {cy})"/>'
            f'<ellipse cx="{cx}" cy="{cy}" rx="17" ry="7" fill="none" stroke="#61dafb" stroke-width="2" transform="rotate(120 {cx} {cy})"/>'
            f'<circle cx="{cx}" cy="{cy}" r="3.2" fill="#61dafb"/>'
        )
    if key == "Next.js":
        cx, cy = x + 19, y + 19
        return (
            f'<circle cx="{cx}" cy="{cy}" r="18" fill="#111" stroke="#fff" stroke-width="1.5"/>'
            f'<text x="{cx}" y="{cy+6}" text-anchor="middle" fill="#fff" font-family="ui-monospace,monospace" font-size="18" font-weight="800">N</text>'
        )
    if key == "Node.js":
        cx, cy = x + 19, y + 19
        return (
            f'<polygon points="{cx},{y+2} {x+35},{y+10} {x+35},{y+28} {cx},{y+36} {x+3},{y+28} {x+3},{y+10}" fill="none" stroke="#68a063" stroke-width="2.5"/>'
            f'<text x="{cx}" y="{cy+5}" text-anchor="middle" fill="#68a063" font-family="ui-monospace,monospace" font-size="13" font-weight="800">JS</text>'
        )
    if key == "Python":
        return (
            f'<rect x="{x+4}" y="{y+3}" width="18" height="16" rx="6" fill="#3776ab"/>'
            f'<rect x="{x+16}" y="{y+19}" width="18" height="16" rx="6" fill="#ffd43b"/>'
            f'<circle cx="{x+10}" cy="{y+9}" r="2" fill="#fff"/>'
            f'<circle cx="{x+28}" cy="{y+29}" r="2" fill="#111"/>'
        )
    if key == "HTML5":
        return (
            f'<polygon points="{x+5},{y+3} {x+33},{y+3} {x+30},{y+32} {x+19},{y+36} {x+8},{y+32}" fill="#e34f26"/>'
            f'<text x="{x+19}" y="{y+25}" text-anchor="middle" fill="#fff" font-family="ui-monospace,monospace" font-size="15" font-weight="900">5</text>'
        )
    if key == "CSS3":
        return (
            f'<polygon points="{x+5},{y+3} {x+33},{y+3} {x+30},{y+32} {x+19},{y+36} {x+8},{y+32}" fill="#1572b6"/>'
            f'<text x="{x+19}" y="{y+25}" text-anchor="middle" fill="#fff" font-family="ui-monospace,monospace" font-size="15" font-weight="900">3</text>'
        )
    if key == "Vite":
        return (
            f'<polygon points="{x+22},{y+2} {x+8},{y+21} {x+18},{y+21} {x+14},{y+36} {x+31},{y+16} {x+20},{y+16}" fill="#a855f7" stroke="#facc15" stroke-width="1.2"/>'
        )
    return (
        f'<rect x="{x+2}" y="{y+2}" width="34" height="34" rx="8" fill="#18181b" stroke="#3f3f46"/>'
        f'<text x="{x+19}" y="{y+24}" text-anchor="middle" fill="#fff" font-family="ui-monospace,monospace" font-size="12">{esc(key[:3])}</text>'
    )


def build_svg(user):
    name = user.get("name") or USERNAME
    bio = user.get("bio") or "Web development"
    avatar_uri = fetch_avatar_data_uri(user.get("avatarUrl") or f"https://avatars.githubusercontent.com/{USERNAME}")

    repos_nodes = (user.get("repositories") or {}).get("nodes") or []
    repos_cnt = int((user.get("repositories") or {}).get("totalCount") or len(repos_nodes))
    stars_cnt = sum(int(r.get("stargazerCount") or 0) for r in repos_nodes)
    prs_cnt = int((user.get("pullRequests") or {}).get("totalCount") or 0)
    issues_cnt = int((user.get("issues") or {}).get("totalCount") or 0)
    cc = user.get("contributionsCollection") or {}
    commits_cnt = int(cc.get("totalCommitContributions") or 0) + int(cc.get("restrictedContributionsCount") or 0)

    cal = cc.get("contributionCalendar") or {}
    year_contribs = int(cal.get("totalContributions") or 0)
    weeks = cal.get("weeks") or []
    streak_days, best_week_idx = compute_streak(weeks)

    lang_sizes = {}
    for r in repos_nodes:
        for edge in ((r.get("languages") or {}).get("edges") or []):
            lname = (edge.get("node") or {}).get("name")
            sz = int(edge.get("size") or 0)
            if lname and sz > 0:
                lang_sizes[lname] = lang_sizes.get(lname, 0) + sz
    tot_sz = sum(lang_sizes.values()) or 1
    top_langs = sorted(lang_sizes.items(), key=lambda x: x[1], reverse=True)[:5]
    # Exact video palette: crimson, off-white/rose, dark-red, mid-red, muted gray
    lang_palette = ["#ef4444", "#f5f5f5", "#dc2626", "#991b1b", "#52525b"]
    lang_entries = []
    for idx, (ln, sz) in enumerate(top_langs):
        pct = round((sz / tot_sz) * 100, 1)
        lang_entries.append((ln, pct, lang_palette[idx % len(lang_palette)]))

    waffle_colors = []
    for _, pct, col in lang_entries:
        cells = max(1, round(pct))
        waffle_colors.extend([col] * cells)
    waffle_colors = (waffle_colors + ["#27272a"] * 100)[:100]

    tech_items = ["JavaScript", "TypeScript", "React", "Next.js", "Node.js", "Python", "HTML5", "CSS3", "Vite"]

    W, H = 960, 610
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{esc(name)} GitHub Profile">',
        '<defs>',
        '  <clipPath id="avClip"><rect x="36" y="22" width="70" height="70" rx="10"/></clipPath>',
        '  <style>',
        '    .px { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }',
        '    @keyframes pulseDot { 0%, 100% { opacity: 1; } 50% { opacity: 0.45; } }',
        '    .blink { animation: pulseDot 2.2s ease-in-out infinite; }',
        '  </style>',
        '</defs>',
        f'<rect width="{W}" height="{H}" fill="#000000"/>',
    ]

    # Top Profile Header (User's GitHub Avatar + Name)
    parts.append('<rect x="34" y="20" width="74" height="74" rx="12" fill="#09090b" stroke="#ef4444" stroke-width="2"/>')
    if avatar_uri:
        parts.append(f'<image href="{avatar_uri}" x="36" y="22" width="70" height="70" clip-path="url(#avClip)" preserveAspectRatio="xMidYMid slice"/>')
    parts.append(f'<text x="126" y="50" class="px" fill="#ffffff" font-size="22" font-weight="700">{esc(name)}</text>')
    parts.append(f'<text x="126" y="72" class="px" fill="#ef4444" font-size="13" font-weight="600">@{esc(USERNAME)}  •  {esc(bio)}</text>')
    parts.append('<text x="126" y="90" class="px" fill="#52525b" font-size="11">github.com/' + esc(USERNAME) + '</text>')

    # Tech Stack Icon Row (matching the video's clean icons)
    for idx, tname in enumerate(tech_items):
        tx = 46 + idx * 98
        ty = 116
        parts.append(render_tech_icon(tname, tx + 16, ty))
        parts.append(f'<text x="{tx + 35}" y="{ty + 54}" text-anchor="middle" class="px" fill="#a1a1aa" font-size="11">{esc(tname)}</text>')

    # Left: ■ stats
    parts.append('<rect x="36" y="206" width="10" height="10" rx="1.5" fill="#ef4444" class="blink"/>')
    parts.append('<text x="54" y="216" class="px" fill="#a1a1aa" font-size="15" font-weight="700">stats</text>')

    stats_items = [
        ("commits", commits_cnt),
        ("PRs", prs_cnt),
        ("issues", issues_cnt),
        ("stars", stars_cnt),
        ("repos", repos_cnt),
    ]
    max_val = max([v for _, v in stats_items] + [1])
    bar_base_y = 376
    max_segs = 14
    seg_h = 8
    seg_gap = 2
    bar_w = 58
    for i, (label, val) in enumerate(stats_items):
        bx = 44 + i * 94
        ratio = (val / max_val) ** 0.42 if val > 0 else 0.08
        segs = max(2 if val > 0 else 1, min(max_segs, round(ratio * max_segs)))
        top_y = bar_base_y - segs * (seg_h + seg_gap)
        parts.append(f'<text x="{bx + bar_w / 2}" y="{top_y - 8}" text-anchor="middle" class="px" fill="#ffffff" font-size="14" font-weight="700">{val:,}</text>')
        for s_idx in range(segs):
            sy_pos = bar_base_y - (s_idx + 1) * (seg_h + seg_gap)
            if s_idx == segs - 1:
                col = "#f87171"
            elif s_idx >= segs - 4:
                col = "#ef4444"
            elif s_idx >= segs // 2:
                col = "#dc2626"
            else:
                col = "#991b1b"
            parts.append(f'<rect x="{bx}" y="{sy_pos}" width="{bar_w}" height="{seg_h}" rx="1.5" fill="{col}"/>')
        parts.append(f'<text x="{bx + bar_w / 2}" y="{bar_base_y + 18}" text-anchor="middle" class="px" fill="#71717a" font-size="12">{esc(label)}</text>')

    # Right: ■ languages (10x10 Pixel Waffle Grid)
    parts.append('<rect x="556" y="206" width="10" height="10" rx="1.5" fill="#ef4444" class="blink"/>')
    parts.append('<text x="574" y="216" class="px" fill="#a1a1aa" font-size="15" font-weight="700">languages</text>')

    wx0, wy0 = 556, 236
    cell_sz, cell_gap = 13, 3
    for idx, col in enumerate(waffle_colors):
        r_idx = idx // 10
        c_idx = idx % 10
        cx = wx0 + c_idx * (cell_sz + cell_gap)
        cy = wy0 + r_idx * (cell_sz + cell_gap)
        parts.append(f'<rect x="{cx}" y="{cy}" width="{cell_sz}" height="{cell_sz}" rx="1.5" fill="{col}"/>')

    lx = 732
    ly0 = 252
    for i, (ln, pct, col) in enumerate(lang_entries):
        ly = ly0 + i * 28
        parts.append(f'<rect x="{lx}" y="{ly - 10}" width="10" height="10" rx="1.5" fill="{col}"/>')
        parts.append(f'<text x="{lx + 18}" y="{ly}" class="px" fill="#e4e4e7" font-size="13">{esc(ln)}</text>')
        parts.append(f'<text x="924" y="{ly}" text-anchor="end" class="px" fill="#71717a" font-size="13">{pct:.1f}%</text>')

    # Bottom: ■ streak (Heatmap + Glowing Active Week Box)
    parts.append('<rect x="36" y="428" width="10" height="10" rx="1.5" fill="#ef4444" class="blink"/>')
    parts.append('<text x="54" y="438" class="px" fill="#a1a1aa" font-size="15" font-weight="700">streak</text>')

    for d_idx, d_lbl in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        parts.append(f'<text x="36" y="{480 + d_idx * 14}" class="px" fill="#52525b" font-size="10">{d_lbl}</text>')

    show_weeks = weeks[-46:] if len(weeks) > 46 else weeks
    hm_x0, hm_y0 = 70, 470
    hm_sz, hm_gap = 11, 3
    seen_months = set()
    month_names = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    offset = max(0, len(weeks) - len(show_weeks))
    for w_idx, w in enumerate(show_weeks):
        wx = hm_x0 + w_idx * (hm_sz + hm_gap)
        days = w.get("contributionDays") or []
        if days:
            try:
                m_num = int(days[0]["date"].split("-")[1])
                m_key = days[0]["date"][:7]
                if m_key not in seen_months and w_idx < len(show_weeks) - 2:
                    seen_months.add(m_key)
                    parts.append(f'<text x="{wx}" y="460" class="px" fill="#71717a" font-size="10">{month_names[m_num]}</text>')
            except Exception:
                pass
        for d in days:
            cnt = int(d.get("contributionCount") or 0)
            wd = int(d.get("weekday") or 0)
            wy = hm_y0 + wd * (hm_sz + hm_gap)
            if cnt == 0:
                c = "#16161a"
            elif cnt <= 2:
                c = "#7f1d1d"
            elif cnt <= 5:
                c = "#b91c1c"
            elif cnt <= 10:
                c = "#ef4444"
            else:
                c = "#f87171"
            parts.append(f'<rect x="{wx}" y="{wy}" width="{hm_sz}" height="{hm_sz}" rx="1.5" fill="{c}"/>')

    # Highlight box around busiest streak cluster (like the glowing red frame in the video)
    if best_week_idx >= offset:
        hw_idx = max(0, min(len(show_weeks) - 5, best_week_idx - offset - 2))
        hx = hm_x0 + hw_idx * (hm_sz + hm_gap) - 3
        hy = hm_y0 - 3
        hw = 5 * (hm_sz + hm_gap) + 3
        hh = 7 * (hm_sz + hm_gap) + 3
        parts.append(f'<rect x="{hx}" y="{hy}" width="{hw}" height="{hh}" rx="3" fill="none" stroke="#f87171" stroke-width="1.5"/>')

    # Right summary for streak
    parts.append(f'<text x="742" y="498" class="px" fill="#ef4444" font-size="22" font-weight="800">{year_contribs:,}</text>')
    parts.append('<text x="742" y="516" class="px" fill="#71717a" font-size="11">contributions this year</text>')
    parts.append(f'<text x="742" y="548" class="px" fill="#ffffff" font-size="18" font-weight="700">{streak_days} days</text>')
    parts.append('<text x="742" y="564" class="px" fill="#71717a" font-size="11">current streak</text>')

    parts.append(f'<text x="926" y="596" text-anchor="end" class="px" fill="#27272a" font-size="9">Updated {datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}</text>')
    parts.append('</svg>')
    return "\n".join(parts)


if __name__ == "__main__":
    user_data = fetch_graphql()
    svg_out = build_svg(user_data)
    with open("profile-dashboard.svg", "w", encoding="utf-8") as f:
        f.write(svg_out)
    print("Generated exact video-style profile-dashboard.svg!")
