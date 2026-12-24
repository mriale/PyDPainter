#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4
"""Tests for palette-keyframe remapping across animation frames."""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np

from libs import animation, layer
from libs.layer import LayerStack

import contextlib
with contextlib.redirect_stdout(None):
    import pygame


PAL_A = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)]
# Same colors as PAL_A, in a different order (like a multi-palette GIF).
PAL_B = [(0, 0, 255), (255, 255, 0), (255, 0, 0), (0, 255, 0)]
PAL_C = [(1, 2, 3), (4, 5, 6), (7, 8, 9), (10, 11, 12)]
VISIBLE = [PAL_A[0], PAL_A[1], PAL_A[2], PAL_A[3],
           PAL_A[1], PAL_A[0], PAL_A[2], PAL_A[3]]
INDICES_A = [0, 1, 2, 3, 1, 0, 2, 3]
INDICES_B = [2, 3, 0, 1, 3, 2, 0, 1]


class PaletteConfig:
    """Minimal config stand-in for palette-keyframe operations."""

    LAYER_INDICATORX = 0
    pixel_width = 4
    pixel_height = 2

    def __init__(self):
        self.pal = list(PAL_A)
        self.truepal = list(PAL_A)
        self.loadpal = list(PAL_A)
        animation.animation_set_config(self)
        layer.layer_set_config(self)
        self.anim = animation.Animation()


def indexed_image(pal, indices, size=(4, 2)):
    img = pygame.Surface(size, 0, 8)
    img.set_palette(pal)
    arr = pygame.surfarray.pixels2d(img)
    arr[:] = np.array(indices, dtype=np.uint8).reshape(size)
    del arr
    return img


def make_frame(cfg, pal, indices, is_pal_key=True):
    img = indexed_image(pal, indices)
    stack = LayerStack(indicatorx=cfg.LAYER_INDICATORX)
    stack.set("canvas", img, priority=1, kind="canvas")
    stack.config = cfg
    return animation.Frame(img, delay=3, pal=pal, truepal=pal,
                           is_pal_key=is_pal_key, layers=stack)


class PaletteKeyframeTests(unittest.TestCase):
    def setUp(self):
        self.cfg = PaletteConfig()
        self.anim = self.cfg.anim
        self.anim.frame = [
            make_frame(self.cfg, PAL_A, INDICES_A),
            make_frame(self.cfg, PAL_B, INDICES_B, is_pal_key=False),
        ]
        self.anim.num_frames = 2
        # "Global" applied with frame 1 selected: one palette, one key frame.
        self.frame_work = [
            animation.Frame(None, pal=PAL_A, truepal=PAL_A, is_pal_key=True),
            animation.Frame(None, pal=PAL_A, truepal=PAL_A, is_pal_key=False),
        ]

    def visible_rgb(self, frame):
        img = frame.layers.get("canvas").image
        pixels = pygame.surfarray.array2d(img)
        pal = img.get_palette()
        # get_at() on an 8-bit surface swaps red/blue on little-endian SDL,
        # so resolve colors through the surface's palette instead.
        return [tuple(pal[int(pixels[x, y])])[0:3]
                for x in range(4) for y in range(2)]

    def test_global_remap_updates_the_canvas_layers(self):
        self.anim.apply_pal_keyframes(self.frame_work, remap=True)

        self.assertTrue(self.cfg.anim.global_palette)
        for frame in self.anim.frame:
            self.assertEqual(frame.pal, PAL_A)
            # frame.image and the layer the editor draws must be the same
            # surface, otherwise the remapped pixels are never displayed.
            self.assertIs(frame.image, frame.layers.get("canvas").image)
            self.assertEqual(self.visible_rgb(frame), VISIBLE)

        # The second frame actually changed indices, not just its palette.
        second = self.anim.frame[1].layers.get("canvas").image
        pixels = pygame.surfarray.array2d(second)
        self.assertEqual(list(pixels.flatten()), INDICES_A)

    def test_without_remap_only_the_palette_changes(self):
        self.anim.apply_pal_keyframes(self.frame_work, remap=False)

        pixels = pygame.surfarray.array2d(
            self.anim.frame[1].layers.get("canvas").image)
        self.assertEqual(list(pixels.flatten()), INDICES_B)
        self.assertEqual(self.visible_rgb(self.anim.frame[1]),
                         [PAL_A[i] for i in INDICES_B])
        self.assertIs(self.anim.frame[1].image,
                      self.anim.frame[1].layers.get("canvas").image)

    def test_remap_uses_frame_palette_not_a_stale_surface_palette(self):
        # Switching frames updates every layer surface's palette, so another
        # frame's canvas can have a palette that disagrees with frame.pal.
        canvas = self.anim.frame[1].layers.get("canvas").image
        canvas.set_palette(PAL_C)

        self.anim.apply_pal_keyframes(self.frame_work, remap=True)

        self.assertEqual(self.visible_rgb(self.anim.frame[1]), VISIBLE)

    def test_remap_keeps_user_layer_transparency(self):
        frame = self.anim.frame[1]
        overlay = indexed_image(PAL_B, [0] * 8)
        frame.layers.set("ink", overlay, priority=2, kind="user")

        self.anim.apply_pal_keyframes(self.frame_work, remap=True)

        pixels = pygame.surfarray.array2d(frame.layers.get("ink").image)
        self.assertTrue(np.all(pixels == 0))


if __name__ == "__main__":
    unittest.main()
