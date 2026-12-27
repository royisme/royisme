#!/usr/bin/env python3
"""Refresh the profile: metrics card, flagship cards and the Latest list.

Python 3 standard library only, so GitHub Actions runs it with no pip step.
One GraphQL request fetches everything. Needs GH_TOKEN (or GITHUB_TOKEN).

Outputs:
  assets/metrics-{light,dark}.svg      880x188
  assets/card-<repo>-{light,dark}.svg  880x136
  README.md                            <!--LATEST:START--> ... <!--LATEST:END-->
"""
import datetime as dt
import json
import os
import pathlib
import re
import sys
import urllib.request
from xml.sax.saxutils import escape

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fontdata import MONO_400, MONO_500, SERIF_500  # noqa: E402
from theme import MONO, SERIF, THEMES, font_face, mix, mono_width  # noqa: E402

LOGIN = "royisme"
ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
README = ROOT / "README.md"

# Which technical domain each public repo belongs to. A repo with commits in
# the last 12 months that is missing here is reported on stderr and left out.
AGENTIC, ONDEVICE, SPEECH, PRODUCTS = "Agentic Coding", "On-device AI", "Speech & MLX", "Products"
DOMAINS = [AGENTIC, ONDEVICE, SPEECH, PRODUCTS]
DOMAIN_OF = {
    **dict.fromkeys(["sake", "moziBot", "membox", "agent-skills", "pia-go", "codebase-rag",
                     "mcp-task-relay", "BobaMixer", "selfwork-plugin", "vibebox",
                     "openclaw-warden", "groundhog", "Hippomem"], AGENTIC),
    **dict.fromkeys(["qwen-ane-llm", "qwen3-openai-server-manager"], ONDEVICE),
    **dict.fromkeys(["qwen-speech-mlx", "qwen3-tts-fast", "breeze-tts-fast",
                     "mlx-local-server"], SPEECH),
    **dict.fromkeys(["pikabaka", "relire", "lingo", "eve", "eve-wall-e", "sanctum", "tally",
                     "justplay", "ChromaDesign", "sakai", "glidekit", "showcase-kit",
                     "gcloudOps"], PRODUCTS),
}

# Flagship cards: repo -> (eyebrow, one-line value, icon)
FLAGSHIPS = {
    "pikabaka": ("PRODUCT · ELECTRON · MACOS + WINDOWS",
                 "Open-source AI copilot for interviews & meetings", "bubble"),
    "sake": ("AGENTIC CODING · PYTHON TUI",
             "Terminal coding agent that keeps the cache warm", "terminal"),
    "qwen-ane-llm": ("ON-DEVICE AI · APPLE NEURAL ENGINE",
                     "LLM inference on Apple Neural Engine, OpenAI API", "chip"),
}

LATEST_COUNT = 5
RELEASE_WINDOW = dt.timedelta(days=90)  # a release this recent wins over commits
NOISE = re.compile(
    r"^(merge\b|revert\b|wip\b|clean(up)?\b|update\s+readme|readme\b|(fix\s+)?typo|bump\b|"
    r"chore\b|ci\b|docs?\b|style\b|format|lint|initial commit$|init$|update$|test$|"
    r"v?\d+(\.\d+)+$|release\s+v?\d)",
    re.I,
)
MD_SPECIAL = re.compile(r"([\\\[\]*_\x60<>])")

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      totalPullRequestContributions
      contributionCalendar { totalContributions }
      commitContributionsByRepository(maxRepositories: 100) {
        repository { name isPrivate isFork owner { login } }
      }
    }
    repositories(first: 30, privacy: PUBLIC, isFork: false, ownerAffiliations: OWNER,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes {
        name url isArchived
        latestRelease { name tagName url publishedAt }
        defaultBranchRef { target { ... on Commit {
          history(first: 12) { nodes { messageHeadline committedDate url author { user { login } } } }
        } } }
      }
    }
  }
