import colorsys
import unittest

from luker_launcher.theme import (
    DEFAULT_THEME,
    LEGACY_THEME_ALIASES,
    LOGO_BAR_COLORS,
    LOGO_BAR_RGB,
    LOGO_STOPPED_COLOR,
    PRESET_THEMES,
    THEME_COLOR_KEYS,
    _parse_hex_color,
    contrast_ratio,
    get_theme_colors,
    is_light_color,
    logo_bar_brightness,
    logo_bar_glow_color,
    mix_color,
    readable_text_color,
    relative_luminance,
    shade_color,
    theme_elevation_mode,
    theme_supports_blur,
)
from luker_launcher.ui.icons import THEME_ICON_KINDS

REQUIRED_COLOR_KEYS = (
    "bg",
    "card",
    "card_hover",
    "border",
    "text",
    "text_dim",
    "text_muted",
    "accent",
    "on_accent",
    "success",
    "error",
    "warning",
    "info",
)


class ThemeTests(unittest.TestCase):
    def test_default_theme_exists(self):
        self.assertIn(DEFAULT_THEME, PRESET_THEMES)

    def test_theme_set_and_display_names(self):
        self.assertEqual(
            tuple(PRESET_THEMES),
            ('keji_orange', 'jingfen_purple', 'dagong_white', 'deepseek'),
        )
        self.assertEqual(
            {name: (theme['name'], theme['short_name']) for name, theme in PRESET_THEMES.items()},
            {
                'keji_orange': ('克己橙', '克己橙'),
                'jingfen_purple': ('精分紫', '精分紫'),
                'dagong_white': ('万象白', '万象白'),
                'deepseek': ('DeepSeek 无忧蓝', '无忧蓝'),
            },
        )

    def test_removed_themes_are_absent(self):
        for name in ('forest_green', 'crimson'):
            self.assertNotIn(name, PRESET_THEMES)

    def test_all_themes_have_colors_and_metadata(self):
        for name, theme in PRESET_THEMES.items():
            with self.subTest(theme=name):
                for key in REQUIRED_COLOR_KEYS:
                    self.assertIn(key, theme)
                self.assertTrue(theme["name"])
                self.assertTrue(theme["short_name"])
                self.assertTrue(theme["icon"])
                self.assertTrue(theme["brand_icon"])

    def test_invalid_theme_falls_back_to_default(self):
        colors = get_theme_colors("not-a-theme")
        expected = {key: PRESET_THEMES[DEFAULT_THEME][key] for key in REQUIRED_COLOR_KEYS}
        self.assertEqual(colors, expected)

    def test_theme_colors_include_only_color_keys(self):
        colors = get_theme_colors(DEFAULT_THEME)

        self.assertEqual(tuple(colors), THEME_COLOR_KEYS)
        self.assertEqual(THEME_COLOR_KEYS, REQUIRED_COLOR_KEYS)
        for metadata in ("name", "short_name", "icon", "brand_icon", "card_image", "log_image"):
            self.assertNotIn(metadata, colors)

    def test_legacy_aliases_point_to_existing_themes(self):
        for legacy, current in LEGACY_THEME_ALIASES.items():
            with self.subTest(legacy=legacy):
                self.assertIn(current, PRESET_THEMES)
                self.assertNotIn(legacy, PRESET_THEMES)

    def test_cloud_gray_alias_migrates_to_dagong_white(self):
        self.assertEqual(LEGACY_THEME_ALIASES["cloud_gray"], "dagong_white")

    def test_ocean_cyan_alias_migrates_to_deepseek(self):
        self.assertEqual(LEGACY_THEME_ALIASES["ocean_cyan"], "deepseek")

    def test_renamed_theme_ids_migrate(self):
        for legacy, current in (
            ("summer", "keji_orange"),
            ("deep_blue", "keji_orange"),
            ("purple_night", "jingfen_purple"),
            ("mist_gray", "dagong_white"),
        ):
            with self.subTest(legacy=legacy):
                self.assertEqual(LEGACY_THEME_ALIASES[legacy], current)

    def test_removed_themes_fall_back_to_jingfen_purple(self):
        for legacy in ("forest_green", "crimson", "rose_pink"):
            with self.subTest(legacy=legacy):
                self.assertEqual(LEGACY_THEME_ALIASES[legacy], "jingfen_purple")

    def test_deepseek_theme_declares_card_and_log_art(self):
        theme = PRESET_THEMES["deepseek"]

        self.assertEqual(theme["short_name"], "无忧蓝")
        self.assertEqual(theme["card_image"], "luker_launcher/assets/deepseek/card.png")
        self.assertEqual(
            theme["log_image"],
            "luker_launcher/assets/deepseek/character.png",
        )

    def test_keji_orange_theme_declares_card_and_log_art(self):
        theme = PRESET_THEMES["keji_orange"]

        self.assertEqual(theme["short_name"], "克己橙")
        self.assertEqual(theme["card_image"], "luker_launcher/assets/claude/card.png")
        self.assertEqual(
            theme["log_image"],
            "luker_launcher/assets/claude/character.png",
        )

    def test_returned_theme_is_a_copy(self):
        colors = get_theme_colors(DEFAULT_THEME)
        colors["bg"] = "#000000"
        self.assertNotEqual(PRESET_THEMES[DEFAULT_THEME]["bg"], "#000000")

    def test_dagong_white_is_the_only_theme_without_blur(self):
        for name in PRESET_THEMES:
            with self.subTest(theme=name):
                self.assertEqual(theme_supports_blur(name), name != "dagong_white")

    def test_theme_icons_are_known_kinds(self):
        for name, theme in PRESET_THEMES.items():
            with self.subTest(theme=name):
                self.assertIn(theme["icon"], THEME_ICON_KINDS)

    def test_brand_icons_map_to_expected_assets(self):
        self.assertEqual(
            {name: theme["brand_icon"] for name, theme in PRESET_THEMES.items()},
            {
                'keji_orange': 'luker_launcher/assets/claude/icon.png',
                'jingfen_purple': 'luker_launcher/assets/gemini/icon.png',
                'dagong_white': 'luker_launcher/assets/gpt/icon.png',
                'deepseek': 'luker_launcher/assets/deepseek/icon.png',
            },
        )

    def test_unknown_theme_uses_default_blur_support(self):
        self.assertEqual(theme_supports_blur("not-a-theme"), theme_supports_blur(DEFAULT_THEME))


