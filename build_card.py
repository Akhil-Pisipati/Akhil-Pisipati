#!/usr/bin/env python3
"""Builds card.svg for the Akhil-Pisipati GitHub profile README.

No token  -> sample data (to preview the design).
With token -> your real data from the GitHub GraphQL API (the GitHub Action does this daily).

    GITHUB_USER=Akhil-Pisipati GH_TOKEN=ghp_xxx python build_card.py

Edit CONFIG for the text that is yours to write.
"""
import base64, datetime, html, json, math, os, random, re, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))

CONFIG = dict(
    username="Akhil-Pisipati",
    name="Akhil",
    role="First-year CSE student",
    tagline="Fintech and data/AI · open source · working toward GSoC",
    quote="Ship small, learn fast.",             # sample line: replace with yours
    status="Currently building My Bud, a planner web app.",
    # Top languages. "manual" shows the list below (best while you have few public repos).
    # "auto" measures your public GitHub code, and falls back to this list if there is none yet.
    languages_source="manual",
    languages=[("TypeScript", 40), ("Python", 35), ("JavaScript", 15), ("CSS", 10)],   # EDIT ME: your own estimate
    pfp=os.path.join(HERE, "pfp.jpg"),
    out=os.path.join(HERE, "card.svg"),
)

# crimson steel palette
BG, SURF, BORDER = "#0B0C10", "#14161D", "#272A36"
TXT, SEC, LAB, TRACK = "#F1F5F9", "#A8B1C2", "#94A3B8", "#1C1F2A"
G1, G2, G3 = "#DC2626", "#94A3B8", "#E2E8F0"
RED_LIGHT, RED = "#F87171", "#EF4444"
EMPTY = "#7A8398"
BEST = "#E2E8F0"
RADII = [1.6, 3.2, 4.6, 6.0, 7.4]
DOT_COL = [EMPTY, RED_LIGHT, RED_LIGHT, RED, RED]
SANS = '"Segoe UI", system-ui, -apple-system, sans-serif'
WEEKS = 26
PREVIEW = os.environ.get("PREVIEW_SHINE") == "1"   # freeze the shine mid-sweep for a still image


BADGES = {"TypeScript": "TS", "JavaScript": "JS", "Python": "PY", "HTML": "HT", "CSS": "CS", "Java": "JV",
          "C++": "C+", "C": "C", "C#": "C#", "Go": "GO", "Rust": "RS", "Kotlin": "KT", "Dart": "DT", "PHP": "PH",
          "Ruby": "RB", "Swift": "SW", "Shell": "SH", "SQL": "SQ", "Vue": "VU", "Jupyter Notebook": "NB", "R": "R"}
SKY = ["#1A1D26", "#4B1D1D", "#991B1B", "#DC2626", "#F87171"]


def badge(name):
    return BADGES.get(name, name[:2].upper())


def mix(a, b, t):
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02X%02X%02X" % tuple(round(x + (y - x) * t) for x, y in zip(pa, pb))


def esc(s):
    return html.escape(str(s), quote=True)


