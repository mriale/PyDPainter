#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4

import contextlib, copy
with contextlib.redirect_stdout(None):
    import pygame
    from pygame.locals import *

import libs.gadget
from libs.gadget import *

import libs.cyclerender as cyclerender

from libs.prim import *
from libs.menureq import *
from libs.picio import *
from libs.layer import *

config = None

anim_filetype_list = np.array([
["ANIM", "Amiga IFF anim"],
["ANBR", "Amiga IFF animbrush"],
["ANMB", "Amiga IFF animbrush"],
["GIF", "Animated GIF"],
["ORA", "OpenRaster layered animation"],
])

#Only GIF files trigger the scale chooser with the system file dialog.
ANIM_SCALE_EXTENSIONS = (".gif",)

def animation_set_config(config_in):
    global config
    config = config_in

def io_error_anim_req(title, message, filename, *args):
    linelen = 33
    if len(filename) > linelen:
        short_file = "..." + filename[-(linelen-3):]
    else:
        short_file = filename
    dummy = question_req(config.pixel_req_canvas,
             title,
             message % (short_file, *args),
             ["OK"],
             [K_RETURN])

prev_time = 0
progress_req = None
def load_progress_anim(percent):
    global prev_time

    curr_time = pygame.time.get_ticks()
    if curr_time - prev_time > 33:
        prev_time = curr_time
        update_progress_req(progress_req, config.pixel_req_canvas, percent)

#Draw palettes with list
class PalKeyListGadget(ListGadget):
    def drawGhost(self, screen, bgcolor, rect):
        x,y,w,h = rect
        fadesurf = pygame.Surface((w,h), SRCALPHA)
        fadesurf.fill((bgcolor[0],bgcolor[1],bgcolor[2],76))
        for i in range(0, w, 2):
            for j in range(0, h+1, 4):
                pygame.draw.rect(fadesurf, (bgcolor[0],bgcolor[1],bgcolor[2],180), (i,j,1,1), 0)
        for i in range(1, w, 2):
            for j in range(2, h+1, 4):
                pygame.draw.rect(fadesurf, (bgcolor[0],bgcolor[1],bgcolor[2],180), (i,j,1,1), 0)
        screen.blit(fadesurf, (x,y), (0,0,w,h))

    def drawPalKey(self, screen, pal, prect):
        x,y,w,h = prect
        colorw = w / len(pal)
        pali = 0
        cx = x
        while x < x+w and pali < len(pal):
            pygame.draw.rect(screen, pal[pali], (int(cx), y, max(1,math.ceil(colorw)), h))
            pali += 1
            cx += colorw
    
    def draw(self, screen, font, offset=(0,0), fgcolor=(0,0,0), bgcolor=(160,160,160), hcolor=(208,208,224)):
        need_redraw = self.need_redraw
        super(PalKeyListGadget, self).draw(screen, font, offset, fgcolor, bgcolor, hcolor)
        x,y,w,h = self.rect
        xo, yo = offset
        px = font.xsize//8
        py = font.ysize//8
        self.fontx = font.xsize
        self.fonty = int(font.ysize * 1.5)
        self.fonth = font.ysize

        if self.type == Gadget.TYPE_CUSTOM:
            if not need_redraw:
                return

            #List text
            if self.label == "#":
                screen.set_clip(self.screenrect)
                topi = self.top_item
                numlines = self.numlines
                xo += font.xsize * 6
                wp = w-font.xsize * 6
                for i in range(topi, topi+numlines):
                    if i < len(self.items):
                        framei = int(self.items[i])-1
                        pal = self.frame_work[framei].pal
                        is_pal_key = self.frame_work[framei].is_pal_key
                        self.drawPalKey(screen, pal, (x+xo+2*px, y+yo+2*py+(i-topi)*font.ysize, wp-4*px, font.ysize))
                        if not is_pal_key:
                            self.drawGhost(screen, bgcolor, [x+offset[0]+2*px, y+offset[1]+2*py+(i-topi)*font.ysize, w-4*px, font.ysize])
                screen.set_clip(None)



