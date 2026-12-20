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

    def test_operator_and_mouse_portrait_are_live_without_displacing_controls(self):
        html = TEMPLATE.read_text(encoding='utf-8')
        self.assertEqual(html.count('id="opto-live-cam"'), 1)
        self.assertEqual(html.count('id="opto-mouse-card"'), 1)
        self.assertEqual(html.count('id="opto-mouse-state"'), 1)
        self.assertIn('/assets/img/game_operator_stylized.png', html)
        self.assertIn('/assets/img/game_mous.png', html)
        self.assertIn('id="opto-live-caption"', html)
        self.assertLess(html.index('id="opto-live-cam"'), html.index('id="opto-maze-canvas"'))
        self.assertLess(html.index('id="opto-maze-canvas"'), html.index('class="opto-dpad"'))
        css = CSS.read_text(encoding='utf-8')
        self.assertNotIn('.opto-stage.is-fullframe .opto-mouse-card {', css)
        self.assertNotIn('.opto-stage.is-fullframe .opto-live-cam {', css)
        portrait = BASE / 'conference-root/assets/img/opto_operator.webp'
        self.assertIn('/assets/img/opto_operator.webp', html)
        self.assertTrue(portrait.is_file())
        self.assertIn('opto-signal', html)
        js = JS.read_text(encoding='utf-8')
        self.assertIn('prefers-reduced-motion: reduce', js)
        for event in ('pulse', 'alert', 'win'):
            self.assertIn(f'triggerOperatorReaction("{event}"', js)
            self.assertIn(f'.opto-broadcast.is-{event}', css)

    def test_mouse_model_has_ears_paws_and_fiber_highlights(self):
        js = JS.read_text(encoding='utf-8')
        self.assertIn('mouseEarInnerMat', js)
        self.assertIn('mousePawMat', js)
        self.assertIn('mouseFiberGlow', js)
        # A flat mascot on top of the 3D character obscures its heading and casts a second silhouette.
        self.assertNotIn('mousePortraitSprite', js)
        self.assertIn('mouseHeadGroup', js)
        self.assertIn('mouseEars.forEach', js)
        self.assertIn('tailJoints.forEach', js)
        self.assertIn('fiberSocket.getWorldPosition(laserLineEnd)', js)
        self.assertIn('mouseHalo', js)

    def test_lab_lighting_and_walls_follow_the_map_and_keep_ir_invisible(self):
        js = JS.read_text(encoding='utf-8')
        self.assertIn('new THREE.InstancedMesh', js)
        self.assertIn('layoutWalls(lvl.map)', js)
        self.assertIn('makeLabBackdrop()', js)
        beams = js.split('function updateBeams3D(segments)', 1)[1].split('function countPlaced', 1)[0]
        infrared, visible = beams.split('var mat = seg.warning', 1)
        self.assertIn('clipSegmentToCircle', infrared)
        self.assertNotIn('addBeamGlow', infrared)
        self.assertIn('if (!seg.warning) addBeamGlow', visible)

    def test_live_play_keeps_tools_clear_and_replay_shows_lock_state(self):
        js = JS.read_text(encoding='utf-8')
        css = CSS.read_text(encoding='utf-8')
        self.assertIn('body:has(#opto-maze-root.is-playing) #support-chat-launcher', css)
        self.assertIn('root.classList.toggle("is-playing"', js)
        replay = js.split('function updateReplayPlayback', 1)[1].split('function update(dt)', 1)[0]
        self.assertIn('paintExit(', replay)
        self.assertIn('resetOperator("بازپخش")', js)
        self.assertIn('makeWallCapTexture()', js)

    def test_briefing_remains_readable_in_the_dark_lab(self):
        css = CSS.read_text(encoding='utf-8')
        self.assertIn('#view-chess .opto-overlay-msg { background: rgba(3, 15, 27, .82); }', css)
        self.assertIn('#view-chess .opto-overlay-card { background: #0b2035;', css)
        self.assertIn('#view-chess .opto-brief-rules summary { color: #8be8f3;', css)
