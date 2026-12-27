#!/opt/homebrew/opt/python@3.11/bin/python3.11
"""Build the hero SVGs and the embedded font module.

Outputs:
  assets/hero-light.svg, assets/hero-dark.svg   880x300, transparent
  scripts/fontdata.py                           base64 WOFF2 subsets for build_profile.py

Serif headlines are converted to <path> outlines (Newsreader, OFL), so they
render the same everywhere. Mono text uses an IBM Plex Mono subset embedded
with @font-face plus a system fallback stack.

Needs fontTools + brotli (local only; CI runs build_profile.py, which needs
neither). Source fonts are downloaded to .cache/fonts/ (git-ignored).
"""
import base64
import io
import pathlib
import sys
import urllib.request

from fontTools import subset
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

from theme import MONO, THEMES, font_face, mono_width

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache" / "fonts"
ASSETS = ROOT / "assets"
GF = "https://raw.githubusercontent.com/google/fonts/main/ofl/newsreader/"
PLEX = "https://royzhu.dev/cf-fonts/s/ibm-plex-mono/5.2.7/latin/{}/normal.woff2"
SOURCES = {
    "newsreader.ttf": GF + "Newsreader%5Bopsz%2Cwght%5D.ttf",
    "newsreader-italic.ttf": GF + "Newsreader-Italic%5Bopsz%2Cwght%5D.ttf",
    "plex-mono-400.woff2": PLEX.format(400),
    "plex-mono-500.woff2": PLEX.format(500),
}
ASCII = "".join(chr(c) for c in range(0x20, 0x7F)) + "·–—…"


def fetch():
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        path = CACHE / name
        if not path.exists():
            print("download", url, file=sys.stderr)
            path.write_bytes(urllib.request.urlopen(url, timeout=60).read())
    return {n: CACHE / n for n in SOURCES}


def serif(path, wght, opsz):
    return instancer.instantiateVariableFont(TTFont(path), {"wght": wght, "opsz": opsz})


def _save(font):
    buf = io.BytesIO()
    font.save(buf)
    return buf.getvalue()


def woff2_subset(font, text):
    """Return a base64 WOFF2 holding only the glyphs for text."""
    opts = subset.Options()
    opts.flavor = "woff2"
    opts.layout_features = ["kern"]
    opts.hinting = False
    opts.desubroutinize = True
    opts.notdef_outline = False
    opts.name_IDs = [1, 2]
    opts.drop_tables += ["DSIG", "STAT", "meta", "FFTM"]
    font = TTFont(io.BytesIO(_save(font)))  # the subsetter mutates; work on a copy
    sub = subset.Subsetter(opts)
    sub.populate(text=text)
    sub.subset(font)
    font.flavor = "woff2"
    return base64.b64encode(_save(font)).decode()


class Kerner:
    """Pair kerning from the GPOS 'kern' feature (formats 1 and 2)."""

    def __init__(self, font):
        gpos = font["GPOS"].table
        idx = sorted({i for fr in gpos.FeatureList.FeatureRecord if fr.FeatureTag == "kern"
                      for i in fr.Feature.LookupListIndex})
        self.lookups = []
        for i in idx:
            lk = gpos.LookupList.Lookup[i]
            subs = []
            for st in lk.SubTable:
                if lk.LookupType == 9:
                    if st.ExtensionLookupType != 2:
                        continue
                    st = st.ExtSubTable
                elif lk.LookupType != 2:
                    continue
                subs.append(st)
            self.lookups.append(subs)

    def __call__(self, left, right):
        total = 0
        for subs in self.lookups:
            for st in subs:
                glyphs = st.Coverage.glyphs
                if left not in glyphs:
                    continue
                if st.Format == 1:
                    rec = next((p for p in st.PairSet[glyphs.index(left)].PairValueRecord
                                if p.SecondGlyph == right), None)
                    if rec is None:
                        continue
                    v = rec.Value1
                else:
                    c1 = st.ClassDef1.classDefs.get(left, 0)
                    c2 = st.ClassDef2.classDefs.get(right, 0)
                    v = st.Class1Record[c1].Class2Record[c2].Value1
                total += (getattr(v, "XAdvance", 0) or 0) if v else 0
                break
        return total


def num(v):
    s = f"{v:.1f}"
    return s[:-2] if s.endswith(".0") else s


