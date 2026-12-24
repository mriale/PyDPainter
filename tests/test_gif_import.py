#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4
"""Tests for color-preserving GIF frame import."""

import math
import os
import struct
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np

from libs import animation, layer, picio
from libs.animation import Animation
from libs.config import quantize_palette, unique_palette
from libs.gifwriter import GIFWriter


import contextlib
with contextlib.redirect_stdout(None):
    import pygame


RED = (255, 0, 0)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)
WHITE = (255, 255, 255)
BACKGROUND = (10, 20, 30)


class DisplayInfoStub:
    def get_id(self, mode):
        return None

    def match_resolution(self, width, height):
        return None


class GifConfig:
    """Minimal config stand-in for load_pic()."""

    LAYER_INDICATORX = 0
    NTSC_MONITOR_ID = 0x00011000
    VGA_MONITOR_ID = 0x00031000
    MODE_HIRES = 0x8000
    MODE_LACE = 0x4
    SCANLINES_OFF = 0

    def __init__(self):
        self.pal = [(0, 0, 0)] * 256
        self.truepal = list(self.pal)
        self.loadpal = list(self.pal)
        self.backuppal = list(self.pal)
        self.color_depth = 256
        self.NUM_COLORS = 256
        self.display_mode = -1
        self.cranges = []
        self.display_info = DisplayInfoStub()
        self.ora_iffinfo_loaded = False
        self.pixel_canvas = pygame.Surface((1, 1), 0, 8)
        self.pixel_canvas.set_palette(self.pal)
        self.bgcolor = 0
        animation.animation_set_config(self)
        layer.layer_set_config(self)
        picio.picio_set_config(self)
        self.anim = Animation()

    def unique_palette(self, pal):
        return unique_palette(pal)

    def quantize_palette(self, pal, color_depth=16):
        return quantize_palette(pal, color_depth)

    def guess_color_depth(self, pal):
        return 256

    def set_all_palettes(self, *args, **kwargs):
        pass


def gif_frame(indices, palette=None, left=0, top=0, disposal=0,
              transparent_index=None, delay=10):
    indices = np.asarray(indices, dtype=np.uint8)
    return {
        "local_palette": palette,
        "image_data": indices,
        "delay_time": delay,
        "disposal_method": disposal,
        "transparency": 0 if transparent_index is None else 1,
        "transparent_color_index": 0 if transparent_index is None
                                   else transparent_index,
        "image_left_position": left,
        "image_top_position": top,
        "image_width": indices.shape[0],
        "image_height": indices.shape[1],
    }


def pad_test_palette(palette):
    """GIF color tables must contain a power-of-two number of entries."""
    palette = list(palette)
    target = 2
    while target < len(palette):
        target *= 2
    while len(palette) < target:
        palette.append(palette[-1])
    return palette


class LocalTableGIFWriter(GIFWriter):
    """GIFWriter that writes local tables even when a global table exists.

    PyDPainter's writer never emits both, but files in the wild can, and the
    parser must keep such local tables at their original size.
    """

    def write_image_descriptor(self):
        frame = self.frame
        xcoord = frame.get("image_left_position", 0)
        ycoord = frame.get("image_top_position", 0)
        width = frame.get("image_width", self.header["width"])
        height = frame.get("image_height", self.header["height"])
        self.file.write(struct.pack("B", 0x2C))
        self.file.write(struct.pack("<HH", xcoord, ycoord))
        self.file.write(struct.pack("<HH", width, height))
        pal = frame.get("local_palette")
        if pal is not None:
            flags = (int(math.log(len(pal), 2)) - 1) | 0x80
            self.file.write(struct.pack("B", flags))
            self.write_palette(pal)
        else:
            self.file.write(b"\x00")


def write_gif(path, width, height, global_palette, frames,
              writer_class=GIFWriter):
    if global_palette is not None:
        global_palette = pad_test_palette(global_palette)
    for frame in frames:
        if frame["local_palette"] is not None:
            frame["local_palette"] = pad_test_palette(frame["local_palette"])
    header = {
        "width": width,
        "height": height,
        "global_num_colors": len(global_palette) if global_palette else 2,
        "global_color_table": 1 if global_palette else 0,
    }
    writer = writer_class(path, header, global_palette)
    for frame in frames:
        writer.write_frame(frame)
    writer.file.write(struct.pack("B", 0x3B))
    writer.file.close()
    # Keep __del__ from writing the trailer to a closed file.
    del writer.file


