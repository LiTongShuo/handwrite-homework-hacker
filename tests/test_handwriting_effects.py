import argparse
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from render_project import HandwritingEffects, bounded_float, default_skill_root, load_renderer, renderer_with_effects


class EffectsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.upstream = load_renderer(default_skill_root())

    def make_renderer(self, drift=0.035, tilt=0.55):
        args = argparse.Namespace(config=None, dpi=240, font_size=10, seed=123)
        config = self.upstream.make_config(args)
        config.handwriting.perturb_y_sigma_px = 10 * 240 / 72 * drift
        config.handwriting.math_perturb_y_sigma_ratio = drift
        renderer = renderer_with_effects(self.upstream, HandwritingEffects(tilt, drift, drift))
        return renderer(config, Path.cwd(), 2)

    def test_seed_reproduces_tilt_and_varies_by_line(self):
        effect = HandwritingEffects()
        first = [effect.angle(123, f'line:{i}') for i in range(20)]
        self.assertEqual(first, [effect.angle(123, f'line:{i}') for i in range(20)])
        self.assertNotEqual(first, [effect.angle(124, f'line:{i}') for i in range(20)])
        self.assertEqual(len(set(first)), len(first))
        self.assertTrue(all(-0.55 <= angle <= 0.55 for angle in first))

    def test_rotation_reserves_space_and_zero_preserves_image(self):
        image = Image.new('RGBA', (300, 40))
        ImageDraw.Draw(image).rectangle((2, 2, 297, 37), fill='blue')
        result = HandwritingEffects(line_tilt_deg=3).rotate(image, 123, 'line')
        self.assertGreater(result.height, image.height)
        self.assertIs(HandwritingEffects(line_tilt_deg=0).rotate(image, 123, 'line'), image)

    def test_invalid_effect_parameters_are_rejected(self):
        for value in ['-1', 'nan', 'inf', '5.1']:
            with self.assertRaises(argparse.ArgumentTypeError):
                bounded_float(5)(value)

    def test_real_character_drift_is_repeatable_and_can_be_disabled(self):
        still = self.make_renderer(drift=0, tilt=0)
        moving = self.make_renderer(drift=0.08, tilt=0)
        args = ('一二三四五六七八九十', 40, 1000)
        before = still.engine.render_line(*args, seed_extra='drift-test')
        after = moving.engine.render_line(*args, seed_extra='drift-test')
        again = moving.engine.render_line(*args, seed_extra='drift-test')
        self.assertEqual((after.size, after.tobytes()), (again.size, again.tobytes()))
        self.assertNotEqual((before.size, before.tobytes()), (after.size, after.tobytes()))

    def test_wrapped_text_and_inline_math_stay_within_column(self):
        from markdown_to_handwrite.markdown_parser import InlinePart
        renderer = self.make_renderer(tilt=5)
        renderer.active_token = 'bounds-test'
        parts = [InlinePart('text', '一二三四五六七八九十' * 8),
                 InlinePart('math', r'\frac{x^2+1}{2}'), InlinePart('text', '计算结果。')]
        lines = renderer._layout_rich_parts(parts, 33, renderer.content_w, 38, 'paragraph:test')
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(line.width <= renderer.content_w for line in lines))
        for line in lines:
            for visual, baseline in line.visuals:
                self.assertGreaterEqual(line.baseline - baseline, 0)
                self.assertLessEqual(line.baseline - baseline + visual.height, line.height)

    def test_long_formula_is_cached_without_repeated_rotation(self):
        renderer = self.make_renderer(tilt=5)
        renderer.active_token = 'formula-test'
        formula = r'\frac{d}{dx}x^{n+1}=(n+1)x^n'
        first = renderer._render_formula_image(formula, 'first')
        second = renderer._render_formula_image(formula, 'second')
        self.assertIs(first, second)
        self.assertLessEqual(first.width, renderer.content_w - renderer._formula_indent())


if __name__ == '__main__':
    unittest.main()
