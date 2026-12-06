"""Regression tests: use one BiDi engine, including mixed digits and niqqud."""
from pathlib import Path
import sys
import unittest
from PIL import Image, ImageDraw, ImageFont, features
COMPONENT = Path(__file__).resolve().parents[1] / 'custom_components' / 'trmnl_family_screen'
sys.path.append(str(COMPONENT))
from layout import FamilyScreen

@unittest.skipUnless(features.check_feature('raqm'), 'RAQM unavailable')
class RTLTest(unittest.TestCase):
    def test_logical_text_matches_single_raqm_pass(self):
        fontpath = COMPONENT / 'fonts' / 'NotoSansHebrew-Regular.ttf'
        screen = FamilyScreen(fontpath, fontpath)
        for text, ltr in [('לילה טוב', False), ('שָׁלוֹם עוֹלָם', False), ('חשבון · 12:30', False), ('25/11/2026', True), ('12 / 24°', True)]:
            with self.subTest(text=text):
                actual = Image.new('L', (800, 60), 255)
                expected = actual.copy()
                screen.text(ImageDraw.Draw(actual), text, 790, 5, 780, 30, ltr=ltr)
                font = ImageFont.truetype(fontpath, 30, layout_engine=ImageFont.Layout.RAQM)
                ImageDraw.Draw(expected).text((790,5), text, font=font, fill=0, anchor='rt', direction='ltr' if ltr else 'rtl')
                self.assertEqual(actual.tobytes(), expected.tobytes())


class BasicRTLTest(unittest.TestCase):
    def test_isolated_times_do_not_render_control_glyphs(self):
        fontpath = COMPONENT / 'fonts' / 'NotoSansHebrew-Regular.ttf'
        screen = FamilyScreen(fontpath, fontpath)
        screen.raqm = False
        image = Image.new('L', (500, 80), 255)
        lines, _, visual, _ = screen.wrap_text(ImageDraw.Draw(image), 'חוג · \u206616:30–17:15\u2069', 500, 24)
        self.assertEqual(len(lines), 1)
        rendered = visual(lines[0])
        self.assertIn('16:30–17:15', rendered)
        self.assertNotIn('\u2066', rendered)
        self.assertNotIn('\u2069', rendered)

if __name__ == '__main__': unittest.main()