class LogoColorTests(unittest.TestCase):
    def test_brightness_wraps_per_bar(self):
        self.assertAlmostEqual(logo_bar_brightness(0, 0.0), 0.7)
        self.assertEqual(logo_bar_brightness(1, 0.0), logo_bar_brightness(0, 0.25))

    def test_custom_brightness_range(self):
        self.assertAlmostEqual(
            logo_bar_brightness(0, 0.0, center=0.6, amplitude=0.4),
            0.6,
        )
        self.assertAlmostEqual(
            logo_bar_brightness(0, 0.25, center=0.6, amplitude=0.4),
            1.0,
        )
        self.assertAlmostEqual(
            logo_bar_brightness(0, 0.75, center=0.6, amplitude=0.4),
            0.2,
        )


class LogoGlowColorTests(unittest.TestCase):
    def test_stopped_color_matches_tray_icon(self):
        self.assertEqual(LOGO_STOPPED_COLOR, '#6e7681')

    def test_glow_dims_to_forty_percent(self):
        self.assertEqual(
            logo_bar_glow_color(0, 0.75),
            shade_color(LOGO_BAR_COLORS[0], 0.4),
        )

    def test_glow_peaks_at_base_color(self):
        self.assertEqual(logo_bar_glow_color(0, 0.25), LOGO_BAR_COLORS[0])

    def test_glow_range_is_visible_on_every_bar(self):
        def channels(color: str) -> tuple[int, int, int]:
            return (
                int(color[1:3], 16),
                int(color[3:5], 16),
                int(color[5:7], 16),
            )

        for index in range(4):
            with self.subTest(index=index):
                samples = [channels(logo_bar_glow_color(index, phase / 20)) for phase in range(20)]
                channel_ranges = [
                    max(sample[channel] for sample in samples)
                    - min(sample[channel] for sample in samples)
                    for channel in range(3)
                ]
                self.assertGreater(max(channel_ranges), 100)


class LogoPaletteTests(unittest.TestCase):
    def test_blue_and_green_bars_are_hue_separated(self):
        def hue(rgb: tuple[int, int, int]) -> float:
            return colorsys.rgb_to_hsv(*(channel / 255 for channel in rgb))[0] * 360

        self.assertGreaterEqual(abs(hue(LOGO_BAR_RGB[2]) - hue(LOGO_BAR_RGB[3])), 35)


class ShadeColorTests(unittest.TestCase):
    def test_darkens_each_channel(self):
        self.assertEqual(shade_color("#3fb950", 0.75), "#2f8b3c")

    def test_clamps_brightness(self):
        self.assertEqual(shade_color("#ffffff", 2), "#ffffff")
        self.assertEqual(shade_color("#000000", 10), "#000000")

    def test_invalid_color_is_returned_unchanged(self):
        self.assertEqual(shade_color("not-a-color", 0.5), "not-a-color")


