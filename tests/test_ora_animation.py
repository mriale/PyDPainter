#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4
"""Tests for the layered OpenRaster animation format."""

import io
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np

from libs import animation, layer, picio
from libs.config import unique_palette
from libs.layer import LayerStack

import contextlib
with contextlib.redirect_stdout(None):
    import pygame


PAL_A = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)]
# Same colors in a different order, like a local-palette GIF frame.
PAL_B = [(0, 0, 255), (255, 255, 0), (255, 0, 0), (0, 255, 0)]
INDICES_A = [0, 1, 2, 3, 1, 0, 2, 3]
INDICES_B = [2, 3, 0, 1, 3, 2, 0, 1]
INK = [0, 0, 1, 1, 0, 0, 0, 0]
PALETTE_NS = "https://github.com/mriale/pydpainter"
SIZE = (4, 2)
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def localname(tag):
    return tag.rsplit("}", 1)[-1]


def indexed_image(pal, indices, size=SIZE):
    img = pygame.Surface(size, 0, 8)
    img.set_palette(pal)
    arr = pygame.surfarray.pixels2d(img)
    arr[:] = np.array(indices, dtype=np.uint8).reshape(size)
    del arr
    return img


def png_palette(data):
    """Return the PLTE entries of an indexed PNG."""
    assert data[:8] == PNG_SIGNATURE
    pos = 8
    while pos < len(data):
        length = int.from_bytes(data[pos:pos + 4], "big")
        tag = data[pos + 4:pos + 8]
        payload = data[pos + 8:pos + 8 + length]
        if tag == b"PLTE":
            return [tuple(payload[i:i + 3]) for i in range(0, len(payload), 3)]
        pos += 12 + length
    return None


def png_color_type(data):
    assert data[:8] == PNG_SIGNATURE
    return data[8 + 8 + 9]  # bit depth at +8, color type at +9


def truecolor_surface(size, color):
    surface = pygame.Surface(size, 0)
    surface.fill(color)
    return surface


class AnimationConfig:
    """Minimal config stand-in shared by the animation save/load paths."""

    LAYER_INDICATORX = 0
    pixel_width, pixel_height = SIZE
    screen_width, screen_height = SIZE
    color_depth = 256
    NUM_COLORS = 4
    display_mode = 0
    cranges = []

    def __init__(self, pal=PAL_A):
        self.pal = list(pal)
        self.truepal = list(pal)
        self.loadpal = list(pal)
        self.backuppal = list(pal)
        self.pending_ora_layers = None
        self.pixel_canvas = None
        self.layers = None
        animation.animation_set_config(self)
        layer.layer_set_config(self)
        picio.picio_set_config(self)
        self.anim = animation.Animation()

    def unique_palette(self, pal):
        return unique_palette(pal)

    def guess_color_depth(self, pal):
        return 256


def make_frame(cfg, pal, indices, delay=6, ink_visible=True):
    canvas = indexed_image(pal, indices)
    stack = LayerStack(indicatorx=cfg.LAYER_INDICATORX)
    stack.config = cfg
    stack.set("canvas", canvas, priority=1, kind="canvas")
    ink = indexed_image(pal, INK)
    stack.set("ink", ink, priority=2, kind="user", visible=ink_visible)
    return animation.Frame(canvas, delay=delay, pal=pal, truepal=pal,
                           is_pal_key=True, layers=stack)


def build_save_config():
    cfg = AnimationConfig()
    cfg.anim.frame = [
        make_frame(cfg, PAL_A, INDICES_A, delay=6),
        # Same pixels and palette as frame 1, only the delay differs.
        make_frame(cfg, PAL_A, INDICES_A, delay=12),
        make_frame(cfg, PAL_B, INDICES_B, delay=6, ink_visible=False),
    ]
    cfg.anim.num_frames = 3
    cfg.anim.curr_frame = 2
    cfg.anim.frame_rate = 12
    cfg.pal = list(PAL_A)
    cfg.truepal = list(PAL_A)
    return cfg