def levels(cols):
    nz = sorted(c for col in cols for c in col if c > 0)
    if not nz:
        return [[0] * 7 for _ in cols]
    q1, q2, q3 = nz[len(nz) // 4], nz[len(nz) // 2], nz[(3 * len(nz)) // 4]

    def lv(c):
        return 0 if c == 0 else 1 if c <= q1 else 2 if c <= q2 else 3 if c <= q3 else 4

    return [[lv(c) for c in col] for col in cols]


def month_ticks(first_sunday):
    changes, last_m = [], None
    for i in range(WEEKS):
        d = first_sunday + datetime.timedelta(days=7 * i)
        if d.month != last_m:
            changes.append((i, d.strftime("%b")))
        last_m = d.month
    if len(changes) > 1 and changes[1][0] - changes[0][0] < 3:   # drop a cramped first label
        changes = changes[1:]
    return changes


def streaks(flat):
    best = run = 0
    for c in flat:
        run = run + 1 if c > 0 else 0
        best = max(best, run)
    cur, i = 0, len(flat) - 1
    if i >= 0 and flat[i] == 0:
        i -= 1
    while i >= 0 and flat[i] > 0:
        cur += 1
        i -= 1
    return cur, best


def sample_data():
    random.seed(7)
    cols = []
    for col in range(WEEKS):
        out = []
        for row in range(7):
            b = min(4, int(random.random() ** 1.6 * 5.2 * (0.55 + col / WEEKS * 0.7)))
            if row in (0, 6) and random.random() < .5:
                b = max(0, b - 1)
            out.append([0, random.randint(1, 2), random.randint(3, 5), random.randint(6, 9), random.randint(10, 14)][b])
        cols.append(out)
    cols[17][3] = 24
    return dict(
        stars=12, followers=4, year_total=248, cols=cols,
        first_sunday=datetime.date(2026, 11, 22) - datetime.timedelta(weeks=WEEKS - 1),
        streak=5, best_streak=26,
        projects=[
            ("My Bud", "Timetable, tasks and future-planning web app", "TypeScript", 0, 0),
            ("EduMind AI", "AI study app for smart education", "Main language", 0, 0),
            ("Project 3", "Pin a repository to show it here", "Main language", 0, 0),
            ("Project 4", "Pin a repository to show it here", "Main language", 0, 0)],
        langs=[("TypeScript", 41), ("Python", 29), ("JavaScript", 18), ("HTML", 8), ("CSS", 4)],
        note="Sample numbers. Replace with your own data.")


QUERY = """query($login:String!){user(login:$login){
 followers{totalCount}
 contributionsCollection{contributionCalendar{totalContributions weeks{firstDay contributionDays{contributionCount}}}}
 pinnedItems(first:4,types:REPOSITORY){nodes{... on Repository{name description stargazerCount forkCount primaryLanguage{name}}}}
 repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){nodes{stargazerCount
  languages(first:6,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}}}"""


def fetch(username, token):
    if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", username):
        sys.exit("Invalid username")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": username}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "readme-card"})
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    if "errors" in payload or not payload.get("data", {}).get("user"):
        sys.exit("GitHub API error: " + json.dumps(payload.get("errors", payload))[:300])
    return parse(payload["data"]["user"])


def parse(u):
    cal = u["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"]
    flat = [d["contributionCount"] for w in weeks for d in w["contributionDays"]]
    cur, best = streaks(flat)
    last = weeks[-WEEKS:]
    cols = [[d["contributionCount"] for d in w["contributionDays"]] + [0] * (7 - len(w["contributionDays"])) for w in last]
    while len(cols) < WEEKS:                      # brand-new accounts have fewer than 26 weeks
        cols.insert(0, [0] * 7)
    first_sunday = datetime.date.fromisoformat(last[0]["firstDay"]) - datetime.timedelta(weeks=WEEKS - len(last))
    repos = u["repositories"]["nodes"]
    sizes = {}
    for r in repos:
        for e in r["languages"]["edges"]:
            sizes[e["node"]["name"]] = sizes.get(e["node"]["name"], 0) + e["size"]
    total = sum(sizes.values())
    langs = [(n, round(100 * s / total)) for n, s in sorted(sizes.items(), key=lambda kv: -kv[1])[:5]] if total else []
    projects = [(p["name"], p["description"] or "No description yet", (p["primaryLanguage"] or {}).get("name", "Main language"),
                 p["stargazerCount"], p["forkCount"]) for p in u["pinnedItems"]["nodes"] if p]
    while len(projects) < 4:
        projects.append((f"Project {len(projects) + 1}", "Pin a repository to show it here", "Main language", 0, 0))
    return dict(stars=sum(r["stargazerCount"] for r in repos), followers=u["followers"]["totalCount"],
                year_total=cal["totalContributions"], cols=cols, first_sunday=first_sunday, streak=cur, best_streak=best,
                projects=projects[:4], langs=langs, note="Updated daily")


def render(d):
    c = CONFIG
    lv = levels(d["cols"])
    mx = max((v, ci, ri) for ci, col in enumerate(d["cols"]) for ri, v in enumerate(col))
    bc, br = (mx[1], mx[2]) if mx[0] > 0 else (None, None)
    pfp = base64.b64encode(open(c["pfp"], "rb").read()).decode() if os.path.exists(c["pfp"]) else ""
    o = []
    a = o.append
    a(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 1600" width="860" height="1600" role="img" aria-labelledby="t d">
<title id="t">{esc(c["name"])}'s GitHub profile card</title>
<desc id="d">Profile, about, pinned projects, languages, a 26 week activity map and a commit skyline.</desc>
<defs>
<linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{G1}"/><stop offset="0.5" stop-color="{G2}"/><stop offset="1" stop-color="{G3}"/></linearGradient>
<linearGradient id="bar" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#991B1B"/><stop offset="1" stop-color="#DC2626"/></linearGradient>
<linearGradient id="sheen" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset="0.5" stop-color="#fff" stop-opacity="0.30"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<radialGradient id="glow"><stop offset="0.55" stop-color="#DC2626" stop-opacity="0.42"/><stop offset="1" stop-color="#DC2626" stop-opacity="0"/></radialGradient>
<clipPath id="av"><circle cx="196" cy="150" r="76"/></clipPath>
<clipPath id="card"><rect x="57" y="57" width="278" height="274" rx="16"/></clipPath>
</defs>
<style>
text{{font-family:{SANS}}}
.lab{{font-size:12px;fill:{LAB}}}
.h{{font-size:16px;font-weight:700;fill:{TXT}}}
.cell{{animation:pop .5s ease-out both}}
@keyframes pop{{from{{opacity:0}}to{{opacity:1}}}}
.shine{{animation:sweep 6s ease-in-out infinite}}
@keyframes sweep{{0%{{transform:translateX(-150px)}}30%,100%{{transform:translateX(440px)}}}}
.glow{{animation:pulse 3s ease-in-out infinite}}
@keyframes pulse{{0%,100%{{opacity:.55}}50%{{opacity:1}}}}
.bld{{transform-box:fill-box;transform-origin:50% 100%;animation:rise 9s ease-in-out infinite both}}
@keyframes rise{{0%{{transform:scaleY(0)}}12%{{transform:scaleY(1.06)}}16%,86%{{transform:scaleY(1)}}100%{{transform:scaleY(0)}}}}
.lead{{animation:lead 9s ease-in-out infinite both}}
@keyframes lead{{0%,20%{{opacity:0}}28%,86%{{opacity:1}}100%{{opacity:0}}}}
@media (prefers-reduced-motion:reduce){{.cell,.shine,.glow,.bld,.lead{{animation:none}}.shine{{display:none}}}}
</style>
<rect width="860" height="1600" fill="{BG}"/>
<rect x="25" y="25" width="810" height="340" rx="16" fill="{BG}" stroke="url(#g)" stroke-width="2"/>
<g transform="rotate(-4 196 194)">
<rect x="57" y="57" width="278" height="274" rx="16" fill="{SURF}"/>
<circle class="glow" cx="196" cy="150" r="104" fill="url(#glow)"/>''')
    if pfp:
        a(f'<image href="data:image/jpeg;base64,{pfp}" x="120" y="74" width="152" height="152" preserveAspectRatio="xMidYMid slice" clip-path="url(#av)"/>')
    else:
        a(f'<circle cx="196" cy="150" r="76" fill="{TRACK}"/><text x="196" y="160" font-size="34" font-weight="700" fill="{TXT}" text-anchor="middle">{esc(c["name"][:2].upper())}</text>')
    a(f'<circle cx="196" cy="150" r="76" fill="none" stroke="url(#g)" stroke-width="3"/>')
    a(f'<text x="196" y="266" font-size="22" font-weight="700" fill="{TXT}" text-anchor="middle">{esc(c["name"])}</text>')
    a(f'<text x="196" y="288" class="lab" text-anchor="middle">{esc(c["role"])}</text>')
    # light sweep across the whole card
    cls = "" if PREVIEW else ' class="shine"'
    tr = ' transform="translate(190 0)"' if PREVIEW else ""
    a(f'<g clip-path="url(#card)"><g{cls}{tr}><polygon points="40,57 120,57 30,331 -50,331" fill="url(#sheen)"/><polygon points="132,57 146,57 56,331 42,331" fill="url(#sheen)" opacity="0.6"/></g></g>')
    a(f'<rect x="57" y="57" width="278" height="274" rx="16" fill="none" stroke="url(#g)" stroke-width="3"/></g>')
    a(f'<text x="376" y="80" class="lab">GitHub profile</text><text x="376" y="122" font-size="38" font-weight="700" fill="{TXT}">@{esc(c["username"])}</text><text x="376" y="152" font-size="15" fill="{SEC}">{esc(c["tagline"])}</text>')
    for i, (v, l) in enumerate([(d["stars"], "Stars"), (d["followers"], "Followers"),
                                (d["year_total"], "Contributions, this year"), (d["streak"], "Current streak, days")]):
        x, y = 376 + (i % 2) * 226, 176 + (i // 2) * 92
        a(f'<rect x="{x}" y="{y}" width="210" height="76" rx="16" fill="{SURF}" stroke="{BORDER}"/><text x="{x + 20}" y="{y + 40}" font-size="28" font-weight="700" fill="{TXT}">{v:,}</text><text x="{x + 20}" y="{y + 62}" class="lab">{l}</text>')
    a(f'<rect x="24.5" y="388.5" width="811" height="88" rx="16" fill="{SURF}" stroke="{BORDER}"/><text x="44" y="414" class="lab">About</text><text x="44" y="442" font-size="17" font-style="italic" fill="{TXT}">“{esc(c["quote"])}”</text><text x="44" y="464" font-size="14" fill="{SEC}">{esc(c["status"])}</text>')
    a(f'<text x="24" y="512" class="h">Pinned projects</text>')
    for i, (n, desc, lang, st, fk) in enumerate(d["projects"]):
        x, y = 24 + (i % 2) * 414, 526 + (i // 2) * 120
        desc = desc if len(desc) <= 52 else desc[:49] + "..."
        a(f'<rect x="{x + .5}" y="{y + .5}" width="397" height="104" rx="16" fill="{SURF}" stroke="{BORDER}"/><text x="{x + 20}" y="{y + 34}" font-size="17" font-weight="700" fill="{TXT}">{esc(n)}</text><text x="{x + 20}" y="{y + 58}" font-size="13" fill="{SEC}">{esc(desc)}</text><circle cx="{x + 26}" cy="{y + 82}" r="5" fill="#DC2626"/><text x="{x + 38}" y="{y + 86}" font-size="13" fill="{SEC}">{esc(lang)}</text><text x="{x + 170}" y="{y + 86}" font-size="13" fill="{SEC}">Stars {st}</text><text x="{x + 252}" y="{y + 86}" font-size="13" fill="{SEC}">Forks {fk}</text>')

    use_manual = c["languages_source"] == "manual" or not d["langs"]
    langs = c["languages"] if use_manual else d["langs"]
    lang_title = "Languages I use" if use_manual else "Top languages"
    a(f'<rect x="24.5" y="776.5" width="811" height="196" rx="16" fill="{SURF}" stroke="{BORDER}"/><text x="44" y="806" class="h">{lang_title}</text>')
    if langs:
        top = max(p for _, p in langs) or 1
        for i, (n, p) in enumerate(langs[:5]):
            cy = 836 + i * 28
            a(f'<rect x="44" y="{cy - 11}" width="26" height="22" rx="5" fill="{TRACK}" stroke="{BORDER}"/><text x="57" y="{cy + 4}" font-size="11" font-weight="700" fill="{TXT}" text-anchor="middle">{esc(badge(n))}</text><text x="82" y="{cy + 5}" font-size="14" fill="{TXT}">{esc(n)}</text><rect x="210" y="{cy - 5}" width="510" height="10" rx="5" fill="{TRACK}"/><rect x="210" y="{cy - 5}" width="{max(8, round(510 * p / top))}" height="10" rx="5" fill="url(#bar)"/><text x="810" y="{cy + 6}" font-size="18" font-weight="700" fill="{TXT}" text-anchor="end">{p}%</text>')
    else:
        a(f'<text x="44" y="860" font-size="14" fill="{SEC}">Add your languages in CONFIG, or push a public repository.</text>')

    # activity: dot sizes
    a(f'<rect x="24.5" y="996.5" width="811" height="262" rx="16" fill="{SURF}" stroke="{BORDER}"/><text x="44" y="1026" class="h">Activity, last 26 weeks</text>')
    gx, gy, P = 44, 1074, 18
    for col, mn in month_ticks(d["first_sunday"]):
        a(f'<text x="{gx + col * P}" y="1058" class="lab">{mn}</text>')
    for col in range(WEEKS):
        for row in range(7):
            cx, cy = gx + col * P + 7, gy + row * P + 7
            if (col, row) == (bc, br):
                a(f'<circle cx="{cx}" cy="{cy}" r="7.6" fill="{BEST}"/>')
            else:
                l = lv[col][row]
                a(f'<circle class="cell" style="animation-delay:{round((col * 7 + row) * 0.004, 3)}s" cx="{cx}" cy="{cy}" r="{RADII[l]}" fill="{DOT_COL[l]}"/>')
    ly = gy + 7 * P + 12
    a(f'<text x="{gx}" y="{ly + 11}" class="lab">Less</text>')
    for i in range(5):
        a(f'<circle cx="{gx + 48 + i * 18}" cy="{ly + 7}" r="{RADII[i]}" fill="{DOT_COL[i]}"/>')
    a(f'<text x="{gx + 48 + 5 * 18}" y="{ly + 11}" class="lab">More</text>')
    if bc is not None:
        a(f'<circle cx="{gx + 220}" cy="{ly + 7}" r="7.4" fill="{BEST}"/><text x="{gx + 234}" y="{ly + 11}" class="lab">Best day</text>')
    for i, (l, v) in enumerate([("Current streak", f'{d["streak"]} days'), ("Best streak", f'{d["best_streak"]} days'), ("Contributions, this year", f'{d["year_total"]:,}')]):
        y = 1066 + i * 52
        a(f'<text x="580" y="{y}" class="lab">{l}</text><text x="580" y="{y + 26}" font-size="22" font-weight="700" fill="{TXT}">{v}</text>')

    # skyline
    a(f'<rect x="24.5" y="1282.5" width="811" height="250" rx="16" fill="{SURF}" stroke="{BORDER}"/><text x="44" y="1312" class="h">Commit skyline, last 26 weeks</text>')
    X0, Y0, SP, BW, TDX, TDY = 44, 1494, 18, 13, 5, 4
    best_top = None
    for k in range(6, -1, -1):                      # far rows first, so near rows cover them
        row = 6 - k
        for col in range(WEEKS):
            cnt = d["cols"][col][row]
            H = min(56, 3 + math.sqrt(cnt) * 9)
            x = X0 + col * SP + k * 4
            base = Y0 - k * 8
            t = base - H
            is_best = (col, row) == (bc, br)
            front = BEST if is_best else SKY[lv[col][row]]
            topc = "#FFFFFF" if is_best else mix(front, "#FFFFFF", .28)
            side = "#94A3B8" if is_best else mix(front, "#000000", .38)
            st = f' stroke="{BORDER}" stroke-width=".6"' if lv[col][row] == 0 and not is_best else ""
            delay = round((6 - k) * 0.0 + k * 0.22 + col * 0.03, 2)
            a(f'<g class="bld" style="animation-delay:{delay}s">'
              f'<rect x="{x}" y="{t:.1f}" width="{BW}" height="{H:.1f}" fill="{front}"{st}/>'
              f'<polygon points="{x},{t:.1f} {x + TDX},{t - TDY:.1f} {x + BW + TDX},{t - TDY:.1f} {x + BW},{t:.1f}" fill="{topc}"/>'
              f'<polygon points="{x + BW},{t:.1f} {x + BW + TDX},{t - TDY:.1f} {x + BW + TDX},{base - TDY:.1f} {x + BW},{base}" fill="{side}"/></g>')
            if is_best:
                best_top = (x + BW / 2 + 2, t - TDY)
    if best_top:
        bx, by = best_top
        a(f'<g class="lead"><line x1="{bx:.1f}" y1="{by - 4:.1f}" x2="{bx:.1f}" y2="1352" stroke="{BEST}" stroke-width="1.5"/><text x="{bx + 8:.1f}" y="1356" class="lab" style="fill:{BEST}">Best day</text></g>')
    a(f'<text x="580" y="1380" class="lab">Each building is one day.</text><text x="580" y="1398" class="lab">Taller means more contributions that day.</text>')

    a(f'<text x="24" y="1572" font-size="13" fill="{SEC}">github.com/{esc(c["username"])}</text><text x="836" y="1572" font-size="12" fill="{LAB}" text-anchor="end">{esc(d["note"])}</text></svg>')
    return "\n".join(o)


if __name__ == "__main__":
    user = os.environ.get("GITHUB_USER") or CONFIG["username"]
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    CONFIG["username"] = user
    data = fetch(user, token) if token else sample_data()
    open(CONFIG["out"], "w", encoding="utf-8").write(render(data))
    print("wrote", CONFIG["out"], "(live data)" if token else "(sample data)")
