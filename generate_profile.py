import base64
import json
import os
import subprocess
import urllib.request
from datetime import datetime

USERNAME = os.environ.get("GH_USERNAME", "emadcode")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    login
    bio
    avatarUrl
    followers { totalCount }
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
    days = []
    for w in weeks:
        for d in w.get("contributionDays", []):
            days.append(d)
    days.sort(key=lambda x: x["date"])
    if not days:
        return 0
    streak = 0
    # Count backwards from today (allow today=0 if yesterday>0)
    idx = len(days) - 1
    if days[idx]["contributionCount"] == 0 and idx > 0 and days[idx - 1]["contributionCount"] > 0:
        idx -= 1
    while idx >= 0 and days[idx]["contributionCount"] > 0:
        streak += 1
        idx -= 1
    return streak


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def build_svg(user):
    name = user.get("name") or USERNAME
    bio = user.get("bio") or "Web Developer from Egypt"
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
    streak_days = compute_streak(weeks)

    # Aggregate top 5 languages
    lang_sizes = {}
    for r in repos_nodes:
        for edge in ((r.get("languages") or {}).get("edges") or []):
            lname = (edge.get("node") or {}).get("name")
            sz = int(edge.get("size") or 0)
            if lname and sz > 0:
                lang_sizes[lname] = lang_sizes.get(lname, 0) + sz
    tot_sz = sum(lang_sizes.values()) or 1
    top_langs = sorted(lang_sizes.items(), key=lambda x: x[1], reverse=True)[:5]
    lang_palette = ["#ef4444", "#fca5a5", "#dc2626", "#991b1b", "#52525b"]
    lang_entries = []
    for idx, (ln, sz) in enumerate(top_langs):
        pct = round((sz / tot_sz) * 100, 1)
        lang_entries.append((ln, pct, lang_palette[idx % len(lang_palette)]))

    # Build 10x10 waffle grid cells (100 squares)
    waffle_colors = []
    for ln, pct, col in lang_entries:
        cells = max(1, round(pct))
        waffle_colors.extend([col] * cells)
    waffle_colors = (waffle_colors + ["#18181b"] * 100)[:100]

    # Tech stack badges (matching Emad's stack)
    tech_stack = [
        ("JS", "#eab308", "#000000", "JavaScript"),
        ("TS", "#3b82f6", "#ffffff", "TypeScript"),
        ("⚛", "#0ea5e9", "#ffffff", "React"),
        ("N", "#18181b", "#ffffff", "Next.js"),
        ("JS", "#22c55e", "#000000", "Node.js"),
        ("🐍", "#2563eb", "#facc15", "Python"),
        ("H5", "#f97316", "#ffffff", "HTML5"),
        ("C3", "#0284c7", "#ffffff", "CSS3"),
        ("C#", "#7c3aed", "#ffffff", "C#"),
        ("SQL", "#0891b2", "#ffffff", "MySQL"),
    ]

    W, H = 960, 620
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{esc(name)} GitHub Stats">',
        '<defs>',
        '  <clipPath id="avatarClip"><rect x="34" y="26" width="84" height="84" rx="14"/></clipPath>',
        '  <filter id="redGlow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="4" result="blur"/><feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge></filter>',
        '</defs>',
        f'<rect width="{W}" height="{H}" rx="18" fill="#050505" stroke="#27272a" stroke-width="1.5"/>',
    ]

    # Header with Emad's GitHub Avatar + Name + Bio
    parts.append('<rect x="30" y="22" width="92" height="92" rx="17" fill="#09090b" stroke="#ef4444" stroke-width="2" filter="url(#redGlow)"/>')
    if avatar_uri:
        parts.append(f'<image href="{avatar_uri}" x="34" y="26" width="84" height="84" clip-path="url(#avatarClip)" preserveAspectRatio="xMidYMid slice"/>')
    parts.append(f'<text x="142" y="56" fill="#ffffff" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="25" font-weight="700">{esc(name)}</text>')
    parts.append(f'<text x="142" y="82" fill="#ef4444" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="14" font-weight="600">@{esc(USERNAME)}  •  {esc(bio)} 🇪🇬</text>')
    parts.append('<text x="142" y="104" fill="#71717a" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="12">Full-Stack Web Developer  |  Bot &amp; Automation Builder</text>')

    # Top-right badge
    parts.append('<rect x="748" y="34" width="176" height="32" rx="8" fill="#180808" stroke="#dc2626" stroke-width="1"/>')
    parts.append(f'<text x="836" y="55" text-anchor="middle" fill="#fca5a5" font-family="ui-monospace, monospace" font-size="12" font-weight="700">● {year_contribs:,} contribs / yr</text>')

    # Tech Stack Icon Row
    sx = 34
    sy = 134
    step_x = 90
    for idx, (short, bg, fg, lbl) in enumerate(tech_stack):
        cx = sx + idx * step_x
        parts.append(f'<rect x="{cx + 18}" y="{sy}" width="38" height="38" rx="8" fill="{bg}" stroke="#27272a" stroke-width="1"/>')
        parts.append(f'<text x="{cx + 37}" y="{sy + 24}" text-anchor="middle" fill="{fg}" font-family="ui-monospace, monospace" font-size="13" font-weight="800">{esc(short)}</text>')
        parts.append(f'<text x="{cx + 37}" y="{sy + 54}" text-anchor="middle" fill="#a1a1aa" font-family="ui-monospace, monospace" font-size="11">{esc(lbl)}</text>')

    # Divider
    parts.append('<line x1="34" y1="205" x2="926" y2="205" stroke="#18181b" stroke-width="1"/>')

    # Left section: ■ stats (Segmented Red Pixel Bar Chart)
    parts.append('<rect x="34" y="222" width="10" height="10" rx="2" fill="#ef4444"/>')
    parts.append('<text x="52" y="232" fill="#a1a1aa" font-family="ui-monospace, monospace" font-size="15" font-weight="700">stats</text>')

    stats_items = [
        ("commits", commits_cnt),
        ("PRs", prs_cnt),
        ("issues", issues_cnt),
        ("stars", stars_cnt),
        ("repos", repos_cnt),
    ]
    max_val = max([v for _, v in stats_items] + [1])
    bar_base_y = 376
    max_segs = 11
    seg_h = 9
    seg_gap = 3
    bar_w = 54
    for i, (label, val) in enumerate(stats_items):
        bx = 44 + i * 94
        # Logarithmic-friendly ratio so smaller counts like PRs/repos still show 3-5 pixel blocks clearly
        ratio = (val / max_val) ** 0.42 if val > 0 else 0.08
        segs = max(2 if val > 0 else 1, min(max_segs, round(ratio * max_segs)))
        top_y = bar_base_y - segs * (seg_h + seg_gap)
        parts.append(f'<text x="{bx + bar_w / 2}" y="{top_y - 8}" text-anchor="middle" fill="#ffffff" font-family="ui-monospace, monospace" font-size="14" font-weight="700">{val:,}</text>')
        for s_idx in range(segs):
            sy_pos = bar_base_y - (s_idx + 1) * (seg_h + seg_gap)
            # Top block brightest, bottom darker red
            if s_idx == segs - 1:
                col = "#f87171"
            elif s_idx >= segs - 3:
                col = "#ef4444"
            elif s_idx >= segs // 2:
                col = "#dc2626"
            else:
                col = "#991b1b"
            parts.append(f'<rect x="{bx}" y="{sy_pos}" width="{bar_w}" height="{seg_h}" rx="2" fill="{col}"/>')
        parts.append(f'<text x="{bx + bar_w / 2}" y="{bar_base_y + 18}" text-anchor="middle" fill="#71717a" font-family="ui-monospace, monospace" font-size="12">{esc(label)}</text>')

    # Right section: ■ languages (10x10 Pixel Waffle Grid + Legend)
    parts.append('<rect x="548" y="222" width="10" height="10" rx="2" fill="#ef4444"/>')
    parts.append('<text x="566" y="232" fill="#a1a1aa" font-family="ui-monospace, monospace" font-size="15" font-weight="700">languages</text>')

    wx0, wy0 = 548, 250
    cell_sz, cell_gap = 12, 3
    for idx, col in enumerate(waffle_colors):
        r_idx = idx // 10
        c_idx = idx % 10
        cx = wx0 + c_idx * (cell_sz + cell_gap)
        cy = wy0 + r_idx * (cell_sz + cell_gap)
        parts.append(f'<rect x="{cx}" y="{cy}" width="{cell_sz}" height="{cell_sz}" rx="2" fill="{col}"/>')

    lx = 716
    ly0 = 264
    for i, (ln, pct, col) in enumerate(lang_entries):
        ly = ly0 + i * 26
        parts.append(f'<rect x="{lx}" y="{ly - 10}" width="10" height="10" rx="2" fill="{col}"/>')
        parts.append(f'<text x="{lx + 18}" y="{ly}" fill="#e4e4e7" font-family="ui-monospace, monospace" font-size="13">{esc(ln)}</text>')
        parts.append(f'<text x="920" y="{ly}" text-anchor="end" fill="#71717a" font-family="ui-monospace, monospace" font-size="13">{pct:.1f}%</text>')

    # Bottom section: ■ streak (Contribution Heatmap)
    parts.append('<line x1="34" y1="418" x2="926" y2="418" stroke="#18181b" stroke-width="1"/>')
    parts.append('<rect x="34" y="434" width="10" height="10" rx="2" fill="#ef4444"/>')
    parts.append('<text x="52" y="444" fill="#a1a1aa" font-family="ui-monospace, monospace" font-size="15" font-weight="700">streak</text>')

    # Day labels
    for d_idx, d_lbl in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        parts.append(f'<text x="34" y="{482 + d_idx * 14}" fill="#52525b" font-family="ui-monospace, monospace" font-size="10">{d_lbl}</text>')

    # Contribution weeks (last 48 weeks to fit cleanly next to summary)
    show_weeks = weeks[-48:] if len(weeks) > 48 else weeks
    hm_x0, hm_y0 = 68, 472
    hm_sz, hm_gap = 11, 3
    seen_months = set()
    month_names = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    for w_idx, w in enumerate(show_weeks):
        wx = hm_x0 + w_idx * (hm_sz + hm_gap)
        days = w.get("contributionDays") or []
        if days:
            try:
                m_num = int(days[0]["date"].split("-")[1])
                m_key = days[0]["date"][:7]
                if m_key not in seen_months and w_idx < len(show_weeks) - 2:
                    seen_months.add(m_key)
                    parts.append(f'<text x="{wx}" y="464" fill="#71717a" font-family="ui-monospace, monospace" font-size="10">{month_names[m_num]}</text>')
            except Exception:
                pass
        for d in days:
            cnt = int(d.get("contributionCount") or 0)
            wd = int(d.get("weekday") or 0)
            wy = hm_y0 + wd * (hm_sz + hm_gap)
            if cnt == 0:
                c = "#141417"
            elif cnt <= 2:
                c = "#7f1d1d"
            elif cnt <= 5:
                c = "#b91c1c"
            elif cnt <= 10:
                c = "#ef4444"
            else:
                c = "#f87171"
            parts.append(f'<rect x="{wx}" y="{wy}" width="{hm_sz}" height="{hm_sz}" rx="2" fill="{c}"/>')

    # Right summary for streak
    parts.append(f'<text x="760" y="500" fill="#ef4444" font-family="ui-monospace, monospace" font-size="22" font-weight="800">{year_contribs:,}</text>')
    parts.append('<text x="760" y="518" fill="#71717a" font-family="ui-monospace, monospace" font-size="11">contributions this year</text>')
    parts.append(f'<text x="760" y="550" fill="#ffffff" font-family="ui-monospace, monospace" font-size="18" font-weight="700">{streak_days} days</text>')
    parts.append('<text x="760" y="566" fill="#71717a" font-family="ui-monospace, monospace" font-size="11">current streak</text>')

    parts.append(f'<text x="926" y="604" text-anchor="end" fill="#3f3f46" font-family="ui-monospace, monospace" font-size="10">Updated {datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")}</text>')
    parts.append('</svg>')
    return "\n".join(parts)


if __name__ == "__main__":
    user_data = fetch_graphql()
    svg_out = build_svg(user_data)
    with open("profile-dashboard.svg", "w", encoding="utf-8") as f:
        f.write(svg_out)
    print("Generated profile-dashboard.svg successfully!")
