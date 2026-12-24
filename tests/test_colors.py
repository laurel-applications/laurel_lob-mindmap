import pytest

from app.colors import (
    NEUTRAL_EDGE_COLOR,
    auto_branch_colors,
    derive_edge_color,
    hex_to_hsl,
    hex_to_rgb,
    hsl_to_hex,
    rgb_to_hex,
)


def test_hex_to_rgb_accepts_short_and_long_forms():
    assert hex_to_rgb("#FFFFFF") == (1.0, 1.0, 1.0)
    assert hex_to_rgb("fff") == (1.0, 1.0, 1.0)
    assert hex_to_rgb("#000000") == (0.0, 0.0, 0.0)


def test_hex_to_rgb_rejects_invalid_values():
    with pytest.raises(ValueError):
        hex_to_rgb("#12345")
    with pytest.raises(ValueError):
        hex_to_rgb("not-a-colour")


def test_rgb_to_hex_round_trip():
    assert rgb_to_hex((1.0, 1.0, 1.0)) == "#ffffff"
    assert rgb_to_hex((0.0, 0.0, 0.0)) == "#000000"
    assert hex_to_rgb(rgb_to_hex((0.2, 0.4, 0.6))) == pytest.approx((0.2, 0.4, 0.6))


def test_rgb_to_hex_clamps_out_of_range_channels():
    assert rgb_to_hex((2.0, -1.0, 0.5)) == "#ff0080"


def test_hex_to_hsl_and_back():
    hue, saturation, lightness = hex_to_hsl("#0F766E")

    assert 160 < hue < 180
    assert 70 < saturation < 85
    assert 25 < lightness < 35
    assert hsl_to_hex(hue, saturation, lightness) == "#0f766e"


def test_hsl_to_hex_handles_the_hue_wrap():
    assert hsl_to_hex(360, 100, 50) == "#ff0000"


def test_auto_branch_colors_are_distinct_and_stable():
    fill, line = auto_branch_colors(3)

    assert fill.startswith("#") and len(fill) == 7
    assert line.startswith("#") and len(line) == 7
    # The editor draws free text: the node and its connector share the colour.
    assert fill == line
    assert auto_branch_colors(3) == (fill, line)


def test_auto_branch_colors_spread_across_the_palette():
    fills = {auto_branch_colors(seed)[0] for seed in range(1, 12)}

    assert len(fills) >= 10


def test_derive_edge_color_keeps_the_hue_and_darkens():
    derived = derive_edge_color("#FFE082")
    hue, _, _ = hex_to_hsl("#FFE082")
    derived_hue, saturation, lightness = hex_to_hsl(derived)

    assert abs(derived_hue - hue) < 3
    assert saturation > 50
    assert lightness < 50


def test_derive_edge_color_falls_back_for_achromatic_fills():
    assert derive_edge_color("#FFFFFF") == NEUTRAL_EDGE_COLOR
    assert derive_edge_color("#808080") == NEUTRAL_EDGE_COLOR


def test_derive_edge_color_falls_back_for_invalid_fills():
    assert derive_edge_color("nope") == NEUTRAL_EDGE_COLOR
