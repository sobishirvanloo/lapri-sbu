"""The maze interface stays playable on touch screens without changing its rules."""
from pathlib import Path

from django.test import SimpleTestCase


BASE = Path(__file__).resolve().parents[2]
TEMPLATE = BASE / 'conference/content/templates/content/yalda_chess.html'
CSS = BASE / 'conference-root/assets/css/opto_maze.css'
JS = BASE / 'conference-root/assets/js/opto_maze.js'


class OptoMobileUiTests(SimpleTestCase):
    def test_primary_controls_and_stage_are_first_in_mobile_reading_order(self):
        html = TEMPLATE.read_text(encoding='utf-8')
        self.assertLess(html.index('id="opto-maze-canvas"'), html.index('id="opto-tools"'))
        self.assertLess(html.index('id="opto-maze-canvas"'), html.index('class="opto-dpad"'))
        self.assertLess(html.index('class="opto-dpad"'), html.index('id="opto-tools"'))
        self.assertIn('class="opto-hud-secondary"', html)
        self.assertIn('id="opto-mouse-state"', html)
        self.assertIn('class="opto-brief-rules"', html)
        self.assertIn('۲ تلاش موفق اول', html)
        self.assertIn('داغی ۱۰۰٪ منبع لیزر: توقف موش ۱.۵s و -۱۰۰ امتیاز', html)
        self.assertIn('<h1 class="opto-hud-title">', html)
        self.assertNotIn('id="opto-live-cam"', html)
        self.assertNotIn('id="chess-page-top3-grid"', html)
        self.assertEqual(html.count('id="opto-top3-grid"'), 1)
        self.assertNotIn('class="opto-quick-rules"', html)
        self.assertEqual(html.count('data-fullframe-toggle'), 1)
        for element in ('opto-pause-btn', 'opto-restart-btn', 'hud-time', 'hud-heat',
                        'hud-attempt', 'hud-detectors', 'opto-level-bar', 'opto-briefing'):
            self.assertIn(f'id="{element}"', html)

    def test_touch_layout_and_input_cancellation(self):
        css = CSS.read_text(encoding='utf-8')
        js = JS.read_text(encoding='utf-8')
        self.assertIn('grid-template-areas: "canvas" "controls" "tools"', css)
        self.assertIn('min-width: 48px', css)
        self.assertIn('touch-action: none', css)
        self.assertIn('env(safe-area-inset-bottom', css)
        self.assertIn('#view-chess .opto-toolbar-intro { min-width: 0; flex-direction: column; flex-wrap: nowrap;', css)
        self.assertIn('#view-chess .opto-board-tab { flex: 0 0 auto; min-height: 44px; }', css)
        self.assertIn('#view-chess .opto-heat-pill.is-warm strong, #view-chess .opto-heat-pill.is-overheat strong { color: inherit; }', css)
        self.assertIn('prefers-reduced-motion: reduce', css)
        self.assertIn('touchcancel', js)
        self.assertIn('visibilitychange', js)
        self.assertIn('hud-heat-meter', js)
