"""Project entry point for the installed handwriting renderer."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import random
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image


def default_skill_root():
    checkout = Path(__file__).resolve().parents[1]
    if (checkout / 'scripts/render_notes.py').is_file():
        return checkout
    return Path.home() / '.codex/skills/handwrite-homework-hacker'


@dataclass(frozen=True)
class HandwritingEffects:
    line_tilt_deg: float = 0.55
    char_drift_em: float = 0.035
    math_drift_em: float = 0.022

    def angle(self, seed: int, key: str) -> float:
        digest = hashlib.sha256(f'{seed}:{key}'.encode('utf-8')).digest()
        return random.Random(int.from_bytes(digest[:8], 'big')).uniform(
            -self.line_tilt_deg, self.line_tilt_deg)

    def rotate(self, image: Image.Image, seed: int, key: str) -> Image.Image:
        if self.line_tilt_deg == 0:
            return image
        return image.rotate(self.angle(seed, key), resample=Image.Resampling.BICUBIC,
                            expand=True)


def load_renderer(skill_root: Path):
    script = skill_root / 'scripts' / 'render_notes.py'
    if not script.is_file():
        raise FileNotFoundError(f'Installed handwriting renderer not found: {script}')
    sys.path.insert(0, str(script.parent))
    spec = importlib.util.spec_from_file_location('_project_handwriting_upstream', script)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def renderer_with_effects(upstream, effects: HandwritingEffects):
    from markdown_to_handwrite.renderer import _RichLine

    class EffectsRenderer(upstream.NotesRenderer):
        def _render_rich_items(self, items, size, max_width, normal_line_h, seed_extra):
            line = super()._render_rich_items(items, size, max_width, normal_line_h, seed_extra)
            if not line.width or effects.line_tilt_deg == 0:
                return line
            combined = Image.new('RGBA', (line.width, line.height))
            x = 0
            for visual, baseline in line.visuals:
                combined.alpha_composite(visual, (x, line.baseline - baseline))
                x += visual.width
            image = effects.rotate(combined, self.config.handwriting.seed, seed_extra)
            baseline = line.baseline + (image.height - combined.height) // 2
            # Rotation is measured before wrapping/pagination, including its extra height.
            return _RichLine([(image, baseline)], image.width, image.height, baseline, line.wrapped)

        def _render_formula_image(self, text, seed_extra):
            key = (self.active_token, text, self.content_w, self.config.handwriting.math_font_pt)
            if not hasattr(self, '_effects_formula_cache'):
                self._effects_formula_cache = {}
            if key not in self._effects_formula_cache:
                image = super()._render_formula_image(text, seed_extra)
                image = effects.rotate(image, self.config.handwriting.seed,
                                       f'{self.active_token}:formula:{text}')
                limit = self.content_w - self._formula_indent()
                if image.width > limit:
                    image = image.resize((limit, max(1, round(image.height * limit / image.width))),
                                         Image.Resampling.LANCZOS)
                self._effects_formula_cache[key] = image
            return self._effects_formula_cache[key]

    return EffectsRenderer


def bounded_float(maximum):
    def parse(value):
        number = float(value)
        if not math.isfinite(number) or not 0 <= number <= maximum:
            raise argparse.ArgumentTypeError(f'must be finite and between 0 and {maximum}')
        return number
    return parse


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, add_help=False)
    parser.add_argument('--skill-root', type=Path,
                        default=default_skill_root())
    parser.add_argument('--line-tilt-deg', type=bounded_float(5), default=0.55,
                        help='maximum absolute tilt per line in degrees; 0 disables')
    parser.add_argument('--char-drift-em', type=bounded_float(0.2), default=0.035,
                        help='per-character vertical standard deviation in em; 0 disables')
    parser.add_argument('--math-drift-em', type=bounded_float(0.2), default=0.022,
                        help='vertical drift for mathematical glyphs in em; 0 disables')
    options, renderer_args = parser.parse_known_args(argv)
    if '-h' in renderer_args or '--help' in renderer_args:
        parser.print_help()
    upstream = load_renderer(options.skill_root.resolve())
    effects = HandwritingEffects(options.line_tilt_deg, options.char_drift_em,
                                 options.math_drift_em)
    original_config = upstream.make_config
    configuration_seed = None

    def make_config(args):
        nonlocal configuration_seed
        config = original_config(args)
        configuration_seed = config.handwriting.seed
        config.handwriting.perturb_y_sigma_px = args.font_size * args.dpi / 72 * effects.char_drift_em
        config.handwriting.math_perturb_y_sigma_ratio = effects.math_drift_em
        return config

    upstream.make_config = make_config
    upstream.NotesRenderer = renderer_with_effects(upstream, effects)
    upstream.main(renderer_args)
    # Keep all provenance in the normal manifest, alongside font and layout data.
    output_parser = argparse.ArgumentParser(add_help=False)
    output_parser.add_argument('--output-dir', type=Path, required=True)
    output_options, _ = output_parser.parse_known_args(renderer_args)
    manifest_path = output_options.output_dir / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    manifest['handwriting_effects'] = {
        'line_tilt_max_deg': effects.line_tilt_deg,
        'character_vertical_sigma_em': effects.char_drift_em,
        'math_vertical_sigma_em': effects.math_drift_em,
        'character_vertical_clamp_sigma': 3,
        'seed': configuration_seed,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
