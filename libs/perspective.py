#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4
"""Deluxe Paint III style perspective mode.

Implements a right-handed eye-space model (X right, Y down, Z into the screen),
Euler / brush-local rotations around the brush handle, perspective projection,
and inverse homography sampling for 3D brush stamps and perspective fills.
"""

import contextlib
with contextlib.redirect_stdout(None):
    import pygame
    from pygame.locals import *

import math
import numpy as np

from libs.prim import *

config = None

def perspective_set_config(config_in):
    global config
    config = config_in

def rot_x(t):
    c, s = math.cos(t), math.sin(t)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]])

def rot_y(t):
    c, s = math.cos(t), math.sin(t)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])

def rot_z(t):
    c, s = math.cos(t), math.sin(t)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])

def euler_to_matrix(ax, ay, az):
    """Screen-coordinate (fixed world axis) Euler rotation in degrees."""
    return rot_x(math.radians(ax)) @ rot_y(math.radians(ay)) @ rot_z(math.radians(az))

def matrix_to_euler(R):
    """Extract Screen-coordinate Euler angles (degrees) from rotation matrix R."""
    cy = max(-1.0, min(1.0, float(R[0, 2])))
    ay = math.asin(cy)
    if abs(cy) > 0.999999:
        ay = math.copysign(math.pi / 2, cy)
        ax = math.atan2(-R[1, 2], R[2, 2])
        az = 0.0
    else:
        ax = math.atan2(-R[1, 2], R[2, 2])
        az = math.atan2(-R[0, 1], R[0, 0])
    return [math.degrees(ax), math.degrees(ay), math.degrees(az)]

