"""Shared palette and font stacks for the profile SVGs (stdlib only).

Colours follow the architect theme of royzhu.dev. Every SVG has a
transparent background, so the same file works on GitHub Light, Dark and
Dark Dimmed; README.md picks the light or dark file with <picture>.
"""

THEMES = {
    "light": {
        "ink": "#2D261B",
        "muted": "#6B6254",
        "rule": "#D6C8A4",
        "card": "rgba(253,251,244,0.65)",
        "accent": "#8B402B",
        "base": "#FDFBF4",  # colour the accent is mixed toward for tints
    },
    "dark": {
        "ink": "#EAEFEB",
        "muted": "#96A59D",
        "rule": "#465850",
        "card": "rgba(28,37,34,0.45)",
        "accent": "#45B084",
        "base": "#1C2522",
    },
}

MONO = "'RZ Plex Mono','IBM Plex Mono',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
SERIF = "'RZ Newsreader',Newsreader,'Iowan Old Style',Georgia,serif"
MONO_ADVANCE = 0.6  # IBM Plex Mono advance width, in em


def font_face(family, b64, weight=400, style="normal"):
    return (
        f"@font-face{{font-family:'{family}';"
        f"src:url(data:font/woff2;base64,{b64}) format('woff2');"
        f"font-weight:{weight};font-style:{style}}}"
    )


def mono_width(text, size):
    return len(text) * size * MONO_ADVANCE


def mix(hex_a, hex_b, t):
    """Blend hex_a toward hex_b; t=1 gives hex_a, t=0 gives hex_b."""
    a = [int(hex_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(hex_b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x * t + y * (1 - t)):02X}" for x, y in zip(a, b))
