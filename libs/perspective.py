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
        self.depth = 0               # 0..999 brush-pixel extrusion
        self.light = 0               # 0 none, 1 low, 2 high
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
        self.depth = 0
        self.light = 0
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

    def _clamp_depth(self, value):
        return max(0, min(999, int(value)))

    def _clamp_light(self, value):
        return max(0, min(2, int(value)))

    def _view_dir(self):
        # Eye is at (0, 0, -dist), so -Z points toward the camera.
        # Outward face normals: front cap = -N, back cap = +N, sides = R @ edge_normal.
        return np.array([0.0, 0.0, -1.0], dtype=np.float64)

    def _face_factor(self, normal):
        if int(self.light) <= 0:
            return 1.0
        strength = {1: 0.5, 2: 0.8}.get(int(self.light), 0.0)
        n = np.array(normal, dtype=np.float64)
        ln = float(np.linalg.norm(n))
        if ln < 1e-9:
            return 1.0
        n = n / ln
        dot = float(np.dot(n, self._view_dir()))
        dot = max(0.0, min(1.0, dot))
        return 1.0 - strength * (1.0 - dot)

    def _shade_lut(self, factor, cache=None):
        fkey = int(round(float(factor) * 1000))
        if cache is not None and fkey in cache:
            return cache[fkey]
        lut = np.arange(256, dtype=np.int32)
        pal = np.array(config.pal, dtype=np.float32)
        nearest_cache = {}
        for i, (r, g, b) in enumerate(config.pal[:256]):
            sr = int(max(0, min(255, round(r * factor))))
            sg = int(max(0, min(255, round(g * factor))))
            sb = int(max(0, min(255, round(b * factor))))
            key = (sr, sg, sb)
            ni = nearest_cache.get(key)
            if ni is None:
                d = pal - np.array([sr, sg, sb], dtype=np.float32)
                ni = int(np.argmin(np.sum(d * d, axis=1)))
                nearest_cache[key] = ni
            lut[i] = ni
        lut = lut.astype(np.int32)
        if cache is not None:
            cache[fkey] = lut
        return lut

    def _edge_side_masks(self, brush_array, ckey_idx=None, wrap=False):
        if ckey_idx is None:
            opaque = np.ones(brush_array.shape, dtype=bool)
        else:
            opaque = brush_array != ckey_idx
        if wrap:
            # Tiled fills: only colorkey holes create exposed side walls.
            left = opaque & ~np.roll(opaque, 1, axis=0)
            right = opaque & ~np.roll(opaque, -1, axis=0)
            top = opaque & ~np.roll(opaque, 1, axis=1)
            bottom = opaque & ~np.roll(opaque, -1, axis=1)
        else:
            # Single stamp: out-of-bounds neighbours are transparent.
            left = np.zeros_like(opaque)
            right = np.zeros_like(opaque)
            top = np.zeros_like(opaque)
            bottom = np.zeros_like(opaque)
            left[0, :] = opaque[0, :]
            left[1:, :] = opaque[1:, :] & ~opaque[:-1, :]
            right[-1, :] = opaque[-1, :]
            right[:-1, :] = opaque[:-1, :] & ~opaque[1:, :]
            top[:, 0] = opaque[:, 0]
            top[:, 1:] = opaque[:, 1:] & ~opaque[:, :-1]
            bottom[:, -1] = opaque[:, -1]
            bottom[:, :-1] = opaque[:, :-1] & ~opaque[:, 1:]
        sides = []
        for key, normal_local, mask in [
            ('u_neg', np.array([-1.0, 0.0, 0.0]), left),
            ('u_pos', np.array([1.0, 0.0, 0.0]), right),
            ('v_neg', np.array([0.0, -1.0, 0.0]), top),
            ('v_pos', np.array([0.0, 1.0, 0.0]), bottom),
        ]:
            if np.any(mask):
                sides.append((key, self.R @ normal_local, mask))
        return sides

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

    def _write_samples(self, surf_array, X, Y, idx, mask, ckey_idx, shade_lut=None):
        opaque = (idx != ckey_idx) if ckey_idx is not None else np.ones_like(idx, dtype=bool)
        m = mask & opaque
        if not np.any(m):
            return
        xi, yi = X[m].astype(int), Y[m].astype(int)
        ci = idx[m].astype(np.int32)
        if shade_lut is not None:
            ci = shade_lut[ci]
        if surf_array.dtype == np.uint8:
            surf_array[xi, yi] = ci.astype(np.uint8)
        else:
            lut = self._pal_lut()
            surf_array[xi, yi] = lut[ci]

    def _blend_aa_samples(self, surf_array, Hinv, X, Y, brush_array, bw, bh, ckey_idx, wrap=None, shade_lut=None):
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
                if shade_lut is not None:
                    hit0 = ci >= 0
                    ci[hit0] = shade_lut[ci[hit0]]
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
    def _render_brush_pass(self, surf_array, brush_array, bw, bh, ckey_idx, H, Hinv, X, Y, mask=None, shade_lut=None):
        if Hinv is None or H is None:
            return False
        if self.aa:
            src = brush_array
            ckey = ckey_idx
            if mask is not None:
                src = brush_array.astype(np.int32).copy()
                if ckey_idx is None:
                    ckey = -2
                    src[~mask] = ckey
                else:
                    src[~mask] = ckey_idx
                    ckey = ckey_idx
            self._blend_aa_samples(surf_array, Hinv, X, Y, src, bw, bh, ckey, shade_lut=shade_lut)
            return True
        bx, by, inside = self._sample_grid(Hinv, X, Y)
        idx = np.full(X.shape, -1, dtype=np.int32)
        good = inside & (bx >= 0) & (bx < bw) & (by >= 0) & (by < bh)
        if mask is not None and np.any(good):
            gidx = np.where(good)
            good2 = np.zeros_like(good)
            good2[gidx] = mask[bx[gidx].astype(int), by[gidx].astype(int)]
            good = good2
        if np.any(good):
            idx[good] = brush_array[bx[good].astype(int), by[good].astype(int)].astype(np.int32)
        self._write_samples(surf_array, X, Y, idx, good, ckey_idx, shade_lut=shade_lut)
        return True

    def _brush_world_point(self, bx, by, z=0.0):
        """Continuous brush coordinates (bx, by) with extrusion z -> world point."""
        hx, hy = self._brush_handle()
        Ax, Ay = self._aspect()
        local = np.array([(bx - hx) / Ax, (by - hy) / Ay, 0.0], dtype=np.float64)
        return self.P0 + self.N * float(z) + self.R @ local

    def _clip_poly_near(self, pts):
        """Clip a world-space polygon against Z >= -dist + NEAR_EPS."""
        zmin = -self.dist + self.NEAR_EPS
        out = []
        for i in range(len(pts)):
            a = pts[i - 1]
            b = pts[i]
            da = a[2] - zmin
            db = b[2] - zmin
            if da >= 0:
                out.append(a)
            if (da >= 0) != (db >= 0):
                t = da / (da - db)
                out.append(a + t * (b - a))
        return out

    def _extrusion_quads(self, brush_array, ckey_idx, wrap=False):
        """Return (u0, v0, u1, v1, color_idx, normal_world) for exposed brush edges.

        Consecutive edge segments of the same colour are merged into one quad.
        With wrap=True, tiling neighbours are used so only colourkey holes
        (not tile boundaries) produce side walls.
        """
        if ckey_idx is None:
            opaque = np.ones(brush_array.shape, dtype=bool)
        else:
            opaque = brush_array != ckey_idx
        bw, bh = opaque.shape
        if wrap:
            specs = [
                (np.array([-1.0, 0.0, 0.0]), opaque & ~np.roll(opaque, 1, axis=0), 0),
                (np.array([1.0, 0.0, 0.0]), opaque & ~np.roll(opaque, -1, axis=0), 1),
                (np.array([0.0, -1.0, 0.0]), opaque & ~np.roll(opaque, 1, axis=1), 2),
                (np.array([0.0, 1.0, 0.0]), opaque & ~np.roll(opaque, -1, axis=1), 3),
            ]
        else:
            zero_row = np.zeros((1, bh), dtype=bool)
            zero_col = np.zeros((bw, 1), dtype=bool)
            specs = [
                (np.array([-1.0, 0.0, 0.0]),
                 opaque & ~np.vstack([zero_row, opaque[:-1, :]]), 0),
                (np.array([1.0, 0.0, 0.0]),
                 opaque & ~np.vstack([opaque[1:, :], zero_row]), 1),
                (np.array([0.0, -1.0, 0.0]),
                 opaque & ~np.hstack([zero_col, opaque[:, :-1]]), 2),
                (np.array([0.0, 1.0, 0.0]),
                 opaque & ~np.hstack([opaque[:, 1:], zero_col]), 3),
            ]
        quads = []
        for normal_local, mask, side in specs:
            normal = self.R @ normal_local
            if side in (0, 1):
                for i in range(bw):
                    start = None
                    ci = -1
                    for j in range(bh + 1):
                        active = bool(mask[i, j]) if j < bh else False
                        col = int(brush_array[i, j]) if j < bh else -1
                        if active and start is None:
                            start = j
                            ci = col
                        elif start is not None and (not active or col != ci):
                            u = i + side
                            quads.append((u, start, u, j, ci, normal))
                            # Start the new colour run at this index instead of
                            # dropping the segment up to the next iteration.
                            start = j if active else None
                            ci = col
            else:
                v_off = side - 2
                for j in range(bh):
                    start = None
                    ci = -1
                    for i in range(bw + 1):
                        active = bool(mask[i, j]) if i < bw else False
                        col = int(brush_array[i, j]) if i < bw else -1
                        if active and start is None:
                            start = i
                            ci = col
                        elif start is not None and (not active or col != ci):
                            v = j + v_off
                            quads.append((start, v, i, v, ci, normal))
                            start = i if active else None
                            ci = col
        return quads

    def _raster_triangle_z(self, zbuf, cbuf, GX, GY, n, x0, y0,
                           p0, p1, p2, w0, w1, w2, color):
        """Rasterize one projected triangle, interpolating 1/Z in screen space."""
        ix0 = max(0, int(math.floor(min(p0[0], p1[0], p2[0]) * n)) - x0 * n - 1)
        ix1 = min(len(GX) - 1, int(math.ceil(max(p0[0], p1[0], p2[0]) * n)) - x0 * n + 1)
        iy0 = max(0, int(math.floor(min(p0[1], p1[1], p2[1]) * n)) - y0 * n - 1)
        iy1 = min(len(GY) - 1, int(math.ceil(max(p0[1], p1[1], p2[1]) * n)) - y0 * n + 1)
        if ix0 > ix1 or iy0 > iy1:
            return
        ax, ay = p1[0] - p0[0], p1[1] - p0[1]
        bx, by = p2[0] - p0[0], p2[1] - p0[1]
        area = ax * by - ay * bx
        if abs(area) < 1e-12:
            return
        X = GX[ix0:ix1 + 1, None]
        Y = GY[None, iy0:iy1 + 1]
        e0 = ax * (Y - p0[1]) - ay * (X - p0[0])
        e1 = (p2[0] - p1[0]) * (Y - p1[1]) - (p2[1] - p1[1]) * (X - p1[0])
        e2 = -bx * (Y - p2[1]) + by * (X - p2[0])
        if area > 0:
            inside = (e0 >= 0) & (e1 >= 0) & (e2 >= 0)
        else:
            inside = (e0 <= 0) & (e1 <= 0) & (e2 <= 0)
        if not np.any(inside):
            return
        l0, l1, l2 = e1 / area, e2 / area, e0 / area
        with np.errstate(divide='ignore', invalid='ignore'):
            z = 1.0 / (l0 / w0 + l1 / w1 + l2 / w2)
        zb = zbuf[ix0:ix1 + 1, iy0:iy1 + 1]
        hit = inside & np.isfinite(z) & (z >= self.NEAR_EPS) & (z <= self.maxdist * 4) & (z < zb)
        if np.any(hit):
            zb[hit] = z[hit]
            cbuf[ix0:ix1 + 1, iy0:iy1 + 1][hit] = color

    def _resolve_z_samples(self, surf_array, cbuf, x0, x1, y0, y1, n):
        """Write Z-buffered subpixel samples to the surface (AA on edge pixels)."""
        W, H = x1 - x0 + 1, y1 - y0 + 1
        if n == 1:
            xi, yi = np.where(cbuf >= 0)
            if not np.any(xi):
                return
            ci = cbuf[xi, yi]
            if surf_array.dtype == np.uint8:
                surf_array[xi + x0, yi + y0] = ci.astype(np.uint8)
            else:
                surf_array[xi + x0, yi + y0] = self._pal_lut()[ci]
            return
        nn = n * n
        c = cbuf.reshape(W, n, H, n).transpose(0, 2, 1, 3).reshape(W, H, nn)
        hit = c >= 0
        hits_any = np.any(hit, axis=2)
        if not np.any(hits_any):
            return
        first = np.take_along_axis(c, np.argmax(hit, axis=2)[:, :, None], axis=2)[:, :, 0]
        first = np.where(hits_any, first, -1)
        differing = np.any(hit & (c != first[:, :, None]), axis=2)
        edge = hits_any & ((np.count_nonzero(hit, axis=2) < nn) | differing)
        flat = hits_any & ~edge
        if np.any(flat):
            xi, yi = np.where(flat)
            ci = first[xi, yi]
            if surf_array.dtype == np.uint8:
                surf_array[xi + x0, yi + y0] = ci.astype(np.uint8)
            else:
                surf_array[xi + x0, yi + y0] = self._pal_lut()[ci]
        if np.any(edge):
            dest = surf_array[x0:x1 + 1, y0:y1 + 1]
            if surf_array.dtype == np.uint8:
                dest_idx = dest.astype(np.int32)
            else:
                lut = self._pal_lut()
                inv_lut = {int(v): i for i, v in enumerate(lut)}
                dest_idx = np.vectorize(lambda v: inv_lut.get(int(v), 0))(dest).astype(np.int32)
            pal = np.array(config.pal, dtype=np.float32)
            avg = np.sum(pal[np.where(hit, c, dest_idx[:, :, None])], axis=2) / float(nn)
            ei = np.where(edge)
            dists = np.sum((avg[ei][:, None, :] - pal[None, :, :]) ** 2, axis=2)
            chosen = np.argmin(dists, axis=1).astype(np.int32)
            if surf_array.dtype == np.uint8:
                surf_array[ei[0] + x0, ei[1] + y0] = chosen.astype(np.uint8)
            else:
                surf_array[ei[0] + x0, ei[1] + y0] = self._pal_lut()[chosen]

    def _extruded_bbox(self, bw, bh, depth):
        """Screen bbox of the brush prism (continuous corners, near-plane clipped)."""
        zmin = -self.dist + self.NEAR_EPS
        zd = float(depth)
        xy = [(0, 0), (bw, 0), (bw, bh), (0, bh)]
        pts = {(u, v, z): self._brush_world_point(u, v, z)
               for z in (0.0, zd) for u, v in xy}
        edges = [((u, v, 0.0), (u, v, zd)) for u, v in xy]
        for z in (0.0, zd):
            for i in range(4):
                edges.append(((*xy[i], z), (*xy[(i + 1) % 4], z)))
        proj = []
        for W in pts.values():
            if W[2] >= zmin:
                proj.append(self.project_world(W))
        for ka, kb in edges:
            a, b = pts[ka], pts[kb]
            da, db = a[2] - zmin, b[2] - zmin
            if (da >= 0) != (db >= 0):
                proj.append(self.project_world(a + (da / (da - db)) * (b - a)))
        if not proj:
            return None
        return (max(0, int(math.floor(min(p[0] for p in proj))) - 1),
                min(config.pixel_width - 1, int(math.ceil(max(p[0] for p in proj))) + 1),
                max(0, int(math.floor(min(p[1] for p in proj))) - 1),
                min(config.pixel_height - 1, int(math.ceil(max(p[1] for p in proj))) + 1))

    def _render_extruded_brush(self, surf_array, brush_array, bw, bh, ckey_idx, depth):
        """Render the z=0 and z=depth brush caps plus polygon side extrusions."""
        Hinvd = self._plane_hinv(depth)
        bbox = self._extruded_bbox(bw, bh, depth)
        if bbox is None:
            return False
        x0, x1, y0, y1 = bbox
        if x1 < x0 or y1 < y0:
            return False

        n = 1 if not self.aa else (2 if self.aa == 1 else 4)
        GX = (np.arange(x0 * n, (x1 + 1) * n, dtype=np.float64) + 0.5) / n
        GY = (np.arange(y0 * n, (y1 + 1) * n, dtype=np.float64) + 0.5) / n
        zbuf = np.full((len(GX), len(GY)), np.inf, dtype=np.float64)
        cbuf = np.full((len(GX), len(GY)), -1, dtype=np.int32)
        X, Y = np.meshgrid(GX, GY, indexing='ij')
        light = self._clamp_light(self.light)
        shade_cache = {}

        Cx, Cy = self.center
        Ax, Ay = self._aspect()
        D = self.dist
        for u0, v0, u1, v1, color, normal in self._extrusion_quads(brush_array, ckey_idx):
            lut = self._shade_lut(self._face_factor(normal), shade_cache) if light > 0 else None
            cidx = int(lut[color]) if lut is not None else color
            world = [
                self._brush_world_point(u0, v0, 0.0),
                self._brush_world_point(u1, v1, 0.0),
                self._brush_world_point(u1, v1, depth),
                self._brush_world_point(u0, v0, depth),
            ]
            clipped = self._clip_poly_near(world)
            if len(clipped) < 3:
                continue
            proj = []
            for W in clipped:
                w = float(W[2]) + D
                proj.append((np.array([Cx + Ax * W[0] * D / w,
                                       Cy + Ay * W[1] * D / w]), w))
            for k in range(1, len(proj) - 1):
                self._raster_triangle_z(zbuf, cbuf, GX, GY, n, x0, y0,
                                        proj[0][0], proj[k][0], proj[k + 1][0],
                                        proj[0][1], proj[k][1], proj[k + 1][1], cidx)

        for Hinv, lut in [
            (self.Hinv, self._shade_lut(self._face_factor(-self.N), shade_cache) if light > 0 else None),
            (Hinvd, self._shade_lut(self._face_factor(self.N), shade_cache) if light > 0 else None),
        ]:
            if Hinv is None:
                continue
            bx, by, valid = self._sample_grid(Hinv, X, Y)
            good = valid & (bx >= 0) & (bx < bw) & (by >= 0) & (by < bh)
            if not np.any(good):
                continue
            idx = np.full(X.shape, -1, dtype=np.int32)
            idx[good] = brush_array[bx[good].astype(int), by[good].astype(int)].astype(np.int32)
            if ckey_idx is not None:
                good &= idx != ckey_idx
            if not np.any(good):
                continue
            qw = Hinv[2, 0] * X + Hinv[2, 1] * Y + Hinv[2, 2]
            with np.errstate(divide='ignore', invalid='ignore'):
                pix_z = 1.0 / qw
            good &= np.isfinite(pix_z) & (pix_z >= self.NEAR_EPS) & (pix_z <= self.maxdist * 4) & (pix_z < zbuf)
            if not np.any(good):
                continue
            ci = idx[good]
            if lut is not None:
                ci = lut[ci]
            cbuf[good] = ci
            zbuf[good] = pix_z[good]

        self._resolve_z_samples(surf_array, cbuf, x0, x1, y0, y1, n)
        return True

    def render_brush(self, screen, color, coords, erase=False, primprops=None):
        """Render the current brush transformed onto the perspective plane."""
        if abs(self.N[2]) < 1e-6 and self._clamp_depth(self.depth) <= 0:
            return False
        self.mouse_to_plane(coords)
        image, ckey_idx = config.brush.get_stamp_image(color, erase=erase, primprops=primprops)
        if image is None:
            return False
        bw, bh = image.get_size()
        brush_array = pygame.surfarray.pixels2d(image)
        depth = self._clamp_depth(self.depth)
        light = self._clamp_light(self.light)
        try:
            surf_array = pygame.surfarray.pixels2d(screen)
            array2d_copy = False
        except ValueError:
            # 24-bit surfaces may not support pixels2d reference arrays.
            surf_array = pygame.surfarray.array2d(screen).copy()
            array2d_copy = True
        try:
            if depth > 0:
                return self._render_extruded_brush(surf_array, brush_array, bw, bh, ckey_idx, depth)
            bbox = self._projected_bbox(bw, bh)
            if bbox is None:
                return False
            x0, x1, y0, y1 = bbox
            if x0 > x1 or y0 > y1:
                return False
            xs = np.arange(x0, x1 + 1, dtype=np.float64) + 0.5
            ys = np.arange(y0, y1 + 1, dtype=np.float64) + 0.5
            X, Y = np.meshgrid(xs, ys, indexing='ij')
            front_lut = self._shade_lut(self._face_factor(-self.N)) if light > 0 else None
            self._render_brush_pass(surf_array, brush_array, bw, bh, ckey_idx,
                                    self.H, self.Hinv, X, Y, shade_lut=front_lut)
        finally:
            if array2d_copy:
                pygame.surfarray.blit_array(screen, surf_array)
            surf_array = None
        return True

    def _sample_scanline(self, Hinv, y, x1, x2, brush_array, bw, bh, ckey_idx, wrap=False, mask=None, shade_lut=None):
        xs = np.arange(x1, x2 + 1, dtype=np.float64) + 0.5
        ys = np.full(xs.shape, float(y) + 0.5)
        bx, by, inside = self._sample_grid(Hinv, xs, ys, (bw, bh) if wrap else None)
        if wrap:
            good = inside
        else:
            good = inside & (bx >= 0) & (bx < bw) & (by >= 0) & (by < bh)
        if mask is not None and np.any(good):
            mi = bx[good].astype(int)
            mj = by[good].astype(int)
            m2 = mask[mi, mj]
            g2 = np.zeros_like(good)
            g2[np.where(good)[0]] = m2
            good = g2
        idx = np.full(xs.shape, -1, dtype=np.int32)
        idx[good] = brush_array[bx[good].astype(int), by[good].astype(int)].astype(np.int32)
        if ckey_idx is not None:
            good = good & (idx != ckey_idx)
        if shade_lut is not None and np.any(good):
            idx[good] = shade_lut[idx[good]]
        return xs.astype(int), idx, good

    def _render_scanline_aa(self, surf_array, Hinv, y, x1, x2, brush_array, bw, bh, ckey_idx, wrap=False, mask=None, shade_lut=None):
        xs = np.arange(x1, x2 + 1, dtype=np.float64) + 0.5
        ys = np.full(xs.shape, float(y) + 0.5)
        X = xs.reshape((1, -1))
        Y = ys.reshape((1, -1))
        src = brush_array
        ckey = ckey_idx
        if mask is not None:
            src = brush_array.astype(np.int32).copy()
            if ckey_idx is None:
                ckey = -2
                src[~mask] = ckey
            else:
                src[~mask] = ckey_idx
                ckey = ckey_idx
        self._blend_aa_samples(
            surf_array, Hinv, X, Y, src, bw, bh, ckey,
            wrap=(bw, bh) if wrap else None, shade_lut=shade_lut)

    def _plane_hinv(self, z):
        H = self.build_homography(P0=self.P0 + self.N * float(z))
        try:
            return np.linalg.inv(H)
        except np.linalg.LinAlgError:
            return None

    def _wall_luts(self, brush_array, ckey_idx, light, shade_cache):
        """Precompute flat-shaded wall colors for the infinitely tiled brush.

        Returns (u_neg, u_pos, v_neg, v_pos): for each integer brush boundary,
        the shaded color at each periodic along-edge coordinate, or -1 where no
        exposed wall exists. Normals match _extrusion_quads(wrap=True).
        """
        bw, bh = brush_array.shape
        by_dir = {key: (normal, mask)
                  for key, normal, mask in self._edge_side_masks(brush_array, ckey_idx=ckey_idx, wrap=True)}
        colors = brush_array.astype(np.int32)
        result = {}
        for key in ('u_neg', 'u_pos', 'v_neg', 'v_pos'):
            if key not in by_dir:
                result[key] = np.full((bw, bh), -1, dtype=np.int32)
                continue
            normal, mask = by_dir[key]
            lut = self._shade_lut(self._face_factor(normal), shade_cache) if light > 0 else None
            vals = colors if lut is None else lut[colors]
            if key == 'u_pos':
                # Boundary U=i gets its +X wall from pixel i-1.
                result[key] = np.where(np.roll(mask, 1, axis=0), np.roll(vals, 1, axis=0), -1)
            elif key == 'v_pos':
                result[key] = np.where(np.roll(mask, 1, axis=1), np.roll(vals, 1, axis=1), -1)
            else:
                result[key] = np.where(mask, vals, -1)
        return result

    def _render_tiled_prism(self, surf_array, brush_array, bw, bh, ckey_idx, depth, region):
        """Z-buffered capped-polygon extrusion of the infinitely tiled brush.

        Along an eye ray, brush (u, v, z) vary linearly with camera depth w, so
        the nearest cap or periodic wall plane can be solved analytically per
        subpixel instead of enumerating tiles or rendering depth slices.
        """
        x0, x1, y0, y1 = region
        if x1 < x0 or y1 < y0:
            return False
        n = 1 if not self.aa else (2 if self.aa == 1 else 4)
        GX = (np.arange(x0 * n, (x1 + 1) * n, dtype=np.float64) + 0.5) / n
        GY = (np.arange(y0 * n, (y1 + 1) * n, dtype=np.float64) + 0.5) / n
        X, Y = np.meshgrid(GX, GY, indexing='ij')
        zbuf = np.full(X.shape, np.inf, dtype=np.float64)
        cbuf = np.full(X.shape, -1, dtype=np.int32)
        light = self._clamp_light(self.light)
        shade_cache = {}

        Cx, Cy = self.center
        Ax, Ay = self._aspect()
        D = self.dist
        hx, hy = self._brush_handle()
        K = self.R.T
        c = K @ np.array([self.P0[0], self.P0[1], D + self.P0[2]], dtype=np.float64)
        a = (X - Cx) / (Ax * D)
        b = (Y - Cy) / (Ay * D)
        k0 = K[0, 0] * a + K[0, 1] * b + K[0, 2]
        k1 = K[1, 0] * a + K[1, 1] * b + K[1, 2]
        k2 = K[2, 0] * a + K[2, 1] * b + K[2, 2]

        zlo, zhi = self.NEAR_EPS, self.maxdist * 4
        with np.errstate(divide='ignore', invalid='ignore'):
            w_front = c[2] / k2
            w_back = (c[2] + depth) / k2
        ok2 = (np.abs(k2) > 1e-12) & np.isfinite(w_front) & np.isfinite(w_back)
        w_lo = np.maximum(zlo, np.minimum(w_front, w_back))
        w_hi = np.minimum(zhi, np.maximum(w_front, w_back))
        slab = ok2 & (w_lo <= w_hi)

        # Caps at z=0 and z=depth (tiled periodically).
        for w_cap, lut in [
            (w_front, self._shade_lut(self._face_factor(-self.N), shade_cache) if light > 0 else None),
            (w_back, self._shade_lut(self._face_factor(self.N), shade_cache) if light > 0 else None),
        ]:
            good = ok2 & np.isfinite(w_cap) & (w_cap >= zlo) & (w_cap <= zhi) & (w_cap < zbuf)
            if not np.any(good):
                continue
            gi = np.where(good)
            u = hx + Ax * (w_cap[good] * k0[good] - c[0])
            v = hy + Ay * (w_cap[good] * k1[good] - c[1])
            ci = brush_array[np.mod(np.floor(u).astype(np.int32), bw),
                             np.mod(np.floor(v).astype(np.int32), bh)].astype(np.int32)
            if ckey_idx is not None:
                ci[ci == ckey_idx] = -1
            hit = ci >= 0
            if not np.any(hit):
                continue
            sub = tuple(arr[hit] for arr in gi)
            ci = ci[hit]
            if lut is not None:
                ci = lut[ci]
            cbuf[sub] = ci
            zbuf[sub] = w_cap[sub]

        walls = self._wall_luts(brush_array, ckey_idx, light, shade_cache)
        du_dw = Ax * k0
        dv_dw = Ay * k1
        eps = 1e-9
        u_lo = hx + Ax * (w_lo * k0 - c[0])
        v_lo = hy + Ay * (w_lo * k1 - c[1])
        dw_u = np.where(np.abs(du_dw) > eps, du_dw, 1.0)
        dw_v = np.where(np.abs(dv_dw) > eps, dv_dw, 1.0)
        u_start = np.where(du_dw > eps, np.ceil(u_lo - 1e-9), np.floor(u_lo + 1e-9))
        v_start = np.where(dv_dw > eps, np.ceil(v_lo - 1e-9), np.floor(v_lo + 1e-9))

        # For each periodic wall phase, the earliest boundary along the ray is
        # the only one that can win the Z test; iterating phases is O(bw + bh)
        # and independent of extrusion depth.
        active = slab & (w_lo < zbuf)
        for phase in range(bw):
            if not np.any(active & (np.abs(du_dw) > eps)):
                break
            U = np.where(du_dw > eps,
                         u_start + np.mod(phase - u_start, bw),
                         u_start - np.mod(u_start - phase, bw))
            wu = w_lo + (U - u_lo) / dw_u
            vu = v_lo + dv_dw * (wu - w_lo)
            ui = phase
            vj = np.mod(np.floor(vu).astype(np.int32), bh)
            cu = np.where(du_dw > eps, walls['u_neg'][ui, vj], walls['u_pos'][ui, vj])
            hit = active & (np.abs(du_dw) > eps) & (wu >= w_lo) & (wu <= w_hi) & (wu < zbuf) & (cu >= 0)
            if np.any(hit):
                cbuf[hit] = cu[hit]
                zbuf[hit] = wu[hit]
                active[hit] = False

        for phase in range(bh):
            if not np.any(active & (np.abs(dv_dw) > eps)):
                break
            V = np.where(dv_dw > eps,
                         v_start + np.mod(phase - v_start, bh),
                         v_start - np.mod(v_start - phase, bh))
            wv = w_lo + (V - v_lo) / dw_v
            uv = u_lo + du_dw * (wv - w_lo)
            ui = np.mod(np.floor(uv).astype(np.int32), bw)
            vj = phase
            cv = np.where(dv_dw > eps, walls['v_neg'][ui, vj], walls['v_pos'][ui, vj])
            hit = active & (np.abs(dv_dw) > eps) & (wv >= w_lo) & (wv <= w_hi) & (wv < zbuf) & (cv >= 0)
            if np.any(hit):
                cbuf[hit] = cv[hit]
                zbuf[hit] = wv[hit]
                active[hit] = False

        self._resolve_z_samples(surf_array, cbuf, x0, x1, y0, y1, n)
        return True

    def _fill_passes(self, light):
        """Single-cap pass used by tiled fills when depth == 0."""
        front_lut = self._shade_lut(self._face_factor(-self.N)) if light > 0 else None
        return [(self.Hinv, None, front_lut)]

    def fill_plane(self, screen, color=None, interruptible=True):
        """Perspective FillScreen: tile the brush across the plane to the horizon."""
        depth = self._clamp_depth(self.depth)
        if (abs(self.N[2]) < 1e-6 and depth <= 0) or config.brush.image is None:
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
        progress_req = None
        progress_update = None
        progress_close = None
        if interruptible:
            from libs.menureq import open_progress_req, update_progress_req, close_progress_req
            progress_req = open_progress_req(config.pixel_req_canvas, "Perspective Fill")
            progress_update = update_progress_req
            progress_close = close_progress_req
        try:
            if depth > 0:
                band = 8
                for y in range(0, sh, band):
                    y2 = min(y + band - 1, sh - 1)
                    self._render_tiled_prism(
                        surf_array, brush_array, bw, bh, ckey_idx, depth,
                        (0, sw - 1, y, y2))
                    if progress_req is not None:
                        if array2d_copy:
                            pygame.surfarray.blit_array(screen, surf_array)
                        progress_update(progress_req, config.pixel_req_canvas, (y2 + 1) / sh)
                        if config.xevent.is_key_down([K_ESCAPE]) or config.drawing_interrupted:
                            config.drawing_interrupted = True
                            break
                    elif interruptible and config.has_event():
                        config.drawing_interrupted = True
                        break
            else:
                for y in range(sh):
                    for Hinv, mask, shade_lut in self._fill_passes(self._clamp_light(self.light)):
                        if Hinv is None:
                            continue
                        if self.aa:
                            self._render_scanline_aa(
                                surf_array, Hinv, y, 0, sw - 1, brush_array, bw, bh, ckey_idx, wrap=True, mask=mask, shade_lut=shade_lut)
                        else:
                            xs, idx, good = self._sample_scanline(
                                Hinv, y, 0, sw - 1, brush_array, bw, bh, ckey_idx, wrap=True, mask=mask, shade_lut=shade_lut)
                            good &= xs < sw
                            if np.any(good):
                                if lut is None:
                                    surf_array[xs[good], y] = idx[good].astype(np.uint8)
                                else:
                                    surf_array[xs[good], y] = lut[idx[good]]
                    if interruptible:
                        if progress_req is not None and (y % 8 == 0 or y == sh - 1):
                            if array2d_copy:
                                pygame.surfarray.blit_array(screen, surf_array)
                            progress_update(progress_req, config.pixel_req_canvas, (y + 1) / sh)
                            if config.xevent.is_key_down([K_ESCAPE]) or config.drawing_interrupted:
                                config.drawing_interrupted = True
                                break
                        elif progress_req is None and config.has_event():
                            config.drawing_interrupted = True
                            break
        finally:
            if progress_req is not None and progress_close is not None:
                progress_close(progress_req)
            if array2d_copy:
                pygame.surfarray.blit_array(screen, surf_array)
            surf_array = None
        return True

    def hline_perspective(self, surf_array, y, xs1, xs2):
        """Fill one horizontal span using the perspective brush tiling."""
        depth = self._clamp_depth(self.depth)
        if (abs(self.N[2]) < 1e-6 and depth <= 0) or config.brush.image is None:
            return False
        image, ckey_idx = config.brush.get_stamp_image(config.color)
        if image is None:
            return False
        brush_array = pygame.surfarray.pixels2d(image)
        bw, bh = image.get_size()
        if depth > 0:
            x1 = min(xs2, surf_array.shape[0] - 1)
            if x1 < xs1:
                return False
            return self._render_tiled_prism(
                surf_array, brush_array, bw, bh, ckey_idx, depth,
                (xs1, x1, y, y))
        for Hinv, mask, shade_lut in self._fill_passes(self._clamp_light(self.light)):
            if Hinv is None:
                continue
            if self.aa:
                self._render_scanline_aa(
                    surf_array, Hinv, y, xs1, xs2, brush_array, bw, bh, ckey_idx, wrap=True, mask=mask, shade_lut=shade_lut)
            else:
                xs, idx, good = self._sample_scanline(
                    Hinv, y, xs1, xs2, brush_array, bw, bh, ckey_idx, wrap=True, mask=mask, shade_lut=shade_lut)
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
        u0, v0 = gx / (2.0 * Ax), gy / (2.0 * Ay)
        depth_w = float(self._clamp_depth(self.depth)) / Ay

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

        # Z-depth edges of the 3D grid box (matches perspective depth setting)
        if depth_w > 0:
            for u in (-u0, u0):
                for v in (-v0, v0):
                    draw_world_line(self._brush_world(u, v, 0.0),
                                    self._brush_world(u, v, depth_w), (140, 140, 200))

        # Brush axis indicators with X / Y / Z labels
        tip = draw_world_line(self.P0, self._brush_world(u0 * 1.25, 0.0), axis_colors['x'])
        if tip is not None and hasattr(config, 'font') and config.font is not None:
            config.font.blitstring(surface, (int(tip[0] + ox) + 2, int(tip[1] + oy) - 4),
                                   'X', axis_colors['x'], (0, 0, 0))
        tip = draw_world_line(self.P0, self._brush_world(0.0, -v0 * 1.25), axis_colors['y'])
        if tip is not None and hasattr(config, 'font') and config.font is not None:
            config.font.blitstring(surface, (int(tip[0] + ox) + 2, int(tip[1] + oy) - 4),
                                   'Y', axis_colors['y'], (0, 0, 0))
        z_axis_w = depth_w if depth_w > 0 else (gz / Ay)
        tip = draw_world_line(self.P0, self._brush_world(0.0, 0.0, z_axis_w), axis_colors['z'])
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
        if key == K_KP_PLUS:
            if shift:
                self.depth = max(0, int(self.depth) - 1)
            else:
                self.depth = min(999, int(self.depth) + 1)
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
