import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from luker_launcher.ui import theme_assets

DEEPSEEK_CARD = "luker_launcher/assets/deepseek/card.png"
DEEPSEEK_CHARACTER = "luker_launcher/assets/deepseek/character.png"
CLAUDE_CARD = "luker_launcher/assets/claude/card.png"
CLAUDE_CHARACTER = "luker_launcher/assets/claude/character.png"
GEMINI_CARD = "luker_launcher/assets/gemini/card.png"
GPT_CARD = "luker_launcher/assets/gpt/card.png"

BUNDLED_THEME_ASSETS = {
    "deepseek": (DEEPSEEK_CARD, DEEPSEEK_CHARACTER),
    "claude": (CLAUDE_CARD, CLAUDE_CHARACTER),
}
BUNDLED_CARD_ART = {
    "deepseek": DEEPSEEK_CARD,
    "claude": CLAUDE_CARD,
    "gemini": GEMINI_CARD,
    "gpt": GPT_CARD,
}

BUNDLED_BRAND_ICONS = {
    "claude": "luker_launcher/assets/claude/icon.png",
    "deepseek": "luker_launcher/assets/deepseek/icon.png",
    "gemini": "luker_launcher/assets/gemini/icon.png",
    "openai": "luker_launcher/assets/gpt/icon.png",
}


