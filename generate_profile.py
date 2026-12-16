import io
import json
import os
import subprocess
import urllib.request
from datetime import datetime, timezone
from PIL import Image, ImageEnhance

USERNAME = os.environ.get("GH_USERNAME", "emadcode")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    login
    bio
    avatarUrl
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, orderBy: {field: STARGAZERS, direction: DESC}) {
      totalCount
      nodes {
        name
        description
        url
        stargazerCount
        forkCount
        primaryLanguage { name }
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

PIXEL_FONT_5X7 = {
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
}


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


def build_red_pixel_avatar_rects(avatar_url, x0=36, y0=20, grid=28, cell=7, gap=1):
    """Convert Emad's real GitHub avatar into a red pixel-art mosaic just like the video."""
    try:
        sep = "&" if "?" in avatar_url else "?"
        fresh_url = f"{avatar_url}{sep}t={int(datetime.now(timezone.utc).timestamp())}"
        req = urllib.request.Request(fresh_url, headers={"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
        im = Image.open(io.BytesIO(raw)).convert("L")
        im = ImageEnhance.Contrast(im).enhance(1.35)
        im = im.resize((grid, grid), Image.Resampling.LANCZOS)
        rects = []
        for py in range(grid):
            for px in range(grid):
                lum = im.getpixel((px, py))
                if lum < 28:
                    continue
                if lum < 65:
                    col = "#450a0a"
                elif lum < 105:
                    col = "#7f1d1d"
                elif lum < 145:
                    col = "#b91c1c"
                elif lum < 190:
                    col = "#ef4444"
                elif lum < 228:
                    col = "#f87171"
                else:
                    col = "#fca5a5"
                rx = x0 + px * (cell + gap)
                ry = y0 + py * (cell + gap)
                delay = round(((px + py) % 24) * 0.045 + (lum % 7) * 0.03, 2)
                rects.append(f'<rect x="{rx}" y="{ry}" width="{cell}" height="{cell}" rx="1.2" fill="{col}" style="opacity:0;animation:pxIn 0.45s ease forwards {delay}s, pxShimmer 3.2s ease-in-out infinite {round(delay + 1.0, 2)}s"/>')
        return "\n".join(rects)
    except Exception:
        return ""


def draw_pixel_word(word, x0, y0, cell=11, gap=2):
    rects = []
    cur_x = x0
    for ch in word.upper():
        mat = PIXEL_FONT_5X7.get(ch)
        if not mat:
            cur_x += 3 * (cell + gap)
            continue
        for r_i, row in enumerate(mat):
            for c_i, bit in enumerate(row):
                if bit == "1":
                    col = "#ef4444" if r_i < 5 else "#dc2626"
                    dly = round(0.25 + (len(rects) % 28) * 0.025, 2)
                    rects.append(
                        f'<rect x="{cur_x + c_i*(cell+gap)}" y="{y0 + r_i*(cell+gap)}" '
                        f'width="{cell}" height="{cell}" rx="1.5" fill="{col}" style="opacity:0;animation:pxIn 0.4s ease forwards {dly}s, pxShimmer 2.8s ease-in-out infinite {round(dly + 0.8, 2)}s"/>'
                    )
        cur_x += 6 * (cell + gap)
    return "\n".join(rects)


def esc(s):
    return str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def compute_streak(weeks):
    days = [d for w in weeks for d in w.get("contributionDays", [])]
    days.sort(key=lambda x: x["date"])
    if not days:
        return 0, -1
    streak = 0
    idx = len(days) - 1
    if days[idx]["contributionCount"] == 0 and idx > 0 and days[idx - 1]["contributionCount"] > 0:
        idx -= 1
    while idx >= 0 and days[idx]["contributionCount"] > 0:
        streak += 1
        idx -= 1
    best_week_idx = max(
        range(len(weeks)),
        key=lambda i: sum(d.get("contributionCount", 0) for d in weeks[i].get("contributionDays", [])),
        default=-1,
    )
    return streak, best_week_idx


def render_tech_icon(key, x, y):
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
    return f'<polygon points="{x+22},{y+2} {x+8},{y+21} {x+18},{y+21} {x+14},{y+36} {x+31},{y+16} {x+20},{y+16}" fill="#a855f7" stroke="#facc15" stroke-width="1.2"/>'


def build_hero_about_svg(user):
    avatar_url = user.get("avatarUrl") or f"https://avatars.githubusercontent.com/{USERNAME}"
    avatar_mosaic = build_red_pixel_avatar_rects(avatar_url, x0=44, y0=20, grid=26, cell=6, gap=1)
    pixel_name = draw_pixel_word("EMAD CODER", x0=310, y0=42, cell=8, gap=1.5)

    commits = [
        ("0c7cb47", "(HEAD -> main) ", "shipping SmartServicesBot & automated digital stores", "today"),
        ("560c3c6", "", "crafting full-stack web apps with React, Node.js & Python", "this week"),
        ("d9c640b", "", "building Telegram commerce & payment automation systems", "last week"),
        ("abc6042", "", "writing clean, maintainable frontend & backend code", "2026"),
        ("52965e8", "", "init: Web Developer from Egypt, coffee lover", "2024"),
    ]

    W, H = 960, 495
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        '<defs><style>.px{font-family:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;}@keyframes pulseDot{0%,100%{opacity:1}50%{opacity:.35}}@keyframes pxIn{0%{opacity:0;transform:scale(.6)}70%{opacity:1;transform:scale(1.06)}100%{opacity:1;transform:scale(1)}}@keyframes pxShimmer{0%,100%{opacity:1}50%{opacity:.55}}@keyframes drawLine{from{stroke-dashoffset:200}to{stroke-dashoffset:0}}@keyframes fadeUp{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:translateY(0)}}.blink{animation:pulseDot 2s ease-in-out infinite}</style></defs>',
        f'<rect width="{W}" height="{H}" fill="#000000"/>',
        avatar_mosaic,
        pixel_name,
        '<text x="312" y="138" class="px" fill="#e4e4e7" font-size="14" font-weight="600">Full-Stack Web Developer &amp; Automation Architect</text>',
        '<rect x="312" y="153" width="7" height="7" rx="1" fill="#ef4444"/>',
        '<text x="326" y="161" class="px" fill="#a1a1aa" font-size="12">Egypt  •  Building scalable web apps, bots &amp; APIs</text>',
        '<rect x="312" y="176" width="236" height="24" rx="6" fill="#0d1912" stroke="#22c55e" stroke-width="1"/>',
        '<circle cx="326" cy="188" r="3.5" fill="#22c55e" class="blink"/>',
        '<text x="338" y="192" class="px" fill="#86efac" font-size="11" font-weight="700">AVAILABLE FOR PROJECTS</text>',
        '<rect x="30" y="218" width="900" height="256" rx="10" fill="#050505" stroke="#18181b" stroke-width="1"/>',
        '<rect x="50" y="236" width="9" height="9" rx="1.5" fill="#ef4444" class="blink"/>',
        '<text x="66" y="245" class="px" fill="#e4e4e7" font-size="14" font-weight="700">about</text>',
        '<text x="122" y="245" class="px" fill="#52525b" font-size="12">git log --graph</text>',
        '<line x1="64" y1="278" x2="64" y2="438" stroke="#dc2626" stroke-width="2.5" stroke-dasharray="200" style="animation:drawLine 1.1s ease forwards 0.4s;stroke-dashoffset:200"/>',
    ]

    for i, (sha, branch, msg, when) in enumerate(commits):
        cy = 282 + i * 38
        cdly = round(0.55 + i * 0.16, 2)
        parts.append(f'<rect x="58" y="{cy - 6}" width="12" height="12" rx="2.5" fill="#ef4444" style="opacity:0;animation:pxIn 0.35s ease forwards {cdly}s"/>')
        parts.append(f'<text x="86" y="{cy + 4}" class="px" fill="#a1a1aa" font-size="13" style="opacity:0;animation:fadeUp 0.4s ease forwards {cdly}s">{sha} <tspan fill="#ef4444" font-weight="700">{esc(branch)}</tspan><tspan fill="#e4e4e7">{esc(msg)}</tspan></text>')
        parts.append(f'<text x="908" y="{cy + 4}" text-anchor="end" class="px" fill="#52525b" font-size="11">{esc(when)}</text>')

    parts.append('</svg>')
    return "\n".join(parts)


def build_stack_stats_svg(user):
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
    lang_palette = ["#ef4444", "#f5f5f5", "#dc2626", "#991b1b", "#52525b"]
    lang_entries = [(ln, round((sz / tot_sz) * 100, 1), lang_palette[i % len(lang_palette)]) for i, (ln, sz) in enumerate(top_langs)]

    waffle_colors = []
    for _, pct, col in lang_entries:
        waffle_colors.extend([col] * max(1, round(pct)))
    waffle_colors = (waffle_colors + ["#27272a"] * 100)[:100]

    tech_items = ["JavaScript", "TypeScript", "React", "Next.js", "Node.js", "Python", "HTML5", "CSS3", "Vite"]

    W, H = 960, 560
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        '<defs><style>.px{font-family:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;}@keyframes pulseDot{0%,100%{opacity:1}50%{opacity:.35}}@keyframes pxIn{from{opacity:0}to{opacity:1}}@keyframes pxWave{0%,100%{opacity:1}50%{opacity:.45}}@keyframes glowBox{0%,100%{stroke:#f87171;opacity:1}50%{stroke:#ef4444;opacity:.45}}.blink{animation:pulseDot 2s ease-in-out infinite}</style></defs>',
        f'<rect width="{W}" height="{H}" fill="#000000"/>',
        '<rect x="30" y="10" width="900" height="122" rx="10" fill="#050505" stroke="#18181b" stroke-width="1"/>',
        '<rect x="50" y="28" width="9" height="9" rx="1.5" fill="#ef4444" class="blink"/>',
        '<text x="66" y="37" class="px" fill="#e4e4e7" font-size="14" font-weight="700">stack</text>',
        f'<text x="122" y="37" class="px" fill="#52525b" font-size="12">ls ~/stack | wc -l  {len(tech_items)}</text>',
    ]

    for idx, tname in enumerate(tech_items):
        tx = 50 + idx * 96
        ty = 56
        parts.append(render_tech_icon(tname, tx + 16, ty))
        parts.append(f'<text x="{tx + 35}" y="{ty + 55}" text-anchor="middle" class="px" fill="#a1a1aa" font-size="11">{esc(tname)}</text>')

    # ■ stats
    parts.append('<rect x="36" y="160" width="9" height="9" rx="1.5" fill="#ef4444" class="blink"/>')
    parts.append('<text x="52" y="169" class="px" fill="#a1a1aa" font-size="14" font-weight="700">stats</text>')
    stats_items = [("commits", commits_cnt), ("PRs", prs_cnt), ("issues", issues_cnt), ("stars", stars_cnt), ("repos", repos_cnt)]
    max_val = max([v for _, v in stats_items] + [1])
    bar_base_y, max_segs, seg_h, seg_gap, bar_w = 328, 14, 8, 2, 58
    for i, (label, val) in enumerate(stats_items):
        bx = 44 + i * 94
        ratio = (val / max_val) ** 0.42 if val > 0 else 0.08
        segs = max(2 if val > 0 else 1, min(max_segs, round(ratio * max_segs)))
        top_y = bar_base_y - segs * (seg_h + seg_gap)
        parts.append(f'<text x="{bx + bar_w/2}" y="{top_y - 8}" text-anchor="middle" class="px" fill="#fff" font-size="14" font-weight="700">{val:,}</text>')
        for s_idx in range(segs):
            sy_pos = bar_base_y - (s_idx + 1) * (seg_h + seg_gap)
            col = "#f87171" if s_idx == segs - 1 else ("#ef4444" if s_idx >= segs - 4 else ("#dc2626" if s_idx >= segs // 2 else "#991b1b"))
            parts.append(f'<rect x="{bx}" y="{sy_pos}" width="{bar_w}" height="{seg_h}" rx="1.5" fill="{col}" style="opacity:0;animation:pxIn 0.25s ease forwards {round(0.15 + i*0.12 + s_idx*0.05, 2)}s, pxWave 2.6s ease-in-out infinite {round(0.8 + i*0.2 + s_idx*0.08, 2)}s"/>')
        parts.append(f'<text x="{bx + bar_w/2}" y="{bar_base_y + 18}" text-anchor="middle" class="px" fill="#71717a" font-size="12">{esc(label)}</text>')

    # ■ languages
    parts.append('<rect x="556" y="160" width="9" height="9" rx="1.5" fill="#ef4444" class="blink"/>')
    parts.append('<text x="572" y="169" class="px" fill="#a1a1aa" font-size="14" font-weight="700">languages</text>')
    wx0, wy0, cell_sz, cell_gap = 556, 188, 13, 3
    for idx, col in enumerate(waffle_colors):
        cx = wx0 + (idx % 10) * (cell_sz + cell_gap)
        cy = wy0 + (idx // 10) * (cell_sz + cell_gap)
        parts.append(f'<rect x="{cx}" y="{cy}" width="{cell_sz}" height="{cell_sz}" rx="1.5" fill="{col}" style="opacity:0;animation:pxIn 0.25s ease forwards {round(0.2 + ((idx%10)+(idx//10))*0.04, 2)}s, pxWave 3.4s ease-in-out infinite {round(0.8 + ((idx%10)+(idx//10))*0.07, 2)}s"/>')
    for i, (ln, pct, col) in enumerate(lang_entries):
        ly = 204 + i * 28
        parts.append(f'<rect x="732" y="{ly - 10}" width="10" height="10" rx="1.5" fill="{col}"/>')
        parts.append(f'<text x="750" y="{ly}" class="px" fill="#e4e4e7" font-size="13">{esc(ln)}</text>')
        parts.append(f'<text x="924" y="{ly}" text-anchor="end" class="px" fill="#71717a" font-size="13">{pct:.1f}%</text>')

    # ■ streak
    parts.append('<rect x="36" y="382" width="9" height="9" rx="1.5" fill="#ef4444" class="blink"/>')
    parts.append('<text x="52" y="391" class="px" fill="#a1a1aa" font-size="14" font-weight="700">streak</text>')
    for d_idx, d_lbl in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        parts.append(f'<text x="36" y="{432 + d_idx * 14}" class="px" fill="#52525b" font-size="10">{d_lbl}</text>')

    show_weeks = weeks[-46:] if len(weeks) > 46 else weeks
    hm_x0, hm_y0, hm_sz, hm_gap = 70, 422, 11, 3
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
                    parts.append(f'<text x="{wx}" y="412" class="px" fill="#71717a" font-size="10">{month_names[m_num]}</text>')
            except Exception:
                pass
        for d in days:
            cnt = int(d.get("contributionCount") or 0)
            wd = int(d.get("weekday") or 0)
            wy = hm_y0 + wd * (hm_sz + hm_gap)
            c = "#16161a" if cnt == 0 else ("#7f1d1d" if cnt <= 2 else ("#b91c1c" if cnt <= 5 else ("#ef4444" if cnt <= 10 else "#f87171")))
            parts.append(f'<rect x="{wx}" y="{wy}" width="{hm_sz}" height="{hm_sz}" rx="1.5" fill="{c}" style="opacity:0;animation:pxIn 0.25s ease forwards {round(0.1 + w_idx*0.025, 2)}s"/>')

    if best_week_idx >= offset:
        hw_idx = max(0, min(len(show_weeks) - 5, best_week_idx - offset - 2))
        parts.append(f'<rect x="{hm_x0 + hw_idx*(hm_sz+hm_gap) - 3}" y="{hm_y0 - 3}" width="{5*(hm_sz+hm_gap)+3}" height="{7*(hm_sz+hm_gap)+3}" rx="3" fill="none" stroke="#f87171" stroke-width="1.5" style="animation:glowBox 2s ease-in-out infinite"/>')

    parts.append(f'<text x="742" y="450" class="px" fill="#ef4444" font-size="22" font-weight="800">{year_contribs:,}</text>')
    parts.append('<text x="742" y="468" class="px" fill="#71717a" font-size="11">contributions this year</text>')
    parts.append(f'<text x="742" y="500" class="px" fill="#ffffff" font-size="18" font-weight="700">{streak_days} days</text>')
    parts.append('<text x="742" y="516" class="px" fill="#71717a" font-size="11">current streak</text>')
    parts.append('</svg>')
    return "\n".join(parts)


def build_projects_footer_svg(user):
    all_repos = (user.get("repositories") or {}).get("nodes") or []
    fallbacks = {
        "SmartServicesBot": "Automated Telegram commerce bot & full-stack SaaS admin dashboard.",
    }
    def _repo_score(r):
        nm = r.get("name") or ""
        if nm == USERNAME or nm.endswith("-Data"):
            return (-999, 0)
        desc = (r.get("description") or fallbacks.get(nm) or "").strip()
        return (int(r.get("stargazerCount") or 0) * 10 + (5 if desc else 0) + (3 if nm in ("SmartServicesBot", "portfolio", "LaRose.js", "noor-al-quran", "DeepVision") else 0), len(desc))
    repos = sorted([r for r in all_repos if (r.get("name") or "") != USERNAME and not (r.get("name") or "").endswith("-Data")], key=_repo_score, reverse=True)[:4]
    cc = user.get("contributionsCollection") or {}
    year_contribs = int((cc.get("contributionCalendar") or {}).get("totalContributions") or 0)

    W, H = 960, 420
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        '<defs><style>.px{font-family:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;}@keyframes pulseDot{0%,100%{opacity:1}50%{opacity:.35}}@keyframes termBar{0%{opacity:.18}15%,85%{opacity:1}100%{opacity:.18}}.blink{animation:pulseDot 2s ease-in-out infinite}</style></defs>',
        f'<rect width="{W}" height="{H}" fill="#000000"/>',
        '<rect x="36" y="14" width="9" height="9" rx="1.5" fill="#ef4444" class="blink"/>',
        '<text x="52" y="23" class="px" fill="#e4e4e7" font-size="14" font-weight="700">projects</text>',
        '<text x="130" y="23" class="px" fill="#52525b" font-size="12">gh repo list --pinned</text>',
    ]

    for idx, r in enumerate(repos):
        col_i = idx % 2
        row_i = idx // 2
        rx = 36 + col_i * 452
        ry = 44 + row_i * 124
        rname = (r.get("name") or "project")[:28]
        raw_d = (r.get("description") or fallbacks.get(r.get("name") or "") or "Full-stack project & automation repository.").replace("**", "").strip()
        rdesc = (raw_d[:54] + "...") if len(raw_d) > 54 else raw_d
        plang = ((r.get("primaryLanguage") or {}).get("name")) or "Code"
        stars = int(r.get("stargazerCount") or 0)
        parts.append(f'<rect x="{rx}" y="{ry}" width="436" height="110" rx="8" fill="#050505" stroke="#18181b" stroke-width="1"/>')
        parts.append(f'<text x="{rx+18}" y="{ry+28}" class="px" fill="#ef4444" font-size="15" font-weight="700">{esc(rname)}</text>')
        parts.append(f'<text x="{rx+135+len(rname)*6}" y="{ry+28}" class="px" fill="#52525b" font-size="10">Public</text>')
        # 4 little red pixel squares on top-right of card
        for sq in range(4):
            scol = "#ef4444" if sq >= 2 else "#7f1d1d"
            parts.append(f'<rect x="{rx+380+sq*10}" y="{ry+18}" width="7" height="7" rx="1" fill="{scol}"/>')
        parts.append(f'<text x="{rx+18}" y="{ry+54}" class="px" fill="#a1a1aa" font-size="12">{esc(rdesc)}</text>')
        parts.append(f'<circle cx="{rx+22}" cy="{ry+86}" r="4.5" fill="#ef4444"/>')
        parts.append(f'<text x="{rx+34}" y="{ry+90}" class="px" fill="#e4e4e7" font-size="11.5">{esc(plang)}</text>')
        forks = int(r.get("forkCount") or 0)
        parts.append(f'<text x="{rx+418}" y="{ry+90}" text-anchor="end" class="px" fill="#71717a" font-size="11">★ {stars}  ⑂ {forks}</text>')

    # Terminal footer: $ git push origin main
    parts.append('<rect x="36" y="304" width="888" height="92" rx="8" fill="#050505" stroke="#18181b" stroke-width="1"/>')
    parts.append('<text x="54" y="330" class="px" fill="#ef4444" font-size="13" font-weight="700">$ <tspan fill="#e4e4e7">git push origin main</tspan></text>')
    parts.append(f'<text x="54" y="352" class="px" fill="#71717a" font-size="12">Writing objects: 100% ({year_contribs:,}/{year_contribs:,}), done.</text>')
    for b_i in range(48):
        bx = 54 + b_i * 17
        bcol = "#ef4444" if b_i < 42 else "#f87171"
        parts.append(f'<rect x="{bx}" y="366" width="12" height="12" rx="2" fill="{bcol}" style="opacity:.18;animation:termBar 3.6s ease-in-out infinite {round(b_i*0.045, 2)}s"/>')

    parts.append(f'<text x="924" y="412" text-anchor="end" class="px" fill="#27272a" font-size="9">Updated {datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}</text>')
    parts.append('</svg>')
    return "\n".join(parts)


if __name__ == "__main__":
    user_data = fetch_graphql()
    with open("hero-about.svg", "w", encoding="utf-8") as f:
        f.write(build_hero_about_svg(user_data))
    with open("stack-stats.svg", "w", encoding="utf-8") as f:
        f.write(build_stack_stats_svg(user_data))
    with open("projects-footer.svg", "w", encoding="utf-8") as f:
        f.write(build_projects_footer_svg(user_data))
    print("Generated hero-about.svg, stack-stats.svg, and projects-footer.svg!")
