#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4
"""Tests for Deluxe Paint III perspective math, rendering, and controls."""

import math
import os
import tempfile
import types
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import numpy as np

import contextlib
with contextlib.redirect_stdout(None):
    import pygame

from libs import config as config_module
from libs import perspective as perspective_module
from libs import prim as prim_module
from libs import toolreq as toolreq_module
from libs.prim import Brush, DrawMode, FillMode, PrimProps, hline


PAL = [(i, (i * 7) % 256, (i * 13) % 256) for i in range(256)]


class PerspectiveConfig:
    """Minimal config stand-in for perspective math and renderer tests."""

    def __init__(self, width=320, height=200, aspect_x=1.0, aspect_y=1.0,
                 brush_size=(40, 20), handle=None, color=5, bgcolor=0):
        self.pixel_width = width
        self.pixel_height = height
        self.aspectX = aspect_x
        self.aspectY = aspect_y
        self.symm_on = False
        self.color = color
        self.bgcolor = bgcolor
        self.cycling = False
        self.multicycle = False
        self.pal = list(PAL)
        self.cranges = []
        self.primprops = PrimProps()
        self.primprops.drawmode.value = DrawMode.MATTE
        self.fillmode = self.primprops.fillmode
        self.drawing_interrupted = False
        self.mouse_pos = (width // 2, height // 2)
        self.has_events = False

        img = pygame.Surface(brush_size, 0, 8)
        img.set_palette(self.pal)
        self.brush = Brush(type=Brush.CUSTOM, image=img, pal=self.pal, bgcolor=0)
        self.brush.handle = handle if handle is not None else (brush_size[0] // 2, brush_size[1] // 2)
        self.brush.pen_down = True
        self.perspective = perspective_module.Perspective()

    def set_brush_image(self, array):
        arr = pygame.surfarray.pixels2d(self.brush.image)
        arr[:] = array
        del arr
        self.brush.image_orig = self.brush.image.copy()

    def get_mouse_pixel_pos(self, event=None):
        return self.mouse_pos

    def get_range(self, color):
        return None

    def get_pressure(self):
        return 1.0

    def has_event(self):
        return self.has_events


class PerspectiveMathTest(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.cfg = PerspectiveConfig(aspect_x=2.0, aspect_y=1.0)
        self._old_prim = prim_module.config
        self._old_persp = perspective_module.config
        prim_module.config = self.cfg
        perspective_module.config = self.cfg
        self.p = self.cfg.perspective
        self.p.reset_center(mark_user=False)
        self.p.mouse_to_plane((120, 150))

    def tearDown(self):
        prim_module.config = self._old_prim
        perspective_module.config = self._old_persp

    def test_identity_projection(self):
        for ax, ay, hx, hy in [(1.0, 1.0, 20, 10), (2.0, 1.0, 20, 10)]:
            self.cfg.aspectX, self.cfg.aspectY = ax, ay
            self.cfg.brush.handle = (hx, hy)
            self.p.reset_rotations()
            self.p.reset_center(mark_user=False)
            self.p.mouse_to_plane((120, 150))
            self.p.update_matrix()
            for bx, by in [(0, 0), (39, 0), (39, 19), (0, 19), (hx, hy)]:
                sx, sy = self.p.brush_to_screen(bx, by)
                self.assertAlmostEqual(sx, 120 + bx - hx, places=6)
                self.assertAlmostEqual(sy, 150 + by - hy, places=6)

    def test_known_vector(self):
        self.p.R = perspective_module.euler_to_matrix(-60, 20, 15)
        self.p.angle = [-60.0, 20.0, 15.0]
        self.p.P0 = np.array([-20.0, 50.0, 35.0])
        self.p.update_matrix()
        expected = {
            (0, 0): (123.703, 131.312),
            (39, 0): (147.150, 130.825),
            (39, 19): (138.150, 143.124),
            (0, 19): (112.543, 142.959),
            (20, 10): (130.370, 137.037),
            (13, 7): (127.641, 135.224),
        }
        for (bx, by), (ex, ey) in expected.items():
            sx, sy = self.p.brush_to_screen(bx, by)
            self.assertAlmostEqual(sx, ex, delta=1e-3)
            self.assertAlmostEqual(sy, ey, delta=1e-3)
            bx2, by2 = self.p.screen_to_brush(sx, sy)
            self.assertAlmostEqual(bx2, bx, delta=1e-6)
            self.assertAlmostEqual(by2, by, delta=1e-6)
        prod = self.p.Hinv @ self.p.H
        prod /= prod[2, 2]
        np.testing.assert_allclose(prod, np.identity(3), atol=1e-9)

    def test_ray_roundtrip(self):
        rng = np.random.default_rng(91)
        self.p.reset_center(mark_user=False)
        self.p.mouse_to_plane((120, 150))
        for _ in range(50):
            angles = rng.uniform(-70, 70, size=3)
            self.p.R = perspective_module.euler_to_matrix(*angles)
            self.p.P0 = np.array([-25.0, 40.0, 30.0])
            self.p.update_matrix()
            bx, by = rng.uniform(0, 39), rng.uniform(0, 19)
            sx, sy = self.p.brush_to_screen(bx, by)
            bx2, by2 = self.p.screen_to_brush(sx, sy)
            self.assertAlmostEqual(bx2, bx, delta=1e-6)
            self.assertAlmostEqual(by2, by, delta=1e-6)

    def test_homography_matches_ray(self):
        self.p.R = perspective_module.euler_to_matrix(-35, 25, 10)
        self.p.P0 = np.array([-15.0, 20.0, 45.0])
        self.p.update_matrix()
        Cx, Cy = self.p.center
        Ax, Ay = self.cfg.aspectX, self.cfg.aspectY
        D = self.p.dist
        R = self.p.R
        hx, hy = self.cfg.brush.handle
        E = np.array([0.0, 0.0, -D])
        for sx in range(95, 170, 15):
            for sy in range(115, 160, 10):
                d = np.array([(sx - Cx) / Ax, (sy - Cy) / Ay, D])
                denom = float(np.dot(R @ np.array([0.0, 0.0, 1.0]), d))
                t = float(np.dot(R @ np.array([0.0, 0.0, 1.0]), self.p.P0 - E)) / denom
                W = E + t * d
                L = R.T @ (W - self.p.P0)
                expected = np.array([hx + Ax * L[0], hy + Ay * L[1]])
                actual = self.p.screen_to_brush(sx, sy)
                np.testing.assert_allclose(actual, expected, atol=1e-6)

    def test_rotation_screen_order_independence(self):
        self.p.angle_type = "screen"
        self.p.rotate_axis("x", 30)
        self.p.rotate_axis("y", -45)
        screen_R = self.p.R.copy()
        screen_angle = list(self.p.angle)
        self.p.reset_rotations()
        self.p.rotate_axis("y", -45)
        self.p.rotate_axis("x", 30)
        np.testing.assert_allclose(self.p.R, screen_R, atol=1e-9)
        np.testing.assert_allclose(self.p.angle, screen_angle, atol=1e-9)

        self.p.reset_rotations()
        self.p.angle_type = "brush"
        self.p.rotate_axis("x", 30)
        self.p.rotate_axis("y", -45)
        brush_R = self.p.R.copy()
        self.p.reset_rotations()
        self.p.angle_type = "brush"
        self.p.rotate_axis("y", -45)
        self.p.rotate_axis("x", 30)
        self.assertGreater(np.max(np.abs(self.p.R - brush_R)), 1e-3)

    def test_euler_extraction(self):
        for ax, ay, az in [(20, 30, -40), (-70, 80, 15), (45, -85, -60)]:
            R = perspective_module.euler_to_matrix(ax, ay, az)
            recovered = perspective_module.matrix_to_euler(R)
            np.testing.assert_allclose(recovered, [ax, ay, az], atol=1e-6)
        locked = perspective_module.euler_to_matrix(30, 90, 0)
        recovered = perspective_module.matrix_to_euler(locked)
        self.assertTrue(all(math.isfinite(a) for a in recovered))
        np.testing.assert_allclose(
            perspective_module.euler_to_matrix(*recovered), locked, atol=1e-9)

    def test_mouse_to_plane(self):
        self.p.reset_rotations()
        self.p.reset_center(mark_user=False)
        self.p.P0 = np.array([0.0, 0.0, 0.0])
        P = self.p.mouse_to_plane((160, 120))
        np.testing.assert_allclose(P, [0.0, 20.0, 0.0], atol=1e-9)

        self.p.rotate_axis("x", -90)
        P1 = self.p.mouse_to_plane((160, 130))
        P2 = self.p.mouse_to_plane((160, 140))
        self.assertAlmostEqual(P1[1], P2[1], places=6)
        self.assertNotAlmostEqual(P1[2], P2[2], places=6)

        self.p.reset_rotations()
        self.p.P0 = np.array([0.0, 10.0, 0.0])
        C1 = self.p.mouse_to_plane((160, 130), ctrl=True)
        C2 = self.p.mouse_to_plane((160, 140), ctrl=True)
        self.assertAlmostEqual(C1[1], C2[1], places=6)
        self.assertNotAlmostEqual(C1[2], C2[2], places=6)

    def test_near_plane_clipping(self):
        for angle in range(-180, 181, 30):
            self.p.R = perspective_module.euler_to_matrix(angle, 0, 0)
            self.p.P0 = np.array([0.0, 0.0, -80.0])
            self.p.update_matrix()
            seg = self.p.project_segment(
                self.p.P0 + self.p.R @ np.array([-10.0, 0.0, -40.0]),
                self.p.P0 + self.p.R @ np.array([10.0, 0.0, 40.0]))
            self.assertIsNotNone(seg)
            for pt in seg:
                self.assertTrue(np.all(np.isfinite(pt)))

    def test_parallel_ray_guard(self):
        self.p.R = perspective_module.euler_to_matrix(90, 0, 0)
        self.p.P0 = np.array([0.0, 100.0, 0.0])
        self.p.update_matrix()
        before = self.p.P0.copy()
        result = self.p.mouse_to_plane((160, 100))
        np.testing.assert_allclose(result, before)
        self.assertFalse(self.p.render_brush(
            pygame.Surface((320, 200), 0, 8), 5, (160, 100)))


class PerspectiveRendererTest(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.cfg = PerspectiveConfig(aspect_x=1.0, aspect_y=1.0,
                                     brush_size=(40, 20), handle=(20, 10))
        self._old_prim = prim_module.config
        self._old_persp = perspective_module.config
        prim_module.config = self.cfg
        perspective_module.config = self.cfg
        arr = np.zeros((40, 20), dtype=np.uint8)
        arr[5:35, 5:15] = 5
        arr[0:2, 0:2] = 7
        self.cfg.set_brush_image(arr)
        self.p = self.cfg.perspective
        self.p.active = True
        self.p.reset_center(mark_user=False)

    def tearDown(self):
        prim_module.config = self._old_prim
        perspective_module.config = self._old_persp

    def new_surface(self, depth=8):
        surf = pygame.Surface((self.cfg.pixel_width, self.cfg.pixel_height), 0, depth)
        if depth == 8:
            surf.set_palette(self.cfg.pal)
        surf.fill(0 if depth == 8 else (0, 0, 0))
        return surf

    def test_identity_matches_brush_draw(self):
        for ax, handle, mouse in [(1.0, (20, 10), (160, 100)),
                                  (2.0, (20, 10), (160, 100)),
                                  (1.0, (0, 0), (140, 120)),
                                  (2.0, (39, 19), (200, 110))]:
            self.cfg.aspectX, self.cfg.aspectY = ax, 1.0
            self.cfg.brush.handle = handle
            self.cfg.mouse_pos = mouse
            self.p.reset_rotations()
            self.p.mouse_to_plane(mouse)
            s1 = self.new_surface()
            s2 = self.new_surface()
            self.cfg.brush.draw(s1, 5, mouse)
            self.p.render_brush(s2, 5, mouse)
            np.testing.assert_array_equal(
                pygame.surfarray.pixels2d(s1), pygame.surfarray.pixels2d(s2))

    def test_rotation_foreshortening(self):
        self.p.reset_rotations()
        self.p.mouse_to_plane((160, 100))
        corners = [self.p.brush_to_screen(x, y)
                   for x, y in [(0, 0), (39, 0), (39, 19), (0, 19)]]
        flat_w = max(c[0] for c in corners) - min(c[0] for c in corners)
        flat_h = max(c[1] for c in corners) - min(c[1] for c in corners)
        self.p.rotate_axis("x", -90)
        corners = [self.p.brush_to_screen(x, y)
                   for x, y in [(0, 0), (39, 0), (39, 19), (0, 19)]]
        tilt_w = max(c[0] for c in corners) - min(c[0] for c in corners)
        tilt_h = max(c[1] for c in corners) - min(c[1] for c in corners)
        self.assertLess(tilt_h, flat_h / 5)
        # Perspective depth variation across the tilted plane scales width
        # slightly, but it stays roughly the brush's original width.
        self.assertGreater(tilt_w, flat_w * 0.9)
        self.assertLess(tilt_w, flat_w * 1.2)

    def test_no_holes_under_magnification(self):
        self.p.reset_rotations()
        self.p.P0 = np.array([0.0, 0.0, -80.0])  # Z + D = 20, 5x magnification
        self.p.update_matrix()
        surf = self.new_surface()
        self.p.render_brush(surf, 5, (160, 100))
        arr = pygame.surfarray.pixels2d(surf).copy()
        # Inverse-map destination pixels; the whole interior of the brush
        # magnified 5x must be solid with no gaps.
        xs = np.arange(self.cfg.pixel_width, dtype=np.float64) + 0.5
        ys = np.arange(self.cfg.pixel_height, dtype=np.float64) + 0.5
        X, Y = np.meshgrid(xs, ys, indexing='ij')
        bx, by, valid = self.p._sample_grid(self.p.Hinv, X, Y)
        interior = valid & (bx >= 6) & (bx < 34) & (by >= 6) & (by < 14)
        self.assertGreater(np.count_nonzero(interior), 1000)
        self.assertTrue(np.all(arr[interior] == 5))
        self.assertGreaterEqual(np.count_nonzero(arr), 7600)

    def test_colorkey_transparency(self):
        surf = self.new_surface()
        arr = pygame.surfarray.pixels2d(surf)
        arr[:] = 9
        del arr
        self.p.mouse_to_plane((160, 100))
        self.p.render_brush(surf, 5, (160, 100))
        arr = pygame.surfarray.pixels2d(surf).copy()
        self.assertEqual(int(arr[160, 90]), 9)  # transparent brush top edge
        self.assertEqual(int(arr[150, 100]), 5)

    def test_draw_modes_and_palette(self):
        for depth in (8, 24):
            for drawmode in (DrawMode.MATTE, DrawMode.COLOR, DrawMode.REPLACE,
                             DrawMode.CYCLE):
                self.cfg.primprops.drawmode.value = drawmode
                self.cfg.brush.cache.image[256] = None
                self.cfg.brush.cache.image[5] = None
                surf = self.new_surface(depth)
                self.p.reset_rotations()
                self.p.mouse_to_plane((160, 100))
                self.p.render_brush(surf, 5, (160, 100))
                try:
                    arr = pygame.surfarray.pixels2d(surf).copy()
                except ValueError:
                    arr = pygame.surfarray.array2d(surf).copy()
                if depth == 8:
                    expected = 5
                    corner_expected = 0 if drawmode == DrawMode.REPLACE else 9
                else:
                    expected = (self.cfg.pal[5][0] << 16) | (self.cfg.pal[5][1] << 8) | self.cfg.pal[5][2]
                    corner_expected = ((self.cfg.pal[0][0] << 16) | (self.cfg.pal[0][1] << 8) | self.cfg.pal[0][2]) if drawmode == DrawMode.REPLACE else 0
                if drawmode == DrawMode.REPLACE:
                    # REPLACE writes colorkey pixels too (no transparency).
                    # Brush pixel (3,3) is 0 (bgcolor) - should be written.
                    surf2 = self.new_surface(depth)
                    if depth == 8:
                        pygame.surfarray.pixels2d(surf2)[:] = 9
                    else:
                        surf2.fill((9, 9, 9))
                    self.p.reset_rotations()
                    self.p.mouse_to_plane((160, 100))
                    self.p.render_brush(surf2, 5, (160, 100))
                    try:
                        arr2 = pygame.surfarray.pixels2d(surf2).copy()
                    except ValueError:
                        arr2 = pygame.surfarray.array2d(surf2).copy()
                    if depth == 8:
                        self.assertEqual(int(arr2[143, 93]), 0)
                    else:
                        bg_expected = (self.cfg.pal[0][0] << 16) | (self.cfg.pal[0][1] << 8) | self.cfg.pal[0][2]
                        self.assertEqual(int(arr2[143, 93]), bg_expected)
                    self.assertEqual(int(arr2[150, 100]), expected)
                else:
                    self.assertEqual(int(arr[150, 100]), expected)

    def test_fill_screen_tiling(self):
        arr = np.zeros((16, 12), dtype=np.uint8)
        for x in range(16):
            for y in range(12):
                arr[x, y] = 5 + (x % 4)
        self.cfg.brush.image = pygame.Surface((16, 12), 0, 8)
        self.cfg.brush.image.set_palette(self.cfg.pal)
        self.cfg.set_brush_image(arr)
        self.cfg.brush.handle = (8, 6)
        self.p.reset_rotations()
        self.p.mouse_to_plane((32, 24))
        surf = pygame.Surface((64, 48), 0, 8)
        surf.set_palette(self.cfg.pal)
        surf.fill(0)
        self.assertTrue(self.p.fill_plane(surf, interruptible=False))
        out = pygame.surfarray.pixels2d(surf).copy()
        self.assertEqual(out[8, 4], arr[8 % 16, 4 % 12])
        self.assertEqual(out[24, 16], arr[24 % 16, 16 % 12])
        self.assertTrue(np.all(np.isin(np.unique(out), np.unique(arr))))

    def test_hline_perspective_matches_fill_plane(self):
        self.p.R = perspective_module.euler_to_matrix(-35, 20, 10)
        self.p.P0 = np.array([-15.0, 20.0, 40.0])
        self.p.update_matrix()
        s1 = self.new_surface()
        s2 = self.new_surface()
        self.p.fill_plane(s1, interruptible=False)
        self.cfg.fillmode.value = FillMode.PERSPECTIVE
        self.cfg.fillmode.bounds = [10, 5, 50, 40]
        for y in range(5, 41):
            hline(s2, 5, y, 10, 50)
        a1 = pygame.surfarray.pixels2d(s1).copy()
        a2 = pygame.surfarray.pixels2d(s2).copy()
        np.testing.assert_array_equal(a1[10:51, 5:41], a2[10:51, 5:41])

    def test_aa_modes(self):
        self.p.rotate_axis("x", -45)
        self.p.rotate_axis("y", 20)
        self.p.mouse_to_plane((160, 100))
        results = []
        for aa in (0, 1, 2):
            self.p.aa = aa
            surf = self.new_surface()
            self.p.render_brush(surf, 5, (160, 100))
            results.append(pygame.surfarray.pixels2d(surf).copy())
        self.assertGreater(np.count_nonzero(results[0] != results[1]), 10)
        self.assertGreater(np.count_nonzero(results[0] != results[2]), 10)
        # Flat interior color (5) must remain unchanged by AA.
        center = self.p.screen_to_brush(160.5, 100.5)
        bx, by = int(center[0]), int(center[1])
        if self.cfg.brush.image.get_colorkey() is not None:
            self.assertEqual(results[2][160, 100], 5)


class PerspectiveDepthLightTest(unittest.TestCase):
    """Depth extrusion, polygon Z-buffer, and flat per-face lighting tests."""

    def setUp(self):
        pygame.init()
        self.cfg = PerspectiveConfig(aspect_x=1.0, aspect_y=1.0,
                                     brush_size=(20, 12), handle=(10, 6))
        self.cfg.pal = [(i, i, i) for i in range(256)]
        self.cfg.brush.image.set_palette(self.cfg.pal)
        self.cfg.brush.pal = self.cfg.pal
        self._old_prim = prim_module.config
        self._old_persp = perspective_module.config
        prim_module.config = self.cfg
        perspective_module.config = self.cfg
        arr = np.zeros((20, 12), dtype=np.uint8)
        arr[2:18, 2:10] = 100
        self.cfg.set_brush_image(arr)
        self.p = self.cfg.perspective
        self.p.active = True
        self.p.reset_center(mark_user=False)

    def tearDown(self):
        prim_module.config = self._old_prim
        perspective_module.config = self._old_persp

    def new_surface(self, depth=8):
        surf = pygame.Surface((self.cfg.pixel_width, self.cfg.pixel_height), 0, depth)
        if depth == 8:
            surf.set_palette(self.cfg.pal)
        surf.fill(0 if depth == 8 else (0, 0, 0))
        return surf

    def render(self, surf, angle_x=0.0, angle_y=0.0):
        self.p.reset_rotations()
        self.p.P0 = np.array([0.0, 0.0, 0.0])
        self.p.rotate_axis("x", angle_x)
        self.p.rotate_axis("y", angle_y)
        self.p.mouse_to_plane((160, 100))
        self.p.render_brush(surf, 100, (160, 100))
        try:
            return pygame.surfarray.pixels2d(surf).copy()
        except ValueError:
            return pygame.surfarray.array2d(surf).copy()

    def test_depth_zero_light_zero_regression(self):
        self.p.depth = 0
        self.p.light = 0
        for angle in (0.0, -35.0):
            surf = self.new_surface()
            out = self.render(surf, angle)
            bx, by, valid = self.p._sample_grid(self.p.Hinv,
                                                np.arange(320)[:, None] + 0.5,
                                                np.arange(200)[None, :] + 0.5)
            expected = valid & (bx >= 2) & (bx < 18) & (by >= 2) & (by < 10)
            np.testing.assert_array_equal(out > 0, expected)
            self.assertEqual(set(np.unique(out)) - {0}, {100})

    def test_depth_extrusion_visible_and_front_cap_on_top(self):
        self.p.depth = 0
        self.p.light = 0
        front = self.render(self.new_surface(), angle_x=-45)
        self.p.depth = 20
        deep = self.render(self.new_surface(), angle_x=-45)
        # Extrusion adds pixels beyond the z=0 footprint.
        self.assertGreater(np.count_nonzero(deep & ~front), 20)
        # Front face is nearest at N[2] > 0, so its center stays on top.
        self.assertEqual(int(deep[160, 100]), 100)
        self.assertEqual(int(front[160, 100]), 100)
        # Back cap is behind the front cap from this angle and must not overwrite it.
        self.assertNotEqual(int(deep[160, 100]), 0)

    def test_bottom_view_zbuffer_is_solid_without_banding(self):
        self.p.depth = 20
        self.p.light = 2
        out = self.render(self.new_surface(), angle_x=-150)
        front_center = self.p.project_world(self.p._brush_world_point(10, 6, 0))
        back_center = self.p.project_world(self.p._brush_world_point(10, 6, 20))
        fx, fy = int(round(front_center[0])), int(round(front_center[1]))
        bx, by = int(round(back_center[0])), int(round(back_center[1]))
        self.assertLess(fy, by)
        # Every row between the two caps must be covered by a side face.
        col = out[fx, fy:by + 1]
        self.assertTrue(np.all(col > 0), "gap between caps: %s" % col)
        # Back cap is nearer when N[2] < 0; its flat shade is brighter than the
        # dark front cap and must win wherever the two caps overlap.
        back_factor = self.p._face_factor(self.p.N)
        front_factor = self.p._face_factor(-self.p.N)
        self.assertGreater(back_factor, front_factor)
        self.assertEqual(int(out[bx, by]), int(self.p._shade_lut(back_factor)[100]))
        # Side faces are flat-shaded (no gradient across a face).
        self.assertLessEqual(len(np.unique(col)), 3)

    def test_depth_change_moves_back_cap_in_bottom_view(self):
        self.p.light = 2
        self.p.depth = 10
        a = self.render(self.new_surface(), angle_x=-150)
        self.p.depth = 30
        b = self.render(self.new_surface(), angle_x=-150)
        center10 = self.p.project_world(self.p._brush_world_point(10, 6, 10))
        center30 = self.p.project_world(self.p._brush_world_point(10, 6, 30))
        self.assertGreater(center30[1], center10[1])
        self.assertGreater(np.count_nonzero(b), np.count_nonzero(a))
        self.assertEqual(int(b[int(round(center30[0])), int(round(center30[1]))]),
                         int(self.p._shade_lut(self.p._face_factor(self.p.N))[100]))

    def test_lighting_modes_and_flat_faces(self):
        self.p.depth = 15
        expected = {}
        for light in (0, 1, 2):
            self.p.light = light
            out = self.render(self.new_surface(), angle_x=-40, angle_y=15)
            expected[light] = out
            allowed = {100}
            if light > 0:
                cache = {}
                for n in [self.p.N, -self.p.N] + [self.p.R @ v for v in (
                        np.array([-1., 0., 0.]), np.array([1., 0., 0.]),
                        np.array([0., -1., 0.]), np.array([0., 1., 0.]))]:
                    allowed.add(int(self.p._shade_lut(self.p._face_factor(n), cache)[100]))
            self.assertLessEqual(set(np.unique(out)) - {0}, allowed)
        # No lighting leaves source color unchanged on all faces.
        self.assertEqual(set(np.unique(expected[0])) - {0}, {100})
        # Low/High darken faces, with High darkest on side faces.
        for light in (1, 2):
            self.p.light = light
            self.assertEqual(int(expected[light][160, 100]),
                             int(self.p._shade_lut(self.p._face_factor(-self.p.N))[100]))
        side_low = set(np.unique(expected[1])) - {0, int(expected[1][160, 100])}
        side_high = set(np.unique(expected[2])) - {0, int(expected[2][160, 100])}
        self.assertTrue(side_low and side_high)
        self.assertLess(max(side_high), max(side_low))

    def test_edge_on_side_polygon_faces_viewer_at_full_brightness(self):
        # Rotate -90 deg about X: N=[0,1,0], brush plane is horizontal (top view).
        # The visible extruded side wall faces the camera (-Z) and must be unshaded.
        self.p.depth = 20
        self.p.light = 2
        out = self.render(self.new_surface(), angle_x=-90)
        np.testing.assert_allclose(self.p.N, [0.0, 1.0, 0.0], atol=1e-9)
        np.testing.assert_allclose(self.p._view_dir(), [0.0, 0.0, -1.0])
        visible_side = self.p.R @ np.array([0.0, 1.0, 0.0])
        self.assertAlmostEqual(self.p._face_factor(visible_side), 1.0)
        # Caps are edge-on and dark; the side wall is the full-brightness face.
        self.assertAlmostEqual(self.p._face_factor(-self.p.N), 0.2)
        self.assertAlmostEqual(self.p._face_factor(self.p.N), 0.2)
        self.assertEqual(set(np.unique(out)) - {0}, {100})
        # FillScreen polygon walls use the same lighting rules as stamps.
        # A colorkey hole creates tiled side walls; the wall facing the camera
        # must be full brightness while both caps stay dark.
        fill_brush = np.full((20, 12), 100, dtype=np.uint8)
        fill_brush[8:12, 4:8] = 0
        self.cfg.set_brush_image(fill_brush)
        self.p.reset_rotations()
        self.p.P0 = np.array([0.0, 0.0, 0.0])
        self.p.rotate_axis("x", -90)
        self.p.update_matrix()
        fill_surf = self.new_surface()
        self.p.fill_plane(fill_surf, interruptible=False)
        fill_out = pygame.surfarray.pixels2d(fill_surf).copy()
        self.assertEqual(set(np.unique(fill_out)) - {0},
                         {100, int(self.p._shade_lut(0.2)[100])})
        self.assertGreater(np.count_nonzero(fill_out == 100), 0)

    def test_front_cap_bright_and_neutral_sides_dark(self):
        self.p.depth = 20
        self.p.light = 2
        out = self.render(self.new_surface(), angle_x=0)
        self.assertAlmostEqual(self.p._face_factor(-self.p.N), 1.0)
        self.assertAlmostEqual(self.p._face_factor(self.p.R @ np.array([0., 1., 0.])), 0.2)
        self.assertEqual(int(out[160, 100]), 100)

    def test_near_plane_clipping_with_depth(self):
        self.p.depth = 60
        self.p.light = 1
        self.p.reset_rotations()
        self.p.P0 = np.array([0.0, 0.0, -80.0])  # z=20 at P0
        self.p.rotate_axis("x", -40)
        self.p.update_matrix()
        surf = self.new_surface()
        self.p.render_brush(surf, 100, (160, 100))
        out = pygame.surfarray.pixels2d(surf).copy()
        self.assertGreater(np.count_nonzero(out), 0)
        self.assertTrue(np.all(out >= 0))

    def test_aa_and_surface_depths_with_depth(self):
        self.p.depth = 25
        self.p.light = 2
        self.p.rotate_axis("x", -35)
        self.p.rotate_axis("y", 15)
        self.p.mouse_to_plane((160, 100))
        for surf_depth in (8, 24):
            for aa in (0, 1, 2):
                self.p.aa = aa
                surf = self.new_surface(surf_depth)
                self.assertTrue(self.p.render_brush(surf, 100, (160, 100)))
                try:
                    out = pygame.surfarray.pixels2d(surf).copy()
                except ValueError:
                    out = pygame.surfarray.array2d(surf).copy()
                self.assertGreater(np.count_nonzero(out), 50)
                # Transparent corner of the brush stays background.
                corner = out[145, 95]
                if surf_depth == 8:
                    self.assertEqual(int(corner), 0)
                else:
                    self.assertEqual(int(corner), 0)
        self.p.aa = 0

    def test_fill_plane_and_hline_with_depth_light(self):
        self.p.depth = 5
        self.p.light = 2
        self.p.R = perspective_module.euler_to_matrix(-35, 20, 10)
        self.p.P0 = np.array([-15.0, 20.0, 40.0])
        self.p.update_matrix()
        s1 = self.new_surface()
        s2 = self.new_surface()
        self.p.fill_plane(s1, interruptible=False)
        self.cfg.fillmode.value = FillMode.PERSPECTIVE
        self.cfg.fillmode.bounds = [10, 5, 50, 40]
        for y in range(5, 41):
            hline(s2, 100, y, 10, 50)
        a1 = pygame.surfarray.pixels2d(s1).copy()
        a2 = pygame.surfarray.pixels2d(s2).copy()
        np.testing.assert_array_equal(a1[10:51, 5:41], a2[10:51, 5:41])
        self.p.depth = 0
        self.p.light = 0
        a0 = self.new_surface()
        self.p.fill_plane(a0, interruptible=False)
        self.assertTrue(np.any(a1 != pygame.surfarray.pixels2d(a0)))

    def test_fill_plane_bottom_view_is_solid(self):
        # Rotate 180 degrees about Y so N[2] < 0 (back cap nearest).
        self.cfg.brush.image.set_colorkey(None)
        self.cfg.set_brush_image(np.full((20, 12), 100, dtype=np.uint8))
        self.cfg.brush.image.set_colorkey(None)
        self.p.depth = 8
        self.p.light = 1
        self.p.R = perspective_module.euler_to_matrix(0, 180, 0)
        self.p.update_matrix()
        self.p.P0 = np.array([0.0, 0.0, 0.0])
        surf = pygame.Surface((64, 48), 0, 8)
        surf.set_palette(self.cfg.pal)
        surf.fill(0)
        self.p.fill_plane(surf, interruptible=False)
        out = pygame.surfarray.pixels2d(surf).copy()
        self.assertTrue(np.all(out > 0))
        back_lut = self.p._shade_lut(self.p._face_factor(self.p.N))
        self.assertEqual(int(out[32, 24]), int(back_lut[100]))

    def test_gradient_extrusion_has_no_missing_side_polygons(self):
        # A gradient with a different colour on every pixel along an exposed
        # edge used to skip every other side quad, leaving background gaps.
        grad = np.zeros((20, 12), dtype=np.uint8)
        for i in range(2, 18):
            grad[i, 2:10] = 20 + i
        solid = np.where(grad > 0, 100, 0).astype(np.uint8)

        self.p.depth = 10
        self.p.light = 0
        self.p.aa = 0

        self.cfg.set_brush_image(solid)
        self.cfg.brush.image.set_colorkey((0, 0, 0))
        solid_out = self.render(self.new_surface(), angle_x=270)

        self.cfg.set_brush_image(grad)
        self.cfg.brush.image.set_colorkey((0, 0, 0))
        out = self.render(self.new_surface(), angle_x=270)

        # Every pixel inside the prism silhouette must be covered.
        self.assertEqual(int(np.count_nonzero((solid_out > 0) & (out == 0))), 0)
        # Every gradient colour must have its own extruded side polygon.
        self.assertEqual(set(int(v) for v in np.unique(out)) - {0},
                         set(range(22, 38)))
        quads = self.p._extrusion_quads(
            pygame.surfarray.pixels2d(self.cfg.brush.image), 0)
        coverage = sum(max(abs(q[2] - q[0]), abs(q[3] - q[1])) for q in quads)
        self.assertEqual(coverage, 2 * (16 + 8))


class PerspectiveIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        env = {"HOME": self.tmpdir.name, "USERPROFILE": self.tmpdir.name,
               "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}
        self.env_patch = patch.dict(os.environ, env)
        self.env_patch.start()
        self.argv_patch = patch("sys.argv", ["PyDPainter.py"])
        self.argv_patch.start()
        self.app = config_module.pydpainter("")
        self.p = self.app.perspective

    def tearDown(self):
        self.app.running = False
        self.argv_patch.stop()
        self.env_patch.stop()
        self.tmpdir.cleanup()

    def event_pos(self, px, py):
        ox, oy, sx, sy = self.app.window_canvas_rect
        return (int(ox + px * sx / self.app.screen_width),
                int(oy + py * sy / self.app.screen_height))

    def mouse_event(self, evtype, px, py, button=1):
        return pygame.event.Event(evtype, pos=self.event_pos(px, py),
                                  button=button, buttons=(1, 0, 0) if evtype == pygame.MOUSEBUTTONDOWN else (0, 0, 0))

    def key_event(self, key, mod=0, unicode=""):
        return pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod, unicode=unicode)

    def test_perspective_survives_initialize_surfaces(self):
        self.p.enter()
        self.p.rotate_axis("x", -30)
        self.p.change_dist(20)
        self.p.set_center((120, 80))
        p_object = self.p
        self.app.initialize_surfaces()
        self.assertIs(self.app.perspective, p_object)
        self.assertAlmostEqual(self.app.perspective.angle[0], -30)
        self.assertAlmostEqual(self.app.perspective.dist, 120)
        self.assertEqual(self.app.perspective.center, [120, 80])
        self.assertTrue(self.app.perspective.active)
        self.app.perspective.exit()

    def test_enter_exit_no_stray_pixels(self):
        self.app.recompose()
        before = pygame.image.tobytes(self.app.screen, "RGB")
        canvas_before = pygame.image.tobytes(self.app.pixel_canvas, "RGB")
        self.p.enter()
        self.app.recompose()
        self.assertNotEqual(before, pygame.image.tobytes(self.app.screen, "RGB"))
        self.p.exit()
        self.app.recompose()
        self.assertEqual(before, pygame.image.tobytes(self.app.screen, "RGB"))
        self.assertEqual(canvas_before, pygame.image.tobytes(self.app.pixel_canvas, "RGB"))

    def test_keypad_rotations_and_reset(self):
        self.p.enter()
        self.assertTrue(self.p.handle_event(self.key_event(pygame.K_KP7)))
        self.assertAlmostEqual(self.p.angle[0], -1)
        self.assertTrue(self.p.handle_event(self.key_event(pygame.K_KP8, pygame.KMOD_SHIFT)))
        self.assertAlmostEqual(self.p.angle[0], -1 + self.p.angle_step)
        self.assertTrue(self.p.handle_event(self.key_event(pygame.K_KP2)))
        self.assertAlmostEqual(self.p.angle[2], 1)
        self.p.change_dist(20)
        self.assertTrue(self.p.handle_event(self.key_event(pygame.K_KP0)))
        np.testing.assert_allclose(self.p.R, np.identity(3), atol=1e-9)
        self.assertEqual(self.p.fixed_axis, "z")
        self.assertEqual(self.p.dist, 120)
        self.assertTrue(self.p.handle_event(self.key_event(pygame.K_KP0, pygame.KMOD_SHIFT)))
        self.assertEqual(self.p.dist, self.p.default_dist)
        self.assertEqual(self.p.center, [self.app.pixel_width / 2.0,
                                         self.app.pixel_height / 2.0])
        self.p.exit()

    def test_fixed_axis_and_normal_move(self):
        self.p.enter()
        self.p.handle_event(self.key_event(pygame.K_KP9, pygame.KMOD_SHIFT))
        self.assertEqual(self.p.fixed_axis, "x")
        before = self.p.P0.copy()
        self.p.handle_event(self.key_event(ord("'"), 0, "'"))
        self.assertAlmostEqual(self.p.P0[0] - before[0], self.p.SMALL_MOVE)
        self.p.handle_event(self.key_event(ord('"'), pygame.KMOD_SHIFT, '"'))
        self.assertAlmostEqual(self.p.P0[0] - before[0],
                               self.p.SMALL_MOVE + self.p.LARGE_MOVE)
        old_dist = self.p.dist
        self.p.handle_event(self.key_event(ord("<"), pygame.KMOD_SHIFT, "<"))
        self.assertAlmostEqual(self.p.dist, old_dist - self.p.distdelta)
        for _ in range(100):
            self.p.handle_event(self.key_event(ord("<"), pygame.KMOD_SHIFT, "<"))
        self.assertGreaterEqual(self.p.dist, self.p.mindist)
        self.p.handle_event(self.key_event(pygame.K_KP3, pygame.KMOD_SHIFT))
        self.assertEqual(self.p.fixed_axis, "z")
        self.p.exit()

    def test_exit_by_tool_click(self):
        self.p.enter()
        self.assertTrue(self.p.active)
        toolg = self.app.toolbar.tool_id("line")
        ge = self.app.toolbar.click(toolg, pygame.MOUSEBUTTONDOWN)
        self.assertTrue(len(ge) > 0)
        # Simulate the toolbar event dispatch from config.run.
        for te in ge:
            if te.gadget.id not in ("grid", "zoom", "magnify"):
                self.p.exit()
        self.assertFalse(self.p.active)
        self.assertEqual(self.app.menubar.title_right, "")

    def test_undo_one_entry_per_stroke(self):
        self.p.enter()
        idx = self.app.undo_index
        self.p.handle_event(self.mouse_event(pygame.MOUSEBUTTONDOWN, 100, 80))
        self.p.handle_event(self.mouse_event(pygame.MOUSEMOTION, 110, 85))
        self.p.handle_event(self.mouse_event(pygame.MOUSEMOTION, 120, 90))
        self.p.handle_event(self.mouse_event(pygame.MOUSEBUTTONUP, 120, 90))
        self.assertEqual(self.app.undo_index, idx + 1)
        self.app.undo()
        self.assertEqual(self.app.undo_index, idx)
        self.p.exit()

    def test_config_roundtrip(self):
        p = self.p
        p.angle_step = 37
        p.angle_type = "brush"
        p.aa = 2
        p.depth = 123
        p.light = 2
        p.display_mode = "pos"
        p.auto_grid = True
        self.app.saveConfig()
        p.angle_step = 90
        p.angle_type = "screen"
        p.aa = 0
        p.depth = 0
        p.light = 0
        p.display_mode = "angle"
        p.auto_grid = False
        self.app.readConfig()
        self.assertEqual(p.angle_step, 37)
        self.assertEqual(p.angle_type, "brush")
        self.assertEqual(p.aa, 2)
        self.assertEqual(p.depth, 123)
        self.assertEqual(p.light, 2)
        self.assertEqual(p.display_mode, "pos")
        self.assertTrue(p.auto_grid)

    def test_settings_req_cancel(self):
        from libs.toolreq import perspective_settings_req
        p = self.p
        p.angle_step = 45
        p.angle_type = "brush"
        p.aa = 1
        p.display_mode = "pos"
        pygame.event.post(self.key_event(pygame.K_ESCAPE, 0, "\x1b"))
        self.assertFalse(perspective_settings_req(self.app.pixel_req_canvas))
        self.assertEqual(p.angle_step, 45)
        self.assertEqual(p.angle_type, "brush")
        self.assertEqual(p.aa, 1)
        self.assertEqual(p.display_mode, "pos")
        pygame.event.post(self.key_event(pygame.K_RETURN, 0, "\r"))
        self.assertTrue(perspective_settings_req(self.app.pixel_req_canvas))

    def test_depth_keybinding(self):
        self.p.enter()
        self.assertEqual(self.p.depth, 0)
        self.assertTrue(self.p.handle_event(self.key_event(pygame.K_KP_PLUS)))
        self.assertEqual(self.p.depth, 1)
        self.assertTrue(self.p.handle_event(self.key_event(pygame.K_KP_PLUS, pygame.KMOD_SHIFT)))
        self.assertEqual(self.p.depth, 0)
        self.assertTrue(self.p.handle_event(self.key_event(pygame.K_KP_PLUS, pygame.KMOD_SHIFT)))
        self.assertEqual(self.p.depth, 0)
        self.p.depth = 999
        self.assertTrue(self.p.handle_event(self.key_event(pygame.K_KP_PLUS)))
        self.assertEqual(self.p.depth, 999)
        with patch.object(self.p, 'fill_plane', return_value=True) as fill:
            self.assertTrue(self.p.handle_event(self.key_event(pygame.K_KP_MINUS)))
            fill.assert_called_once()
        self.p.exit()

    def test_settings_req_depth_and_lighting(self):
        from libs import toolreq as tr
        from libs.gadget import Gadget

        def run_req(clicks, final_key):
            captured = {}
            orig_str2req = tr.str2req
            pos = {'xy': (0, 0)}
            events = []

            def build_events(req):
                req.center(self.app.pixel_req_canvas)
                for spec in clicks:
                    if spec[0] == 'depth_spinner':
                        g = req.find_gadget('Depth:', 2)
                        x, y, w, h = g.screenrect
                        cx, cy = x + w // 2, y + 1
                    else:
                        _, label, idx = spec
                        matches = [g for g in req.gadgets
                                   if g.type == Gadget.TYPE_BOOL and g.label == label]
                        g = matches[idx]
                        x, y, w, h = g.screenrect
                        cx, cy = x + w // 2, y + h // 2
                    events.append(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                                     pos=(cx, cy), button=1, buttons=(1, 0, 0)))
                    events.append(pygame.event.Event(pygame.MOUSEBUTTONUP,
                                                     pos=(cx, cy), button=1, buttons=(0, 0, 0)))
                uni = '\r' if final_key == pygame.K_RETURN else '\x1b'
                events.append(self.key_event(final_key, 0, uni))

            def capture(*args, **kwargs):
                r = orig_str2req(*args, **kwargs)
                captured['req'] = r
                return r

            orig_wait = self.app.xevent.wait

            def scripted_wait():
                if not events:
                    build_events(captured['req'])
                if events:
                    ev = events.pop(0)
                    if ev.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
                        pos['xy'] = ev.pos
                    return ev
                return orig_wait()

            with patch.object(tr, 'str2req', side_effect=capture), \
                 patch.object(self.app.xevent, 'wait', side_effect=scripted_wait), \
                 patch.object(self.app, 'get_mouse_pointer_pos', side_effect=lambda event=None: pos['xy']):
                return tr.perspective_settings_req(self.app.pixel_req_canvas)

        self.p.depth = 0
        self.p.light = 0
        self.assertTrue(run_req([('depth_spinner',), ('bool', 'High', 1)], pygame.K_RETURN))
        self.assertEqual(self.p.depth, 1)
        self.assertEqual(self.p.light, 2)

        # Cancel must restore both depth and lighting.
        self.p.depth = 17
        self.p.light = 2
        self.assertFalse(run_req([('bool', 'Low', 1)], pygame.K_ESCAPE))
        self.assertEqual(self.p.depth, 17)
        self.assertEqual(self.p.light, 2)

    def test_config_load_clamps_depth_and_light(self):
        cfgfile = os.path.join(self.tmpdir.name, 'clamp.cfg')
        with open(cfgfile, 'w') as f:
            f.write('persp_depth=1500\npersp_light=9\n')
        with patch.object(self.app.args, 'config', cfgfile):
            self.app.perspective.depth = 0
            self.app.perspective.light = 0
            self.app.readConfig()
        self.assertEqual(self.app.perspective.depth, 999)
        self.assertEqual(self.app.perspective.light, 2)

    def test_center_set_mode(self):
        from libs.menus import DoPerspectiveCenter
        self.p.enter()
        DoPerspectiveCenter().selected({})
        self.assertTrue(self.p.center_set_mode)
        e = self.mouse_event(pygame.MOUSEBUTTONDOWN, 100, 60)
        expected = self.app.get_mouse_pixel_pos(e)
        self.p.handle_event(e)
        self.assertFalse(self.p.center_set_mode)
        self.assertAlmostEqual(self.p.center[0], expected[0], delta=1)
        self.assertAlmostEqual(self.p.center[1], expected[1], delta=1)
        self.p.exit()


if __name__ == "__main__":
    unittest.main()
