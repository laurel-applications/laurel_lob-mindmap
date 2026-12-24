"""Colour helpers: automatic branch palettes and tone derivation.

The editor assigns connector (edge) colours automatically so the user never
has to pick them by hand. A node and the connector that feeds it share the
same hue: a soft pastel for the node, a saturated tone for the line.
"""

from __future__ import annotations

import colorsys

NEUTRAL_EDGE_COLOR = "#94A3B8"

# Well separated hues so neighbouring branches never look alike.
PALETTE_HUES: tuple[int, ...] = (
    213, 145, 35, 5, 275, 175, 330, 240, 25, 190, 100, 310,
)

PASTEL_SATURATION = 62
PASTEL_LIGHTNESS = 91
LINE_SATURATION = 68
LINE_LIGHTNESS = 42


def pastel_color(hue: int) -> str:
    """A very light version of a hue, kept for surfaces and badges."""
    return hsl_to_hex(hue, PASTEL_SATURATION, PASTEL_LIGHTNESS)


def hex_to_rgb(value: str) -> tuple[float, float, float]:
    """``"#0F766E"`` -> ``(0.059, 0.463, 0.431)``."""
    raw = (value or "").strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(char * 2 for char in raw)
    if len(raw) != 6:
        raise ValueError(f"invalid hex colour: {value!r}")
    return tuple(int(raw[index:index + 2], 16) / 255 for index in (0, 2, 4))


def rgb_to_hex(rgb) -> str:
    """RGB floats (0..1) -> ``"#rrggbb"``."""
    return "#" + "".join(
        f"{max(0, min(255, round(channel * 255))):02x}" for channel in rgb
    )


def hex_to_hsl(value: str) -> tuple[float, float, float]:
    """``"#0F766E"`` -> ``(hue, saturation, lightness)`` in percent/degrees."""
    red, green, blue = hex_to_rgb(value)
    hue, lightness, saturation = colorsys.rgb_to_hls(red, green, blue)
    return hue * 360.0, saturation * 100.0, lightness * 100.0


def hsl_to_hex(hue: float, saturation: float, lightness: float) -> str:
    """HSL (degrees/percent) -> ``"#rrggbb"``."""
    red, green, blue = colorsys.hls_to_rgb(
        (hue % 360.0) / 360.0, lightness / 100.0, saturation / 100.0
    )
    return rgb_to_hex((red, green, blue))


def auto_branch_colors(seed: int) -> tuple[str, str]:
    """Pick the colour of a branch.

    The editor draws free text with coloured connectors, so the node colour
    and the connector colour are the same saturated tone. The seed is the node
    id, so colours are scattered across the palette and stay stable once
    persisted.
    """
    index = (int(seed) * 7 + 3) % len(PALETTE_HUES)
    hue = PALETTE_HUES[index]
    color = hsl_to_hex(hue, LINE_SATURATION, LINE_LIGHTNESS)
    return color, color


def derive_edge_color(fill: str) -> str:
    """Derive the connector colour that matches a node fill.

    Same hue, more saturated and darker. Achromatic fills (white, grey) fall
    back to a neutral slate so the line stays readable.
    """
    try:
        hue, saturation, lightness = hex_to_hsl(fill)
    except ValueError:
        return NEUTRAL_EDGE_COLOR
    if saturation <= 6:
        return NEUTRAL_EDGE_COLOR
    return hsl_to_hex(
        hue,
        max(saturation, LINE_SATURATION),
        min(max(lightness, LINE_LIGHTNESS), 46),
    )