%s
}
fragment card on Repository { name url stargazerCount forkCount primaryLanguage { name color } }
"""


def graphql(variables):
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("set GH_TOKEN, e.g. GH_TOKEN=$(gh auth token)")
    aliases = "\n".join(f'  f{i}: repository(owner: "{LOGIN}", name: "{n}") {{ ...card }}'
                        for i, n in enumerate(FLAGSHIPS))
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY % aliases, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-readme-build"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.load(resp)
    if body.get("errors"):
        sys.exit(f"GraphQL errors: {body['errors']}")
    return body["data"]


# ---- shared SVG pieces --------------------------------------------------------
def svg_open(w, h, title, theme, css):
    c = THEMES[theme]
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-labelledby="t"><title id="t">{escape(title)}</title>',
        "<style>" + css
        + f".m{{font-family:{MONO}}}.s{{font-family:{SERIF}}}.w5{{font-weight:500}}"
        f".ink{{fill:{c['ink']}}}.mut{{fill:{c['muted']}}}.acc{{fill:{c['accent']}}}"
        f".ln{{fill:none;stroke:{c['ink']};stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}}"
        f".la{{fill:none;stroke:{c['accent']};stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}}"
        f".lm{{fill:none;stroke:{c['muted']};stroke-width:1.25;stroke-linecap:round;stroke-linejoin:round}}"
        "</style>",
        f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="10" fill="{c["card"]}" '
        f'stroke="{c["rule"]}"/>',
    ]


def num(v):
    s = f"{v:.1f}"
    return s[:-2] if s.endswith(".0") else s


def percents(counts):
    """Whole-number shares that add up to 100 (largest remainder)."""
    total = sum(counts)
    raw = [c * 100 / total for c in counts]
    out = [int(r) for r in raw]
    for i in sorted(range(len(raw)), key=lambda i: raw[i] - out[i], reverse=True)[: 100 - sum(out)]:
        out[i] += 1
    return out


# ---- metrics card -------------------------------------------------------------
def metrics_svg(theme, stats, domains, today):
    c = THEMES[theme]
    css = font_face("RZ Plex Mono", MONO_400, 400) + font_face("RZ Plex Mono", MONO_500, 500)
    out = svg_open(880, 188, "GitHub activity, last 12 months", theme, css)
    for i, (label, value) in enumerate(stats):
        x = 32 + i * 280
        if i:
            out.append(f'<path d="M{x - 20} 22V92" stroke="{c["rule"]}"/>')
        out += [f'<text class="m w5 mut" x="{x}" y="40" font-size="14" letter-spacing="1.4">{label}</text>',
                f'<text class="m w5 ink" x="{x}" y="84" font-size="40">{value:,}</text>']

    counts = [n for _, n in domains]
    shares = percents(counts)
    tints = [mix(c["accent"], c["base"], t) for t in (1.0, 0.74, 0.52, 0.34)]
    x, gap, width = 32.0, 3, 816
    usable = width - gap * (len(domains) - 1)
    for i, n in enumerate(counts):
        w = usable * n / sum(counts)
        out.append(f'<rect x="{num(x)}" y="106" width="{num(w)}" height="12" rx="2" fill="{tints[i]}"/>')
        x += w + gap
    for i, ((name, n), pct) in enumerate(zip(domains, shares)):
        lx, ly = 32 + (i % 2) * 268, 146 + (i // 2) * 26
        out += [f'<rect x="{lx}" y="{ly - 11}" width="12" height="12" rx="2" fill="{tints[i]}"/>',
                f'<text class="m" x="{lx + 20}" y="{ly}" font-size="16"><tspan class="mut">{escape(name)}</tspan>'
                f'<tspan class="w5 ink"> {n} · {pct}%</tspan></text>']
    out += ['<text class="m w5 mut" x="848" y="146" font-size="14" letter-spacing="1.4" '
            'text-anchor="end">ACTIVE REPOS BY DOMAIN</text>',
            f'<text class="m mut" x="848" y="172" font-size="14" text-anchor="end">updated {today}</text>',
            "</svg>"]
    return "\n".join(out) + "\n"


# ---- flagship cards -----------------------------------------------------------
ICONS = {  # 48x48 line drawings; .ln = ink, .la = accent
    "bubble": '<path class="ln" d="M8 8h32a4 4 0 0 1 4 4v18a4 4 0 0 1-4 4H22l-9 8v-8H8a4 4 0 0 1-4-4V12a4 4 0 0 1 4-4z"/>'
              '<path class="la" d="M14 21v0M19 17v8M24 13v16M29 18v6M34 21v0"/>',
    "terminal": '<rect class="ln" x="4" y="8" width="40" height="32" rx="3"/><path class="ln" d="M4 15h40"/>'
                '<path class="la" d="M11 22l6 5-6 5M21 33h11"/>',
    "chip": '<rect class="ln" x="12" y="12" width="24" height="24" rx="2"/>'
            '<path class="ln" d="M18 6v6M24 6v6M30 6v6M18 36v6M24 36v6M30 36v6M6 18h6M6 24h6M6 30h6M36 18h6M36 24h6M36 30h6"/>'
            '<rect class="la" x="18" y="18" width="12" height="12"/><path class="la" d="M24 18v12M18 24h12"/>',
}
STAR = "M7 1l1.8 3.8 4.2.5-3.1 2.9.8 4.1L7 10.3 3.3 12.3l.8-4.1L1 5.3l4.2-.5z"
FORK = ("M4 2.5a1.5 1.5 0 1 0 0 .01M10 2.5a1.5 1.5 0 1 0 0 .01M7 13a1.5 1.5 0 1 0 0 .01"
        "M4 4v1.5a2 2 0 0 0 2 2h2a2 2 0 0 0 2-2V4M7 7.5V11.5")
META_SIZE = 16


def card_svg(theme, repo, eyebrow, blurb, icon):
    css = (font_face("RZ Newsreader", SERIF_500, 500) + font_face("RZ Plex Mono", MONO_400, 400)
           + font_face("RZ Plex Mono", MONO_500, 500))
    out = svg_open(880, 136, f"{repo['name']} — {blurb}", theme, css)
    out += [f'<text class="m w5 acc" x="32" y="38" font-size="14" letter-spacing="1.4">{escape(eyebrow)}</text>',
            f'<text class="s w5 ink" x="32" y="78" font-size="30">{escape(repo["name"])}</text>',
            f'<text class="m mut" x="32" y="108" font-size="18">{escape(blurb)}</text>',
            f'<g transform="translate(800 22)">{ICONS[icon]}</g>']
    # meta line, laid out right to left: forks, stars, language
    lang = repo["primaryLanguage"] or {"name": "", "color": THEMES[theme]["muted"]}
    x, y = 848.0, 108
    parts = []
    for value, glyph in ((repo["forkCount"], FORK), (repo["stargazerCount"], STAR)):
        text = str(value)
        parts.append(f'<text class="m ink" x="{num(x)}" y="{y}" font-size="{META_SIZE}" text-anchor="end">{text}</text>')
        x -= mono_width(text, META_SIZE) + 20
        parts.append(f'<path class="lm" transform="translate({num(x)} {y - 12})" d="{glyph}"/>')
        x -= 18
    parts.append(f'<text class="m mut" x="{num(x)}" y="{y}" font-size="{META_SIZE}" text-anchor="end">{escape(lang["name"])}</text>')
    x -= mono_width(lang["name"], META_SIZE) + 10
    parts.append(f'<circle cx="{num(x)}" cy="{y - 5.5}" r="5" fill="{lang["color"]}"/>')
    blurb_end = 32 + mono_width(blurb, 18)
    if blurb_end > x - 24:
        sys.exit(f"{repo['name']}: blurb ends at {blurb_end:.0f}px and runs into the meta line at {x:.0f}px")
    out += parts + ["</svg>"]
    return "\n".join(out) + "\n"


# ---- Latest -------------------------------------------------------------------
def when(iso):
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))


def tidy(headline):
    text = re.sub(r"^\w+(\([^)]*\))?!?:\s*", "", headline).strip()
    text = text[:1].upper() + text[1:]
    if len(text) > 68:
        text = text[:67].rstrip() + "…"
    return MD_SPECIAL.sub(r"\\\1", text)


def latest(repos, now):
    events = []
    for repo in repos:
        if repo["isArchived"] or repo["name"] == LOGIN:
            continue
        rel = repo["latestRelease"]
        if rel and now - when(rel["publishedAt"]) <= RELEASE_WINDOW:
            label = rel["tagName"] if rel["name"] in (None, "", rel["tagName"]) else f'{rel["tagName"]} · {rel["name"]}'
            events.append((when(rel["publishedAt"]), repo, f"released [{tidy(label)}]({rel['url']})"))
            continue
        target = (repo["defaultBranchRef"] or {}).get("target") or {}
        for c in target.get("history", {}).get("nodes", []):
            user = (c["author"] or {}).get("user") or {}
            head = c["messageHeadline"].strip()
            if NOISE.match(head) or len(head) < 10 or (user.get("login") or "").endswith("[bot]"):
                continue
            events.append((when(c["committedDate"]), repo, f"[{tidy(head)}]({c['url']})"))
            break
    events.sort(key=lambda e: e[0], reverse=True)
    return [f"- **[{r['name']}]({r['url']})** — {text} <sub>{t:%Y-%m-%d}</sub>"
            for t, r, text in events[:LATEST_COUNT]]


# ---- main ---------------------------------------------------------------------
def main():
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    data = graphql({"login": LOGIN, "from": (now - dt.timedelta(days=365)).isoformat(),
                    "to": now.isoformat()})
    user = data["user"]
    cc = user["contributionsCollection"]
    stats = [("CONTRIBUTIONS", cc["contributionCalendar"]["totalContributions"]),
             ("COMMITS", cc["totalCommitContributions"]),
             ("PULL REQUESTS", cc["totalPullRequestContributions"])]

    active = {e["repository"]["name"] for e in cc["commitContributionsByRepository"]
              if e["repository"]["owner"]["login"] == LOGIN and not e["repository"]["isPrivate"]
              and not e["repository"]["isFork"] and e["repository"]["name"] != LOGIN}
    unmapped = sorted(active - DOMAIN_OF.keys())
    if unmapped:
        print("not in DOMAIN_OF, left out of the domain bar:", ", ".join(unmapped), file=sys.stderr)
    domains = [(d, sum(DOMAIN_OF.get(n) == d for n in active)) for d in DOMAINS]
    domains = [(d, n) for d, n in domains if n > 0]
    if not domains:
        sys.exit("no active mapped repositories found in the last 12 months")

    today = f"{now:%Y-%m-%d}"
    ASSETS.mkdir(exist_ok=True)
    written = []
    for theme in THEMES:
        written.append(ASSETS / f"metrics-{theme}.svg")
        written[-1].write_text(metrics_svg(theme, stats, domains, today), encoding="utf-8")
        for i, (name, (eyebrow, blurb, icon)) in enumerate(FLAGSHIPS.items()):
            written.append(ASSETS / f"card-{name}-{theme}.svg")
            written[-1].write_text(card_svg(theme, data[f"f{i}"], eyebrow, blurb, icon), encoding="utf-8")

    lines = latest(user["repositories"]["nodes"], now)
    text = README.read_text(encoding="utf-8")
    new, count = re.subn(r"(<!--LATEST:START-->).*?(<!--LATEST:END-->)",
                         lambda m: m.group(1) + "\n" + "\n".join(lines) + "\n" + m.group(2), text, flags=re.S)
    if count != 1:
        sys.exit("README.md needs exactly one <!--LATEST:START--> ... <!--LATEST:END--> block")
    README.write_text(new, encoding="utf-8")

    print("stats:", ", ".join(f"{k.lower()} {v:,}" for k, v in stats))
    print("domains:", ", ".join(f"{d} {n}" for d, n in domains))
    for p in written:
        print(f"{p.relative_to(ROOT)}  {p.stat().st_size / 1024:.1f} KB")
    print("latest:", *lines, sep="\n  ")


if __name__ == "__main__":
    main()
