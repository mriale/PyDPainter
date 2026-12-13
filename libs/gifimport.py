#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4
"""Helpers for importing GIF frames without losing their visible colors.

If the source color tables can represent the finished frames they are kept
verbatim, including their order and unused entries:

* a GIF whose frames all use the global table is composited directly in index
  space, which round-trips that table and the original pixel indices;
* a GIF with local tables keeps each frame's table when the composited frame
  only contains colors from it.

Otherwise frames are composited in truecolor, honoring transparency and the
disposal method, and each finished frame is reduced to an indexed image:

* frames with at most 256 colors get an exact palette;
* frames with more colors are reduced with a weighted median-cut quantizer;
* the whole animation shares one palette only when all frames together fit
  into 256 colors.

The old import path blitted 8-bit frames between different palettes.  pygame
remaps such blits by nearest color which throws away most of the visible
colors, so compositing is deliberately done with numpy RGB arrays instead.
"""

import contextlib
import heapq

import numpy as np

with contextlib.redirect_stdout(None):
    import pygame

MAX_COLORS = 256


def _pack_colors(colors):
    colors = np.asarray(colors, dtype=np.uint32)
    return (colors[:, 0] << 16) | (colors[:, 1] << 8) | colors[:, 2]


def _unpack_colors(packed):
    packed = np.asarray(packed, dtype=np.uint32)
    colors = np.empty((len(packed), 3), dtype=np.uint8)
    colors[:, 0] = (packed >> 16) & 0xFF
    colors[:, 1] = (packed >> 8) & 0xFF
    colors[:, 2] = packed & 0xFF
    return colors


def color_histogram(rgb):
    """Return unique colors, their counts and an inverse map for an RGB array."""
    rgb = np.asarray(rgb, dtype=np.uint8)
    flat = rgb.reshape(-1, 3)
    packed = _pack_colors(flat)
    packed_unique, inverse, counts = np.unique(
        packed, return_inverse=True, return_counts=True)
    colors = _unpack_colors(packed_unique)
    return colors, counts.astype(np.int64), inverse.reshape(rgb.shape[:-1])