def load_gif(path, is_brush=False, status_func=None):
    config = GifConfig()
    pic = picio.load_pic(path, config, is_anim=not is_brush,
                         cmd_load=True, is_brush=is_brush,
                         status_func=status_func)
    return config, pic


def frame_rgb(frame):
    indices = pygame.surfarray.array2d(frame.image)
    palette = np.asarray(frame.truepal, dtype=np.uint8)
    return palette[indices]


class GifImportTest(unittest.TestCase):
    def test_different_local_palettes_keep_transparency_colors(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "two-frames.gif")
            palette_a = [RED, GREEN, BLUE, WHITE]
            palette_b = [WHITE, BLUE, GREEN, RED]
            # pygame surfarrays are indexed as [x, y].
            frame0 = np.array([[0, 1],
                               [0, 1],
                               [2, 3],
                               [2, 3]], dtype=np.uint8)
            # Index 3 is transparent.  Under it the previous frame must show.
            frame1 = np.array([[3, 3],
                               [3, 3],
                               [0, 2],
                               [0, 2]], dtype=np.uint8)
            write_gif(path, 4, 2, None, [
                gif_frame(frame0, palette_a, disposal=1),
                gif_frame(frame1, palette_b, disposal=1,
                          transparent_index=3),
            ])

            config, pic = load_gif(path)

        self.assertEqual(pic.get_size(), (4, 2))
        self.assertEqual(config.anim.num_frames, 2)
        # Each frame keeps the exact local color table from the file.
        self.assertFalse(config.anim.global_palette)
        self.assertEqual([f.is_pal_key for f in config.anim.frame],
                         [True, True])
        self.assertEqual(config.anim.frame[0].truepal, palette_a)
        self.assertEqual(config.anim.frame[1].truepal, palette_b)

        first = frame_rgb(config.anim.frame[0])
        second = frame_rgb(config.anim.frame[1])
        expected_first = np.asarray(palette_a, dtype=np.uint8)[frame0]
        expected_second = expected_first.copy()
        visible = frame1 != 3
        expected_second[visible] = np.asarray(palette_b, dtype=np.uint8)[
            frame1[visible]]
        np.testing.assert_array_equal(first, expected_first)
        np.testing.assert_array_equal(second, expected_second)

    def test_global_palette_order_and_unused_entries_are_preserved(self):
        # Deliberately not sorted by RGB, with entries no frame uses.
        palette = [(0, 0, 0), (200, 0, 50), (5, 240, 10), (90, 90, 200),
                   (255, 255, 255), (1, 2, 3), (4, 5, 6), (7, 8, 9)]
        frame0 = np.array([[1, 3],
                           [2, 4],
                           [1, 3]], dtype=np.uint8)
        frame1 = np.array([[5, 5],
                           [6, 6],
                           [7, 7]], dtype=np.uint8)

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "global.gif")
            write_gif(path, 3, 2, palette, [
                gif_frame(frame0),
                gif_frame(frame1),
            ])
            config, pic = load_gif(path)

            self.assertTrue(config.anim.global_palette)
            self.assertEqual([f.is_pal_key for f in config.anim.frame],
                             [True, False])
            for frame in config.anim.frame:
                self.assertEqual(frame.truepal, palette)
            # Index-space compositing keeps the original pixel indices.
            np.testing.assert_array_equal(
                pygame.surfarray.array2d(config.anim.frame[0].image), frame0)
            np.testing.assert_array_equal(
                pygame.surfarray.array2d(config.anim.frame[1].image), frame1)

            # Saving must write the same global table in the same order.
            config.pixel_width, config.pixel_height = pic.get_size()
            saved = os.path.join(tmpdir, "saved.gif")
            picio.save_gif_anim(saved, config)
            reloaded, _reloaded_pic = load_gif(saved)

        self.assertTrue(reloaded.anim.global_palette)
        self.assertEqual(reloaded.anim.frame[0].truepal, palette)
        np.testing.assert_array_equal(frame_rgb(reloaded.anim.frame[0]),
                                      frame_rgb(config.anim.frame[0]))
        np.testing.assert_array_equal(frame_rgb(reloaded.anim.frame[1]),
                                      frame_rgb(config.anim.frame[1]))

    def test_short_local_palette_is_kept_at_its_original_size(self):
        # A local table may be shorter than the global table.  It must not be
        # padded to the global size, or round-tripping changes the file.
        global_palette = [(value, value, value) for value in range(16)]
        local_palette = [RED, GREEN, BLUE, WHITE]
        indices = np.array([[0, 1],
                            [2, 3]], dtype=np.uint8)

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "short-local.gif")
            write_gif(path, 2, 2, global_palette, [
                gif_frame(indices, local_palette),
            ], writer_class=LocalTableGIFWriter)
            config, _pic = load_gif(path)

        self.assertFalse(config.anim.global_palette)
        self.assertEqual([f.is_pal_key for f in config.anim.frame], [True])
        self.assertEqual(config.anim.frame[0].truepal, local_palette)
        np.testing.assert_array_equal(
            pygame.surfarray.array2d(config.anim.frame[0].image), indices)

    def test_frames_over_256_colors_use_exact_per_frame_palettes(self):
        reds = [(value, 0, 0) for value in range(256)]
        greens = [(0, value, 0) for value in range(256)]
        indices = np.arange(256, dtype=np.uint8).reshape(16, 16)

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "exact.gif")
            write_gif(path, 16, 16, None, [
                gif_frame(indices, reds, disposal=1),
                gif_frame(indices, greens, disposal=1),
            ])
            config, _pic = load_gif(path)

        self.assertFalse(config.anim.global_palette)
        self.assertEqual([f.is_pal_key for f in config.anim.frame],
                         [True, True])
        for frame, expected in zip(config.anim.frame, (reds, greens)):
            used = {tuple(color) for color in
                    frame_rgb(frame).reshape(-1, 3).tolist()}
            self.assertEqual(used, set(expected))

    def test_import_reports_progress_through_color_reduction(self):
        palette_a = [(value, 0, 0) for value in range(200)]
        palette_b = [(0, value, 0) for value in range(200)]
        indices = np.arange(200, dtype=np.uint8).reshape(10, 20)
        progress = []

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "progress.gif")
            write_gif(path, 10, 20, None, [
                gif_frame(indices, palette_a, disposal=1),
                gif_frame(indices, palette_b, disposal=1),
            ])
            load_gif(path, status_func=progress.append)

        self.assertTrue(progress)
        self.assertGreaterEqual(progress[-1], 0.999)
        self.assertTrue(
            all(later >= earlier
                for earlier, later in zip(progress, progress[1:])),
            progress)

    def test_saved_per_frame_animation_roundtrips_exactly(self):
        palette_a = [(value, 0, 0) for value in range(200)]
        palette_b = [(0, value, 0) for value in range(200)]
        indices = np.arange(200, dtype=np.uint8).reshape(10, 20)

        with tempfile.TemporaryDirectory() as tmpdir:
            source = os.path.join(tmpdir, "source.gif")
            write_gif(source, 10, 20, None, [
                gif_frame(indices, palette_a, disposal=1),
                gif_frame(indices, palette_b, disposal=1),
            ])
            config, pic = load_gif(source)
            config.pixel_width, config.pixel_height = pic.get_size()
            first = frame_rgb(config.anim.frame[0])
            second = frame_rgb(config.anim.frame[1])

            saved = os.path.join(tmpdir, "saved.gif")
            picio.save_gif_anim(saved, config)
            reloaded, _reloaded_pic = load_gif(saved)

        # Each frame needs its own color table; the round trip must not lose
        # the visible colors of either frame.
        np.testing.assert_array_equal(frame_rgb(reloaded.anim.frame[0]), first)
        np.testing.assert_array_equal(frame_rgb(reloaded.anim.frame[1]), second)

    def test_frames_over_256_composited_colors_are_quantized(self):
        width, height = 32, 16
        reds = np.array([(value, 0, 0) for value in range(256)],
                        dtype=np.uint8)
        greens = np.array([(0, value, 0) for value in range(255)],
                          dtype=np.uint8)
        x = np.arange(width)[:, None]
        y = np.arange(height)[None, :]

        frame0_indices = ((x * height + y) % 256).astype(np.uint8)
        frame1_indices = np.full((width, height), 255, dtype=np.uint8)
        visible = np.broadcast_to(x < 16, (width, height))
        frame1_indices[visible] = ((x * height + y) % 255).astype(np.uint8)[
            visible]

        palette0 = [tuple(color) for color in reds]
        palette1 = [tuple(color) for color in greens] + [(1, 1, 1)]

        expected = np.empty((width, height, 3), dtype=np.uint8)
        expected[:] = reds[frame0_indices]
        expected[visible] = greens[frame1_indices[visible]]

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "quantized.gif")
            write_gif(path, width, height, None, [
                gif_frame(frame0_indices, palette0, disposal=1),
                gif_frame(frame1_indices, palette1, disposal=1,
                          transparent_index=255),
            ])
            config, _pic = load_gif(path)

        self.assertFalse(config.anim.global_palette)
        self.assertEqual(config.anim.frame[0].truepal, palette0)
        actual = frame_rgb(config.anim.frame[1])
        difference = np.abs(actual.astype(np.int16) -
                            expected.astype(np.int16))
        self.assertLessEqual(int(difference.max()), 16)
        self.assertLess(float(difference.mean()), 2.0)
        self.assertLessEqual(len(config.anim.frame[1].truepal), 256)

    def test_disposal_two_restores_logical_background(self):
        palette = [BACKGROUND, RED, GREEN, BLUE]
        frame0 = np.full((4, 2), 1, dtype=np.uint8)
        frame1 = np.full((4, 2), 2, dtype=np.uint8)
        frame2 = np.full((4, 2), 0, dtype=np.uint8)
        frame2[0:2, :] = 3

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "disposal2.gif")
            write_gif(path, 4, 2, palette, [
                gif_frame(frame0, disposal=1),
                gif_frame(frame1, disposal=2),
                gif_frame(frame2, disposal=1, transparent_index=0),
            ])
            config, _pic = load_gif(path)

        expected = np.full((4, 2, 3), BACKGROUND, dtype=np.uint8)
        expected[0:2, :] = BLUE
        np.testing.assert_array_equal(frame_rgb(config.anim.frame[2]),
                                      expected)

    def test_disposal_three_restores_the_previous_canvas(self):
        palette = [BACKGROUND, RED, GREEN, BLUE]
        full = lambda value: np.full((4, 2), value, dtype=np.uint8)

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "disposal3.gif")
            write_gif(path, 4, 2, palette, [
                gif_frame(full(1), disposal=1),
                gif_frame(full(2), disposal=1),
                gif_frame(full(3), disposal=3),
                gif_frame(full(0), disposal=1, transparent_index=0),
            ])
            config, _pic = load_gif(path)

        np.testing.assert_array_equal(
            frame_rgb(config.anim.frame[2]),
            np.broadcast_to(np.asarray(BLUE, dtype=np.uint8), (4, 2, 3)))
        # Disposal 3 on frame 3 restores the green frame, not frame 1.
        np.testing.assert_array_equal(
            frame_rgb(config.anim.frame[3]),
            np.broadcast_to(np.asarray(GREEN, dtype=np.uint8), (4, 2, 3)))

    def test_disposal_zero_and_one_keep_partial_frames(self):
        palette = [BACKGROUND, RED, GREEN]
        for disposal in (0, 1):
            with self.subTest(disposal=disposal):
                with tempfile.TemporaryDirectory() as tmpdir:
                    path = os.path.join(tmpdir, "partial.gif")
                    write_gif(path, 4, 2, palette, [
                        gif_frame(np.full((4, 2), 1, dtype=np.uint8)),
                        gif_frame(np.full((2, 1), 2, dtype=np.uint8),
                                  left=1, top=1, disposal=disposal),
                        gif_frame(np.full((4, 2), 0, dtype=np.uint8),
                                  transparent_index=0),
                    ])
                    config, _pic = load_gif(path)

                expected = np.broadcast_to(
                    np.asarray(RED, dtype=np.uint8), (4, 2, 3)).copy()
                expected[1:3, 1:2] = GREEN
                np.testing.assert_array_equal(
                    frame_rgb(config.anim.frame[2]), expected)

    def test_brush_import_reserves_index_zero_for_transparency(self):
        palette = [(9, 9, 9), RED, GREEN, BLUE]
        # pygame surfarrays are indexed as [x, y]; index 0 is transparent.
        indices = np.array([[0, 1],
                            [0, 1],
                            [2, 3],
                            [0, 3]], dtype=np.uint8)

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "brush.gif")
            write_gif(path, 4, 2, palette, [
                gif_frame(indices, transparent_index=0),
            ])
            config, pic = load_gif(path, is_brush=True)

        self.assertEqual(config.bgcolor, 0)
        frame = config.anim.frame[0]
        self.assertIs(pic, frame.image)
        self.assertEqual(frame.truepal[0], (9, 9, 9))
        actual_indices = pygame.surfarray.array2d(pic)
        transparent = indices == 0
        np.testing.assert_array_equal(actual_indices[transparent], 0)

        actual = frame_rgb(frame)
        expected = np.empty((4, 2, 3), dtype=np.uint8)
        expected[:] = np.asarray(BLUE, dtype=np.uint8)
        visible = ~transparent
        expected[visible] = np.asarray(palette, dtype=np.uint8)[
            indices[visible]]
        np.testing.assert_array_equal(actual[visible], expected[visible])


if __name__ == "__main__":
    unittest.main()
