"""Opt-in brush generator tests using a local script with no network calls."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
from libs import config, menus


class TestBrushGenerator(unittest.TestCase):
    def test_import_and_cancel(self):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder).resolve() / "generate brush.py"
            env = {"PYDPAINTER_BRUSH_GENERATOR": str(script), "HOME": folder,
                   "USERPROFILE": folder}
            with patch.dict(os.environ, env), patch("sys.argv", ["PyDPainter.py"]):
                app = config.pydpainter("")
                cmd = menus.DoGenerateBrush()
                original = pygame.image.tobytes(app.pixel_canvas, "RGB")
                image = pygame.Surface((300, 150))
                image.fill((255, 0, 0))
                pygame.image.save(image, str(script.with_name("result.png")))
                script.write_text('from pathlib import Path\nprint(Path.cwd() / "result.png")')
                cmd.selected({})
                child = cmd.pending[0]
                cmd.selected({})
                self.assertIs(child, cmd.pending[0])
                child.wait(timeout=10)
                cmd.poll()
                self.assertEqual(app.brush.image.get_size(), (128, 64))
                self.assertEqual(app.brush.image.get_bitsize(), 8)
                # Hide the normal floating brush preview before comparing pixels.
                app.toolbar.tool_id(app.tool_selected).action.hide()
                self.assertEqual(original, pygame.image.tobytes(app.pixel_canvas, "RGB"))
                brush = app.brush
                script.write_text("pass")
                cmd.selected({})
                cmd.pending[0].wait(timeout=10)
                cmd.poll()
                self.assertIs(brush, app.brush)
                with self.assertRaises(ValueError):
                    cmd.apply(script.parent, "result.png", app.pixel_canvas, brush)