def nearest_color_indices(colors, palette):
    """Map every distinct color to the closest palette entry.

    The distance is plain squared RGB distance, matching the mapping used by
    the rest of the editor.  Distances are evaluated in chunks so even a large
    GIF cannot allocate a huge temporary array.
    """
    colors = np.asarray(colors, dtype=np.int32)
    palette = np.asarray(palette, dtype=np.int32)
    result = np.empty(len(colors), dtype=np.uint8)
    if len(colors) == 0 or len(palette) == 0:
        result.fill(0)
        return result

    chunk = max(1, 1_000_000 // len(palette))
    for start in range(0, len(colors), chunk):
        block = colors[start:start + chunk]
        diff = block[:, None, :] - palette[None, :, :]
        distance = np.sum(diff * diff, axis=2)
        result[start:start + len(block)] = np.argmin(distance, axis=1)
    return result


def _box_mean(colors, counts, box):
    weights = counts[box].astype(np.float64)
    total = weights.sum()
    if total <= 0:
        mean = colors[box].mean(axis=0)
    else:
        mean = (colors[box].astype(np.float64) * weights[:, None]).sum(0) / total
    return np.clip(np.rint(mean), 0, 255).astype(np.uint8)


def _median_cut(colors, counts, max_colors):
    """Split the color cube into at most *max_colors* weighted boxes."""
    def box_info(box):
        box_colors = colors[box]
        ranges = (box_colors.max(axis=0).astype(np.int64) -
                  box_colors.min(axis=0).astype(np.int64))
        channel = int(np.argmax(ranges))
        color_range = int(ranges[channel])
        # Prefer boxes that cover a wide range and contain many pixels.
        score = color_range * int(counts[box].sum())
        return channel, score

    first = np.arange(len(colors), dtype=np.int32)
    first_channel, first_score = box_info(first)
    heap = [(-first_score, 0, first, first_channel)]
    finished = []
    sequence = 1

    while len(finished) + len(heap) < max_colors and heap:
        negative_score, _sequence, box, channel = heapq.heappop(heap)
        if len(box) < 2 or negative_score >= 0:
            finished.append(box)
            continue

        order = np.argsort(colors[box, channel], kind="stable")
        ordered = box[order]
        cumulative = np.cumsum(counts[ordered])
        target = cumulative[-1] / 2.0
        split = int(np.searchsorted(cumulative, target))
        split = max(1, min(split, len(ordered) - 1))

        for child in (ordered[:split], ordered[split:]):
            child_channel, child_score = box_info(child)
            if len(child) >= 2 and child_score > 0:
                heapq.heappush(heap, (-child_score, sequence, child,
                                      child_channel))
                sequence += 1
            else:
                finished.append(child)

    while heap:
        _score, _sequence, box, _channel = heapq.heappop(heap)
        finished.append(box)

    return np.stack([_box_mean(colors, counts, box) for box in finished])


def _unique_palette(palette):
    if len(palette) == 0:
        return palette
    packed = _pack_colors(palette)
    _, first = np.unique(packed, return_index=True)
    return palette[np.sort(first)]


def _refine_palette(colors, counts, palette, iterations=2):
    """Improve a median-cut palette with a few weighted k-means passes."""
    weights_all = counts.astype(np.float64)
    for _ in range(iterations):
        indices = nearest_color_indices(colors, palette)
        sums = np.zeros((len(palette), 3), dtype=np.float64)
        weights = np.zeros(len(palette), dtype=np.float64)
        np.add.at(sums, indices, colors.astype(np.float64) * weights_all[:, None])
        np.add.at(weights, indices, weights_all)
        nonempty = weights > 0
        if not np.any(nonempty):
            break
        new_palette = palette.copy()
        new_palette[nonempty] = np.clip(
            np.rint(sums[nonempty] / weights[nonempty, None]),
            0, 255).astype(np.uint8)
        if np.array_equal(new_palette, palette):
            break
        palette = new_palette
    return _unique_palette(palette)


def build_palette(colors, counts, max_colors=MAX_COLORS):
    """Return an exact or quantized palette for a color histogram."""
    if len(colors) == 0:
        return np.zeros((0, 3), dtype=np.uint8)
    if len(colors) <= max_colors:
        return np.asarray(colors, dtype=np.uint8).copy()
    palette = _median_cut(colors, counts, max_colors)
    palette = _refine_palette(colors, counts, palette)
    return palette[:max_colors]


def pad_palette(palette):
    """Pad a palette to a power-of-two length suitable for GIFWriter."""
    palette = np.asarray(palette, dtype=np.uint8)
    if len(palette) == 0:
        return np.zeros((2, 3), dtype=np.uint8)
    target = 2 if len(palette) < 2 else 1 << (len(palette) - 1).bit_length()
    if target == len(palette):
        return palette.copy()
    padding = np.repeat(palette[-1:], target - len(palette), axis=0)
    return np.vstack([palette, padding])


def index_rgb_image(rgb, palette):
    """Convert an RGB array to palette indices."""
    colors, _counts, inverse = color_histogram(rgb)
    nearest = nearest_color_indices(colors, palette)
    return nearest[inverse]


def make_indexed_surface(indices, palette):
    """Create an 8-bit pygame surface from indices and a palette."""
    indices = np.asarray(indices, dtype=np.uint8)
    surface = pygame.Surface(indices.shape, 0, 8)
    surface.set_palette([tuple(int(value) for value in color)
                         for color in palette])
    pixels = pygame.surfarray.pixels2d(surface)
    pixels[:] = indices
    del pixels
    return surface


def _logical_background(gif):
    if gif.global_palette:
        index = gif.header.get("background_color_index", 0)
        if 0 <= index < len(gif.global_palette):
            return np.asarray(gif.global_palette[index], dtype=np.uint8)
    return np.zeros(3, dtype=np.uint8)


def composite_gif_frames(gif, progress_func=None):
    """Composite GIF frames into truecolor RGB arrays.

    Returns ``(frames, background, first_transparency_mask,
    first_transparent_color)``.  The mask is only used for brush imports; it
    marks pixels that were transparent in the first frame.  When
    *progress_func* is set it receives a 0.0..1.0 value as frames are done.
    """
    width = gif.header["width"]
    height = gif.header["height"]
    background = _logical_background(gif)
    canvas = np.empty((width, height, 3), dtype=np.uint8)
    canvas[:] = background

    frames = []
    first_mask = None
    first_transparent_color = None
    total_frames = max(1, len(gif.frames))

    for frame_number, frame in enumerate(gif.frames):
        palette = frame.get("local_palette")
        if palette is None:
            palette = gif.global_palette
        if palette is None:
            raise ValueError("GIF frame has no color table")

        colors = np.asarray(palette, dtype=np.uint8)
        indices = np.asarray(frame["image_data"], dtype=np.intp)
        if indices.ndim != 2:
            raise ValueError("GIF frame data is not two-dimensional")

        disposal = int(frame.get("disposal_method", 0))
        transparency = bool(frame.get("transparency", 0))
        transparent_index = int(frame.get("transparent_color_index", 0))
        if transparency:
            paint = indices != transparent_index
        else:
            paint = np.ones(indices.shape, dtype=bool)

        left = int(frame.get("image_left_position", 0))
        top = int(frame.get("image_top_position", 0))
        patch = colors[indices]
        previous = canvas.copy() if disposal == 3 else None

        x0 = max(left, 0)
        y0 = max(top, 0)
        x1 = min(left + indices.shape[0], width)
        y1 = min(top + indices.shape[1], height)
        if x1 > x0 and y1 > y0:
            source = patch[x0 - left:x1 - left, y0 - top:y1 - top]
            mask = paint[x0 - left:x1 - left, y0 - top:y1 - top]
            target = canvas[x0:x1, y0:y1]
            target[mask] = source[mask]

            if frame_number == 0:
                first_mask = np.zeros((width, height), dtype=bool)
                first_mask[x0:x1, y0:y1] = ~mask
        elif frame_number == 0:
            first_mask = np.zeros((width, height), dtype=bool)

        if frame_number == 0 and transparency and \
           0 <= transparent_index < len(colors):
            first_transparent_color = colors[transparent_index].copy()

        frames.append(canvas.copy())

        if disposal == 2:
            if x1 > x0 and y1 > y0:
                canvas[x0:x1, y0:y1] = background
        elif disposal == 3 and previous is not None:
            canvas = previous

        if progress_func is not None:
            progress_func((frame_number + 1) / total_frames)

    return frames, background, first_mask, first_transparent_color


def _composite_global_index_frames(gif, progress_func=None):
    """Composite a global-palette-only GIF without leaving index space.

    Composite RGB frames cannot be mapped back to the original color table
    without ambiguity when entries share a color, and rebuilding the table
    loses its order and unused entries.  Frames that all use the global color
    table can be composited directly as indices instead, which round-trips the
    original palette and pixel indices exactly.
    """
    global_palette = gif.global_palette
    if global_palette is None:
        raise ValueError("GIF has no global color table")
    palette = np.asarray(global_palette, dtype=np.uint8)
    width = gif.header["width"]
    height = gif.header["height"]
    background_index = int(gif.header.get("background_color_index", 0))
    if not 0 <= background_index < len(palette):
        background_index = 0

    canvas = np.full((width, height), background_index, dtype=np.uint8)
    frames = []
    first_mask = None
    first_transparent_color = None
    total_frames = max(1, len(gif.frames))

    for frame_number, frame in enumerate(gif.frames):
        indices = np.asarray(frame["image_data"], dtype=np.uint8)
        if indices.ndim != 2:
            raise ValueError("GIF frame data is not two-dimensional")

        disposal = int(frame.get("disposal_method", 0))
        transparency = bool(frame.get("transparency", 0))
        transparent_index = int(frame.get("transparent_color_index", 0))
        if transparency:
            paint = indices != transparent_index
        else:
            paint = np.ones(indices.shape, dtype=bool)

        left = int(frame.get("image_left_position", 0))
        top = int(frame.get("image_top_position", 0))
        previous = canvas.copy() if disposal == 3 else None

        x0 = max(left, 0)
        y0 = max(top, 0)
        x1 = min(left + indices.shape[0], width)
        y1 = min(top + indices.shape[1], height)
        if x1 > x0 and y1 > y0:
            source = indices[x0 - left:x1 - left, y0 - top:y1 - top]
            mask = paint[x0 - left:x1 - left, y0 - top:y1 - top]
            target = canvas[x0:x1, y0:y1]
            target[mask] = source[mask]

            if frame_number == 0:
                first_mask = np.zeros((width, height), dtype=bool)
                first_mask[x0:x1, y0:y1] = ~mask
        elif frame_number == 0:
            first_mask = np.zeros((width, height), dtype=bool)

        if frame_number == 0 and transparency and \
           0 <= transparent_index < len(palette):
            first_transparent_color = palette[transparent_index].copy()

        frames.append(canvas.copy())

        if disposal == 2:
            if x1 > x0 and y1 > y0:
                canvas[x0:x1, y0:y1] = background_index
        elif disposal == 3 and previous is not None:
            canvas = previous

        if progress_func is not None:
            progress_func((frame_number + 1) / total_frames)

    return frames, palette, first_mask, first_transparent_color


def _exact_indices_for_palette(rgb, palette):
    """Map *rgb* onto *palette* exactly, or return None if a color is absent.

    The first occurrence of a duplicated RGB value wins, so an exact palette
    keeps its original order and values.  Mapping is done by packed RGB rather
    than nearest color so that only colors actually in the table match.
    """
    palette = np.asarray(palette, dtype=np.uint8)
    if len(palette) == 0:
        return None

    colors, _counts, inverse = color_histogram(rgb)
    packed_colors = _pack_colors(colors)
    packed_palette = _pack_colors(palette)
    order = np.argsort(packed_palette, kind="stable")
    sorted_palette = packed_palette[order]
    positions = np.searchsorted(sorted_palette, packed_colors)
    if np.any(positions >= len(sorted_palette)):
        return None
    if not np.array_equal(sorted_palette[positions], packed_colors):
        return None

    return order[positions][inverse].astype(np.uint8), palette


def _brush_frame(rgb, mask, transparent_color, max_colors):
    """Build the first frame of a brush, keeping transparent pixels at index 0."""
    visible_colors, counts, inverse = color_histogram(rgb[~mask])
    visible_palette = build_palette(visible_colors, counts, max_colors - 1)

    if transparent_color is None:
        transparent_color = np.zeros(3, dtype=np.uint8)
    palette = np.vstack([
        np.asarray(transparent_color, dtype=np.uint8).reshape(1, 3),
        visible_palette,
    ])

    indices = np.zeros(rgb.shape[:2], dtype=np.uint8)
    visible_indices = nearest_color_indices(visible_colors, visible_palette)
    indices[~mask] = visible_indices[inverse] + 1
    return indices, pad_palette(palette)


def import_gif_frames(gif, is_brush=False, status_func=None,
                      progress_start=0.0, progress_end=1.0):
    """Return indexed frame descriptions for *gif*.

    Each item is a dict with ``indices``, ``palette`` and ``is_pal_key``.
    The return value also reports whether the animation uses one global
    palette and, for brushes, the index reserved for transparency (or None).

    *status_func* receives a 0.0..1.0 progress value covering compositing
    and color reduction, mapped into the given progress range.
    """
    span = progress_end - progress_start

    def report(fraction):
        if status_func is not None:
            fraction = min(1.0, max(0.0, fraction))
            status_func(progress_start + span * fraction)

    def composite_progress(fraction):
        report(fraction * 0.05)

    # Compositing is cheap compared with color reduction, but it still takes
    # long enough on large animations to be worth a small share of the bar.
    total_frames = max(1, len(gif.frames))

    def frame_progress(frame_number):
        report(0.05 + 0.95 * (frame_number + 1) / total_frames)

    # When every frame uses the global color table, compositing directly in
    # index space preserves the original palette order, its unused entries and
    # the original pixel indices.
    if not is_brush and gif.global_palette is not None and \
        all(frame.get("local_palette") is None for frame in gif.frames):
        index_frames, palette, _mask, _transparent = \
            _composite_global_index_frames(gif, progress_func=composite_progress)
        palette = pad_palette(palette)
        results = []
        for frame_number, indices in enumerate(index_frames):
            results.append({
                "indices": indices,
                "palette": palette,
                # The first frame starts the shared global palette range.
                "is_pal_key": frame_number == 0,
            })
            frame_progress(frame_number)
        return results, True, None

    rgb_frames, _background, first_mask, first_transparent = \
        composite_gif_frames(gif, progress_func=composite_progress)
    if not rgb_frames:
        raise ValueError("GIF has no frames")

    total_frames = max(1, len(rgb_frames))

    brush_transparency = bool(
        is_brush and first_mask is not None and np.any(first_mask))

    if brush_transparency:
        results = []
        for frame_number, rgb in enumerate(rgb_frames):
            if frame_number == 0:
                indices, palette = _brush_frame(
                    rgb, first_mask, first_transparent, MAX_COLORS)
            else:
                colors, counts, inverse = color_histogram(rgb)
                palette = pad_palette(build_palette(colors, counts))
                indices = nearest_color_indices(colors, palette)[inverse]
            results.append({
                "indices": indices,
                "palette": palette,
                "is_pal_key": True,
            })
            frame_progress(frame_number)
        return results, False, 0

    # Local color tables can often be kept verbatim too.  That is only valid
    # when the composited frame contains no colors inherited from a different
    # table; otherwise fall through to the exact/quantized palette builder.
    if not is_brush and any(frame.get("local_palette") is not None
                            for frame in gif.frames):
        preserved = []
        for frame_number, rgb in enumerate(rgb_frames):
            source = gif.frames[frame_number].get("local_palette")
            if source is None:
                source = gif.global_palette
            mapped = None if source is None else \
                _exact_indices_for_palette(rgb, source)
            if mapped is None:
                preserved = None
                break
            indices, palette = mapped
            preserved.append((indices, pad_palette(palette)))

        if preserved is not None:
            results = []
            for frame_number, (indices, palette) in enumerate(preserved):
                results.append({
                    "indices": indices,
                    "palette": palette,
                    # Each frame carries its own color table.
                    "is_pal_key": True,
                })
                frame_progress(frame_number)
            return results, False, None

    packed_frames = [_pack_colors(rgb.reshape(-1, 3)) for rgb in rgb_frames]
    if len(packed_frames) == 1:
        union = np.unique(packed_frames[0])
    else:
        union = np.unique(np.concatenate(packed_frames))

    if len(union) <= MAX_COLORS:
        global_palette = pad_palette(_unpack_colors(union))
        results = []
        for frame_number, rgb in enumerate(rgb_frames):
            indices = index_rgb_image(rgb, global_palette)
            results.append({
                "indices": indices,
                "palette": global_palette,
                # Only the first frame starts a new palette range.
                "is_pal_key": frame_number == 0,
            })
            frame_progress(frame_number)
        return results, True, None

    results = []
    for frame_number, rgb in enumerate(rgb_frames):
        colors, counts, inverse = color_histogram(rgb)
        palette = build_palette(colors, counts)
        indices = nearest_color_indices(colors, palette)[inverse]
        results.append({
            "indices": indices,
            "palette": pad_palette(palette),
            # Every frame carries a local color table, so every frame starts a
            # new palette range.  This also keeps GIF export valid.
            "is_pal_key": True,
        })
        frame_progress(frame_number)
    return results, False, None