class MixColorTests(unittest.TestCase):
    def test_blends_channels(self):
        self.assertEqual(mix_color("#000000", "#ffffff", 0.5), "#808080")
        self.assertEqual(mix_color("#ff0000", "#0000ff", 0.5), "#800080")

    def test_ratio_is_clamped(self):
        self.assertEqual(mix_color("#102030", "#ffffff", 2), "#ffffff")
        self.assertEqual(mix_color("#102030", "#ffffff", -1), "#102030")

    def test_invalid_colors_return_base(self):
        self.assertEqual(mix_color("not-a-color", "#ffffff", 0.5), "not-a-color")
        self.assertEqual(mix_color("#102030", "not-a-color", 0.5), "#102030")


class LightColorTests(unittest.TestCase):
    def test_light_and_dark_backgrounds(self):
        self.assertTrue(is_light_color("#f0ede8"))
        self.assertTrue(is_light_color(PRESET_THEMES["dagong_white"]["bg"]))
        self.assertTrue(is_light_color("#ffffff"))
        self.assertFalse(is_light_color(PRESET_THEMES["keji_orange"]["bg"]))
        self.assertFalse(is_light_color("#000000"))

    def test_invalid_color_is_not_light(self):
        self.assertFalse(is_light_color("not-a-color"))
        self.assertFalse(is_light_color("#12345"))


class ElevationModeTests(unittest.TestCase):
    def test_light_opaque_theme_uses_shadow(self):
        self.assertEqual(theme_elevation_mode('dagong_white'), 'shadow')

    def test_dark_themes_use_tonal_surfaces(self):
        for name in ('keji_orange', 'jingfen_purple', 'deepseek'):
            with self.subTest(theme=name):
                self.assertEqual(theme_elevation_mode(name), 'tonal')

    def test_unknown_theme_falls_back_to_default_mode(self):
        self.assertEqual(
            theme_elevation_mode('not-a-theme'),
            theme_elevation_mode(DEFAULT_THEME),
        )


class ContrastTests(unittest.TestCase):
    def test_black_and_white_contrast(self):
        self.assertAlmostEqual(contrast_ratio('#000000', '#ffffff'), 21.0, places=1)
        self.assertEqual(contrast_ratio('#808080', '#808080'), 1.0)
        self.assertEqual(contrast_ratio('not-a-color', '#ffffff'), 0.0)

    def test_relative_luminance_rejects_invalid(self):
        self.assertIsNone(relative_luminance('not-a-color'))
        self.assertGreater(relative_luminance('#ffffff') or 0.0, 0.99)

    def test_semantic_colors_reach_readable_contrast_on_surfaces(self):
        for name, theme in PRESET_THEMES.items():
            for background_key in ('bg', 'card'):
                for semantic_key in ('success', 'error', 'warning'):
                    with self.subTest(
                        theme=name,
                        background=background_key,
                        semantic=semantic_key,
                    ):
                        adjusted = readable_text_color(
                            theme[semantic_key],
                            theme[background_key],
                        )
                        self.assertGreaterEqual(
                            contrast_ratio(adjusted, theme[background_key]),
                            4.5,
                        )

    def test_readable_text_color_keeps_already_readable_color(self):
        self.assertEqual(readable_text_color('#000000', '#ffffff'), '#000000')
        self.assertNotEqual(readable_text_color('#ff0266', '#ffffff'), '#ff0266')


class DagongWhiteTests(unittest.TestCase):
    def test_surfaces_are_neutral_gray(self):
        theme = PRESET_THEMES["dagong_white"]
        for key in ("bg", "card", "card_hover", "border"):
            with self.subTest(key=key):
                channels = [int(theme[key][index : index + 2], 16) for index in (1, 3, 5)]
                self.assertLessEqual(max(channels) - min(channels), 16)


class HexColorParseTests(unittest.TestCase):
    def test_parses_valid_rgb_hex(self):
        self.assertEqual(_parse_hex_color('#aabbcc'), (0xAA, 0xBB, 0xCC))
        self.assertEqual(_parse_hex_color('#000000'), (0, 0, 0))

    def test_rejects_invalid_values(self):
        self.assertIsNone(_parse_hex_color('aabbcc'))
        self.assertIsNone(_parse_hex_color('#abc'))
        self.assertIsNone(_parse_hex_color('#zzzzzz'))


if __name__ == "__main__":
    unittest.main()