def outline(font, text, x, y, size):
    """Return (svg path d, end x) for text set on the (x, y) baseline."""
    cmap, gs, hmtx = font.getBestCmap(), font.getGlyphSet(), font["hmtx"]
    kern = Kerner(font)
    scale = size / font["head"].unitsPerEm
    pen = SVGPathPen(gs, ntos=num)
    prev = None
    for ch in text:
        g = cmap[ord(ch)]
        if prev:
            x += kern(prev, g) * scale
        gs[g].draw(TransformPen(pen, (scale, 0, 0, -scale, x, y)))
        x += hmtx[g][0] * scale
        prev = g
    return pen.getCommands(), x


# ---- layout -----------------------------------------------------------------
W, H = 880, 300
EYEBROW = "ROY ZHU · SOFTWARE ENGINEER · WATERLOO, ON"
SUB = ["AI engineering · agentic coding", "on-device LLM on Apple Silicon"]
TITLE_SIZE = 50
MONO_SIZE = 20
NODES = [("01", "Agent"), ("02", "MCP"), ("03", "MLX · ANE")]
STAMP = "RZ-2026 · REV 16 · 1:1"
SPAN = "16 yrs"
BOX_X, BOX_W, BOX_H, BOX_Y0, BOX_STEP = 620, 180, 40, 20, 80
LEFT_LIMIT = 552  # the right column (grid) starts here


def hero(theme, paths, fonts_css):
    c = THEMES[theme]
    cx = BOX_X + BOX_W / 2
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        'role="img" aria-labelledby="t">',
        '<title id="t">Roy Zhu — Big systems taught me to build small ones.</title>',
        "<style>",
        fonts_css,
        f".m{{font-family:{MONO};font-size:{MONO_SIZE}px}}"
        ".w5{font-weight:500}"
        f".ink{{fill:{c['ink']}}}.mut{{fill:{c['muted']}}}.acc{{fill:{c['accent']}}}"
        f".box{{fill:none;stroke:{c['ink']};stroke-width:1.25}}"
        f".dim{{fill:none;stroke:{c['muted']};stroke-width:1}}"
        f".ext{{fill:none;stroke:{c['rule']};stroke-width:1}}"
        f".flow{{fill:none;stroke:{c['accent']};stroke-width:1.5;stroke-dasharray:4 6;"
        "animation:flow 6s linear infinite}"
        "@keyframes flow{to{stroke-dashoffset:-60}}"
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}}",
        "</style>",
        "<defs>",
        '<pattern id="g" width="20" height="20" patternUnits="userSpaceOnUse">'
        f'<path d="M20 0H0V20" fill="none" stroke="{c["rule"]}" stroke-width=".6"/></pattern>',
        '<radialGradient id="rg" cx="0.55" cy="0.45" r="0.62">'
        '<stop offset="0" stop-color="#fff"/><stop offset="0.6" stop-color="#fff" stop-opacity="0.7"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>',
        f'<mask id="mk"><rect x="{LEFT_LIMIT}" y="0" width="{W - LEFT_LIMIT}" height="248" fill="url(#rg)"/></mask>',
        "</defs>",
        # left column
        "<g>",
        f'<text class="m w5 mut" x="32" y="48">{EYEBROW}</text>',
        f'<path class="ink" d="{paths["t1"]}"/>',
        f'<path class="ink" d="{paths["t2a"]}"/>',
        f'<path class="acc" d="{paths["t2b"]}"/>',
        f'<text class="m mut" x="32" y="214">{SUB[0]}</text>',
        f'<text class="m mut" x="32" y="242">{SUB[1]}</text>',
        "</g>",
    ]
    # dimension annotation:  --|<-- 16 yrs -->|--
    y, x0, x1 = 276, 48, 496
    mid = (x0 + x1) / 2
    half = mono_width(SPAN, MONO_SIZE) / 2 + 10
    out += [
        "<g>",
        f'<path class="ext" d="M32 {y}H{x0}M{x1} {y}H{x1 + 16}M{x0} {y - 12}V{y + 12}M{x1} {y - 12}V{y + 12}"/>',
        f'<path class="dim" d="M{x0} {y}H{num(mid - half)}M{num(mid + half)} {y}H{x1}"/>',
        f'<path class="mut" d="M{x0} {y}l9 -4v8zM{x1} {y}l-9 -4v8z"/>',
        f'<text class="m ink" x="{num(mid)}" y="{y + 7}" text-anchor="middle">{SPAN}</text>',
        "</g>",
    ]
    # right column: grid + Agent -> MCP -> MLX/ANE
    out.append(f'<rect x="{LEFT_LIMIT}" y="0" width="{W - LEFT_LIMIT}" height="248" '
               'fill="url(#g)" mask="url(#mk)"/>')
    for i, (idx, label) in enumerate(NODES):
        top = BOX_Y0 + i * BOX_STEP
        d = f"M{BOX_X} {top}h{BOX_W}v{BOX_H}h-{BOX_W}z"
        out += [
            f'<path class="box" d="{d}"/>',
            f'<text class="m mut" x="576" y="{top + 27}">{idx}</text>',
            f'<text class="m w5 ink" x="{num(cx)}" y="{top + 27}" text-anchor="middle">{label}</text>',
        ]
        if i:  # downward connector into this box
            y0, y1 = top - BOX_STEP + BOX_H, top
            out += [f'<path class="flow" d="M{num(cx)} {y0}V{y1 - 6}"/>',
                    f'<path class="acc" d="M{num(cx)} {y1}l-5 -8h10z"/>']
    # return loop: results flow back up to the agent
    y_top = BOX_Y0 + BOX_H / 2
    y_bot = BOX_Y0 + 2 * BOX_STEP + BOX_H / 2
    right = BOX_X + BOX_W
    out += [f'<path class="flow" d="M{right} {num(y_bot)}H{right + 36}V{num(y_top)}H{right + 6}"/>',
            f'<path class="acc" d="M{right} {num(y_top)}l8 -5v10z"/>']
    # title block
    sw = mono_width(STAMP, MONO_SIZE) + 20
    sx = W - 20 - sw
    out += [
        "<g>",
        f'<rect x="{num(sx)}" y="254" width="{num(sw)}" height="34" fill="none" stroke="{c["rule"]}"/>',
        f'<text class="m w5 mut" x="{num(sx + sw / 2)}" y="278" text-anchor="middle">{STAMP}</text>',
        "</g>",
        "</svg>",
    ]
    return "\n".join(out) + "\n"