def scale_detached_frames(anim, cfg, factor):
    """Scale every frame of a detached animation config in place.

    Anim brushes are built from brush images rather than from the live
    animation, so they cannot use Animation.scaled_save_config().  Page
    fields on cfg are updated as well so the GIF/IFF writers and layer
    flattening both see the scaled dimensions.
    """
    if factor <= 1 or not anim.frame:
        return
    w, h = anim.frame[0].image.get_size()
    sw, sh = w * factor, h * factor
    cfg.pixel_width, cfg.pixel_height = sw, sh
    cfg.screen_width, cfg.screen_height = sw, sh
    cfg.symm_center = (sw // 2, sh // 2)
    sm = copy.copy(cfg.sm)
    sm.x, sm.y = sw, sh
    sm.max_x, sm.max_y = sw, sh
    cfg.sm = sm
    for frame in anim.frame:
        if frame.image is None:
            continue
        scaled = cfg._resize_surface(frame.image, sw, sh, True)
        frame.image = scaled
        if frame.layers is not None:
            frame.layers.set("canvas", scaled, priority=1, kind="canvas")
            frame.layers.config = cfg
    cfg.pixel_canvas = anim.frame[0].image
    cfg.layers = anim.frame[0].layers


def remap_surface_to_palette(img, src_pal, dest_pal, keep_transparent_index=False):
    """Re-quantize *img* from *src_pal* to *dest_pal* keeping its colors.

    A frame's layer surfaces may be carrying the palette of the last frame
    that was displayed, so interpret their indices with the frame's own
    palette.  Blitting an 8-bit image directly would use the surface palette,
    which is why the indices are copied into a temporary surface first.
    Index 0 is the transparent color on user layers, so optionally keep those
    pixels at index 0 in the remapped image.
    """
    if img is None or not isinstance(img, pygame.Surface):
        return img

    transparent_pixels = None
    if img.get_bytesize() == 1:
        indices = pygame.surfarray.array2d(img)
        keyed = pygame.Surface(img.get_size(), 0, 8)
        keyed.set_palette(src_pal)
        arr = pygame.surfarray.pixels2d(keyed)
        arr[:] = indices
        del arr

        src = pygame.Surface(img.get_size(), 0, 24)
        src.blit(keyed, (0, 0))
        if keep_transparent_index:
            transparent_pixels = indices == 0
    else:
        src = img

    out = convert8(src, dest_pal)
    if transparent_pixels is not None:
        arr = pygame.surfarray.pixels2d(out)
        try:
            arr[transparent_pixels] = 0
        finally:
            del arr
    out.set_palette(dest_pal)
    return out


def _surface_palette(pal):
    """Palette padded to 256 entries for pygame surfaces."""
    pal = list(pal)
    if len(pal) < 256:
        pal.extend([pal[0]] * (256 - len(pal)))
    return pal


def _build_cycle_frames(cfg, scale=1, num_frames=None, delay=None):
    """Build Frame objects that render the active color ranges.

    The cycles are baked into each frame's pixel indices instead of rotating
    a per-frame palette.  All frames share the picture's original palette, so
    the resulting animation has a global palette and GIF/IFF writers can use
    frame differencing instead of writing a palette for every frame.
    """
    plan = cyclerender.compute_cycle_plan(cfg)
    if not plan["ranges"]:
        raise ValueError("No active color ranges to render")

    if num_frames is None:
        num_frames = plan["frames"]
    num_frames = max(1, min(int(num_frames), cyclerender.CYCLE_MAX_FRAMES))
    if delay is None:
        delay = plan["delay"]
    delay = max(1, int(delay))

    src = cfg.layers.get_flattened(exclude=["R"])
    w, h = src.get_size()
    sw, sh = w * scale, h * scale
    base_pal = list(cfg.pal)
    base_truepal = list(cfg.truepal)

    frames = []
    for i in range(num_frames):
        img = cfg._resize_surface(src, sw, sh, True) if scale > 1 else src.copy()
        if i > 0:
            lut = cyclerender.cycle_index_lut(cfg, plan, i)
            pixels = pygame.surfarray.pixels2d(img)
            try:
                pixels[:] = lut[pixels]
            finally:
                del pixels
        img.set_palette(base_pal)
        layers = cfg.new_layer_stack(img)
        # Only the first frame needs a full rewrite when saving; later frames
        # differ only in the cycled indices and can use frame compression.
        frame = Frame(img, delay=delay, pal=base_pal, truepal=base_truepal,
                      is_pal_key=(i == 0), layers=layers)
        frame.loadpal = list(cfg.loadpal)
        frames.append(frame)
    return frames, sw, sh


def build_cycle_animation(cfg, scale=1, num_frames=None, delay=None):
    """Return a new Animation built from the current picture's color cycle."""
    frames, sw, sh = _build_cycle_frames(cfg, scale, num_frames, delay)
    anim = Animation()
    anim.frame = frames
    anim.num_frames = len(frames)
    anim.curr_frame = 1
    anim.frame_rate = max(1, 60 // frames[0].delay)
    anim.global_palette = True
    return anim


def build_cycle_save_config(cfg, scale=1, num_frames=None, delay=None):
    """Return a detached config whose anim is ready for save_gif_anim()."""
    save_config = copy.copy(cfg)
    frames, sw, sh = _build_cycle_frames(save_config, scale, num_frames, delay)
    save_config.anim = Animation()
    save_config.anim.frame = frames
    save_config.anim.num_frames = len(frames)
    save_config.anim.curr_frame = 1
    save_config.anim.frame_rate = max(1, 60 // frames[0].delay)
    save_config.anim.global_palette = True
    save_config.pixel_canvas = frames[0].image
    save_config.layers = frames[0].layers
    save_config.pixel_width = sw
    save_config.pixel_height = sh
    save_config.screen_width = sw
    save_config.screen_height = sh
    save_config.symm_center = (sw // 2, sh // 2)
    save_config.pal = list(frames[0].pal)
    save_config.truepal = list(frames[0].truepal)
    sm = copy.copy(cfg.sm)
    sm.x = sw
    sm.y = sh
    sm.max_x = sw
    sm.max_y = sh
    save_config.sm = sm
    return save_config


def save_cycle_gif(filename, scale=1, status_func=None):
    """Ask for cycle settings, render, and save an animated GIF.

    Returns True when a file was written, False when the requestor was
    canceled.  Raises ValueError when no color ranges are active.  A progress
    requestor is shown for the save unless the caller supplies status_func.
    """
    global progress_req
    plan = cyclerender.compute_cycle_plan(config)
    if not plan["ranges"]:
        raise ValueError("No active color ranges to render")
    # The Picture Save requestor already supplied the scale factor, so don't
    # ask for it a second time here.
    result = cyclerender.cycle_settings_req(config.pixel_req_canvas, config, plan, show_scale=False)
    if result is None:
        return False
    num_frames, delay = result

    progress = None
    if status_func is None:
        progress = open_progress_req(config.pixel_req_canvas, "Saving...")
        progress_req = progress
        status_func = load_progress_anim

    try:
        status_func(0.0)
        save_config = build_cycle_save_config(config, scale, num_frames, delay)
        libs.picio.save_gif_anim(filename, save_config, status_func=status_func)
    finally:
        if progress is not None:
            close_progress_req(progress)
            progress_req = None

    return True


class Frame:
    def __init__(self, image=None, delay=3, pal=None, truepal=None, is_pal_key = False, layers=None):
        self.image = image
        if delay < 1:
            self.delay = 3
        else:
            self.delay = delay

        self.is_pal_key = is_pal_key

        if pal == None:
            self.pal = list(config.pal)
        else:
            self.pal = list(pal)

        if truepal == None:
            self.truepal = list(config.truepal)
        else:
            self.truepal = list(truepal)

        self.loadpal = list(config.loadpal)
        if layers is None:
            self.layers = LayerStack(indicatorx=config.LAYER_INDICATORX)
        else:
            self.layers = layers

    def copy(self):
        image = None
        if self.image != None:
            image = self.image.copy()

        return Frame(image, self.delay, self.pal, self.truepal, layers=self.layers.copy())

class Animation:
    def __init__(self):
        self.num_frames = 1
        self.curr_frame = 1
        self.frame_rate = 10
        self.frame = [Frame(is_pal_key=True)]
        self.playing = False
        self.play_loop=False
        self.play_ping_pong=False
        self.play_reverse=False
        self.currdir = 0
        self.repeat = False
        self.frame_bookmark = -1
        self.global_palette = True
        self.iter_frames = []
        self.curr_frame_bak = 1
        self.iter_progress_req = None
        self.iter_len = 0
        self.iter_prev_time = 0
        self.update_menu_state()

    def iter_progress_anim(self, percent):
        curr_time = pygame.time.get_ticks()
        if curr_time - self.iter_prev_time > 33:
            self.iter_prev_time = curr_time
            update_progress_req(self.iter_progress_req, config.pixel_req_canvas, percent)

    def __iter__(self):
        if len(self.iter_frames) == 0:
            self.iter_frames = [*range(1,self.num_frames+1)]
        self.curr_frame_bak = self.curr_frame
        self.iter_len = len(self.iter_frames)
        self.iter_progress_req = open_progress_req(config.pixel_req_canvas, "Processing...")
        return self

    def __next__(self):
        config.save_undo()
        if len(self.iter_frames) == 0:
            self.save_curr_frame()
            self.curr_frame = self.curr_frame_bak
            self.show_curr_frame(doAction=False)
            close_progress_req(self.iter_progress_req)
            raise StopIteration
        self.iter_progress_anim((self.iter_len-len(self.iter_frames)) / self.iter_len)
        frame_no = self.iter_frames.pop(0)
        self.save_curr_frame()
        self.curr_frame = frame_no
        self.show_curr_frame(doAction=False)
        return frame_no

    def save_curr_frame(self):
        f = self.curr_frame-1
        config.clear_pixel_draw_canvas()
        frame = self.frame[f]
        config.ensure_frame_layers(frame)
        # Adopt the live stack: the frame and the editor share the same
        # layer surfaces, so no copies are needed when switching frames.
        frame.layers = config.layers
        canvas = frame.layers.get("canvas")
        if canvas is not None and isinstance(canvas.image, pygame.Surface):
            frame.image = canvas.image
        frame.pal = list(config.pal)
        frame.truepal = list(config.truepal)
        frame.loadpal = list(config.loadpal)

    def show_curr_frame(self, doAction=True):
        if self.curr_frame > self.num_frames:
            self.curr_frame = self.num_frames
        elif self.curr_frame < 1:
            self.curr_frame = 1
        f = self.curr_frame-1
        frame = self.frame[f]
        if frame.image == None:
            frame.image = pygame.Surface((config.pixel_width, config.pixel_height), 0, 8)
            frame.image.set_palette(frame.pal)
            frame.image.fill(config.bgcolor)
        else:
            frame.image.set_palette(frame.pal)
            config.set_all_palettes(frame.pal)
            config.pal = list(frame.pal)
            config.truepal = list(frame.truepal)
            config.loadpal = list(frame.loadpal)

        frame.layers = config.ensure_frame_layers(frame)
        config.layers = frame.layers
        config.proj[config.proj_index].layers = config.layers
        name = frame.layers.current_layer_name
        if not config.select_layer(name):
            config.select_layer("canvas")
        config.stencil.reframe(config.pixel_canvas)

        framestr = f"{self.curr_frame}/{self.num_frames}"
        framestr = ((9-len(framestr)) * " ") + framestr
        config.animtoolbar.tool_id("framecount").label = framestr
        config.animtoolbar.tool_id("frameslider").maxvalue = self.num_frames
        config.animtoolbar.tool_id("frameslider").value = self.curr_frame-1

        self.update_menu_state()

        config.clear_undo()
        config.save_undo()
        if doAction:
            config.doKeyAction()

    def update_menu_state(self):
        if config is not None and hasattr(config, "menubar") and config.menubar is not None:
            anim_menu = config.menubar.menu_id("anim")
            if anim_menu is not None:
                save_item = anim_menu.menu_id("save")
                if save_item is not None:
                    save_item.enabled = self.num_frames > 1

    def convert_animbrush(self, config):
        self.frame = list()
        self.num_frames = 0
        self.global_palette = True
        for bframe in config.brush.frame:
            frame = Frame(bframe.image.copy())
            frame.layers.set("canvas", bframe.image.copy(), priority=1, kind="canvas")
            frame.layers.config = config
            self.frame.append(frame)
            self.num_frames += 1

    def first_frame(self):
        if self.num_frames == 1:
            return
        if self.curr_frame != 1:
            self.save_curr_frame()
            self.curr_frame = 1
            self.show_curr_frame()

    def last_frame(self):
        if self.num_frames == 1:
            return
        if self.curr_frame != self.num_frames:
            self.save_curr_frame()
            self.curr_frame = self.num_frames
            self.show_curr_frame()

    def prev_frame(self):
        if self.num_frames == 1:
            return
        self.save_curr_frame()
        self.curr_frame -= 1
        if self.curr_frame < 1:
            self.curr_frame = self.num_frames
        self.show_curr_frame()

    def next_frame(self, doAction=True):
        if self.num_frames == 1:
            return
        self.save_curr_frame()
        self.curr_frame += 1
        if self.curr_frame > self.num_frames:
            self.curr_frame = 1
        self.show_curr_frame(doAction)

    def add_frame(self):
        config.animtoolbar.tool_id("addframe").state = 0
        answer = self.num_req(config.pixel_req_canvas, "Add Frames", "Count", 1)
        if answer != None:
            for i in range(answer):
                self.save_curr_frame()
                self.frame.insert(self.curr_frame, self.frame[self.curr_frame-1].copy())
                self.num_frames += 1
                self.next_frame()


    def delete_frame(self):
        config.animtoolbar.tool_id("deleteframe").state = 0
        answer = self.num_req(config.pixel_req_canvas, "Delete Frames", "Count", 1)
        if answer != None:
            for i in range(answer):
                if self.num_frames > 1:
                    self.save_curr_frame()
                    del self.frame[self.curr_frame-1]
                    self.num_frames -= 1
                    if self.curr_frame > self.num_frames:
                        self.curr_frame = self.num_frames
                    self.show_curr_frame()


    def copy_frame_to_all(self):
        self.save_curr_frame()
        frame = self.frame[self.curr_frame-1]
        for i in range(self.num_frames):
            self.frame[i] = frame.copy()
        self.show_curr_frame()

    def delete_all_frames(self):
        self.set_frame_count(1)

    def set_frame_count(self, count):
        self.save_curr_frame()
        if count > self.num_frames:
            while self.num_frames < count:
                self.frame.insert(self.curr_frame, self.frame[self.curr_frame-1].copy())
                self.num_frames += 1
        elif count < self.num_frames:
            while self.num_frames > count:
                del self.frame[self.curr_frame-1]
                self.num_frames -= 1
                if self.curr_frame > self.num_frames:
                    self.curr_frame = self.num_frames

        self.show_curr_frame()

    def ask_frame(self):
        self.ask_frame_req(config.pixel_req_canvas)

    def pal_keyframe_list(self):
        self.pal_keyframe_list_req(config.pixel_req_canvas)

    def fps_list(self):
        self.fps_list_req(config.pixel_req_canvas)

    def play(self, loop=False, ping_pong=False, reverse=False, stop=False):
        #print(f"play({loop=}, {ping_pong=}, {reverse=}, {stop=})")
        if self.num_frames == 1:
            return
        if stop:
            self.playing = False
            config.animtoolbar.tool_id("play").state = 0
            config.animtoolbar.tool_id("play").redraw = True
            pygame.time.set_timer(config.TOOLEVENT, TIMEROFF)
        else:
            self.play_loop=loop
            self.play_ping_pong=ping_pong
            self.play_reverse=reverse
            self.playing = True
            self.currdir = 1
            if self.play_reverse:
                self.currdir = -1
            config.animtoolbar.tool_id("play").state = 1
            config.animtoolbar.tool_id("play").redraw = True
            config.menubar.title_right = ""  # get rid of coords
            pygame.time.set_timer(config.TOOLEVENT, 1000//self.frame_rate)

    def remember_frame(self):
        if self.frame_bookmark > 0:
            self.save_curr_frame()
            self.curr_frame = self.frame_bookmark
            self.show_curr_frame()

    def pal_key_range(self, frameno=-1):
        if frameno < 1:
            frameno = self.curr_frame
        from_key = 1
        to_key = 1
        if frameno > 0 and frameno <= len(self.frame):
            if self.frame[frameno-1].is_pal_key:
                from_key = frameno
            else:
                from_key = frameno
                while from_key > 1 and not self.frame[from_key-1].is_pal_key:
                    from_key -= 1
            to_key = frameno + 1
            while to_key <= len(self.frame) and not self.frame[to_key-1].is_pal_key:
                to_key += 1
            to_key -= 1
            to_key = min(to_key, len(self.frame))
        return [from_key, to_key]

    def ask_global_palette(self, numframes):
        # save previous requestor
        prr = config.pixel_req_rect
        prc = config.pixel_req_canvas.copy()
        oldcursor = config.cursor.shape
        config.cursor.shape = config.cursor.NORMAL

        retval = question_req(config.pixel_req_canvas,
                 "Import frames into anim",
                 "About to import %d frames.\nPalette type:" % (numframes),
                 ["Global", "Local", "Cancel"],
                 [K_g, K_l, K_ESCAPE])

        # restore previous requestor
        config.pixel_req_rect = prr
        config.pixel_req_canvas = prc
        config.cursor.shape = oldcursor

        return retval


    def ask_apply_multi(self, name):
        return self.ask_apply_multi_req(config.pixel_req_canvas, name)

    def downscale_frames(self, factor):
        """Shrink every loaded frame (and its layers) for a scaled import."""
        if factor <= 1 or not self.frame:
            return
        for frame in self.frame:
            if frame.image is not None:
                frame.image = libs.picio.downscale_pic(frame.image, factor)
            if frame.layers is not None:
                for layer in list(frame.layers.layers.values()):
                    if isinstance(layer.image, pygame.Surface):
                        layer.image = libs.picio.downscale_pic(layer.image, factor)
                canvas = frame.layers.get("canvas")
                if canvas is not None and isinstance(canvas.image, pygame.Surface):
                    frame.image = canvas.image
        config.pixel_canvas = self.frame[0].image

    def scaled_save_config(self, factor):
        """Return a detached config whose frames are scaled for export."""
        save_config = copy.copy(config)
        save_config.anim = Animation()
        frames = []
        for frame in self.frame:
            if frame.layers is not None:
                src = frame.layers.get_flattened(exclude=["R"])
            else:
                src = frame.image
            if src is None:
                continue
            w, h = src.get_size()
            scaled = save_config._resize_surface(src, w*factor, h*factor, True)
            layers = save_config.new_layer_stack(scaled)
            # Flattening this stack must use the scaled page size, not the
            # live document's config (see LayerStack.get_page_size).
            layers.config = save_config
            newframe = Frame(scaled, delay=frame.delay, pal=frame.pal,
                             truepal=frame.truepal, is_pal_key=frame.is_pal_key,
                             layers=layers)
            newframe.loadpal = list(frame.loadpal)
            frames.append(newframe)
        if not frames:
            return save_config
        save_config.anim.frame = frames
        save_config.anim.num_frames = len(frames)
        save_config.anim.curr_frame = min(self.curr_frame, len(frames))
        save_config.anim.frame_rate = self.frame_rate
        save_config.anim.global_palette = self.global_palette
        save_config.pixel_canvas = frames[0].image
        save_config.layers = frames[0].layers
        save_config.pixel_width, save_config.pixel_height = frames[0].image.get_size()
        save_config.screen_width = save_config.pixel_width
        save_config.screen_height = save_config.pixel_height
        save_config.symm_center = (save_config.pixel_width // 2,
                                   save_config.pixel_height // 2)
        sm = copy.copy(config.sm)
        sm.x = save_config.pixel_width
        sm.y = save_config.pixel_height
        sm.max_x = save_config.pixel_width
        sm.max_y = save_config.pixel_height
        save_config.sm = sm
        return save_config

    def render_cycle(self, scale=1, num_frames=None, delay=None, ask=True):
        """Replace the current animation with one rendered from color cycling.

        Every frame keeps the picture's global palette; the cycling is baked
        into the frame's pixel indices instead.  ``ask`` shows the frame/delay
        requestor first.
        """
        # Start from the original palette and stop the live cycling timers so
        # they can't rotate config.pal underneath the rendered frames.
        config.stop_cycling()
        plan = cyclerender.compute_cycle_plan(config)
        if not plan["ranges"]:
            raise ValueError("No active color ranges to render")
        if ask:
            result = cyclerender.cycle_settings_req(config.pixel_req_canvas, config, plan)
            if result is None:
                return False
            num_frames, delay, scale = result

        new_anim = build_cycle_animation(config, scale, num_frames, delay)
        self.frame = new_anim.frame
        self.num_frames = new_anim.num_frames
        self.curr_frame = 1
        self.curr_frame_bak = 1
        self.frame_rate = new_anim.frame_rate
        self.global_palette = new_anim.global_palette
        self.playing = False
        self.play_loop = False
        self.play_ping_pong = False
        self.play_reverse = False
        self.currdir = 0
        self.repeat = False
        self.frame_bookmark = -1
        self.iter_frames = []

        w, h = self.frame[0].image.get_size()
        config.pixel_width, config.pixel_height = w, h
        config.screen_width, config.screen_height = w, h
        config.pixel_canvas = self.frame[0].image
        config.layers = self.frame[0].layers
        config.initialize_surfaces()
        self.show_curr_frame()
        return True

    def open_file(self):
        global progress_req
        config.stop_cycling()
        filename, scale = file_req(config.pixel_req_canvas, "Open Animation", "Open", config.filepath, config.filename, scale=True, scale_extensions=ANIM_SCALE_EXTENSIONS)
        if filename != (()) and filename != "":
            progress_req = open_progress_req(config.pixel_req_canvas, "Loading...")
            try:
                config.pixel_canvas = libs.picio.load_pic(filename, config, status_func=load_progress_anim, is_anim=True)
                if scale > 1:
                    # load_pic() replaces config.anim when another animation
                    # is already open, so scale the animation it just loaded.
                    config.anim.downscale_frames(scale)
                    w, h = config.pixel_canvas.get_size()
                    sm = config.display_info.match_resolution(w, h)
                    if sm is not None:
                        config.display_mode = sm.mode_id
                config.bgcolor = 0
                config.color = 1
                close_progress_req(progress_req)
                config.truepal = list(config.pal)
                config.pal = config.unique_palette(config.pal)
                config.layers_loaded = True
                config.initialize_surfaces()
                config.filepath = os.path.dirname(filename)
                config.filename = filename
                config.modified_count = 0
                config.anim.show_curr_frame()
            except Exception as ex:
                close_progress_req(progress_req)
                io_error_anim_req("Load Error", "Unable to open anim:\n%s\n%s", filename, str(ex))

    def import_frames(self):
        global progress_req
        config.stop_cycling()
        filename, scale = file_req(config.pixel_req_canvas, "Import Frames", "Open", config.filepath, config.filename, scale=True)
        if filename != (()) and filename != "":
            config.stencil.clear()
            config.stencil.free()
            progress_req = open_progress_req(config.pixel_req_canvas, "Loading...")
            try:
                config.pixel_canvas = libs.picio.load_pic(filename, config, status_func=load_progress_anim, import_frames=True)
                if scale > 1:
                    config.anim.downscale_frames(scale)
                    w, h = config.pixel_canvas.get_size()
                    sm = config.display_info.match_resolution(w, h)
                    if sm is not None:
                        config.display_mode = sm.mode_id
                config.bgcolor = 0
                config.color = 1
                close_progress_req(progress_req)
                config.truepal = list(config.pal)
                config.pal = config.unique_palette(config.pal)
                config.layers_loaded = True
                config.initialize_surfaces()
                config.filepath = os.path.dirname(filename)
                config.filename = filename
                config.modified_count = 0
                config.anim.show_curr_frame()
            except Exception as ex:
                close_progress_req(progress_req)
                io_error_anim_req("Load Error", "Unable to import frames:\n%s\n%s", filename, str(ex))

    def export_frames(self):
        global progress_req
        config.stop_cycling()
        config.stencil.enable = False
        filename, scale = file_req(config.pixel_req_canvas, "Export Frames", "Save", config.filepath, config.filename, filetype_list=libs.menus.pic_filetype_list, scale=True)
        if filename != (()) and filename != "":
            progress_req = open_progress_req(config.pixel_req_canvas, "Saving...")
            matches = re.fullmatch(r"^(.*?)([0-9]*)\.([^.]+)$", filename)
            file_root = matches[1]
            file_ext = matches[3]

            self.first_frame()
            self.show_curr_frame(doAction=False)

            error = ""
            try:
                for i in range(0, self.num_frames):
                    load_progress_anim(self.curr_frame / self.num_frames)
                    frame_filename = file_root + ("%04d"%i) + "." + file_ext
                    frame_config = copy.copy(config)
                    canvas = config.layers.get_flattened(exclude=["R"])
                    if scale > 1:
                        w, h = canvas.get_size()
                        canvas = frame_config._resize_surface(canvas, w*scale, h*scale, True)
                        frame_config.pixel_width = w*scale
                        frame_config.pixel_height = h*scale
                        frame_config.screen_width = w*scale
                        frame_config.screen_height = h*scale
                    frame_config.pixel_canvas = canvas
                    libs.picio.save_pic(frame_filename, frame_config)
                    self.next_frame()
                    self.show_curr_frame(doAction=False)
            except Exception as ex:
                error = str(ex)

            close_progress_req(progress_req)
            if len(error) > 0:
                io_error_anim_req("Save Error", "Unable to save frame:\n%s\n%s", frame_filename, error)

    def save_file(self):
        global progress_req
        config.stop_cycling()
        config.stencil.enable = False
        self.save_curr_frame()
        filename, scale = file_req(config.pixel_req_canvas, "Save Animation", "Save", config.filepath, config.filename, filetype_list=anim_filetype_list, scale=True, scale_extensions=ANIM_SCALE_EXTENSIONS)
        if filename != (()) and filename != "":
            progress_req = open_progress_req(config.pixel_req_canvas, "Saving...")
            try:
                save_config = self.scaled_save_config(scale) if scale > 1 else config
                libs.picio.save_anim(filename, save_config, status_func=load_progress_anim, overwrite=True)

                close_progress_req(progress_req)
                config.filepath = os.path.dirname(filename)
                config.filename = filename
                config.modified_count = 0
                config.anim.show_curr_frame()
            except Exception as ex:
                close_progress_req(progress_req)
                io_error_anim_req("Save Error", "Unable to save anim:\n%s\n%s", filename, str(ex))

    def handle_events(self, event):
        if event.type == KEYDOWN:
            if not event.mod & KMOD_SHIFT and not event.mod & KMOD_CTRL:
                if event.key == K_1:
                    self.prev_frame()
                elif event.key == K_2:
                    self.next_frame()
                elif event.key == K_3:
                    self.ask_frame()
                elif event.key == K_4:
                    self.play(loop=True)
                elif event.key == K_5:
                    self.play()
                elif event.key == K_6:
                    self.play(ping_pong=True)
                elif event.key == K_7:
                    config.brush.prev_frame()
                elif event.key == K_8:
                    config.brush.next_frame()
                elif self.playing and (event.key == K_ESCAPE or event.key == K_SPACE):
                    self.play(stop=True)
                elif event.key == K_PAGEUP:
                    self.prev_frame()
                elif event.key == K_PAGEDOWN:
                    self.next_frame()
            elif event.mod & KMOD_SHIFT and not event.mod & KMOD_CTRL:
                if event.key == K_1:
                    self.first_frame()
                elif event.key == K_2:
                    self.last_frame()
                elif event.key == K_3:
                    self.remember_frame()
                elif event.key == K_4:
                    self.play(loop=True, reverse=True)
                elif event.key == K_5:
                    self.play(reverse=True)
                elif event.key == K_6:
                    self.play(ping_pong=True)
                elif event.key == K_7:
                    config.brush.first_frame()
                elif event.key == K_8:
                    config.brush.last_frame()
            elif not event.mod & KMOD_SHIFT and event.mod & KMOD_CTRL:
                if event.key == K_HOME:
                    self.first_frame()
                elif event.key == K_END:
                    self.last_frame()
        elif event.type == config.TOOLEVENT:
            if self.playing:
                if self.currdir > 0:
                    self.next_frame()
                elif self.currdir < 0:
                    self.prev_frame()
                if self.play_ping_pong:
                    if (self.currdir > 0 and self.curr_frame == self.num_frames) or \
                       (self.currdir < 0 and self.curr_frame == 1):
                        self.currdir = -self.currdir
                if not self.play_ping_pong and not self.play_loop and (\
                   (not self.play_reverse and self.curr_frame == self.num_frames) or \
                   (self.play_reverse and self.curr_frame == 1)):
                    self.play(stop=True)
                else:
                    pygame.time.set_timer(config.TOOLEVENT, config.anim.frame[self.curr_frame-1].delay * 1000 // 60)

    def process_animtoolbar_events(self, mta_list, event):
        for ge in mta_list:
            if ge.gadget.id == "frameslider":
                self.save_curr_frame()
                self.curr_frame = ge.gadget.value + 1
                self.show_curr_frame()
            elif ge.gadget.id == "framecount":
                if ge.type == ge.TYPE_GADGETDOWN:
                    self.ask_frame()
            elif ge.gadget.id == "prev":
                if self.playing:
                    self.currdir = -1
                else:
                    pygame.time.set_timer(config.TOOLEVENT, 500)
                    self.repeat = True
            elif ge.gadget.id == "next":
                if self.playing:
                    self.currdir = 1
                else:
                    pygame.time.set_timer(config.TOOLEVENT, 500)
                    self.repeat = True
            elif ge.gadget.id == "play":
                if ge.gadget.state == 0:
                    self.playing = False
                else:
                    self.playing = True
                    pygame.time.set_timer(config.TOOLEVENT, config.anim.frame[self.curr_frame-1].delay * 1000 // 60)
        if len(mta_list) == 0 and event.type == config.TOOLEVENT:
            if config.animtoolbar.tool_id("prev").state == 1:
                self.prev_frame()
                pygame.time.set_timer(config.TOOLEVENT, 50)
            elif config.animtoolbar.tool_id("next").state == 1:
                self.next_frame()
                pygame.time.set_timer(config.TOOLEVENT, 50)
            elif self.repeat:
                pygame.time.set_timer(config.TOOLEVENT, TIMEROFF)
                self.repeat = False

    def num_req(self, screen, title, prompt, default_num=""):
        # save previous requestor
        prr = config.pixel_req_rect
        prc = config.pixel_req_canvas.copy()
        oldcursor = config.cursor.shape
        config.cursor.shape = config.cursor.NORMAL

        req = str2req(title, """

   %s: _____@@@

[Cancel][OK]
"""%(prompt), "@", mouse_pixel_mapper=config.get_mouse_pixel_pos, font=config.font)
        req.center(screen)
        config.pixel_req_rect = req.get_screen_rect()

        colno = len(prompt) + 5
        numg = req.gadget_id(str(colno)+"_1")
        numg.numonly = True
        numg.value = str(default_num)
        numg.state = 1
        numg.pos = len(numg.value)

        req.draw(screen)
        config.recompose()

        running = 1
        retval = None
        while running:
            event = config.xevent.wait()
            gevents = req.process_event(screen, event)

            if event.type == KEYDOWN:
                if event.key == K_ESCAPE:
                    running = 0 
                elif event.key == K_RETURN:
                    if not req.has_error():
                        if int(numg.value) >= 1:
                            retval = int(numg.value)
                            running = 0

            for ge in gevents:
                if ge.gadget.type == Gadget.TYPE_BOOL:
                    if ge.gadget.label == "OK" and not req.has_error():
                        if int(numg.value) >= 1:
                            retval = int(numg.value)
                            running = 0
                    elif ge.gadget.label == "Cancel":
                        running = 0 

            if not config.xevent.peek((KEYDOWN, KEYUP, MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION, VIDEORESIZE)):
                req.draw(screen)
                config.recompose()

        # restore previous requestor
        config.pixel_req_rect = prr
        config.pixel_req_canvas = prc
        config.cursor.shape = oldcursor

        config.recompose()

        return retval

    def num_frames_req(self, screen):
        answer = self.num_req(screen, "Set Frame Count", "Count", self.num_frames)
        if answer != None:
            self.set_frame_count(answer)

        return

    def ask_frame_req(self, screen):
        answer = self.num_req(screen, "Go To Frame", "Frame", self.curr_frame)
        if answer != None:
            self.save_curr_frame()
            self.curr_frame = answer
            self.frame_bookmark = self.curr_frame
            self.show_curr_frame()

        return

    def get_pal_keys(self, list_itemsg, animframe):
        curr_pal_index = 0
        palkeyframes = []
        frame_work = []
        for i in range(0,config.anim.num_frames):
            f = animframe[i]
            frame_work.append(Frame(None, pal=f.pal, truepal=f.truepal, is_pal_key=f.is_pal_key))
            if f.is_pal_key:
                palkeyframes.append("%5d" % (i+1))
                if i+1 == self.curr_frame:
                    curr_pal_index = len(palkeyframes)-1
            elif i+1 == self.curr_frame:
                palkeyframes.append("%5d" % (i+1))
                curr_pal_index = len(palkeyframes)-1
        list_itemsg.items = palkeyframes
        list_itemsg.top_item = 0
        list_itemsg.value = curr_pal_index
        list_itemsg.frame_work = frame_work
        list_itemsg.need_redraw = True

    def remap_frame_palette(self, frame, new_pal):
        """Remap every image owned by a frame from its old palette to new_pal.

        Frames are drawn from their layer stacks, so replacing only
        frame.image (as the old code did) left the visible canvas using the
        old palette indices.  Remap the layer images as well and keep
        frame.image pointed at the canvas pixel data the editor uses.
        """
        old_pal = frame.pal
        if frame.layers is not None:
            for name in frame.layers.names():
                layer = frame.layers.get(name)
                if layer is None or not isinstance(layer.image, pygame.Surface):
                    continue
                keep_zero = layer.kind == "user"
                layer.image = remap_surface_to_palette(
                    layer.image, old_pal, new_pal, keep_zero)

        canvas = frame.layers.get("canvas") if frame.layers is not None else None
        if canvas is not None and isinstance(canvas.image, pygame.Surface):
            frame.image = canvas.image
        elif frame.image is not None:
            frame.image = remap_surface_to_palette(frame.image, old_pal, new_pal)

    def apply_pal_keyframes(self, frame_work, remap=True):
        """Commit the palettes edited by the Color Keyframes requestor."""
        num_key_frames = 0
        for i, af in enumerate(config.anim.frame):
            fw = frame_work[i]
            if fw.is_pal_key:
                num_key_frames += 1
            if remap and fw.pal != af.pal:
                self.remap_frame_palette(af, fw.pal)
            else:
                pal = _surface_palette(fw.pal)
                if af.image is not None:
                    af.image.set_palette(pal)
                if af.layers is not None:
                    af.layers.set_palette(pal)
            af.pal = fw.pal
            af.truepal = fw.truepal
            af.is_pal_key = fw.is_pal_key
        config.anim.global_palette = num_key_frames == 1

    def pal_keyframe_list_req(self, screen):
        req = str2req("Color Keyframes", """
Frame Colors
############################^^
############################@@
############################@@
############################@@
############################@@
############################@@
############################@@
############################@@
############################@@
############################^^
[Copy][Delete][Global] [Remap]
[Cancel][Undo][OK]
""", "#^@", mouse_pixel_mapper=config.get_mouse_pixel_pos, custom_gadget_type=PalKeyListGadget, font=config.font)
        req.center(screen)
        config.pixel_req_rect = req.get_screen_rect()
        self.save_curr_frame()

        MODE_NORMAL = 0
        MODE_COPY = 1
        mode = MODE_NORMAL

        #list items
        list_itemsg = req.gadget_id("0_1")
        self.get_pal_keys(list_itemsg, config.anim.frame)

        #list up/down arrows
        list_upg = req.gadget_id("28_1")
        list_upg.value = -1
        list_downg = req.gadget_id("28_10")
        list_downg.value = 1

        #list slider
        list_sliderg = req.gadget_id("28_2")
        list_sliderg.value = list_itemsg.top_item

        #all list item gadgets
        listg_list = [list_itemsg, list_upg, list_downg, list_sliderg]
        list_itemsg.listgadgets = listg_list
        list_upg.listgadgets = listg_list
        list_downg.listgadgets = listg_list
        list_sliderg.listgadgets = listg_list

        #remap toggle
        remapg = req.gadget_id("23_11")
        remap = True
        remapg.state = 1

        req.draw(screen)
        config.recompose()

        copy_from_framei = 0
        running = 1
        while running:
            event = config.xevent.wait()
            gevents = req.process_event(screen, event)

            if event.type == KEYDOWN and event.key == K_ESCAPE:
                running = 0

            for ge in gevents:
                if ge.gadget == list_itemsg:
                    if mode == MODE_COPY:
                        mode = MODE_NORMAL
                        listi = list_itemsg.value
                        framei = int(list_itemsg.items[listi])-1
                        frame_work = list_itemsg.frame_work
                        if framei != copy_from_framei:
                            #Copy palette from previously selected palette
                            pal = frame_work[copy_from_framei].pal
                            truepal = frame_work[copy_from_framei].truepal
                            i = framei
                            frame_work[i].is_pal_key = True
                            frame_work[i].pal = list(pal)
                            frame_work[i].truepal = list(truepal)
                            i += 1
                            while i < len(frame_work) and \
                              not frame_work[i].is_pal_key:
                                frame_work[i].pal = list(pal)
                                frame_work[i].truepal = list(truepal)
                                i += 1
                            #Refresh list
                            self.get_pal_keys(list_itemsg, list_itemsg.frame_work)

                if ge.gadget.type == Gadget.TYPE_BOOL:
                    listi = list_itemsg.value
                    framei = int(list_itemsg.items[listi])-1
                    frame_work = list_itemsg.frame_work

                    if ge.gadget.label == "OK":
                        #copy frame_work palettes into frame
                        self.apply_pal_keyframes(frame_work, remap)
                        running = 0
                    elif ge.gadget.label == "Cancel":
                        running = 0
                    elif ge.gadget.label == "Undo":
                        self.get_pal_keys(list_itemsg, config.anim.frame)
                    elif ge.gadget.label == "Remap":
                        remap = (remap+1) % 2
                    elif ge.gadget.label == "Copy":
                        mode = MODE_COPY
                        copy_from_framei = int(list_itemsg.items[listi])-1
                    elif ge.gadget.label == "Delete":
                        if list_itemsg.value != 0 and \
                           frame_work[framei].is_pal_key:
                            #Copy palette from previous key palette
                            frame_work[framei].is_pal_key = False
                            pal = frame_work[framei-1].pal
                            truepal = frame_work[framei-1].truepal
                            i = framei
                            while i < len(frame_work) and \
                              not frame_work[i].is_pal_key:
                                frame_work[i].pal = list(pal)
                                frame_work[i].truepal = list(truepal)
                                i += 1
                            #Manipulate list
                            list_itemsg.items.pop(listi)
                            if listi >= len(list_itemsg.items):
                                list_itemsg.value -= 1
                            list_itemsg.need_redraw = True
                    elif ge.gadget.label == "Global":
                        framei = int(list_itemsg.items[listi])-1
                        frame_work = list_itemsg.frame_work
                        #Copy palette from selected palette
                        pal = frame_work[framei].pal
                        truepal = frame_work[framei].truepal
                        for i in range(0,config.anim.num_frames):
                            frame_work[i].is_pal_key = False
                            frame_work[i].pal = list(pal)
                            frame_work[i].truepal = list(truepal)
                        frame_work[0].is_pal_key = True
                        #Refresh list
                        self.get_pal_keys(list_itemsg, list_itemsg.frame_work)

            if mode == MODE_NORMAL:
                config.cursor.shape = config.cursor.NORMAL
            elif mode == MODE_COPY:
                config.cursor.shape = config.cursor.NORMALTO

            if remap:
                remapg.state = 1

            if not config.xevent.peek((KEYDOWN, KEYUP, MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION, VIDEORESIZE)):
                req.draw(screen)
                config.recompose()

        config.pixel_req_rect = None
        self.show_curr_frame()

        return

    def in_anim_range(self, frame):
        return frame in range(1,self.num_frames+1)

    def get_list_from_range(self, str):
        result = []
        try:
            #Parse string for ranges
            for part in str.split(','):
                if '-' in part:
                    a, b = part.split('-')
                    a, b = int(a), int(b)
                    if self.in_anim_range(a) and self.in_anim_range(b):
                        result.extend(range(a, b + 1))
                    else:
                        return []
                else:
                    a = int(part)
                    if self.in_anim_range(a):
                        result.append(a)
                    else:
                        return []
            #Make list unique
            result = sorted(set(result))
        except:
            result = []

        return result

    def ask_apply_multi_req(self, screen, name):
        req = str2req("Apply to Multiple Frames", """
%s
[All Frames] [Current Frame]

Frames: ___________________

[Cancel][OK]
"""%(name), "@", mouse_pixel_mapper=config.get_mouse_pixel_pos, font=config.font)
        req.center(screen)
        config.pixel_req_rect = req.get_screen_rect()

        frameg = req.gadget_id("8_3")
        frameg.value = "1-" + str(self.num_frames)

        req.draw(screen)
        config.recompose()

        running = 1
        result = []
        while running:
            event = config.xevent.wait()
            gevents = req.process_event(screen, event)

            if event.type == KEYDOWN and event.key == K_ESCAPE:
                running = 0 

            for ge in gevents:
                if ge.gadget.type == Gadget.TYPE_BOOL:
                    if ge.gadget.label == "All Frames":
                        frameg.value = "1-" + str(self.num_frames)
                        frameg.need_redraw = True
                    elif ge.gadget.label == "Current Frame":
                        frameg.value = str(self.curr_frame)
                        frameg.need_redraw = True
                    elif ge.gadget.label == "OK" and not req.has_error():
                        result = self.get_list_from_range(frameg.value)
                        running = 0
                    elif ge.gadget.label == "Cancel":
                        running = 0 
                elif ge.gadget.type == Gadget.TYPE_STRING:
                    if len(self.get_list_from_range(frameg.value)) == 0:
                        frameg.error = True
                        frameg.need_redraw = True
                    elif frameg.error:
                        frameg.error = False
                        frameg.need_redraw = True

            if not config.xevent.peek((KEYDOWN, KEYUP, MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION, VIDEORESIZE)):
                req.draw(screen)
                config.recompose()

        config.pixel_req_rect = None
        config.recompose()

        return result


    def format_fps(self, delay):
        fps_str = "  0"
        if delay > 60:
            fps_str = ("%1.2f" % (60 / delay))[-3:]
        elif delay != 0:
            fps_str = "%3d" % (60 // delay)
        return fps_str

    def format_delay(self, delay):
        delay_str = "%4d" % delay
        return delay_str

    def format_range(self, low, high):
        if low == high:
            range_str = "%4d" % (low)
        else:
            range_str = "%4d-%d" % (low, high)
        range_str = range_str + " "*9
        range_str = range_str[:9]
        return range_str

    def get_fps_list(self, list_itemsg, delay_list):
        fps_list = []
        starti = 1
        last_delay = delay_list[0]
        for i in range(len(delay_list)):
            if delay_list[i] != last_delay:
                fps_str = self.format_fps(last_delay)
                delay_str = self.format_delay(last_delay)
                range_str = self.format_range(starti, i)
                fps_list.append("%s %s %s" % (fps_str, delay_str, range_str))
                starti = i+1
                last_delay = delay_list[i]

        if starti <= config.anim.num_frames:
            i = config.anim.num_frames
            fps_str = self.format_fps(delay_list[i-1])
            delay_str = self.format_delay(delay_list[i-1])
            range_str = self.format_range(starti, i)
            fps_list.append("%s %s %s" % (fps_str, delay_str, range_str))

        list_itemsg.items = fps_list
        list_itemsg.top_item = 0
        list_itemsg.value = 0
        list_itemsg.need_redraw = True

    def fps_list_req(self, screen):
        req = str2req("Set Animation Rate", """
    Delay Frame
FPS 1/60s Range
###################^^ FPS:_____
###################@@ Delay:_____
###################@@ [All Frames]
###################@@ [This Frame]
###################@@ ___________
###################@@
###################@@ [Update]
###################@@
###################@@
###################^^
[Cancel][Undo][OK]
""", "#^@", mouse_pixel_mapper=config.get_mouse_pixel_pos, custom_gadget_type=ListGadget, font=config.font)
        req.center(screen)
        config.pixel_req_rect = req.get_screen_rect()

        #list items
        list_itemsg = req.gadget_id("0_2")
        delay_list = []
        for i in range(config.anim.num_frames):
            delay_list.append(config.anim.frame[i].delay)
        self.get_fps_list(list_itemsg, delay_list)

        #list up/down arrows
        list_upg = req.gadget_id("19_2")
        list_upg.value = -1
        list_downg = req.gadget_id("19_11")
        list_downg.value = 1

        #list slider
        list_sliderg = req.gadget_id("19_3")
        list_sliderg.value = list_itemsg.top_item

        #all list item gadgets
        listg_list = [list_itemsg, list_upg, list_downg, list_sliderg]
        list_itemsg.listgadgets = listg_list
        list_upg.listgadgets = listg_list
        list_downg.listgadgets = listg_list
        list_sliderg.listgadgets = listg_list

        items = list_itemsg.items[0].split()

        #Frames Per Second
        fpsg = req.gadget_id("26_2")
        fpsg.value = items[0]
        fpsg.numonly = True
        fpsg.need_redraw = True

        #Delay (1/60s)
        delayg = req.gadget_id("28_3")
        delayg.value = items[1]
        delayg.numonly = True
        delayg.need_redraw = True

        #Frame Range
        frangeg = req.gadget_id("22_6")
        frangeg.value = items[2]
        frangeg.maxvalue = 20
        frangeg.need_redraw = True

        req.draw(screen)
        config.recompose()

        running = 1
        refresh_fields = False
        while running:
            event = config.xevent.wait()
            gevents = req.process_event(screen, event)

            if event.type == KEYDOWN:
                if event.key == K_ESCAPE:
                    running = 0
                elif event.key in [K_UP, K_DOWN]:
                    refresh_fields = True

            for ge in gevents:
                if ge.gadget == list_itemsg:
                    refresh_fields = True

                if ge.gadget == fpsg:
                    if re.fullmatch(r'^\d*\.?\d+$', fpsg.value) and \
                       float(fpsg.value) > 0:
                        delayg.value = str(int(60 / float(fpsg.value)))
                        delayg.need_redraw = True
                elif ge.gadget == delayg:
                    if re.fullmatch(r'^\d+$', delayg.value) and \
                       int(delayg.value) != 0:
                        fpsg.value = self.format_fps(int(delayg.value)).strip()
                        fpsg.need_redraw = True
                elif ge.gadget.type == Gadget.TYPE_BOOL:
                    listi = list_itemsg.value

                    if ge.gadget.label == "OK" and not req.has_error():
                        for i in range(config.anim.num_frames):
                            config.anim.frame[i].delay = delay_list[i]
                        running = 0
                    elif ge.gadget.label == "Cancel":
                        running = 0
                    elif ge.gadget.label == "Undo":
                        delay_list = []
                        for i in range(config.anim.num_frames):
                            delay_list.append(config.anim.frame[i].delay)
                        self.get_fps_list(list_itemsg, delay_list)
                        refresh_fields = True
                    elif ge.gadget.label == "All Frames":
                        frangeg.value = "1-" + str(config.anim.num_frames)
                        frangeg.need_redraw = True
                    elif ge.gadget.label == "This Frame":
                        frangeg.value = str(config.anim.curr_frame)
                        frangeg.need_redraw = True
                    elif ge.gadget.label == "Update" and not req.has_error():
                        if int(delayg.value) > 0:
                            set_range = self.get_list_from_range(frangeg.value)
                            for frameno in set_range:
                                delay_list[frameno-1] = int(delayg.value)
                            self.get_fps_list(list_itemsg, delay_list)
                            refresh_fields = True

            if refresh_fields:
                listi = list_itemsg.value
                items = list_itemsg.items[listi].split()
                fpsg.value = items[0]
                fpsg.need_redraw = True
                delayg.value = items[1]
                delayg.need_redraw = True
                frangeg.value = items[2]
                frangeg.need_redraw = True
                refresh_fields = False

            if not config.xevent.peek((KEYDOWN, KEYUP, MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION, VIDEORESIZE)):
                req.draw(screen)
                config.recompose()

        config.pixel_req_rect = None
        self.show_curr_frame()

        return

