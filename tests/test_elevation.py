import unittest

from luker_launcher.ui.elevation import (
    ELEVATION_1,
    ELEVATION_2,
    ELEVATION_4,
    ELEVATION_8,
    SHADOW_PASSES,
    normalize_elevation,
    shadow_image,
    shadow_margin,
    should_render_shadow,
)


class ElevationSpecTests(unittest.TestCase):
    def test_normalizes_to_supported_levels(self):
        self.assertEqual(normalize_elevation(0), ELEVATION_1)
        self.assertEqual(normalize_elevation(1), ELEVATION_1)
        self.assertEqual(normalize_elevation(3), ELEVATION_2)
        self.assertEqual(normalize_elevation(5), ELEVATION_4)
        self.assertEqual(normalize_elevation(99), ELEVATION_8)

    def test_each_level_has_two_shadow_passes(self):
        for level in (ELEVATION_1, ELEVATION_2, ELEVATION_4, ELEVATION_8):
            with self.subTest(level=level):
                self.assertEqual(len(SHADOW_PASSES[level]), 2)

    def test_margin_scales_with_dpi(self):
        self.assertEqual(shadow_margin(ELEVATION_1, 1.0), 6)
        self.assertEqual(shadow_margin(ELEVATION_1, 1.5), 8)
        self.assertEqual(shadow_margin(ELEVATION_4, 1.0), 32)
        self.assertEqual(shadow_margin(ELEVATION_8, 1.0), 44)

    def test_compact_shadow_scale_reduces_margin(self):
        self.assertEqual(shadow_margin(ELEVATION_4, 1.0, 0.45), 16)
        self.assertEqual(shadow_margin(ELEVATION_4, 1.5, 0.45), 23)
        self.assertLess(
            shadow_margin(ELEVATION_4, 1.0, 0.45),
            shadow_margin(ELEVATION_4, 1.0),
        )


class ShadowImageTests(unittest.TestCase):
    def setUp(self):
        shadow_image.cache_clear()

    def test_image_size_includes_margin(self):
        image = shadow_image((100, 50), 4, ELEVATION_1, 1.0)
        self.assertEqual(image.size, (112, 62))

    def test_image_size_and_margin_follow_scale(self):
        image = shadow_image((100, 50), 4, ELEVATION_1, 1.5)
        self.assertEqual(image.size, (166, 91))

    def test_compact_shadow_uses_smaller_image(self):
        image = shadow_image((100, 50), 4, ELEVATION_4, 1.0, 0.45)
        self.assertEqual(image.size, (132, 82))

    def test_corners_are_transparent_and_bottom_has_shadow(self):
        image = shadow_image((100, 50), 4, ELEVATION_1, 1.0)
        self.assertEqual(image.getpixel((0, 0))[3], 0)
        self.assertGreater(image.getextrema()[3][1], 0)

    def test_cache_reuses_same_parameters(self):
        first = shadow_image((100, 50), 4, ELEVATION_2, 1.0)
        second = shadow_image((100, 50), 4, ELEVATION_2, 1.0)
        info = shadow_image.cache_info()
        self.assertIs(first, second)
        self.assertEqual(info.hits, 1)
        self.assertEqual(info.misses, 1)

    def test_cache_key_includes_level_and_scale(self):
        first = shadow_image((100, 50), 4, ELEVATION_1, 1.0)
        second = shadow_image((100, 50), 4, ELEVATION_2, 1.0)
        third = shadow_image((100, 50), 4, ELEVATION_1, 1.5)
        self.assertIsNot(first, second)
        self.assertIsNot(first, third)
        self.assertEqual(shadow_image.cache_info().misses, 3)


class ShadowModeTests(unittest.TestCase):
    def test_only_shadow_mode_with_valid_size_renders(self):
        self.assertTrue(should_render_shadow('shadow', 100, 50))
        self.assertFalse(should_render_shadow('tonal', 100, 50))
        self.assertFalse(should_render_shadow('shadow', 1, 50))
        self.assertFalse(should_render_shadow('shadow', 100, 1))


if __name__ == '__main__':
    unittest.main()