class Perspective:
    NEAR_EPS = 2.0
    SMALL_MOVE = 2.0
    LARGE_MOVE = 10.0

    def __init__(self):
        self.active = False
        self.center_set_mode = False
        self.center_user_set = False
        self.stroke_active = False

        w = config.pixel_width if config is not None else 320
        h = config.pixel_height if config is not None else 200
        self.default_dist = 100.0
        self.default_mindist = 20.0
        self.default_maxdist = 500.0
        self.distdelta = 10.0

        self.center = [w / 2.0, h / 2.0]
        self.dist = self.default_dist
        self.mindist = self.default_mindist
        self.maxdist = self.default_maxdist

        self.angle = [0.0, 0.0, 0.0]
        self.R = np.identity(3)
        self.P0 = np.array([0.0, 0.0, 0.0])
        self.N = np.array([0.0, 0.0, 1.0])

        self.angle_type = "screen"
        self.angle_step = 90
        self.aa = 0                  # 0 none, 1 low, 2 high
        self.display_mode = "angle"  # "angle" or "pos"
        self.fixed_axis = "z"
        self.auto_grid = False
        self.grid = [40.0, 40.0, 40.0]

        self.H = np.identity(3)
        self.Hinv = np.identity(3)
        self._p0_ready = False

    # ------------------------------------------------------------------
    # Defaults / state reset
    # ------------------------------------------------------------------
    def sync_grid_to_brush(self):
        bw, bh = config.brush.image.get_size() if config.brush.image is not None else (40, 40)
        self.grid = [float(bw), float(bh), float(bh)]

    def reset_center(self, mark_user=True):
        self.center = [config.pixel_width / 2.0, config.pixel_height / 2.0]
        if not mark_user:
            self.center_user_set = False
        self.update_matrix()

    def reset_rotations(self):
        """Keypad 0: zero rotations, fix z axis, keep distance and center."""
        self.angle = [0.0, 0.0, 0.0]
        self.R = np.identity(3)
        self.angle_type = "screen"
        self.fixed_axis = "z"
        self.update_matrix()

    def reset_settings(self):
        self.angle_step = 90
        self.aa = 0
        self.display_mode = "angle"
        self.auto_grid = False
        self.dist = self.default_dist
        self.mindist = self.default_mindist
        self.maxdist = self.default_maxdist
        self.sync_grid_to_brush()

    def reset_all(self):
        """Shift-Keypad 0 / menu Reset: restore boot-up state."""
        self.reset_rotations()
        self.reset_settings()
        self.reset_center(mark_user=False)
        self._p0_ready = False
        self.center_set_mode = False

    def enter(self):
        if self.active:
            return
        self.active = True
        self.center_set_mode = False
        config.clear_pixel_draw_canvas()
        self.sync_grid_to_brush()
        self.update_matrix()
        mx, my = config.get_mouse_pixel_pos()
        if not self.center_user_set:
            self.reset_center(mark_user=False)
        self._p0_ready = False
        self.mouse_to_plane((mx, my))
        self._p0_ready = True
        self.update_matrix()

    def exit(self):
        if not self.active:
            return
        self.active = False
        self.center_set_mode = False
        if self.stroke_active:
            config.save_undo()
            self.stroke_active = False
        config.brush.pen_down = False
        config.menubar.title_right = ""

    def begin_set_center(self):
        self.center_set_mode = True

    def fill_screen(self):
        if not self.active:
            return False
        config.clear_pixel_draw_canvas()
        ok = self.fill_plane(config.pixel_canvas)
        config.save_undo()
        return ok

    def toggle(self):
        if self.active:
            self.exit()
        else:
            self.enter()

    # ------------------------------------------------------------------
    # Transform helpers
    # ------------------------------------------------------------------
    def _aspect(self):
        return float(config.aspectX), float(config.aspectY)

    def _brush_handle(self):
        return config.brush.handle

    def update_matrix(self):
        self.N = self.R @ np.array([0.0, 0.0, 1.0])
        self.H = self.build_homography()
        try:
            self.Hinv = np.linalg.inv(self.H)
        except np.linalg.LinAlgError:
            self.Hinv = None

    def build_homography(self, P0=None, R=None, handle=None, center=None, dist=None):
        """3x3 homography mapping brush pixel (bx, by, 1) -> (sx*w, sy*w, w),
        where w = Z + D (world depth + eye distance)."""
        P0 = self.P0 if P0 is None else P0
        R = self.R if R is None else R
        handle = self._brush_handle() if handle is None else handle
        Cx, Cy = self.center if center is None else center
        D = self.dist if dist is None else dist
        Ax, Ay = self._aspect()
        hx, hy = handle
        r = R
        A = P0[2] + D - r[2, 0] * hx / Ax - r[2, 1] * hy / Ay
        return np.array([
            [Cx * r[2, 0] / Ax + D * r[0, 0],
             Cx * r[2, 1] / Ay + (Ax * D / Ay) * r[0, 1],
             Cx * A + Ax * D * (P0[0] - r[0, 0] * hx / Ax - r[0, 1] * hy / Ay)],
            [Cy * r[2, 0] / Ax + (Ay * D / Ax) * r[1, 0],
             Cy * r[2, 1] / Ay + D * r[1, 1],
             Cy * A + Ay * D * (P0[1] - r[1, 0] * hx / Ax - r[1, 1] * hy / Ay)],
            [r[2, 0] / Ax, r[2, 1] / Ay, A]
        ], dtype=np.float64)

    def forward(self):
        """Return the brush -> screen homography H."""
        return self.H

    def inverse_homography(self):
        """Return the screen -> brush homography H^-1."""
        return self.Hinv

    def brush_to_screen(self, bx, by, H=None):
        H = self.H if H is None else H
        p = H @ np.array([float(bx), float(by), 1.0])
        if abs(p[2]) < 1e-9:
            return None
        return np.array([p[0] / p[2], p[1] / p[2]])

    def screen_to_brush(self, sx, sy, Hinv=None):
        Hinv = self.Hinv if Hinv is None else Hinv
        if Hinv is None:
            return None
        q = Hinv @ np.array([float(sx), float(sy), 1.0])
        if abs(q[2]) < 1e-9:
            return None
        return np.array([q[0] / q[2], q[1] / q[2]])

    def project_world(self, W):
        """Project a single world point to screen, or None if behind the near plane."""
        Cx, Cy = self.center
        Ax, Ay = self._aspect()
        D = self.dist
        denom = W[2] + D
        if denom < self.NEAR_EPS:
            return None
        return np.array([Cx + Ax * W[0] * D / denom, Cy + Ay * W[1] * D / denom])

    def _clip_segment_near(self, a, b):
        """Clip world-space segment a->b against Z >= -D + NEAR_EPS."""
        zmin = -self.dist + self.NEAR_EPS
        za, zb = a[2], b[2]
        ina, inb = za >= zmin, zb >= zmin
        if not ina and not inb:
            return None
        if ina and inb:
            return a, b
        t = (zmin - za) / (zb - za)
        mid = a + t * (b - a)
        return (a, mid) if ina else (mid, b)

    def project_segment(self, a, b):
        clipped = self._clip_segment_near(a, b)
        if clipped is None:
            return None
        return self.project_world(clipped[0]), self.project_world(clipped[1])

    def rotate_axis(self, axis, delta):
        """delta in degrees; positive/negative selected by the keypad key."""
        if self.angle_type == "brush":
            i = {"x": 0, "y": 1, "z": 2}[axis]
            step = math.radians(delta)
            self.R = self.R @ [rot_x, rot_y, rot_z][i](step)
            self.angle = matrix_to_euler(self.R)
        else:
            i = {"x": 0, "y": 1, "z": 2}[axis]
            self.angle[i] += delta
            self.R = euler_to_matrix(*self.angle)
        self.update_matrix()

    def reset_axis_rotation(self, axis):
        i = {"x": 0, "y": 1, "z": 2}[axis]
        if self.angle_type == "brush":
            self.angle = matrix_to_euler(self.R)
        self.angle[i] = 0.0
        self.R = euler_to_matrix(*self.angle)
        self.update_matrix()

    def _movement_normal(self, ctrl=False):
        if ctrl:
            return np.array([0.0, 1.0, 0.0])
        if self.fixed_axis == "x":
            return np.array([1.0, 0.0, 0.0])
        if self.fixed_axis == "y":
            return np.array([0.0, 1.0, 0.0])
        # Default 'z': follow the tilted brush plane ("lay the brush down"),
        # or the screen plane when unrotated.
        if abs(self.N[2]) < 0.999:
            return self.N
        return np.array([0.0, 0.0, 1.0])

    def mouse_to_plane(self, coords, ctrl=False):
        """Intersect the eye ray through the mouse with the movement plane."""
        mx, my = coords
        Cx, Cy = self.center
        Ax, Ay = self._aspect()
        D = self.dist
        E = np.array([0.0, 0.0, -D])
        d = np.array([(mx - Cx) / Ax, (my - Cy) / Ay, D])
        Nmove = self._movement_normal(ctrl)
        denom = float(np.dot(Nmove, d))
        if abs(denom) < 1e-6:
            return self.P0
        t = float(np.dot(Nmove, self.P0 - E)) / denom
        if t <= 0:
            return self.P0
        P = E + t * d
        if P[2] < -D + self.NEAR_EPS or P[2] > self.maxdist * 4:
            return self.P0
        self.P0 = P
        self.update_matrix()
        return self.P0

    def move_along_fixed_axis(self, step):
        axis = {"x": 0, "y": 1, "z": 2}[self.fixed_axis]
        self.P0[axis] += step
        self.update_matrix()

    def change_dist(self, delta):
        self.dist = max(self.mindist, min(self.maxdist, self.dist + delta))
        self.update_matrix()

    def set_center(self, coords):
        self.center = [float(coords[0]), float(coords[1])]
        self.center_user_set = True
        self.center_set_mode = False
        self.update_matrix()

    def _pal_lut(self):
        return np.array([(r << 16) | (g << 8) | b for r, g, b in config.pal], dtype=np.uint32)

    def _ckey_index(self, image):
        ck = image.get_colorkey()
        if ck is None:
            return None
        rgb = ck[:3]
        try:
            return config.pal.index(tuple(rgb))
        except ValueError:
            return None

    def _sample_grid(self, Hinv, X, Y, wrap=None, aa=0):
        """Return (colors, maskX, maskY) of brush palette indices sampled at (X, Y).

        If wrap=(bw,bh) is given, brush coords wrap modulo size (tiling);
        otherwise out-of-brush samples are transparent.
        """
        qx = Hinv[0, 0] * X + Hinv[0, 1] * Y + Hinv[0, 2]
        qy = Hinv[1, 0] * X + Hinv[1, 1] * Y + Hinv[1, 2]
        qw = Hinv[2, 0] * X + Hinv[2, 1] * Y + Hinv[2, 2]
        with np.errstate(divide='ignore', invalid='ignore'):
            depth = 1.0 / qw
            bx = qx / qw
            by = qy / qw
        valid = (qw > 0) & (depth >= self.NEAR_EPS) & (depth <= self.maxdist * 4)
        bx = np.floor(bx)
        by = np.floor(by)
        if wrap is not None:
            bw, bh = wrap
            bx = np.mod(bx, bw)
            by = np.mod(by, bh)
        return bx, by, valid

    def _projected_bbox(self, bw, bh, H=None):
        H = self.H if H is None else H
        Ax, Ay = self._aspect()
        hx, hy = self._brush_handle()
        # Brush corner world coordinates via H's third row (denominator = Z+D)
        corners = []
        for bx, by in [(0, 0), (bw - 1, 0), (bw - 1, bh - 1), (0, bh - 1)]:
            p = H @ np.array([float(bx), float(by), 1.0])
            if p[2] > self.NEAR_EPS:
                corners.append((p[0] / p[2], p[1] / p[2]))
        if not corners:
            return None
        xs = [c[0] for c in corners]
        ys = [c[1] for c in corners]
        return (max(0, int(math.floor(min(xs))) - 1),
                min(config.pixel_width - 1, int(math.ceil(max(xs))) + 1),
                max(0, int(math.floor(min(ys))) - 1),
                min(config.pixel_height - 1, int(math.ceil(max(ys))) + 1))

    def _write_samples(self, surf_array, X, Y, idx, mask, ckey_idx):
        opaque = (idx != ckey_idx) if ckey_idx is not None else np.ones_like(idx, dtype=bool)
        m = mask & opaque
        if not np.any(m):
            return
        xi, yi = X[m].astype(int), Y[m].astype(int)
        ci = idx[m]
        if surf_array.dtype == np.uint8:
            surf_array[xi, yi] = ci.astype(np.uint8)
        else:
            lut = self._pal_lut()
            surf_array[xi, yi] = lut[ci]

    def _blend_aa_samples(self, surf_array, Hinv, X, Y, brush_array, bw, bh, ckey_idx, wrap=None):
        """Supersampled inverse mapping for Low (2x2) and High (4x4) anti-alias."""
        n = 2 if self.aa == 1 else 4
        nn = n * n
        pal = np.array(config.pal, dtype=np.float32)
        shape = X.shape
        xi = X.astype(int)
        yi = Y.astype(int)

        # Destination palette indices (used for uncovered subpixels so silhouette
        # edges blend against the background instead of collapsing to brush color).
        if surf_array.dtype == np.uint8:
            dest_idx = surf_array[xi, yi].astype(np.int32)
        else:
            lut = self._pal_lut()
            inv_lut = {int(v): i for i, v in enumerate(lut)}
            dest_idx = np.vectorize(lambda v: inv_lut.get(int(v), 0))(surf_array[xi, yi]).astype(np.int32)

        sum_rgb = np.zeros(shape + (3,), dtype=np.float32)
        hit_counts = np.zeros(shape, dtype=np.int32)
        first = np.full(shape, -1, dtype=np.int32)
        differing = np.zeros(shape, dtype=bool)
        samples = np.full((nn,) + shape, -1, dtype=np.int32)

        k = 0
        for i in range(n):
            for j in range(n):
                ox = X + (i + 0.5) / n
                oy = Y + (j + 0.5) / n
                bx, by, inside = self._sample_grid(Hinv, ox, oy, wrap=wrap)
                if wrap is None:
                    good = inside & (bx >= 0) & (bx < bw) & (by >= 0) & (by < bh)
                else:
                    good = inside
                ci = np.full(shape, -1, dtype=np.int32)
                ci[good] = brush_array[bx[good].astype(int), by[good].astype(int)].astype(np.int32)
                if ckey_idx is not None:
                    ci[ci == ckey_idx] = -1
                samples[k] = ci
                k += 1
                hit = ci >= 0
                hit_counts += hit
                # Blend brush hits against destination for uncovered/transparent samples.
                sample_ci = np.where(hit, ci, dest_idx)
                sum_rgb += pal[sample_ci]
                newfirst = hit & (first < 0)
                first[newfirst] = ci[newfirst]
                differing |= hit & (first >= 0) & (ci != first)

        edge = (hit_counts > 0) & ((hit_counts < nn) | differing)
        if np.any(edge):
            avg = sum_rgb[edge] / float(nn)
            # Pick nearest palette color to the blended average (whole palette).
            dists = np.sum((avg[:, None, :] - pal[None, :, :]) ** 2, axis=2)
            chosen = np.argmin(dists, axis=1).astype(np.int32)
            if surf_array.dtype == np.uint8:
                surf_array[xi[edge], yi[edge]] = chosen.astype(np.uint8)
            else:
                surf_array[xi[edge], yi[edge]] = self._pal_lut()[chosen]
        self._write_samples(surf_array, X, Y, first, (first >= 0) & ~edge, ckey_idx)

    # ------------------------------------------------------------------
    # 3D brush rendering
    # ------------------------------------------------------------------
    def render_brush(self, screen, color, coords, erase=False, primprops=None):
        """Render the current brush transformed onto the perspective plane."""
        if self.Hinv is None or abs(self.N[2]) < 1e-6:
            return False
        self.mouse_to_plane(coords)
        image, ckey_idx = config.brush.get_stamp_image(color, erase=erase, primprops=primprops)
        if image is None:
            return False
        bw, bh = image.get_size()
        brush_array = pygame.surfarray.pixels2d(image)
        bbox = self._projected_bbox(bw, bh)
        if bbox is None:
            return False
        x0, x1, y0, y1 = bbox
        if x0 > x1 or y0 > y1:
            return False

        xs = np.arange(x0, x1 + 1, dtype=np.float64) + 0.5
        ys = np.arange(y0, y1 + 1, dtype=np.float64) + 0.5
        X, Y = np.meshgrid(xs, ys, indexing='ij')
        try:
            surf_array = pygame.surfarray.pixels2d(screen)
            array2d_copy = False
        except ValueError:
            # 24-bit surfaces may not support pixels2d reference arrays.
            surf_array = pygame.surfarray.array2d(screen).copy()
            array2d_copy = True
        try:
            if self.aa:
                self._blend_aa_samples(surf_array, self.Hinv, X, Y, brush_array, bw, bh, ckey_idx)
            else:
                bx, by, inside = self._sample_grid(self.Hinv, X, Y)
                idx = np.full(X.shape, -1, dtype=np.int32)
                good = inside & (bx >= 0) & (bx < bw) & (by >= 0) & (by < bh)
                idx[good] = brush_array[bx[good].astype(int), by[good].astype(int)]
                self._write_samples(surf_array, X, Y, idx, good, ckey_idx)
        finally:
            if array2d_copy:
                pygame.surfarray.blit_array(screen, surf_array)
            surf_array = None
        return True

    def _sample_scanline(self, Hinv, y, x1, x2, brush_array, bw, bh, ckey_idx, wrap=False):
        xs = np.arange(x1, x2 + 1, dtype=np.float64) + 0.5
        ys = np.full(xs.shape, float(y) + 0.5)
        bx, by, inside = self._sample_grid(Hinv, xs, ys, (bw, bh) if wrap else None)
        if wrap:
            good = inside
        else:
            good = inside & (bx >= 0) & (bx < bw) & (by >= 0) & (by < bh)
        idx = np.full(xs.shape, -1, dtype=np.int32)
        idx[good] = brush_array[bx[good].astype(int), by[good].astype(int)].astype(np.int32)
        if ckey_idx is not None:
            good = good & (idx != ckey_idx)
        return xs.astype(int), idx, good

    def _render_scanline_aa(self, surf_array, Hinv, y, x1, x2, brush_array, bw, bh, ckey_idx, wrap=False):
        xs = np.arange(x1, x2 + 1, dtype=np.float64) + 0.5
        ys = np.full(xs.shape, float(y) + 0.5)
        X = xs.reshape((1, -1))
        Y = ys.reshape((1, -1))
        self._blend_aa_samples(
            surf_array, Hinv, X, Y, brush_array, bw, bh, ckey_idx,
            wrap=(bw, bh) if wrap else None)

    def fill_plane(self, screen, color=None, interruptible=True):
        """Perspective FillScreen: tile the brush across the plane to the horizon."""
        if self.Hinv is None or abs(self.N[2]) < 1e-6 or config.brush.image is None:
            return False
        draw_color = config.color if color is None else color
        image, ckey_idx = config.brush.get_stamp_image(draw_color)
        if image is None:
            return False
        brush_array = pygame.surfarray.pixels2d(image)
        bw, bh = image.get_size()
        try:
            surf_array = pygame.surfarray.pixels2d(screen)
            array2d_copy = False
        except ValueError:
            surf_array = pygame.surfarray.array2d(screen).copy()
            array2d_copy = True
        lut = self._pal_lut() if surf_array.dtype != np.uint8 else None
        sw, sh = screen.get_size()
        try:
            for y in range(sh):
                if self.aa:
                    self._render_scanline_aa(
                        surf_array, self.Hinv, y, 0, sw - 1, brush_array, bw, bh, ckey_idx, wrap=True)
                else:
                    xs, idx, good = self._sample_scanline(
                        self.Hinv, y, 0, sw - 1, brush_array, bw, bh, ckey_idx, wrap=True)
                    good &= xs < sw
                    if np.any(good):
                        if lut is None:
                            surf_array[xs[good], y] = idx[good].astype(np.uint8)
                        else:
                            surf_array[xs[good], y] = lut[idx[good]]
                if interruptible and config.has_event():
                    config.drawing_interrupted = True
                    break
        finally:
            if array2d_copy:
                pygame.surfarray.blit_array(screen, surf_array)
            surf_array = None
        return True

    def hline_perspective(self, surf_array, y, xs1, xs2):
        """Fill one horizontal span using the perspective brush tiling."""
        if self.Hinv is None or abs(self.N[2]) < 1e-6 or config.brush.image is None:
            return False
        image, ckey_idx = config.brush.get_stamp_image(config.color)
        if image is None:
            return False
        brush_array = pygame.surfarray.pixels2d(image)
        bw, bh = image.get_size()
        if self.aa:
            self._render_scanline_aa(
                surf_array, self.Hinv, y, xs1, xs2, brush_array, bw, bh, ckey_idx, wrap=True)
            return True
        xs, idx, good = self._sample_scanline(
            self.Hinv, y, xs1, xs2, brush_array, bw, bh, ckey_idx, wrap=True)
        if np.any(good):
            if surf_array.dtype == np.uint8:
                surf_array[xs[good], y] = idx[good].astype(np.uint8)
            else:
                surf_array[xs[good], y] = self._pal_lut()[idx[good]]
        return True

    # ------------------------------------------------------------------
    # Non-destructive overlay cursor / grid
    # ------------------------------------------------------------------
    def _brush_world(self, u, v, w=0.0):
        """Brush-local world-unit coordinate -> world point."""
        return self.P0 + self.R @ np.array([u, v, w])

    def draw_overlay(self, surface, offset=(0, 0)):
        """Draw 3D brush frame, grid, axes and Perspective Center crosshair."""
        ox, oy = offset
        Ax, Ay = self._aspect()
        gx, gy, gz = self.grid
        u0, v0, w0 = gx / (2.0 * Ax), gy / (2.0 * Ay), gz / Ay

        line_color = (255, 255, 255)
        center_color = (255, 255, 0)
        axis_colors = {'x': (255, 80, 80), 'y': (80, 255, 80), 'z': (80, 160, 255)}

        def draw_world_line(a, b, color):
            seg = self.project_segment(a, b)
            if seg is None:
                return None
            p1, p2 = seg
            pygame.draw.line(surface, color,
                             (int(round(p1[0] + ox)), int(round(p1[1] + oy))),
                             (int(round(p2[0] + ox)), int(round(p2[1] + oy))), 1)
            return p2

        # Brush frame and grid on the brush plane (w=0)
        for u in (-u0, 0.0, u0):
            draw_world_line(self._brush_world(u, -v0), self._brush_world(u, v0), line_color)
        for v in (-v0, 0.0, v0):
            draw_world_line(self._brush_world(-u0, v), self._brush_world(u0, v), line_color)

        # Z-depth edges of the 3D grid box
        if w0 > 0:
            for u in (-u0, u0):
                for v in (-v0, v0):
                    draw_world_line(self._brush_world(u, v, 0.0),
                                    self._brush_world(u, v, w0), (140, 140, 200))

        # Brush axis indicators with X / Y / Z labels
        tip = draw_world_line(self.P0, self._brush_world(u0 * 1.25, 0.0), axis_colors['x'])
        if tip is not None and hasattr(config, 'font') and config.font is not None:
            config.font.blitstring(surface, (int(tip[0] + ox) + 2, int(tip[1] + oy) - 4),
                                   'X', axis_colors['x'], (0, 0, 0))
        tip = draw_world_line(self.P0, self._brush_world(0.0, -v0 * 1.25), axis_colors['y'])
        if tip is not None and hasattr(config, 'font') and config.font is not None:
            config.font.blitstring(surface, (int(tip[0] + ox) + 2, int(tip[1] + oy) - 4),
                                   'Y', axis_colors['y'], (0, 0, 0))
        tip = draw_world_line(self.P0, self._brush_world(0.0, 0.0, w0), axis_colors['z'])
        if tip is not None and hasattr(config, 'font') and config.font is not None:
            config.font.blitstring(surface, (int(tip[0] + ox) + 2, int(tip[1] + oy) - 4),
                                   'Z', axis_colors['z'], (0, 0, 0))

        # Perspective Center crosshair (stationary)
        cx = int(round(self.center[0] + ox))
        cy = int(round(self.center[1] + oy))
        r = 7 if not self.center_set_mode else 14
        pygame.draw.line(surface, center_color, (cx - r, cy), (cx + r, cy), 1)
        pygame.draw.line(surface, center_color, (cx, cy - r), (cx, cy + r), 1)

        if self.center_set_mode:
            mx, my = config.get_mouse_pixel_pos()
            mx, my = int(round(mx + ox)), int(round(my + oy))
            pygame.draw.line(surface, (255, 255, 255), (mx - 20, my), (mx + 20, my), 1)
            pygame.draw.line(surface, (255, 255, 255), (mx, my - 20), (mx, my + 20), 1)

    def title_string(self):
        if self.display_mode == "pos":
            return "%4d %4d %4d" % (int(round(self.P0[0])),
                                    int(round(self.P0[1])),
                                    int(round(self.P0[2])))
        return "%4d\xb0%4d\xb0%4d\xb0" % tuple(int(round(a)) % 360 for a in self.angle)

    # ------------------------------------------------------------------
    # Event dispatch (called from config.run while active)
    # ------------------------------------------------------------------
    def _in_toolbars(self, event):
        if event.type not in (MOUSEMOTION, MOUSEBUTTONDOWN, MOUSEBUTTONUP):
            return False
        pos = config.get_mouse_pointer_pos(event)
        bars = [config.toolbar, config.menubar]
        for name in ('layertoolbar', 'animtoolbar', 'minitoolbar'):
            bar = getattr(config, name, None)
            if bar is not None and hasattr(bar, 'is_inside'):
                bars.append(bar)
        if any(bar.is_inside(pos) for bar in bars):
            return True
        # Open dropdown menus extend outside the menubar rect.
        menubar = getattr(config, 'menubar', None)
        if menubar is not None and getattr(menubar, 'menus_on', False):
            return True
        return False

    def handle_event(self, event):
        if not self.active:
            return False
        if getattr(config, 'pixel_req_rect', None) is not None:
            return False
        if self._in_toolbars(event):
            return False

        mod = getattr(event, 'mod', 0)
        ctrl = config.xevent.is_key_down([K_LCTRL, K_RCTRL]) if hasattr(config, 'xevent') else bool(mod & KMOD_CTRL)
        shift = bool(mod & KMOD_SHIFT)

        if event.type == MOUSEMOTION:
            if self.center_set_mode:
                return True
            self.mouse_to_plane(config.get_mouse_pixel_pos(event), ctrl=ctrl)
            return True

        if event.type == MOUSEBUTTONDOWN:
            coords = config.get_mouse_pixel_pos(event)
            if self.center_set_mode:
                self.set_center(coords)
                return True
            if event.button in (1, 3):
                erase = event.button == 3
                config.brush.pen_down = True
                if not self.stroke_active:
                    config.clear_pixel_draw_canvas()
                    self.stroke_active = True
                self.render_brush(config.pixel_canvas,
                                  config.bgcolor if erase else config.color,
                                  coords, erase=erase)
                if config.brush.animbrush:
                    config.brush.next_frame(doAction=False)
                libs.tools.cycle()
                return True
            return False

        if event.type == MOUSEBUTTONUP:
            if event.button in (1, 3) and self.stroke_active:
                self.stroke_active = False
                config.brush.pen_down = False
                config.save_undo()
                return True
            return False

        if event.type != KEYDOWN:
            return False

        key = event.key
        if key == K_ESCAPE or key == K_KP_ENTER or (key == K_RETURN and (mod & KMOD_CTRL)):
            self.exit()
            return True

        unicode = getattr(event, 'unicode', '')
        step = self.angle_step if shift else 1
        rot_keys = {
            K_KP7: ('x', -step), K_KP8: ('x', step),
            K_KP4: ('y', -step), K_KP5: ('y', step),
            K_KP1: ('z', -step), K_KP2: ('z', step),
        }
        if key in rot_keys:
            axis, delta = rot_keys[key]
            self.rotate_axis(axis, delta)
            self.mouse_to_plane(config.get_mouse_pixel_pos(), ctrl=ctrl)
            return True

        if key == K_KP9:
            if shift:
                self.fixed_axis = 'x'
            else:
                self.reset_axis_rotation('x')
            return True
        if key == K_KP6:
            if shift:
                self.fixed_axis = 'y'
            else:
                self.reset_axis_rotation('y')
            return True
        if key == K_KP3:
            if shift:
                self.fixed_axis = 'z'
            else:
                self.reset_axis_rotation('z')
            return True
        if key == K_KP0:
            if shift:
                self.reset_all()
            else:
                self.reset_rotations()
            self.mouse_to_plane(config.get_mouse_pixel_pos(), ctrl=ctrl)
            return True
        if key == K_KP_MINUS:
            config.clear_pixel_draw_canvas()
            self.fill_plane(config.pixel_canvas)
            config.save_undo()
            return True
        if key == K_KP_PERIOD:
            self.reset_center()
            self.center_set_mode = False
            return True
        if unicode in (';', ':'):
            self.move_along_fixed_axis(-(self.LARGE_MOVE if (shift or unicode == ':') else self.SMALL_MOVE))
            return True
        if unicode in ("'", '"'):
            self.move_along_fixed_axis(self.LARGE_MOVE if (shift or unicode == '"') else self.SMALL_MOVE)
            return True
        if unicode == '<':
            self.change_dist(-self.distdelta)
            return True
        if unicode == '>':
            self.change_dist(self.distdelta)
            return True
        if unicode == '\\':
            self.display_mode = 'pos' if self.display_mode == 'angle' else 'angle'
            return True
        return False
