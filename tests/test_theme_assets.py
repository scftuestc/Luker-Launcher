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
BUNDLED_CARD_ART_FADE = {
    "claude": (0.30, "smoothstep"),
    "deepseek": (0.30, "smoothstep"),
    "gemini": (0.30, "smoothstep"),
    "gpt": (0.20, "linear"),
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

    def test_card_art_fades_out_only_at_bottom(self):
        """克己橙/无忧蓝/哈基紫为 30% smoothstep、万象白为 20% 线性的底部渐隐；底边透明。"""
        for theme, card_path in BUNDLED_CARD_ART.items():
            with self.subTest(theme=theme):
                card = theme_assets.load_theme_image(card_path)
                self.assertIsNotNone(card)
                alpha = card.getchannel("A")
                width, height = card.size
                fraction, curve = BUNDLED_CARD_ART_FADE[theme]
                fade = max(1, round(height * fraction))
                inner = max(1, round(fade * 0.10))

                self.assertEqual(alpha.crop((0, height - 1, width, height)).getextrema()[1], 0)

                # 渐隐起点前一行为原图不透明度。
                self.assertEqual(
                    alpha.crop((0, height - fade - 1, width, height - fade)).getextrema()[1],
                    255,
                )
                # 线性首行立即衰减；smoothstep 首行仍为 255，进入带内 10% 后不再有全不透明像素。
                start_row = alpha.crop((0, height - fade, width, height - fade + 1)).getextrema()[1]
                if curve == "linear":
                    self.assertLess(start_row, 255)
                else:
                    self.assertEqual(start_row, 255)
                self.assertLess(
                    alpha.crop((0, height - fade + inner, width, height)).getextrema()[1],
                    255,
                )

                # 底部 5% 最大 alpha 不超过 64，防止渐隐退化成硬边或短带。
                fifth = max(1, round(height * 0.05))
                self.assertLessEqual(
                    alpha.crop((0, height - fifth, width, height)).getextrema()[1],
                    64,
                )

    def test_card_art_keeps_top_and_sides_unfaded(self):
        """顶部与左右 5% 区域保留原图 alpha；旧的四边 5% 掩码会把该带封顶在 250。"""
        for theme, card_path in BUNDLED_CARD_ART.items():
            with self.subTest(theme=theme):
                card = theme_assets.load_theme_image(card_path)
                self.assertIsNotNone(card)
                alpha = card.getchannel("A")
                width, height = card.size
                margin = max(1, round(width * 0.05))
                fraction, _curve = BUNDLED_CARD_ART_FADE[theme]
                fade = max(1, round(height * fraction))
                side_height = height - fade

                self.assertGreaterEqual(
                    alpha.crop((0, 0, width, margin)).getextrema()[1], 251, f"{theme} top"
                )
                for label, box in (
                    ("left", (0, 0, margin, side_height)),
                    ("right", (width - margin, 0, width, side_height)),
                ):
                    self.assertGreaterEqual(
                        alpha.crop(box).getextrema()[1], 251, f"{theme} {label}"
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
