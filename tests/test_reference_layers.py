#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4
"""Tests for 24-bit reference layers, display compositing and ORA storage."""

import os
import struct
import tempfile
import unittest
import zipfile
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from libs import picio
from libs.layer import LayerStack

import contextlib
with contextlib.redirect_stdout(None):
    import pygame


PAL = [(0, 0, 0), (255, 0, 0), (0, 255, 0), (0, 0, 255)]
REF_COLOR = (10, 20, 30)
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def indexed_surface(size, index, pal=PAL):
    surface = pygame.Surface(size, 0, 8)
    surface.set_palette(pal)
    surface.fill(index)
    return surface


def truecolor_surface(size, color):
    surface = pygame.Surface(size, 0)
    surface.fill(color)
    return surface


def png_color_type(data):
    assert data[:8] == PNG_SIGNATURE
    length = struct.unpack(">I", data[8:12])[0]
    assert data[12:16] == b"IHDR"
    return data[8 + 8 + 9]  # bit depth at +8, color type at +9


class ReferenceCompositingTest(unittest.TestCase):
    def make_stack(self, size=(4, 4)):
        stack = LayerStack()
        stack.config = SimpleNamespace(pixel_width=size[0], pixel_height=size[1])
        return stack

    def test_reference_shows_through_transparent_canvas(self):
        stack = self.make_stack()
        stack.set("background", truecolor_surface((4, 4), REF_COLOR),
                  priority=0, kind="reference", indicator="R")
        stack.set("canvas", indexed_surface((4, 4), 0),
                  priority=1, kind="canvas")

        display = stack._composite_display()
        self.assertNotEqual(display.get_bytesize(), 1)
        self.assertEqual(tuple(display.get_at((0, 0)))[:3], REF_COLOR)

    def test_layer_opacity_uses_true_alpha_on_screen(self):
        stack = self.make_stack()
        # Black reference under a 50% red canvas: a dither would give only
        # pure black/red pixels, true alpha gives a uniform blend.
        stack.set("background", truecolor_surface((4, 4), (0, 0, 0)),
                  priority=0, kind="reference", indicator="R")
        stack.set("canvas", indexed_surface((4, 4), 1),
                  priority=1, kind="canvas", opacity=128)

        display = stack._composite_display()
        pixels = {tuple(display.get_at((x, y)))[:3]
                  for x in range(4) for y in range(4)}
        self.assertEqual(len(pixels), 1)
        red, green, blue = pixels.pop()
        self.assertTrue(100 <= red <= 155, red)
        self.assertEqual((green, blue), (0, 0))

    def test_flatten_ignores_reference_and_layer_opacity(self):
        stack = self.make_stack()
        stack.set("background", truecolor_surface((4, 4), (0, 255, 0)),
                  priority=0, kind="reference", indicator="R")
        # Even opacity 0 must not hide the layer from a saved picture.
        stack.set("canvas", indexed_surface((4, 4), 1),
                  priority=1, kind="canvas", opacity=0)

        flat = stack.composite()
        self.assertEqual(flat.get_bytesize(), 1)
        self.assertEqual(tuple(flat.get_at((0, 0)))[:3], (255, 0, 0))
        for x in range(4):
            for y in range(4):
                self.assertEqual(flat.get_at_mapped((x, y)), 1)
        # get_flattened() must not resurrect the reference either.
        flushed = stack.get_flattened()
        self.assertEqual(tuple(flushed.get_at((0, 0)))[:3], (255, 0, 0))

    def test_flatten_of_reference_only_stack_is_transparent(self):
        stack = self.make_stack()
        stack.set("background", truecolor_surface((4, 4), (0, 255, 0)),
                  priority=0, kind="reference", indicator="R")
        flat = stack.composite()
        self.assertEqual(flat.get_at_mapped((0, 0)), 0)

    def test_merge_down_refuses_reference(self):
        stack = self.make_stack()
        stack.set("background", truecolor_surface((4, 4), REF_COLOR),
                  priority=0, kind="reference", indicator="R")
        stack.set("canvas", indexed_surface((4, 4), 1),
                  priority=1, kind="canvas")
        stack.current_layer_name = "canvas"

        self.assertFalse(stack.merge_down("canvas"))
        self.assertTrue(stack.has_key("canvas"))
        self.assertTrue(stack.has_key("background"))