def main():
    src = fetch()
    roman = serif(src["newsreader.ttf"], 500, 50)
    italic = serif(src["newsreader-italic.ttf"], 500, 50)
    mono4 = TTFont(src["plex-mono-400.woff2"])
    mono5 = TTFont(src["plex-mono-500.woff2"])

    paths = {}
    paths["t1"], end1 = outline(roman, "Big systems taught me", 32, 112, TITLE_SIZE)
    paths["t2a"], x = outline(roman, "to build ", 32, 168, TITLE_SIZE)
    paths["t2b"], end2 = outline(italic, "small ones.", x, 168, TITLE_SIZE)
    widest_mono = max(mono_width(s, MONO_SIZE) for s in [EYEBROW, *SUB])
    for name, end in (("title 1", end1), ("title 2", end2), ("mono", 32 + widest_mono)):
        if end > LEFT_LIMIT:
            sys.exit(f"{name} ends at {end:.0f}px, past the left column ({LEFT_LIMIT}px)")
    print(f"title widths: {end1 - 32:.0f}px, {end2 - 32:.0f}px; mono {widest_mono:.0f}px")

    text4 = "".join(SUB) + SPAN + "".join(i for i, _ in NODES)
    text5 = EYEBROW + STAMP + "".join(n for _, n in NODES)
    css = (font_face("RZ Plex Mono", woff2_subset(mono4, text4), 400)
           + font_face("RZ Plex Mono", woff2_subset(mono5, text5), 500))
    ASSETS.mkdir(exist_ok=True)
    for theme in THEMES:
        out = ASSETS / f"hero-{theme}.svg"
        out.write_text(hero(theme, paths, css), encoding="utf-8")
        print(f"{out.relative_to(ROOT)}  {out.stat().st_size / 1024:.1f} KB")

    # fonts reused by build_profile.py (stdlib only, so it cannot subset itself)
    card_serif = serif(src["newsreader.ttf"], 500, 30)
    mod = ROOT / "scripts" / "fontdata.py"
    mod.write_text(
        '"""Generated by build_hero.py: base64 WOFF2 subsets (printable ASCII).\n\n'
        "IBM Plex Mono and Newsreader are licensed under the SIL Open Font License 1.1.\n"
        '"""\n'
        f'MONO_400 = "{woff2_subset(mono4, ASCII)}"\n'
        f'MONO_500 = "{woff2_subset(mono5, ASCII)}"\n'
        f'SERIF_500 = "{woff2_subset(card_serif, ASCII)}"\n',
        encoding="utf-8",
    )
    print(f"{mod.relative_to(ROOT)}  {mod.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