class ThemeAssetTests(unittest.TestCase):
    def tearDown(self):
        theme_assets.load_theme_image.cache_clear()

    def test_loads_rgba_image_and_caches_result(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "sample.png"
            Image.new("RGBA", (4, 6), (1, 2, 3, 128)).save(path)

            with patch.object(theme_assets, "resource_path", return_value=path) as resource:
                first = theme_assets.load_theme_image("sample.png")
                second = theme_assets.load_theme_image("sample.png")

        self.assertIs(first, second)
        self.assertIsNotNone(first)
        self.assertEqual(first.mode, "RGBA")
        self.assertEqual(first.size, (4, 6))
        resource.assert_called_once_with("sample.png")

    def test_missing_file_returns_none_and_logs_warning(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "missing.png"
            with (
                patch.object(theme_assets, "resource_path", return_value=path),
                self.assertLogs("luker_launcher.ui.theme_assets", level="WARNING"),
            ):
                self.assertIsNone(theme_assets.load_theme_image("missing.png"))

    def test_corrupt_image_returns_none_and_logs_warning(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "broken.png"
            path.write_bytes(b"not an image")
            with (
                patch.object(theme_assets, "resource_path", return_value=path),
                self.assertLogs("luker_launcher.ui.theme_assets", level="WARNING"),
            ):
                self.assertIsNone(theme_assets.load_theme_image("broken.png"))

    def test_unexpected_errors_are_not_swallowed(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "sample.png"
            path.write_bytes(b"placeholder")
            with (
                patch.object(theme_assets, "resource_path", return_value=path),
                patch.object(theme_assets.Image, "open", side_effect=RuntimeError("bug")),
                self.assertRaises(RuntimeError),
            ):
                theme_assets.load_theme_image("sample.png")

    def test_empty_path_returns_none(self):
        self.assertIsNone(theme_assets.load_theme_image(None))
        self.assertIsNone(theme_assets.load_theme_image(""))

    def test_theme_helpers_read_metadata(self):
        theme = {
            "card_image": "card.png",
            "log_image": "character.png",
            "brand_icon": "brand.png",
        }

        with patch.object(theme_assets, "load_theme_image", side_effect=lambda path: path):
            self.assertEqual(theme_assets.theme_card_image(theme), "card.png")
            self.assertEqual(theme_assets.theme_log_image(theme), "character.png")
            self.assertEqual(theme_assets.theme_brand_icon(theme), "brand.png")
            self.assertIsNone(theme_assets.theme_card_image({}))
            self.assertIsNone(theme_assets.theme_log_image({}))
            self.assertIsNone(theme_assets.theme_brand_icon({}))

    def test_bundled_brand_icons_are_transparent_square_images(self):
        for theme, path in BUNDLED_BRAND_ICONS.items():
            with self.subTest(theme=theme):
                icon = theme_assets.load_theme_image(path)
                self.assertIsNotNone(icon)
                self.assertEqual(icon.mode, "RGBA")
                self.assertEqual(icon.size, (96, 96))
                alpha = icon.getchannel("A")
                width, height = icon.size
                for point in (
                    (0, 0),
                    (width - 1, 0),
                    (0, height - 1),
                    (width - 1, height - 1),
                ):
                    self.assertLessEqual(alpha.getpixel(point), 8, point)
                self.assertGreaterEqual(alpha.getextrema()[1], 200)

    def test_bundled_theme_assets_have_expected_shape(self):
        for theme, (card_path, character_path) in BUNDLED_THEME_ASSETS.items():
            with self.subTest(theme=theme):
                card = theme_assets.load_theme_image(card_path)
                character = theme_assets.load_theme_image(character_path)

                self.assertIsNotNone(card)
                self.assertIsNotNone(character)
                self.assertGreaterEqual(card.width, 768)
                self.assertLessEqual(card.width, 1536)
                self.assertLessEqual(abs(card.width - card.height), 2)
                self.assertGreaterEqual(character.width, 768)
                self.assertLessEqual(character.width, 1536)
                self.assertAlmostEqual(character.width / character.height, 3 / 4, delta=0.02)
                self.assertEqual(card.mode, "RGBA")
                self.assertEqual(character.mode, "RGBA")
                self.assertGreaterEqual(card.getchannel("A").getextrema()[1], 200)
                self.assertGreaterEqual(character.getchannel("A").getextrema()[1], 200)

    def test_all_bundled_card_art_is_square_rgba(self):
        for theme, path in BUNDLED_CARD_ART.items():
            with self.subTest(theme=theme):
                card = theme_assets.load_theme_image(path)
                self.assertIsNotNone(card)
                self.assertEqual(card.size, (1024, 1024))
                self.assertEqual(card.mode, "RGBA")
                self.assertGreaterEqual(card.getchannel("A").getextrema()[1], 200)

    def test_card_art_fades_out_on_all_four_edges(self):
        for theme, card_path in BUNDLED_CARD_ART.items():
            with self.subTest(theme=theme):
                card = theme_assets.load_theme_image(card_path)
                self.assertIsNotNone(card)
                alpha = card.getchannel("A")
                width, height = card.size

                for point in (
                    (0, height // 2),
                    (width - 1, height // 2),
                    (width // 2, 0),
                    (width // 2, height - 1),
                ):
                    self.assertLessEqual(alpha.getpixel(point), 16, point)
                self.assertGreater(alpha.getpixel((width // 2, height // 2)), 200)

    def test_card_art_has_gradual_outer_edge(self):
        """外圈 2.5% 不应出现全不透明像素，避免 5% 渐隐退化成硬边。"""
        for theme, path in BUNDLED_CARD_ART.items():
            with self.subTest(theme=theme):
                card = theme_assets.load_theme_image(path)
                self.assertIsNotNone(card)
                alpha = card.getchannel("A")
                width, height = card.size
                margin = max(1, round(width * 0.025))

                for offset in range(margin):
                    self.assertLess(
                        alpha.crop((offset, 0, offset + 1, height)).getextrema()[1],
                        255,
                        f"{theme} left x={offset}",
                    )
                    self.assertLess(
                        alpha.crop((width - 1 - offset, 0, width - offset, height)).getextrema()[1],
                        255,
                        f"{theme} right x={offset}",
                    )
                    self.assertLess(
                        alpha.crop((0, offset, width, offset + 1)).getextrema()[1],
                        255,
                        f"{theme} top y={offset}",
                    )
                    self.assertLess(
                        alpha.crop((0, height - 1 - offset, width, height - offset)).getextrema()[
                            1
                        ],
                        255,
                        f"{theme} bottom y={offset}",
                    )

    def test_character_art_has_rounded_transparent_corners(self):
        for theme, (_card_path, character_path) in BUNDLED_THEME_ASSETS.items():
            with self.subTest(theme=theme):
                character = theme_assets.load_theme_image(character_path)
                self.assertIsNotNone(character)
                alpha = character.getchannel("A")
                width, height = character.size

                for point in (
                    (0, 0),
                    (width - 1, 0),
                    (0, height - 1),
                    (width - 1, height - 1),
                ):
                    self.assertLessEqual(alpha.getpixel(point), 8, point)
                self.assertGreater(alpha.getpixel((width // 2, height // 2)), 200)


if __name__ == "__main__":
    unittest.main()