class ReferenceORATest(unittest.TestCase):
    def build_save_config(self):
        canvas = indexed_surface((4, 4), 1)
        reference = truecolor_surface((4, 4), REF_COLOR)
        canvas_layer = SimpleNamespace(
            image=canvas, visible=True, opacity=100,
            kind="canvas", indicator="", transparent_index=0)
        reference_layer = SimpleNamespace(
            image=reference, visible=True, opacity=128,
            kind="reference", indicator="R", transparent_index=0)
        layers = {
            "canvas": canvas_layer,
            "background": reference_layer,
        }

        class FakeLayers:
            def names(self):
                return list(layers)

            def get(self, name):
                return layers.get(name)

            def get_flattened(self, exclude=None):
                return canvas

        return SimpleNamespace(
            pixel_width=4, pixel_height=4,
            pal=list(PAL), truepal=list(PAL),
            color_depth=256, NUM_COLORS=4,
            display_mode=0, cranges=[],
            layers=FakeLayers(),
        )

    def build_load_config(self):
        return SimpleNamespace(
            pixel_width=4, pixel_height=4,
            pal=list(PAL), truepal=list(PAL),
            unique_palette=lambda pal: list(pal),
            guess_color_depth=lambda pal: 256,
        )

    def test_reference_roundtrip_stays_24bit_and_keeps_opacity(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            filename = os.path.join(tmpdir, "reference.ora")
            picio.save_ora(filename, self.build_save_config())

            with zipfile.ZipFile(filename) as archive:
                color_types = sorted(
                    png_color_type(archive.read(name))
                    for name in archive.namelist()
                    if name.startswith("data/layer")
                )
                self.assertEqual(color_types, [2, 3])  # reference + indexed canvas
                stack_xml = archive.read("stack.xml")

            self.assertIn(b'reference', stack_xml)
            self.assertIn(b'indicator="R"', stack_xml)

            cfg = self.build_load_config()
            merged = picio.load_ora(filename, cfg)
            pending = {item["name"]: item for item in cfg.pending_ora_layers}

            self.assertEqual(tuple(merged.get_at((0, 0)))[:3], (255, 0, 0))
            self.assertEqual(pending["canvas"]["opacity"], 100)

            background = pending["background"]
            self.assertEqual(background["kind"], "reference")
            self.assertEqual(background["indicator"], "R")
            self.assertEqual(background["opacity"], 128)
            self.assertNotEqual(background["image"].get_bytesize(), 1)
            self.assertEqual(
                tuple(background["image"].get_at((0, 0)))[:3], REF_COLOR)


class ResizeSurfaceTest(unittest.TestCase):
    def test_resize_keeps_reference_truecolor(self):
        from libs import config as config_module
        src = truecolor_surface((4, 4), REF_COLOR)
        out = config_module.pydpainter._resize_surface(
            SimpleNamespace(pal=PAL), src, 2, 2, True)
        self.assertNotEqual(out.get_bytesize(), 1)
        self.assertEqual(out.get_size(), (2, 2))
        self.assertEqual(tuple(out.get_at((0, 0)))[:3], REF_COLOR)

    def test_resize_keeps_indexed_layers_indexed(self):
        from libs import config as config_module
        src = indexed_surface((4, 4), 1)
        out = config_module.pydpainter._resize_surface(
            SimpleNamespace(pal=PAL), src, 2, 2, True)
        self.assertEqual(out.get_bytesize(), 1)
        self.assertEqual(out.get_size(), (2, 2))
        self.assertEqual(out.get_at_mapped((0, 0)), 1)


if __name__ == "__main__":
    unittest.main()