class ORAAnimationRoundTripTest(unittest.TestCase):
    def setUp(self):
        self.cfg = build_save_config()

    def test_save_writes_frame_groups_gimp_bottom_to_top(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            filename = os.path.join(tmpdir, "anim.ora")
            self.assertTrue(picio.save_anim(filename, self.cfg))

            with zipfile.ZipFile(filename) as archive:
                names = archive.namelist()
                self.assertEqual(names[0], "mimetype")
                self.assertEqual(archive.read("mimetype"), b"image/openraster")
                for required in ("stack.xml", "mergedimage.png",
                                 "Thumbnails/thumbnail.png", "iffinfo"):
                    self.assertIn(required, names)

                root = ET.fromstring(archive.read("stack.xml"))
                self.assertEqual(root.get("version"), "0.0.6")
                self.assertEqual(root.get("{%s}animation" % PALETTE_NS), "1")
                self.assertEqual(root.get("{%s}frame-count" % PALETTE_NS), "3")
                self.assertEqual(root.get("{%s}fps" % PALETTE_NS), "12")
                self.assertEqual(root.get("{%s}current-frame" % PALETTE_NS), "2")
                # Frame 3 uses a different palette, so this is not global.
                self.assertEqual(root.get("{%s}global-palette" % PALETTE_NS),
                                 "0")

                root_stack = [node for node in root
                              if localname(node.tag) == "stack"][0]
                groups = [node for node in root_stack
                          if localname(node.tag) == "stack"]
                # OpenRaster lists the topmost child first, so frame 1 (the
                # bottom of the animation) must be the last group.
                self.assertEqual(
                    [int(node.get("{%s}frame" % PALETTE_NS)) for node in groups],
                    [3, 2, 1])
                self.assertEqual(
                    [node.get("visibility") for node in groups],
                    ["hidden", "visible", "hidden"])

                # Non-current frames hide every layer from generic viewers,
                # while the real visibility is kept in pyd:visible.
                for node in groups:
                    frame_no = int(node.get("{%s}frame" % PALETTE_NS))
                    for layer_node in node:
                        if localname(layer_node.tag) != "layer":
                            continue
                        if frame_no == 2:
                            self.assertEqual(layer_node.get("visibility"),
                                             "visible")
                        else:
                            self.assertEqual(layer_node.get("visibility"),
                                             "hidden")
                        self.assertIsNotNone(
                            layer_node.get("{%s}visible" % PALETTE_NS))

                # Frame 3's ink layer was hidden; that must survive the round
                # trip even though generic visibility is forced to hidden.
                frame3 = groups[0]
                ink = [node for node in frame3
                       if localname(node.tag) == "layer" and
                       node.get("name") == "ink"][0]
                self.assertEqual(ink.get("{%s}visible" % PALETTE_NS), "0")

    def test_reference_layers_stay_truecolor(self):
        cfg = AnimationConfig()
        first = make_frame(cfg, PAL_A, INDICES_A)
        ref_color = (10, 20, 30)
        first.layers.set("background", truecolor_surface(SIZE, ref_color),
                         priority=0, kind="reference", indicator="R",
                         opacity=128)
        cfg.anim.frame = [first, make_frame(cfg, PAL_A, INDICES_B,
                                            delay=9)]
        cfg.anim.num_frames = 2
        cfg.anim.curr_frame = 1

        with tempfile.TemporaryDirectory() as tmpdir:
            filename = os.path.join(tmpdir, "reference.ora")
            picio.save_anim(filename, cfg)

            with zipfile.ZipFile(filename) as archive:
                root = ET.fromstring(archive.read("stack.xml"))
                root_stack = [node for node in root
                              if localname(node.tag) == "stack"][0]
                frame1 = [node for node in root_stack
                          if localname(node.tag) == "stack" and
                          node.get("{%s}frame" % PALETTE_NS) == "1"][0]
                ref = [node for node in frame1
                       if localname(node.tag) == "layer" and
                       node.get("name") == "background"][0]
                self.assertEqual(ref.get("{%s}kind" % PALETTE_NS),
                                 "reference")
                self.assertEqual(png_color_type(archive.read(ref.get("src"))),
                                 2)  # truecolor, not indexed

            loaded_cfg = AnimationConfig()
            picio.load_ora(filename, loaded_cfg)
            background = loaded_cfg.anim.frame[0].layers.get("background")
            self.assertIsNotNone(background)
            self.assertNotEqual(background.image.get_bytesize(), 1)
            self.assertEqual(tuple(background.image.get_at((0, 0)))[:3],
                             ref_color)
            self.assertEqual(background.opacity, 128)
            self.assertEqual(background.indicator, "R")

    def test_large_frames_get_a_valid_scaled_thumbnail(self):
        cfg = AnimationConfig()
        cfg.pixel_width, cfg.pixel_height = 320, 200
        indices = [(i * 7) % 4 for i in range(320 * 200)]
        canvas = indexed_image(PAL_A, indices, size=(320, 200))
        stack = LayerStack(indicatorx=0)
        stack.config = cfg
        stack.set("canvas", canvas, priority=1, kind="canvas")
        frame = animation.Frame(canvas, pal=PAL_A, truepal=PAL_A,
                                layers=stack)
        cfg.anim.frame = [frame]
        cfg.anim.num_frames = 1
        cfg.anim.curr_frame = 1

        with tempfile.TemporaryDirectory() as tmpdir:
            filename = os.path.join(tmpdir, "large.ora")
            picio.save_anim(filename, cfg)
            with zipfile.ZipFile(filename) as archive:
                thumb = archive.read("Thumbnails/thumbnail.png")
        self.assertEqual(png_color_type(thumb), 2)
        image = pygame.image.load(io.BytesIO(thumb), "thumbnail.png")
        self.assertLessEqual(max(image.get_size()), 256)

    def test_shared_palette_animation_gets_one_keyframe(self):
        cfg = AnimationConfig()
        cfg.anim.frame = [
            make_frame(cfg, PAL_A, INDICES_A, delay=4),
            make_frame(cfg, PAL_A, INDICES_B, delay=4),
            make_frame(cfg, PAL_A, INDICES_A, delay=4),
        ]
        cfg.anim.num_frames = 3
        cfg.anim.curr_frame = 1

        with tempfile.TemporaryDirectory() as tmpdir:
            filename = os.path.join(tmpdir, "global.ora")
            picio.save_anim(filename, cfg)

            with zipfile.ZipFile(filename) as archive:
                root = ET.fromstring(archive.read("stack.xml"))
                self.assertEqual(root.get("{%s}global-palette" % PALETTE_NS),
                                 "1")

            loaded = AnimationConfig()
            picio.load_ora(filename, loaded)
            self.assertEqual([f.is_pal_key for f in loaded.anim.frame],
                             [True, False, False])
            self.assertTrue(loaded.anim.global_palette)

    def test_identical_frames_share_deduplicated_data_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            filename = os.path.join(tmpdir, "anim.ora")
            picio.save_anim(filename, self.cfg)

            with zipfile.ZipFile(filename) as archive:
                root = ET.fromstring(archive.read("stack.xml"))
                root_stack = [node for node in root
                              if localname(node.tag) == "stack"][0]
                groups = {
                    int(node.get("{%s}frame" % PALETTE_NS)): node
                    for node in root_stack if localname(node.tag) == "stack"
                }

                def sources(frame_no):
                    return {
                        layer_node.get("src")
                        for layer_node in groups[frame_no]
                        if localname(layer_node.tag) == "layer"
                    }

                # Frames 1 and 2 have identical pixels and palettes.
                self.assertEqual(sources(1), sources(2))
                self.assertNotEqual(sources(1), sources(3))

                data_files = [name for name in archive.namelist()
                              if name.startswith("data/")]
                self.assertEqual(len(data_files), 4)
                # Content hashes make the names self-describing.
                for name in data_files:
                    self.assertRegex(name, r"^data/[0-9a-f]{64}\.png$")

    def test_roundtrip_preserves_frames_layers_and_palette_keys(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            filename = os.path.join(tmpdir, "anim.ora")
            picio.save_anim(filename, self.cfg)

            with zipfile.ZipFile(filename) as archive:
                root = ET.fromstring(archive.read("stack.xml"))
                groups = [node for node in
                          [n for n in root if localname(n.tag) == "stack"][0]
                          if localname(node.tag) == "stack"]
                # Each group's indexed PNGs carry that frame's own palette.
                palettes = {}
                for node in groups:
                    frame_no = int(node.get("{%s}frame" % PALETTE_NS))
                    for layer_node in node:
                        if localname(layer_node.tag) != "layer":
                            continue
                        palette = png_palette(
                            archive.read(layer_node.get("src")))
                        if palette is not None:
                            palettes.setdefault(frame_no, palette)
                self.assertEqual(palettes[1], PAL_A)
                self.assertEqual(palettes[2], PAL_A)
                self.assertEqual(palettes[3], PAL_B)

            cfg = AnimationConfig()
            merged = picio.load_ora(filename, cfg)

            self.assertEqual(cfg.anim.num_frames, 3)
            self.assertEqual(cfg.anim.curr_frame, 2)
            self.assertEqual(cfg.anim.frame_rate, 12)
            self.assertFalse(cfg.anim.global_palette)

            # Frame 1 is a key; frame 2 shares its palette; frame 3 differs.
            self.assertEqual([f.is_pal_key for f in cfg.anim.frame],
                             [True, False, True])
            self.assertEqual(cfg.anim.frame[0].truepal, PAL_A)
            self.assertEqual(cfg.anim.frame[1].truepal, PAL_A)
            self.assertEqual(cfg.anim.frame[2].truepal, PAL_B)
            self.assertEqual(cfg.anim.frame[0].pal, unique_palette(PAL_A))
            self.assertEqual(cfg.anim.frame[2].pal, unique_palette(PAL_B))
            self.assertEqual([f.delay for f in cfg.anim.frame], [6, 12, 6])

            # The loaded frames keep their own layer stacks and pixels.
            first = cfg.anim.frame[0]
            self.assertTrue(first.layers.has_key("canvas"))
            self.assertTrue(first.layers.has_key("ink"))
            self.assertIs(first.image, first.layers.get("canvas").image)
            self.assertEqual(
                list(pygame.surfarray.array2d(
                    first.layers.get("canvas").image).flatten()),
                INDICES_A)
            self.assertEqual(
                list(pygame.surfarray.array2d(
                    first.layers.get("ink").image).flatten()),
                INK)

            last = cfg.anim.frame[2]
            self.assertFalse(last.layers.get("ink").visible)
            self.assertTrue(first.layers.get("ink").visible)

            # Only the current frame's layers are handed to the live editor.
            pending = {item["name"]: item for item in cfg.pending_ora_layers}
            self.assertIn("canvas", pending)
            self.assertIn("ink", pending)
            self.assertEqual(cfg.pal, list(PAL_A))
            self.assertEqual(
                list(pygame.surfarray.array2d(
                    pending["canvas"]["image"]).flatten()),
                INDICES_A)

            # mergedimage.png shows the current frame (frame 2).
            current_flat = cfg.anim.frame[1].layers.get_flattened(exclude=["R"])
            self.assertEqual(
                pygame.image.tobytes(merged, "P"),
                pygame.image.tobytes(current_flat, "P"))


class DisplayInfoStub:
    def get_id(self, mode):
        return None

    def match_resolution(self, width, height):
        return None


class LoadPicConfig(AnimationConfig):
    NTSC_MONITOR_ID = 0x00011000
    VGA_MONITOR_ID = 0x00031000
    MODE_HIRES = 0x8000
    MODE_LACE = 0x4
    SCANLINES_OFF = 0

    def __init__(self):
        super().__init__()
        self.display_info = DisplayInfoStub()
        self.display_mode = -1
        self.ora_iffinfo_loaded = False
        self.layers_loaded = False
        self.pixel_canvas = pygame.Surface(SIZE, 0, 8)
        self.pixel_canvas.set_palette(self.pal)

    def _resize_surface(self, image, width, height, resize):
        return image


class ORAAnimationLoadPicTest(unittest.TestCase):
    def test_load_pic_keeps_every_animation_frame(self):
        cfg = build_save_config()
        with tempfile.TemporaryDirectory() as tmpdir:
            filename = os.path.join(tmpdir, "anim.ora")
            picio.save_anim(filename, cfg)

            load_cfg = LoadPicConfig()
            # Pretend another animation is already open: load_pic must replace
            # it rather than appending to the old frames.
            load_cfg.anim.num_frames = 7
            pic = picio.load_pic(filename, load_cfg,
                                 is_anim=True, cmd_load=True)

            self.assertEqual(load_cfg.anim.num_frames, 3)
            self.assertEqual(load_cfg.anim.curr_frame, 2)
            self.assertEqual(pic.get_size(), SIZE)
            self.assertEqual(len(load_cfg.anim.frame), 3)
            for frame in load_cfg.anim.frame:
                self.assertTrue(frame.layers.has_key("canvas"))
                self.assertTrue(frame.layers.has_key("ink"))
                self.assertIs(frame.image,
                              frame.layers.get("canvas").image)
            self.assertTrue(load_cfg.pending_ora_layers)


if __name__ == "__main__":
    unittest.main()
