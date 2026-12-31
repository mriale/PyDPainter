#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4

import os
import sys
import contextlib
with contextlib.redirect_stdout(None):
    import pygame
    from pygame.locals import *

from libs.menubar import *
from libs.menureq import *
from libs.gadget import *
from libs.picio import *
from libs.stencil import *
from libs.layer import LayerStack
from libs.layertools import DoAddLayer, DoDelLayer, DoClone, DoMerge, DoMoveLayer

config = None

pic_filetype_list = np.array([
["IFF", "Amiga IFF image"],
["ILBM","Amiga IFF image"],
["LBM", "PC IFF PBM image"],
["GIF", "GIF image"],
["BMP", "Windows BMP image"],
["JPG", "JPEG image (lossy)"],
["JPEG","JPEG image (lossy)"],
["PNG", "PNG image"],
["ORA", "OpenRaster layered image"],
["TGA", "Targa image"],
])

class MenuAction(Action):
    def toolHide(self):
        if config.toolbar.tool_id(config.tool_selected) != None and \
           config.toolbar.tool_id(config.tool_selected).action != None:
            config.toolbar.tool_id(config.tool_selected).action.hide()

class MenuActionMulti(MenuAction):
    def get_name(self):
        return ""

    def is_ask_multi(self):
        return True

    def selected(self, attrs):
        if config.anim.num_frames > 1:
            if self.is_ask_multi():
                frame_range = config.anim.ask_apply_multi(self.get_name())
            else:
                frame_range = range(1, config.anim.num_frames + 1)
            curr_frame_bak = config.anim.curr_frame
            for frame_no in frame_range:
                config.anim.save_curr_frame()
                config.anim.curr_frame = frame_no
                config.anim.show_curr_frame(doAction=False)
                self.selectedMulti(attrs)
                config.save_undo()
            config.anim.save_curr_frame()
            config.anim.curr_frame = curr_frame_bak
            config.anim.show_curr_frame(doAction=False)
        else:
            self.selectedMulti(attrs)
        config.save_undo()
        config.doKeyAction()

class MenuActionBrush(MenuAction):
    def preSelected(self, attrs):
        pass

    def selected(self, attrs):
        self.preSelected(attrs)
        if len(config.brush.frame) > 1:
            for frame_no in config.brush:
                self.selectedMulti(attrs)
        else:
            self.selectedMulti(attrs)
        self.postSelected(attrs)
        config.doKeyAction()

    def postSelected(self, attrs):
        pass

class DoDummy(MenuAction):
    def selected(self, attrs):
        pass

class DoNew(MenuAction):
    def selected(self, attrs):
        config.pick_canvas = None
        config.menubar.menu_id("effect").menu_id("background").menu_id("free").action.selected("")
        prev_layers_loaded = config.layers_loaded
        config.layers_loaded = True
        if screen_format_req(config.pixel_req_canvas,new_clicked=True):
            config.modified_count = 0
            config.filename = ""
            config.anim.__init__()
        else:
            config.layers_loaded = prev_layers_loaded

def io_error_req(title, message, filename, *args):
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
def load_progress(percent):
    global prev_time

    curr_time = pygame.time.get_ticks()
    if curr_time - prev_time > 33:
        prev_time = curr_time
        update_progress_req(progress_req, config.pixel_req_canvas, percent)

class DoOpen(MenuAction):
    def selected(self, attrs):
        global progress_req
        config.stop_cycling()
        config.clear_pixel_draw_canvas()
        config.pick_canvas = None
        filename, scale = file_req(config.pixel_req_canvas, "Open Picture", "Open", config.filepath, config.filename, scale=True)
        if filename != (()) and filename != "":
            progress_req = open_progress_req(config.pixel_req_canvas, "Loading...")
            try:
                config.pixel_canvas = load_pic(filename, config, status_func=load_progress)
                if scale > 1:
                    config.pixel_canvas = downscale_pic(config.pixel_canvas, scale)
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
            except Exception as ex:
                close_progress_req(progress_req)
                io_error_req("Load Error", "Unable to open image:\n%s\n%s", filename, str(ex))
        config.doKeyAction()

class DoSave(MenuAction):
    def selected(self, attrs):
        config.stop_cycling()
        config.pick_canvas = None
        config.clear_pixel_draw_canvas()
        filename = config.filename
        scale = 1
        cycle_gif = False
        if filename == "":
            filename, scale, cycle_gif = file_req(config.pixel_req_canvas, "Save Picture", "Save", config.filepath, config.filename, filetype_list=pic_filetype_list, scale=True, cycle=True)
        if filename != (()) and filename != "":
            try:
                if cycle_gif:
                    if not filename.lower().endswith(".gif"):
                        filename = os.path.splitext(filename)[0] + ".gif"
                    if save_cycle_gif(filename, scale):
                        config.filename = filename
                        config.modified_count = 0
                elif filename.lower().endswith(".ora"):
                    save_pic(filename, config)
                else:
                    merge_config = copy.copy(config)
                    merge_config.pixel_canvas = config.layers.get_flattened(exclude=["R"])
                    if scale > 1:
                        w, h = merge_config.pixel_canvas.get_size()
                        merge_config.pixel_canvas = merge_config._resize_surface(
                            merge_config.pixel_canvas, w*scale, h*scale, True)
                        merge_config.pixel_width = w*scale
                        merge_config.pixel_height = h*scale
                        merge_config.screen_width = w*scale
                        merge_config.screen_height = h*scale
                    save_pic(filename, merge_config)
                config.filename = filename
                config.modified_count = 0
            except Exception as ex:
                io_error_req("Save Error", "Unable to save image:\n%s\n%s", filename, str(ex))
        config.doKeyAction()

class DoSaveAs(MenuAction):
    def selected(self, attrs):
        config.stop_cycling()
        config.pick_canvas = None
        config.clear_pixel_draw_canvas()
        filename, scale, cycle_gif = file_req(config.pixel_req_canvas, "Save Picture", "Save", config.filepath, config.filename, filetype_list=pic_filetype_list, scale=True, cycle=True)
        if filename != (()) and filename != "":
            try:
                if cycle_gif:
                    if not filename.lower().endswith(".gif"):
                        filename = os.path.splitext(filename)[0] + ".gif"
                    if save_cycle_gif(filename, scale):
                        config.filename = filename
                        config.modified_count = 0
                elif filename.lower().endswith(".ora"):
                    save_pic(filename, config, overwrite=True)
                else:
                    merge_config = copy.copy(config)
                    merge_config.pixel_canvas = config.layers.get_flattened(exclude=["R"])
                    if scale > 1:
                        w, h = merge_config.pixel_canvas.get_size()
                        merge_config.pixel_canvas = merge_config._resize_surface(
                            merge_config.pixel_canvas, w*scale, h*scale, True)
                        merge_config.pixel_width = w*scale
                        merge_config.pixel_height = h*scale
                        merge_config.screen_width = w*scale
                        merge_config.screen_height = h*scale
                    save_pic(filename, merge_config, overwrite=True)
            except Exception as ex:
                io_error_req("Save Error", "Unable to save image:\n%s\n%s", filename, str(ex))
                return
            config.filename = filename
            config.modified_count = 0

class DoRevert(MenuAction):
    def selected(self, attrs):
        global progress_req
        config.stop_cycling()
        config.pick_canvas = None
        filename = config.filename
        if filename != "":
            if config.modified_count >= 1:
                linelen = 33
                if len(filename) > linelen:
                    short_file = "..." + filename[-(linelen-3):]
                else:
                    short_file = filename
                answer = question_req(config.pixel_req_canvas,
                         "Unsaved Changes",
                         "Are you sure you want to revert\nto file:\n"+short_file,
                         ["Yes","No"],
                         [K_RETURN, K_ESCAPE])
                if answer == 1:
                    return
            else:
                return

            progress_req = open_progress_req(config.pixel_req_canvas, "Loading...")
            try:
                config.pixel_canvas = load_pic(filename, config, status_func=load_progress)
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
            except Exception as ex:
                close_progress_req(progress_req)
                io_error_req("Load Error", "Unable to open image:\n%s\n%s", filename, str(ex))

class DoPictureFlipX(MenuActionMulti):
    def get_name(self):
        return "Flip Horizontally"

    def selectedMulti(self, attrs):
        config.clear_pixel_draw_canvas()
        config.stencil.free()
        config.transform_layers(lambda img: pygame.transform.flip(img, True, False))

class DoPictureFlipY(MenuActionMulti):
    def get_name(self):
        return "Flip Vertically"

    def selectedMulti(self, attrs):
        config.clear_pixel_draw_canvas()
        config.stencil.free()
        config.transform_layers(lambda img: pygame.transform.flip(img, False, True))

class DoPalette(MenuAction):
    def selected(self, attrs):
        self.toolHide()
        palette_req(config.pixel_req_canvas)
        config.save_undo()
        config.doKeyAction()

def resizePalette(origpal, numcol):
    if len(origpal) < numcol:
        pal = list(origpal)
        defpal = config.get_default_palette(numcol)
        while len(pal) < numcol:
            pal.append(defpal[len(pal)])
    elif len(origpal) > numcol:
        pal = origpal[0:numcol]
    else:
        pal = origpal
    return pal

class DoPictureBrushPalette(MenuAction):
    def selected(self, attrs):
        if config.brush.pal != None:
            config.stop_cycling()
            truepal = resizePalette(config.brush.pal, config.NUM_COLORS)
            pal = config.quantize_palette(truepal, config.color_depth)
            config.pal = list(pal)
            config.truepal = list(truepal)
            config.set_all_palettes(pal, config.truepal)

class DoPictureRestorePalette(MenuAction):
    def selected(self, attrs):
        config.stop_cycling()
        pal = resizePalette(config.loadpal, config.NUM_COLORS)
        config.pal = list(pal)
        config.truepal = list(pal)
        config.set_all_palettes(pal, config.truepal)

class DoPictureDefaultPalette(MenuAction):
    def selected(self, attrs):
        config.stop_cycling()
        pal = config.get_default_palette(config.NUM_COLORS)
        config.pal = list(pal)
        config.truepal = list(pal)
        config.set_all_palettes(pal, config.truepal)

class DoCycle(MenuAction):
    def selected(self, attrs):
        if config.cycling:
            config.stop_cycling()
        else:
            config.start_cycling()

class DoPictureBG2FG(MenuActionMulti):
    def get_name(self):
        return "Copy BG to FG"

    def selectedMulti(self, attrs):
        config.stop_cycling()
        config.stencil.clear()
        config.stencil.free()
        #replace FG color with BG color
        surf_array = pygame.surfarray.pixels2d(config.pixel_canvas)
        bgcolor = config.bgcolor
        color = config.color
        tfarray = np.equal(surf_array, bgcolor)
        surf_array[tfarray] = color
        surf_array = None

class DoPictureBGxFG(MenuActionMulti):
    def get_name(self):
        return "Swap BG and FG"

    def selectedMulti(self, attrs):
        config.stop_cycling()
        config.stencil.clear()
        config.stencil.free()
        #swap FG color with BG color
        surf_array = pygame.surfarray.pixels2d(config.pixel_canvas)
        bgcolor = config.bgcolor
        color = config.color
        bgarray = np.equal(surf_array, bgcolor)
        fgarray = np.equal(surf_array, color)
        surf_array[bgarray] = color
        surf_array[fgarray] = bgcolor
        surf_array = None

class DoPictureRemap(MenuActionMulti):
    def get_name(self):
        return "Remap Palette"

    def selectedMulti(self, attrs):
        config.stop_cycling()
        config.stencil.clear()
        config.stencil.free()

        def remap(img):
            if img.get_bytesize() != 1:
                return img
            original = pygame.surfarray.array2d(img)
            img.set_palette(config.loadpal)
            rgb = pygame.Surface(img.get_size(), 0)
            rgb.blit(img, (0, 0))
            newimg = convert8(rgb, config.pal)
            arr = pygame.surfarray.pixels2d(newimg)
            try:
                arr[original == 0] = 0
            finally:
                del arr
            newimg.set_palette(config.pal)
            return newimg

        config.transform_layers(remap, kinds=("canvas", "user", "background"))
        config.set_all_palettes(config.pal)
        config.clear_undo()

def spare_frame(index=None):
    """Return (project, frame, stack) for a spare page."""
    if index is None:
        index = (config.proj_index + 1) % len(config.proj)
    proj = config.proj[index]
    if proj.anim is not None and len(proj.anim.frame) > 0:
        frame = proj.anim.frame[proj.anim.curr_frame-1]
        st = config.ensure_frame_layers(frame)
        return proj, frame, st
    if proj.layers is None:
        proj.layers = LayerStack(indicatorx=config.LAYER_INDICATORX)
    return proj, None, proj.layers

def spare_image(index=None):
    proj, frame, st = spare_frame(index)
    if st is not None and st.has_key("canvas"):
        return st.get_flattened(exclude=["R"])
    if proj.pixel_canvas is not None:
        return proj.pixel_canvas.copy()
    return None

class DoSpareSwap(MenuAction):
    def selected(self, attrs):
        config.clear_pixel_draw_canvas()

        #Back up current canvas
        config.anim.save_curr_frame()
        i = config.proj_index
        config.proj[i].pixel_canvas = config.pixel_canvas
        config.proj[i].filepath = config.filepath
        config.proj[i].filename = config.filename
        config.proj[i].modified_count = config.modified_count
        config.proj[i].anim = config.anim
        config.proj[i].layers = config.layers
        config.proj[i].stencil = config.stencil
        config.proj[i].indicators = config.menubar.indicators

        #Switch to new canvas
        config.proj_index = (config.proj_index + 1) % len(config.proj)
        i = config.proj_index
        config.filepath = config.proj[i].filepath
        config.filename = config.proj[i].filename
        config.modified_count = config.proj[i].modified_count
        config.anim = config.proj[i].anim
        config.layers = config.proj[i].layers
        config.stencil = config.proj[i].stencil
        config.set_active_canvas(config.proj[i].pixel_canvas)

        if config.proj[i].indicators is None:
            config.menubar.indicators = {}
        else:
            config.menubar.indicators = config.proj[i].indicators

        config.anim.show_curr_frame(doAction=False)

        config.clear_undo()
        config.save_undo()
        config.doKeyAction()

class DoSpareCopy(MenuAction):
    def selected(self, attrs):
        sparei = (config.proj_index + 1) % len(config.proj)
        config.clear_pixel_draw_canvas()
        flat = config.layers.get_flattened(exclude=["R"])
        proj, frame, st = spare_frame(sparei)

        # Replace the spare page with a single flattened canvas.
        for name in list(st.layers.keys()):
            st.delete(name)
        st.set("canvas", flat.copy(), priority=1, kind="canvas")
        st.set("fg", proj.stencil, priority=10,
               visible=proj.stencil.enable, kind="stencil")
        st.current_layer_name = "canvas"
        proj.pixel_canvas = st.get("canvas").image
        proj.layers = st
        if frame is not None:
            frame.image = proj.pixel_canvas
            frame.layers = st

        config.clear_undo()
        config.save_undo()

class DoMergeFront(MenuActionMulti):
    def get_name(self):
        return "Merge Spare in Front"

    def selectedMulti(self, attrs):
        sparei = (config.proj_index + 1) % len(config.proj)
        config.clear_pixel_draw_canvas()
        src = spare_image(sparei)
        if src is None:
            return
        src_array = pygame.surfarray.array2d(src)
        dst = pygame.surfarray.pixels2d(config.pixel_canvas)
        try:
            mask = src_array != config.bgcolor
            dst[mask] = src_array[mask]
        finally:
            del dst

class DoMergeBack(MenuActionMulti):
    def get_name(self):
        return "Merge Spare in Back"

    def selectedMulti(self, attrs):
        sparei = (config.proj_index + 1) % len(config.proj)
        config.clear_pixel_draw_canvas()
        src = spare_image(sparei)
        if src is None:
            return
        newimage = src.copy()
        newimage.set_palette(config.pal)
        current = pygame.surfarray.array2d(config.pixel_canvas)
        arr = pygame.surfarray.pixels2d(newimage)
        try:
            mask = current != config.bgcolor
            arr[mask] = current[mask]
        finally:
            del arr
        config.pixel_canvas.blit(newimage, (0,0))
        newimage = None

class DoPageSize(MenuAction):
    def selected(self, attrs):
        page_size_req(config.pixel_req_canvas)

class DoShowPage(MenuAction):
    def selected(self, attrs):
        config.clear_pixel_draw_canvas()
        page_preview_req(config.pixel_req_canvas)
        config.doKeyAction()

class DoScreenFormat(MenuAction):
    def selected(self, attrs):
        screen_format_req(config.pixel_req_canvas)

class DoLayerPanel(MenuAction):
    def selected(self, attrs):
        show = not config.layertoolbar.visible
        config.layout.set_visible("layertoolbar", show)
        config.layertoolbar.visible = show
        config.doKeyAction()

class DoAbout(MenuAction):
    def selected(self, attrs):
        about_req(config.pixel_req_canvas)

class DoQuit(MenuAction):
    def selected(self, attrs):
        config.running = False

class DoGenerateBrush(MenuAction):
    """Run one user-selected local script without blocking the paint loop."""
    timer = None
    pending = None

    def selected(self, attrs):
        import subprocess
        import tempfile
        from pathlib import Path

        cls = DoGenerateBrush
        if cls.pending is not None:
            return
        script = Path(os.environ.get("PYDPAINTER_BRUSH_GENERATOR", ""))
        if not script.is_absolute() or not script.is_file():
            io_error_req("Brush", "Check generator path:\n%s", str(script))
            return
        if cls.timer is None:
            cls.timer = pygame.event.custom_type()
        try:
            output = tempfile.TemporaryFile()
            try:
                child = subprocess.Popen(
                    [sys.executable, "-I", "-X", "utf8", str(script)],
                    cwd=script.parent, stdin=subprocess.DEVNULL,
                    stdout=output, stderr=subprocess.DEVNULL)
            except OSError:
                output.close()
                raise
        except OSError:
            io_error_req("Brush", "Cannot start:\n%s", str(script))
            return
        cls.pending = child, output, script.parent, config.pixel_canvas, config.brush
        pygame.time.set_timer(cls.timer, 250)

    @classmethod
    def poll(cls):
        if cls.pending is None:
            return
        child, output, folder, canvas, brush = cls.pending
        if child.poll() is None:
            return
        pygame.time.set_timer(cls.timer, 0)
        cls.pending = None
        try:
            with output:
                output.seek(0)
                data = output.read(8193)
            if child.returncode or len(data) > 8192:
                raise ValueError()
            cls.apply(folder, data.decode("utf8").strip(), canvas, brush)
        except (OSError, ValueError, pygame.error):
            io_error_req("Brush", "Generator failed. Check:\n%s", str(folder))

    @staticmethod
    def apply(folder, filename, canvas, brush):
        from pathlib import Path
        if not filename:
            return
        path = Path(filename)
        if (path.parent != folder or path.is_symlink() or not path.is_file()
                or path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp")):
            raise ValueError()
        if (config.pixel_canvas is not canvas or config.brush is not brush
                or any(config.get_mouse_pressed()) or config.anim.playing):
            io_error_req("Brush", "Editor busy or changed.\nOpen manually:\n%s", filename)
            return
        image = pygame.image.load(filename).convert()
        scale = min(1, 128 / max(image.get_size()))
        size = tuple(max(1, round(n * scale)) for n in image.get_size())
        config.stop_cycling()
        image = convert8(pygame.transform.smoothscale(image, size), config.pal)
        config.brush = Brush(type=Brush.CUSTOM, screen=image, bgcolor=config.bgcolor, pal=config.pal)
        config.setDrawMode(DrawMode.MATTE)

class DoBrushOpen(MenuAction):
    def selected(self, attrs):
        config.stop_cycling()
        filename, scale = file_req(config.pixel_req_canvas, "Open Brush", "Open", config.filepath, config.filename, scale=True)
        if filename != (()) and filename != "":
            try:
                brush_config = copy.copy(config)
                brush_config.anim = Animation()
                newimage = load_pic(filename, brush_config, is_brush=True)
                if scale > 1:
                    newimage = downscale_pic(newimage, scale)
                newimage.set_palette(config.pal)
                config.brush = Brush(type=Brush.CUSTOM, screen=newimage, bgcolor=brush_config.bgcolor, pal=brush_config.pal)
                reduced = newimage.copy()
                surf_array = pygame.surfarray.pixels2d(reduced)
                surf_array &= config.NUM_COLORS-1
                surf_array = None
                config.brush.image = reduced
                config.brush.image_orig = reduced
                config.setDrawMode(DrawMode.MATTE)
            except Exception as ex:
                io_error_req("Load Error", "Unable to open brush:\n%s\n%s", filename, str(ex))
        config.doKeyAction()

class DoBrushSaveAs(MenuAction):
    def selected(self, attrs):
        if config.brush.type != config.brush.CUSTOM:
            return
        config.stop_cycling()
        filename, scale = file_req(config.pixel_req_canvas, "Save Brush", "Save", config.filepath, config.filename, filetype_list=pic_filetype_list, scale=True)
        if filename != (()) and filename != "":
            brush_config = copy.copy(config)
            brush_config.pixel_canvas = config.brush.image.copy()
            brush_config.pixel_canvas.set_colorkey(None)
            brush_config.pixel_width, brush_config.pixel_height = config.brush.image.get_size()
            if scale > 1:
                w, h = brush_config.pixel_canvas.get_size()
                brush_config.pixel_canvas = brush_config._resize_surface(
                    brush_config.pixel_canvas, w*scale, h*scale, True)
                brush_config.pixel_width, brush_config.pixel_height = w*scale, h*scale
                brush_config.screen_width, brush_config.screen_height = w*scale, h*scale
            try:
                save_pic(filename, brush_config, overwrite=True, bgcolor=config.brush.bgcolor)
            except Exception as ex:
                io_error_req("Save Error", "Unable to save brush:\n%s\n%s", filename, str(ex))
                return

class DoBrushRestore(MenuActionBrush):
    def selectedMulti(self, attrs):
        if config.brush.type != config.brush.CUSTOM:
            if not "image_backup" in dir(config.brush):
                return
            config.brush.type = config.brush.CUSTOM
        backup = config.brush.image_backup.copy()
        backup.set_palette(config.pal)
        surf_array = pygame.surfarray.pixels2d(backup)
        surf_array &= config.NUM_COLORS-1
        surf_array = None
        ow,oh = backup.get_size()
        config.brush.aspect = 1.0
        config.brush.image = backup
        config.brush.image_orig = backup
        config.brush.size = oh
        config.brush.rotate = 0
        if len(config.brush.frame) > 1:
            config.brush.animbrush = True
        config.setDrawMode(DrawMode.MATTE)

class DoBrushStretch(MenuAction):
    def selected(self, attrs):
        if config.brush.type != Brush.CUSTOM:
            return

        rot = config.brush.rotate
        config.brush.rotate = 0
        sx, sy = (0,0)
        config.brush.handle_type = config.brush.CORNER_LR
        ow,oh = config.brush.image_orig.get_size()
        w,h = config.brush.image.get_size()
        config.cursor.shape = 4
        config.clear_pixel_draw_canvas()
        config.brush.size = config.brush.size
        config.brush.draw(config.pixel_canvas, config.color, config.get_mouse_pixel_pos(ignore_grid=True))
        config.recompose()
        first_time = True
        wait_for_mouseup = 1 + pygame.mouse.get_pressed()[0]
        while wait_for_mouseup:
            event = config.xevent.poll()
            while event.type == pygame.MOUSEMOTION and config.xevent.peek((MOUSEMOTION)):
                #get rid of extra mouse movements
                event = config.xevent.poll()

            if event.type == pygame.NOEVENT and not first_time:
                event = config.xevent.wait()

            mouseX, mouseY = config.get_mouse_pixel_pos(event, ignore_grid=True)
            if event.type == MOUSEMOTION:
                config.clear_pixel_draw_canvas()
                if event.buttons[0] and wait_for_mouseup:
                    if mouseX-sx > 0 and mouseY-sy > 0:
                        config.brush.aspect = (mouseX-sx) / ow * oh / (mouseY-sy)
                    config.brush.size = mouseY-sy
                    config.brush.draw(config.pixel_canvas, config.color, (sx, sy))
                else:
                    config.brush.draw(config.pixel_canvas, config.color, (mouseX, mouseY))
            elif event.type == MOUSEBUTTONDOWN:
                if event.button == 1:
                    sx, sy = (mouseX-w, mouseY-h)
                    config.brush.handle_type = config.brush.CORNER_UL
            elif event.type == MOUSEBUTTONUP and wait_for_mouseup:
                if event.button == 1:
                    wait_for_mouseup -= 1

            config.recompose()
            first_time = False

        config.brush.handle_type = config.brush.CENTER
        config.doKeyAction()

class DoBrushHalve(MenuAction):
    def selected(self, attrs):
        config.brush.size //= 2
        config.doKeyAction()

class DoBrushDouble(MenuAction):
    def selected(self, attrs):
        config.brush.size *= 2
        config.doKeyAction()

class DoBrushDoubleHoriz(MenuAction):
    def selected(self, attrs):
        config.brush.aspect *= 2.0
        config.brush.size = config.brush.size
        config.doKeyAction()

class DoBrushDoubleVert(MenuAction):
    def selected(self, attrs):
        config.brush.aspect /= 2.0
        config.brush.size *= 2
        config.doKeyAction()

class DoBrushFlipX(MenuActionBrush):
    def selectedMulti(self, attrs):
        if config.brush.type == Brush.CUSTOM:
            w,h = config.brush.image.get_size()
            newimage = pygame.transform.flip(config.brush.image.copy(), True, False)
            config.brush.image = newimage
            config.brush.image_orig = newimage
            config.brush.handle_frac[0] = 1 - config.brush.handle_frac[0]
            config.brush.aspect = 1.0
            config.brush.rotate = 0
            config.brush.size = h

class DoBrushFlipY(MenuActionBrush):
    def selectedMulti(self, attrs):
        if config.brush.type == Brush.CUSTOM:
            w,h = config.brush.image.get_size()
            newimage = pygame.transform.flip(config.brush.image.copy(), False, True)
            config.brush.image = newimage
            config.brush.image_orig = newimage
            config.brush.handle_frac[1] = 1 - config.brush.handle_frac[1]
            config.brush.aspect = 1.0
            config.brush.rotate = 0
            config.brush.size = h

class DoBrushOutline(MenuActionBrush):
    init_size = None

    def preSelected(self, attrs):
        self.init_size = config.brush.image.get_size()

    def selectedMulti(self, attrs):
        if config.brush.type != Brush.CUSTOM:
            return
        if config.color == config.brush.bgcolor:
            return
        w,h = self.init_size

        #create surface to hold new brush
        newimage = pygame.Surface((w+2, h+2),0, config.pixel_canvas)
        newimage.set_palette(config.pal)
        newimage.fill(config.brush.bgcolor)
        newimage.set_colorkey(config.brush.bgcolor)

        #create brush to add edges
        addimage = config.brush.image.copy()
        surf_array = pygame.surfarray.pixels2d(addimage)
        bgcolor = config.brush.bgcolor
        color = config.color
        tfarray = np.not_equal(surf_array, bgcolor)
        surf_array[tfarray] = color
        surf_array[np.logical_not(tfarray)] = bgcolor
        surf_array = None
        addimage.set_colorkey(bgcolor)
 
        #edge up,down,left,right
        newimage.blit(addimage, (0,1))
        newimage.blit(addimage, (2,1))
        newimage.blit(addimage, (1,0))
        newimage.blit(addimage, (1,2))
        #blit original brush
        newimage.blit(config.brush.image, (1,1))

        #put new image in brush
        config.brush.image = newimage
        config.brush.image_orig = newimage

    def postSelected(self, attrs):
        w,h = self.init_size
        config.brush.aspect = 1
        config.brush.rotate = 0
        config.brush.size = h+2

class DoBrushTrim(MenuActionBrush):
    init_size = None

    def preSelected(self, attrs):
        self.init_size = config.brush.image.get_size()

    def selectedMulti(self, attrs):
        if config.brush.type != Brush.CUSTOM:
            return
        w,h = self.init_size
        if w <= 2 or h <= 2:
            return
        #create surface to hold new brush
        newimage = pygame.Surface((w-2, h-2),0, config.pixel_canvas)
        newimage.set_palette(config.pal)
        newimage.set_colorkey(config.brush.bgcolor)

        #create brush to cut away edges
        cutimage = config.brush.image.copy()
        surf_array = pygame.surfarray.pixels2d(cutimage)
        bgcolor = config.brush.bgcolor
        color = (bgcolor+1) % config.NUM_COLORS
        tfarray = np.not_equal(surf_array, bgcolor)
        surf_array[tfarray] = color
        surf_array[np.logical_not(tfarray)] = bgcolor
        surf_array = None
        cutimage.set_colorkey(color)
 
        #blit original brush
        newimage.blit(config.brush.image, (-1,-1))
        #cut up,down,left,right
        newimage.blit(cutimage, (-1,-2))
        newimage.blit(cutimage, (-1,0))
        newimage.blit(cutimage, (-2,-1))
        newimage.blit(cutimage, (0,-1))

        #put new image in brush
        config.brush.image = newimage
        config.brush.image_orig = newimage

    def postSelected(self, attrs):
        w,h = self.init_size
        config.brush.aspect = 1
        config.brush.rotate = 0
        config.brush.size = h-2

class DoBrushRotate90(MenuAction):
    def selected(self, attrs):
        if config.brush.type == Brush.CUSTOM:
            config.brush.rotate = (config.brush.rotate + 90) % 360
            config.doKeyAction()

class DoBrushRotateAny(MenuAction):
    def selected(self, attrs):
        if config.brush.type != Brush.CUSTOM:
            return

        sx, sy = (0,0)
        ow,oh = config.brush.image_orig.get_size()
        w,h = config.brush.image.get_size()
        config.cursor.shape = 5
        config.clear_pixel_draw_canvas()
        config.brush.size = config.brush.size
        rotimage = config.brush.image
        mouseX, mouseY = config.get_mouse_pixel_pos(ignore_grid=True)
        config.pixel_canvas.blit(rotimage, (mouseX-w,mouseY-h))
        config.recompose()
        start_brush_rot = config.brush.rotate
        angle = 0
        first_time = True
        wait_for_mouseup = 1 + pygame.mouse.get_pressed()[0]
        while wait_for_mouseup:
            event = config.xevent.poll()
            while event.type == pygame.MOUSEMOTION and config.xevent.peek((MOUSEMOTION)):
                #get rid of extra mouse movements
                event = config.xevent.poll()

            if event.type == pygame.NOEVENT and not first_time:
                event = config.xevent.wait()

            mouseX, mouseY = config.get_mouse_pixel_pos(event, ignore_grid=True)
            if event.type == MOUSEMOTION:
                config.clear_pixel_draw_canvas()
                if event.buttons[0] and wait_for_mouseup:
                    angle = int(mda - (math.atan2(mouseY-sy, mouseX-sx) * 180.0 / math.pi))
                    rotimage = pygame.transform.rotate(config.brush.image_orig, angle-start_brush_rot)
                    rw,rh = rotimage.get_size()
                    config.pixel_canvas.blit(rotimage, (sx-rw//2,sy-rh//2))
                    config.brush.rotate = start_brush_rot-angle
                else:
                    config.pixel_canvas.blit(rotimage, (mouseX-w,mouseY-h))
            elif event.type == MOUSEBUTTONDOWN:
                if event.button == 1:
                    sx, sy = (mouseX-w//2, mouseY-h//2)
                    mda = math.atan2(mouseY-sy, mouseX-sx) * 180.0 / math.pi
            elif event.type == MOUSEBUTTONUP and wait_for_mouseup:
                if event.button == 1:
                    wait_for_mouseup -= 1

            config.recompose()
            first_time = False

        config.menubar.title_right = ""

        config.brush.handle_type = config.brush.CENTER
        config.brush.rotate = start_brush_rot-angle

        config.doKeyAction()

class DoBrushRotateRight(MenuAction):
    def selected(self, attrs):
        if not attrs is None and "menu1" in attrs:
            rot = config.brush.rotate
            rot += 1
            config.brush.rotate = rot
        else:
            return False

class DoBrushRotateLeft(MenuAction):
    def selected(self, attrs):
        if not attrs is None and "menu1" in attrs:
            rot = config.brush.rotate
            rot -= 1
            config.brush.rotate = rot
        else:
            return False

class DoBrushSet0(MenuAction):
    def selected(self, attrs):
        if not attrs is None and "menu1" in attrs:
            rot = 0
            config.brush.rotate = rot
        else:
            return False

class DoBrushShearX(MenuAction):
    def selected(self, attrs):
        if config.brush.type != Brush.CUSTOM:
            return

        sx, sy = (0,0)
        ow,oh = config.brush.image_orig.get_size()
        w,h = config.brush.image.get_size()
        config.cursor.shape = config.cursor.LEFT_RIGHT
        config.clear_pixel_draw_canvas()
        config.brush.size = config.brush.size
        config.brush.draw(config.pixel_canvas, config.color, config.get_mouse_pixel_pos(ignore_grid=True))
        config.recompose()
        imgXoffset = 0
        shearimage = config.brush.image.copy()
        clist = drawline(config.pixel_canvas, 1, (0,0), (0,h), coordsonly=True)
        first_time = True
        wait_for_mouseup = 1 + pygame.mouse.get_pressed()[0]
        while wait_for_mouseup:
            event = config.xevent.poll()
            while event.type == pygame.MOUSEMOTION and config.xevent.peek((MOUSEMOTION)):
                #get rid of extra mouse movements
                event = config.xevent.poll()

            if event.type == pygame.NOEVENT and not first_time:
                event = config.xevent.wait()

            mouseX, mouseY = config.get_mouse_pixel_pos(event, ignore_grid=True)
            if event.type == MOUSEMOTION:
                config.clear_pixel_draw_canvas()
                if event.buttons[0] and wait_for_mouseup:
                    xoffset = mouseX - mx
                    shearimage = pygame.Surface((w+abs(xoffset), h),0, config.pixel_canvas)
                    shearimage.set_palette(config.pal)
                    shearimage.set_colorkey(config.brush.bgcolor)
                    shearimage.fill(config.brush.bgcolor)
                    clist = drawline(config.pixel_canvas, 1, (0,0), (xoffset,h), coordsonly=True)
                    if xoffset < 0:
                        imgXoffset = -xoffset
                    else:
                        imgXoffset = 0
                    prevy = -1
                    for coord in clist:
                        if prevy != coord[1]:
                            shearimage.blit(config.brush.image, (imgXoffset+coord[0],coord[1]), area=(0,coord[1],w,1))
                            prevy = coord[1]

                    config.pixel_canvas.blit(shearimage, (sx-w//2-imgXoffset,sy-h//2))
                    config.menubar.title_right = "%d"%(xoffset)
                else:
                    config.pixel_canvas.blit(shearimage, (mouseX-w,mouseY-h))
            elif event.type == MOUSEBUTTONDOWN:
                if event.button == 1:
                    sx, sy = (mouseX-w//2, mouseY-h//2)
                    mx = mouseX
            elif event.type == MOUSEBUTTONUP and wait_for_mouseup:
                if event.button == 1:
                    wait_for_mouseup -= 1

            config.recompose()
            first_time = False

        config.menubar.title_right = ""

        for frame_no in config.brush:
            shearimage.fill(config.brush.bgcolor)
            prevy = -1
            for coord in clist:
                if prevy != coord[1]:
                    shearimage.blit(config.brush.image, (imgXoffset+coord[0],coord[1]), area=(0,coord[1],w,1))
                    prevy = coord[1]
            config.brush.image = shearimage.copy()
            config.brush.image_orig = shearimage.copy()
            config.brush.aspect = 1.0
            config.brush.handle_type = config.brush.CENTER
            config.brush.rotate = 0
            config.brush.size = shearimage.get_height()

        config.doKeyAction()

class DoBrushShearY(MenuAction):
    def selected(self, attrs):
        if config.brush.type != Brush.CUSTOM:
            return

        sx, sy = (0,0)
        ow,oh = config.brush.image_orig.get_size()
        w,h = config.brush.image.get_size()
        config.cursor.shape = config.cursor.UP_DOWN
        config.clear_pixel_draw_canvas()
        config.brush.size = config.brush.size
        config.brush.draw(config.pixel_canvas, config.color, config.get_mouse_pixel_pos(ignore_grid=True))
        config.recompose()
        imgXoffset = 0
        shearimage = config.brush.image.copy()
        clist = drawline(config.pixel_canvas, 1, (0,0), (0,h), coordsonly=True)
        first_time = True
        wait_for_mouseup = 1 + pygame.mouse.get_pressed()[0]
        while wait_for_mouseup:
            event = config.xevent.poll()
            while event.type == pygame.MOUSEMOTION and config.xevent.peek((MOUSEMOTION)):
                #get rid of extra mouse movements
                event = config.xevent.poll()

            if event.type == pygame.NOEVENT and not first_time:
                event = config.xevent.wait()

            mouseX, mouseY = config.get_mouse_pixel_pos(event, ignore_grid=True)
            if event.type == MOUSEMOTION:
                config.clear_pixel_draw_canvas()
                if event.buttons[0] and wait_for_mouseup:
                    yoffset = mouseY - my
                    shearimage = pygame.Surface((w, h+abs(yoffset)),0, config.pixel_canvas)
                    shearimage.set_palette(config.pal)
                    shearimage.set_colorkey(config.brush.bgcolor)
                    shearimage.fill(config.brush.bgcolor)
                    clist = drawline(config.pixel_canvas, 1, (0,0), (w,yoffset), coordsonly=True)
                    if yoffset < 0:
                        imgYoffset = -yoffset
                    else:
                        imgYoffset = 0
                    prevx = -1
                    for coord in clist:
                        if prevx != coord[0]:
                            shearimage.blit(config.brush.image, (coord[0],imgYoffset+coord[1]), area=(coord[0],0,1,h))
                            prevx = coord[0]

                    config.pixel_canvas.blit(shearimage, (sx-w//2,sy-h//2-imgYoffset))
                    config.menubar.title_right = "%d"%(yoffset)
                else:
                    config.pixel_canvas.blit(shearimage, (mouseX-w,mouseY-h))
            elif event.type == MOUSEBUTTONDOWN:
                if event.button == 1:
                    sx, sy = (mouseX-w//2, mouseY-h//2)
                    my = mouseY
            elif event.type == MOUSEBUTTONUP and wait_for_mouseup:
                if event.button == 1:
                    wait_for_mouseup -= 1

            config.recompose()
            first_time = False

        config.menubar.title_right = ""

        for frame_no in config.brush:
            shearimage.fill(config.brush.bgcolor)
            prevx = -1
            for coord in clist:
                if prevx != coord[0]:
                    shearimage.blit(config.brush.image, (coord[0],imgYoffset+coord[1]), area=(coord[0],0,1,h))
                    prevx = coord[0]
            config.brush.image = shearimage.copy()
            config.brush.image_orig = shearimage.copy()
            config.brush.aspect = 1.0
            config.brush.handle_type = config.brush.CENTER
            config.brush.rotate = 0
            config.brush.size = shearimage.get_height()

        config.doKeyAction()

class DoBrushBG2FG(MenuActionBrush):
    def selectedMulti(self, attrs):
        if config.brush.type != Brush.CUSTOM:
            return
        if config.color == config.brush.bgcolor:
            return
        w,h = config.brush.image.get_size()

        #replace FG color with BG color
        surf_array = pygame.surfarray.pixels2d(config.brush.image)
        bgcolor = config.bgcolor
        color = config.color
        tfarray = np.equal(surf_array, bgcolor)
        surf_array[tfarray] = color
        surf_array = None
 
        #put new image in brush
        config.brush.image_orig = config.brush.image
        config.brush.aspect = 1
        config.brush.rotate = 0
        config.brush.size = h

class DoBrushBGxFG(MenuActionBrush):
    def selectedMulti(self, attrs):
        if config.brush.type != Brush.CUSTOM:
            return
        if config.color == config.brush.bgcolor:
            return
        w,h = config.brush.image.get_size()

        #swap FG color with BG color
        surf_array = pygame.surfarray.pixels2d(config.brush.image)
        bgcolor = config.bgcolor
        color = config.color
        bgarray = np.equal(surf_array, bgcolor)
        fgarray = np.equal(surf_array, color)
        surf_array[bgarray] = color
        surf_array[fgarray] = bgcolor
        surf_array = None
 
        #put new image in brush
        config.brush.image_orig = config.brush.image
        config.brush.aspect = 1
        config.brush.rotate = 0
        config.brush.size = h

class DoBrushRemap(MenuActionBrush):
    def selectedMulti(self, attrs):
        if config.brush.type != Brush.CUSTOM:
            return
        config.brush.image.set_palette(config.brush.pal)
        newimage = convert8(config.brush.image.convert(), config.pal)
        config.brush.image = newimage
        config.brush.image_orig = newimage

class DoBrushChangeTransp(MenuActionBrush):
    def selectedMulti(self, attrs):
        if config.brush.type != Brush.CUSTOM:
            return
        w,h = config.brush.image.get_size()
        config.brush.image.set_colorkey(config.bgcolor)
        config.brush.bgcolor = config.bgcolor
        config.brush.bgcolor_orig = config.bgcolor
        config.brush.image_orig = config.brush.image
        config.brush.aspect = 1.0
        config.brush.rotate = 0
        config.brush.size = h

class DoBrushBendX(MenuAction):
    def selected(self, attrs):
        if config.brush.type != Brush.CUSTOM:
            return

        sx, sy = (0,0)
        ow,oh = config.brush.image_orig.get_size()
        w,h = config.brush.image.get_size()
        config.cursor.shape = 6
        config.clear_pixel_draw_canvas()
        config.brush.size = config.brush.size
        config.brush.draw(config.pixel_canvas, config.color, config.get_mouse_pixel_pos(ignore_grid=True))
        config.recompose()
        bendimage = config.brush.image.copy()
        clist = list([drawline(config.pixel_canvas, 1, (0,0), (0,h), coordsonly=True)])
        imgXoffset = 0
        first_time = True
        wait_for_mouseup = 1 + pygame.mouse.get_pressed()[0]
        while wait_for_mouseup:
            event = config.xevent.poll()
            while event.type == pygame.MOUSEMOTION and config.xevent.peek((MOUSEMOTION)):
                #get rid of extra mouse movements
                event = config.xevent.poll()

            if event.type == pygame.NOEVENT and not first_time:
                event = config.xevent.wait()

            mouseX, mouseY = config.get_mouse_pixel_pos(event, ignore_grid=True)
            if event.type == MOUSEMOTION:
                config.clear_pixel_draw_canvas()
                if event.buttons[0] and wait_for_mouseup:
                    xoffset = mouseX - mx
                    bendimage = pygame.Surface((w+abs(xoffset), h),0, config.pixel_canvas)
                    bendimage.set_palette(config.pal)
                    bendimage.set_colorkey(config.brush.bgcolor)
                    bendimage.fill(config.brush.bgcolor)
                    if mouseY-my < -h//2:
                        clist = drawcurve(config.pixel_canvas, 1, (mouseX-mx, 0), (0,h), ((mouseX-mx)//4,h//2), coordsonly=True, handlesymm=False)
                    elif mouseY-my > h//2:
                        clist = drawcurve(config.pixel_canvas, 1, (mouseX-mx, h), (0,0), ((mouseX-mx)//4,h//2), coordsonly=True, handlesymm=False)
                    else:
                        clist = drawcurve(config.pixel_canvas, 1, (0,0), (0,h), (mouseX-mx, mouseY-my+h//2), coordsonly=True, handlesymm=False)
                    if xoffset < 0:
                        imgXoffset = -xoffset
                    else:
                        imgXoffset = 0
                    prevy = -1
                    for seg in clist:
                        for coord in seg:
                            if prevy != coord[1]:
                                bendimage.blit(config.brush.image, (imgXoffset+coord[0],coord[1]), area=(0,coord[1],w,1))
                                prevy = coord[1]

                    config.pixel_canvas.blit(bendimage, (sx-imgXoffset,sy))
                    config.menubar.title_right = "%d"%(xoffset)
                else:
                    config.pixel_canvas.blit(bendimage, (mouseX-w,mouseY-h//2))
            elif event.type == MOUSEBUTTONDOWN:
                if event.button == 1:
                    sx, sy = (mouseX-w, mouseY-h//2)
                    mx, my = (mouseX,mouseY)
            elif event.type == MOUSEBUTTONUP and wait_for_mouseup:
                if event.button == 1:
                    wait_for_mouseup -= 1

            config.recompose()
            first_time = False

        config.menubar.title_right = ""

        for frame_no in config.brush:
            bendimage.fill(config.brush.bgcolor)
            prevy = -1
            for seg in clist:
                for coord in seg:
                    if prevy != coord[1]:
                        bendimage.blit(config.brush.image, (imgXoffset+coord[0],coord[1]), area=(0,coord[1],w,1))
                        prevy = coord[1]
            config.brush.image = bendimage.copy()
            config.brush.image_orig = bendimage.copy()
            config.brush.aspect = 1.0
            config.brush.handle_type = config.brush.CENTER
            config.brush.rotate = 0
            config.brush.size = bendimage.get_height()

        config.doKeyAction()

class DoBrushBendY(MenuAction):
    def selected(self, attrs):
        if config.brush.type != Brush.CUSTOM:
            return

        sx, sy = (0,0)
        ow,oh = config.brush.image_orig.get_size()
        w,h = config.brush.image.get_size()
        config.cursor.shape = 7
        config.clear_pixel_draw_canvas()
        config.brush.size = config.brush.size
        config.brush.draw(config.pixel_canvas, config.color, config.get_mouse_pixel_pos(ignore_grid=True))
        config.recompose()
        bendimage = config.brush.image.copy()
        clist = list([drawline(config.pixel_canvas, 1, (0,0), (w,0), coordsonly=True)])
        imgYoffset = 0
        first_time = True
        wait_for_mouseup = 1 + pygame.mouse.get_pressed()[0]
        while wait_for_mouseup:
            event = config.xevent.poll()
            while event.type == pygame.MOUSEMOTION and config.xevent.peek((MOUSEMOTION)):
                #get rid of extra mouse movements
                event = config.xevent.poll()

            if event.type == pygame.NOEVENT and not first_time:
                event = config.xevent.wait()

            mouseX, mouseY = config.get_mouse_pixel_pos(event, ignore_grid=True)
            if event.type == MOUSEMOTION:
                config.clear_pixel_draw_canvas()
                if event.buttons[0] and wait_for_mouseup:
                    yoffset = mouseY - my
                    bendimage = pygame.Surface((w, h+abs(yoffset)),0, config.pixel_canvas)
                    bendimage.set_palette(config.pal)
                    bendimage.set_colorkey(config.brush.bgcolor)
                    bendimage.fill(config.brush.bgcolor)
                    if mouseX-mx < -w//2:
                        clist = drawcurve(config.pixel_canvas, 1, (0, mouseY-my), (w,0), (w//2,(mouseY-my)//4), coordsonly=True, handlesymm=False)
                    elif mouseX-mx > w//2:
                        clist = drawcurve(config.pixel_canvas, 1, (w, mouseY-my), (0,0), (w//2,(mouseY-my)//4), coordsonly=True, handlesymm=False)
                    else:
                        clist = drawcurve(config.pixel_canvas, 1, (0,0), (w,0), (mouseX-mx+w//2, mouseY-my), coordsonly=True, handlesymm=False)
                    if yoffset < 0:
                        imgYoffset = -yoffset
                    else:
                        imgYoffset = 0
                    prevx = -1
                    for seg in clist:
                        for coord in seg:
                            if prevx != coord[0]:
                                bendimage.blit(config.brush.image, (coord[0],imgYoffset+coord[1]), area=(coord[0],0,1,h))
                                prevx = coord[0]

                    config.pixel_canvas.blit(bendimage, (sx,sy-imgYoffset))
                    config.menubar.title_right = "%d"%(yoffset)
                else:
                    config.pixel_canvas.blit(bendimage, (mouseX-w//2,mouseY-h))
            elif event.type == MOUSEBUTTONDOWN:
                if event.button == 1:
                    sx, sy = (mouseX-w//2, mouseY-h)
                    mx, my = (mouseX,mouseY)
            elif event.type == MOUSEBUTTONUP and wait_for_mouseup:
                if event.button == 1:
                    wait_for_mouseup -= 1

            config.recompose()
            first_time = False

        config.menubar.title_right = ""

        for frame_no in config.brush:
            bendimage.fill(config.brush.bgcolor)
            prevx = -1
            for seg in clist:
                for coord in seg:
                    if prevx != coord[0]:
                        bendimage.blit(config.brush.image, (coord[0],imgYoffset+coord[1]), area=(coord[0],0,1,h))
                        prevx = coord[0]
            config.brush.image = bendimage.copy()
            config.brush.image_orig = bendimage.copy()
            config.brush.aspect = 1.0
            config.brush.handle_type = config.brush.CENTER
            config.brush.rotate = 0
            config.brush.size = bendimage.get_height()

        config.doKeyAction()

class DoBrushHandleCenter(MenuActionBrush):
    def selectedMulti(self, attrs):
        config.brush.handle_type = config.brush.CENTER
        config.brush.size = config.brush.size

class DoBrushHandleCorner(MenuActionBrush):
    def selectedMulti(self, attrs):
        if config.brush.handle_type >= config.brush.CORNER_UL and config.brush.handle_type < config.brush.CORNER_LL:
            config.brush.handle_type += 1
        else:
            config.brush.handle_type = config.brush.CORNER_UL
        config.brush.size = config.brush.size

class DoBrushHandlePlace(MenuAction):
    def selected(self, attrs):
        point_coords = config.get_mouse_pixel_pos(ignore_grid=True)
        config.recompose()
        point_placed = False
        first_time = True
        prev_rot = config.brush.rotate
        config.brush.rotate = 0
        while not point_placed:
            event = config.xevent.poll()
            while event.type == pygame.MOUSEMOTION and config.xevent.peek((MOUSEMOTION)):
                #get rid of extra mouse movements
                event = config.xevent.poll()

            if event.type == pygame.NOEVENT and not first_time:
                event = config.xevent.wait()

            mouseX, mouseY = config.get_mouse_pixel_pos(event, ignore_grid=True)
            if event.type == MOUSEMOTION:
                if not event.buttons[0]:
                    point_coords = (mouseX, mouseY)
            elif event.type == MOUSEBUTTONUP:
                point_placed = True
            config.clear_pixel_draw_canvas()
            config.brush.draw(config.pixel_canvas, config.color, point_coords)
            #current center
            drawline(config.pixel_canvas, 1,
                (mouseX,0), (mouseX,config.pixel_canvas.get_height()),
                xormode=True)
            drawline(config.pixel_canvas, 1,
                (0,mouseY), (config.pixel_canvas.get_width(),mouseY),
                xormode=True)
            config.recompose()
            first_time = False

        bxo = point_coords[0]-config.brush.handle[0]
        byo = point_coords[1]-config.brush.handle[1]
        bw,bh = config.brush.get_wh()

        for frame_no in config.brush:
            config.brush.handle_type = config.brush.PLACE
            config.brush.handle_frac = [(mouseX-bxo)/bw, (mouseY-byo)/bh]
            config.brush.handle_frac_orig = list(config.brush.handle_frac)
            config.brush.size = config.brush.size

        config.brush.rotate = prev_rot
        config.doKeyAction()

class DoMode(MenuAction):
    def selected(self, attrs):
        if not self.gadget.enabled:
            return
        for menug in self.gadget.parent.menug_list:
            menug.checked = False
        self.gadget.checked = True
        config.drawmode.value = DrawMode.LABEL_STR.index(self.gadget.label.lstrip())
        config.menubar.title_extra = self.gadget.label
        config.doKeyAction()

class DoAnimOpen(MenuAction):
    def selected(self, attrs):
        config.anim.open_file()

class DoAnimSave(MenuAction):
    def selected(self, attrs):
        config.anim.save_file()

class DoAnimFrameImport(MenuAction):
    def selected(self, attrs):
        config.anim.import_frames()

class DoAnimFrameExport(MenuAction):
    def selected(self, attrs):
        config.anim.export_frames()

class DoAnimFrameRenderCycle(MenuAction):
    def selected(self, attrs):
        try:
            config.anim.render_cycle()
        except ValueError as ex:
            io_error_req("Render Cycle", "Unable to render cycle:\n%s", str(ex))

class DoAnimFrameAdd(MenuAction):
    def selected(self, attrs):
        config.anim.add_frame()

class DoAnimFrameSetNumber(MenuAction):
    def selected(self, attrs):
        config.anim.num_frames_req(config.pixel_req_canvas)

class DoAnimFrameCopyAll(MenuAction):
    def selected(self, attrs):
        config.anim.copy_frame_to_all()

class DoAnimFrameDelete(MenuAction):
    def selected(self, attrs):
        config.anim.delete_frame()

class DoAnimFrameDeleteAll(MenuAction):
    def selected(self, attrs):
        config.anim.delete_all_frames()

class DoAnimControlSetRate(MenuAction):
    def selected(self, attrs):
        config.anim.fps_list_req(config.pixel_req_canvas)

class DoAnimControlPrevious(MenuAction):
    def selected(self, attrs):
        if not attrs is None and "menu1" in attrs:
            config.anim.prev_frame()

class DoAnimControlNext(MenuAction):
    def selected(self, attrs):
        if not attrs is None and "menu1" in attrs:
            config.anim.next_frame()

class DoAnimControlGoto(MenuAction):
    def selected(self, attrs):
        if not attrs is None and "menu1" in attrs:
            config.anim.ask_frame()

class DoAnimControlPlay(MenuAction):
    def selected(self, attrs):
        if not attrs is None and "menu1" in attrs:
            config.anim.play(loop=True)

class DoAnimControlPlayOnce(MenuAction):
    def selected(self, attrs):
        if not attrs is None and "menu1" in attrs:
            config.anim.play()

class DoAnimControlPingPong(MenuAction):
    def selected(self, attrs):
        if not attrs is None and "menu1" in attrs:
            config.anim.play(ping_pong=True)

class DoAnimBrushOpen(MenuAction):
    def selected(self, attrs):
        global progress_req
        config.stop_cycling()
        filename, scale = file_req(config.pixel_req_canvas, "Open Anim Brush", "Open", config.filepath, config.filename, scale=True, scale_extensions=ANIM_SCALE_EXTENSIONS)
        if filename != (()) and filename != "":
            progress_req = open_progress_req(config.pixel_req_canvas, "Loading...")
            try:
                brush_config = copy.copy(config)
                brush_config.anim = Animation()
                newimage = load_pic(filename, brush_config, is_anim=True, status_func=load_progress)
                close_progress_req(progress_req)
                i=0
                for brush_frame in brush_config.anim.frame:
                    reduced = brush_frame.image.copy()
                    if scale > 1:
                        reduced = downscale_pic(reduced, scale)
                    pal = config.pal
                    reduced.set_palette(pal)
                    surf_array = pygame.surfarray.pixels2d(reduced)
                    surf_array &= config.NUM_COLORS-1
                    surf_array = None
                    if i==0:
                        config.brush = Brush(type=Brush.CUSTOM, screen=reduced, bgcolor=brush_config.bgcolor, pal=brush_config.pal, animbrush=True)
                    else:
                        config.brush.add_frame(reduced)
                    i += 1
                config.setDrawMode(DrawMode.MATTE)
            except Exception as ex:
                close_progress_req(progress_req)
                io_error_req("Load Error", "Unable to open animbrush:\n%s\n%s", filename, str(ex))
        config.doKeyAction()

class DoAnimBrushSave(MenuAction):
    def selected(self, attrs):
        if config.brush.type != config.brush.CUSTOM:
            return
        if not config.brush.animbrush:
            return
        config.stop_cycling()
        filename, scale = file_req(config.pixel_req_canvas, "Save Anim Brush", "Save", config.filepath, config.filename, filetype_list=anim_filetype_list, scale=True, scale_extensions=ANIM_SCALE_EXTENSIONS)
        if filename != (()) and filename != "":
            brush_config = copy.copy(config)
            brush_config.pixel_canvas = config.brush.image.copy()
            brush_config.pixel_canvas.set_colorkey(None)
            brush_config.pixel_width, brush_config.pixel_height = config.brush.image.get_size()
            brush_config.anim = Animation()
            brush_config.anim.convert_animbrush(brush_config)
            if scale > 1:
                scale_detached_frames(brush_config.anim, brush_config, scale)
            try:
                save_anim(filename, brush_config, overwrite=True, transparent_color=config.brush.bgcolor)
            except Exception as ex:
                io_error_req("Save Error", "Unable to save brush:\n%s\n%s", filename, str(ex))
                return

class DoAnimBrushGrabFrames(MenuAction):
    def selected(self, attrs):
        if not attrs is None and "menu1" in attrs:
            if config.tool_selected == "brush":
                config.tool_selected = "dot"
            config.toolbar.click(config.toolbar.tool_id("brush"), MOUSEBUTTONDOWN, attrlist=[["animbrush",True]])

class DoAnimBrushGrabGrid(MenuAction):
    def selected(self, attrs):
        libs.toolreq.brush_req(config.pixel_req_canvas)

class DoAnimBrushSettings(MenuAction):
    def selected(self, attrs):
        animbrush_settings_req(config.pixel_req_canvas)

class DoAnimBrushPrevious(MenuAction):
    def selected(self, attrs):
        if not attrs is None and "menu1" in attrs:
            config.brush.prev_frame()

class DoAnimBrushNext(MenuAction):
    def selected(self, attrs):
        if not attrs is None and "menu1" in attrs:
            config.brush.next_frame()

class DoStencilMake(MenuActionMulti):
    def is_ask_multi(self):
        return False

    def selected(self, attrs):
        config.clear_pixel_draw_canvas()
        if stencil_req(config.pixel_req_canvas):
            super().selected(attrs)
        config.doKeyAction()

    def selectedMulti(self, attrs):
        config.stencil.remake(config.pixel_canvas)

class DoStencilRemake(MenuActionMulti):
    def is_ask_multi(self):
        return False

    def selectedMulti(self, attrs):
        config.stencil.remake(config.pixel_canvas)

class DoStencilLockFG(MenuActionMulti):
    def is_ask_multi(self):
        return False

    def selectedMulti(self, attrs):
        config.stencil.lock_fg(config.pixel_canvas)
        config.doKeyAction()

class DoStencilReverse(MenuAction):
    def selected(self, attrs):
        if config.stencil.enable:
            config.clear_pixel_draw_canvas()
            config.stencil.draw(config.pixel_canvas)
            config.save_undo()
            config.stencil.reverse()
        config.doKeyAction()

class DoStencilOnOff(MenuAction):
    def selected(self, attrs):
        if config.stencil.enable:
            config.clear_pixel_draw_canvas()
            config.stencil.draw(config.pixel_canvas)
            config.save_undo()
        config.stencil.enable = not config.stencil.enable
        config.doKeyAction()

class DoStencilFree(MenuActionMulti):
    def is_ask_multi(self):
        return False

    def selectedMulti(self, attrs):
        if config.stencil.image != None:
            config.clear_pixel_draw_canvas()
            config.stencil.draw(config.pixel_canvas)
            config.save_undo()
        config.stencil.free()

class DoBackgroundFix(MenuAction):
    def selected(self, attrs):
        config.menubar.menu_id("effect").menu_id("background").menu_id("free").action.selected("")
        config.clear_pixel_draw_canvas()
        if config.anim.num_frames > 1:
            config.anim.save_curr_frame()
        config.stash_structural()
        for st in config.frame_layer_stacks():
            canvas_layer = st.get("canvas")
            if canvas_layer is None or \
               not isinstance(canvas_layer.image, pygame.Surface):
                continue
            bg_img = canvas_layer.image.copy()
            st.set("background", bg_img, priority=config.LAYER_BG_PRIORITY,
                   visible=True, indicator="B", kind="background", opacity=255)
            canvas_layer.image.fill(0)
        config.select_layer("canvas")
        config.brush.pen_down = False
        config.bgcolor = 0
        config.save_undo(structural=True)
        config.toolbar.tool_id("text").action.cleartext()
        config.doKeyAction()

class DoBackgroundOpen(MenuAction):
    def selected(self, attrs):
        config.menubar.menu_id("effect").menu_id("background").menu_id("free").action.selected("")
        filename = file_req(config.pixel_req_canvas, "Open Background Picture", "Open", config.filepath, config.filename)
        if filename != (()) and filename != "":
            try:
                # References are 24-bit tracing images, never palette data.
                bg_img = pygame.image.load(filename).convert(24)
                bg_img = pygame.transform.smoothscale(bg_img, config.pixel_canvas.get_size())
                if config.anim.num_frames > 1:
                    config.anim.save_curr_frame()
                config.stash_structural()
                for st in config.frame_layer_stacks():
                    st.set("background", bg_img.copy(),
                           priority=config.LAYER_BG_PRIORITY, visible=True,
                           indicator="R", kind="reference", opacity=255)
                config.select_layer("canvas")
                config.bgcolor = 0
                config.save_undo(structural=True)
            except Exception as ex:
                io_error_req("Load Error", "Unable to open image:\n%s\n%s", filename, str(ex))
        config.doKeyAction()

class DoBackgroundOnOff(MenuAction):
    def selected(self, attrs):
        if not config.layers.has_key("background"):
            return
        if config.layers.get("background").indicator == "":
            return
        canvas = config.layers.get("canvas")
        if canvas is None:
            return
        opacity = canvas.opacity
        enable_state = config.layers.get("background").visible
        if enable_state:
            if opacity == 255:
                opacity = 128
            else:
                enable_state = False
                opacity = 255
        else:
            enable_state = True
            opacity = 255

        config.stash_structural()
        for st in config.frame_layer_stacks():
            if st.has_key("background"):
                st.get("background").visible = enable_state
            canvas_layer = st.get("canvas")
            if canvas_layer is not None:
                canvas_layer.opacity = opacity
        config.save_undo(structural=True)
        config.doKeyAction()

class DoBackgroundFree(MenuAction):
    def selected(self, attrs):
        if not config.layers.has_key("background"):
            return
        config.clear_pixel_draw_canvas()
        if config.anim.num_frames > 1:
            config.anim.save_curr_frame()
        config.stash_structural()
        for st in config.frame_layer_stacks():
            if not st.has_key("background"):
                continue
            bglayer = st.get("background")
            canvas_layer = st.get("canvas")
            if bglayer.image is not None and bglayer.indicator != "R" and \
               canvas_layer is not None and \
               isinstance(canvas_layer.image, pygame.Surface):
                # Flatten the fixed background below the transparent canvas.
                merged = bglayer.image.copy()
                merged.set_palette(config.pal)
                top = canvas_layer.image.copy()
                top.set_colorkey(0)
                merged.blit(top, (0,0))
                canvas_layer.image = merged
            st.delete("background")
            if canvas_layer is not None:
                canvas_layer.opacity = 255
        config.select_layer("canvas")
        config.save_undo(structural=True)
        config.doKeyAction()

class DoPrefsCoords(MenuAction):
    def selected(self, attrs):
        if not self.gadget.enabled:
            return
        self.gadget.checked = not self.gadget.checked
        config.coords_on = self.gadget.checked
        config.doKeyAction()

class DoPrefsFlipCoords(MenuAction):
    def selected(self, attrs):
        if not self.gadget.enabled:
            return
        self.gadget.checked = not self.gadget.checked
        config.coords_flip = self.gadget.checked
        config.doKeyAction()

class DoPrefs1BasedCoords(MenuAction):
    def selected(self, attrs):
        if not self.gadget.enabled:
            return
        self.gadget.checked = not self.gadget.checked
        config.coords_1based = self.gadget.checked
        config.doKeyAction()

class DoPrefsAutoTransp(MenuAction):
    def selected(self, attrs):
        if not self.gadget.enabled:
            return
        self.gadget.checked = not self.gadget.checked
        config.auto_transp_on = self.gadget.checked
        config.doKeyAction()

class DoPrefsMultiCycle(MenuAction):
    def selected(self, attrs):
        if not self.gadget.enabled:
            return
        self.gadget.checked = not self.gadget.checked
        config.multicycle = self.gadget.checked
        config.doKeyAction()

class DoPrefsExclBrush(MenuAction):
    def selected(self, attrs):
        if not self.gadget.enabled:
            return
        self.gadget.checked = not self.gadget.checked
        config.exclbrush = self.gadget.checked
        config.doKeyAction()

class DoPrefsHideMenus(MenuAction):
    def selected(self, attrs):
        if not self.gadget.enabled:
            return
        self.gadget.checked = not self.gadget.checked
        config.menubar.hide_menus = self.gadget.checked
        config.doKeyAction()

class DoPrefsForce1To1Pixels(MenuAction):
    def selected(self, attrs):
        if not self.gadget.enabled:
            return
        self.gadget.checked = not self.gadget.checked
        config.force_1_to_1_pixels = self.gadget.checked
        if config.force_1_to_1_pixels:
            config.set_aspect(0)
            config.resize_display()
            config.minitoolbar.tool_id("aspect").state = 0
        config.doKeyAction()

class DoPrefsTrueSymmetry(MenuAction):
    def selected(self, attrs):
        if not self.gadget.enabled:
            return
        self.gadget.checked = not self.gadget.checked
        config.true_symmetry = self.gadget.checked
        config.doKeyAction()

class DoPrefsSysFileDialog(MenuAction):
    def selected(self, attrs):
        if not self.gadget.enabled:
            return
        self.gadget.checked = not self.gadget.checked
        config.sys_file_dialog = self.gadget.checked
        config.doKeyAction()

class DoPrefsCtrlPickOverride(MenuAction):
    def selected(self, attrs):
        if not self.gadget.enabled:
            return
        self.gadget.checked = not self.gadget.checked
        config.ctrl_pick_override = self.gadget.checked
        config.doKeyAction()

class DoPrefsToolbarsOutside(MenuAction):
    def selected(self, attrs):
        if not self.gadget.enabled:
            return
        self.gadget.checked = not self.gadget.checked
        config.toolbars_outside = self.gadget.checked
        config.layout.overlap = not config.toolbars_outside
        config.tool_visibility_state = 1
        config.doKeyAction()

class DoPrefsSave(MenuAction):
    def selected(self, attrs):
        config.saveConfig()
        config.doKeyAction()

class DoPrefsAutoGrid(MenuAction):
    def selected(self, attrs):
        if not self.gadget.enabled:
            return
        self.gadget.checked = not self.gadget.checked
        config.perspective.auto_grid = self.gadget.checked
        config.doKeyAction()

class DoPerspectiveDo(MenuAction):
    def selected(self, attrs):
        config.perspective.enter()
        config.recompose()
        config.doKeyAction()

class DoPerspectiveFillScreen(MenuAction):
    def selected(self, attrs):
        config.perspective.fill_screen()
        config.doKeyAction()

class DoPerspectiveReset(MenuAction):
    def selected(self, attrs):
        config.perspective.reset_rotations()
        config.recompose()
        config.doKeyAction()

class DoPerspectiveCenter(MenuAction):
    def selected(self, attrs):
        config.perspective.begin_set_center()
        config.recompose()
        config.doKeyAction()

class DoPerspectiveSettings(MenuAction):
    def selected(self, attrs):
        from libs.toolreq import perspective_settings_req
        perspective_settings_req(config.pixel_req_canvas)
        config.doKeyAction()

def init_menubar(config_in):
    global config
    config = config_in

    h = config.fonty
    w = config.screen_width
    menubar_canvas = pygame.Surface((w,h),0)
    menubar = Menubar(menubar_canvas, (0,0,w,h), config.font)
    menubar.title = "PyDPainter"
    menubar.title_extra = " Color"
    menubar.add_menu(
        ["Picture", [
            ["New...", "ctrl-n", DoNew],
            ["Open...", "ctrl-o", DoOpen],
            ["Save", "ctrl-s", DoSave],
            ["Save as...", "ctrl-S", DoSaveAs],
            ["Revert...", "ctrl-alt-z", DoRevert],
            ["---"],
            ["Flip", [
                ["Horiz", " ", DoPictureFlipX],
                ["Vert", " ", DoPictureFlipY],
                ]],
            ["Change Color", [
                ["Palette...", "p", DoPalette],
                ["Use Brush Palette", " ", DoPictureBrushPalette],
                ["Restore Palette", " ", DoPictureRestorePalette],
                ["Default Palette", " ", DoPictureDefaultPalette],
                ["Cycle","Tab", DoCycle],
                ["BG -> FG", " ", DoPictureBG2FG],
                ["BG <-> FG", " ", DoPictureBGxFG],
                ["Remap", " ", DoPictureRemap],
                ]],
            ["Spare", [
                ["Swap", "j", DoSpareSwap],
                ["Copy To Spare", "J", DoSpareCopy],
                ["Merge in front", " ", DoMergeFront],
                ["Merge in back", " ", DoMergeBack],
                ]],
            ["Page Size...", " ", DoPageSize],
            ["Show Page", "S", DoShowPage],
            ["Screen Format...", " ", DoScreenFormat],
            ["About...", " ", DoAbout],
            ["Quit", "Q", DoQuit],
        ]])
    menubar.add_menu(
        ["Brush", [
            ["Open...", " ", DoBrushOpen],
            *([["Generate...", " ", DoGenerateBrush]]
              if os.environ.get("PYDPAINTER_BRUSH_GENERATOR") and not getattr(sys, "frozen", False) else []),
            ["Save as...", " ", DoBrushSaveAs],
            ["Restore","B", DoBrushRestore],
            ["Size", [
                ["Stretch", "Z", DoBrushStretch],
                ["Halve", "h", DoBrushHalve],
                ["Double", "H", DoBrushDouble],
                ["Double Horiz", "X", DoBrushDoubleHoriz],
                ["Double Vert", "Y", DoBrushDoubleVert],
                ]],
            ["Flip", [
                ["Horiz", "x", DoBrushFlipX],
                ["Vert", "y", DoBrushFlipY],
                ]],
            ["Edge", [
                ["Outline", "o", DoBrushOutline],
                ["Trim", "O", DoBrushTrim],
                ]],
            ["Rotate", [
                ["90 Degrees", "z", DoBrushRotate90],
                ["Any Angle", " ", DoBrushRotateAny],
                ["Right 1\xB0", "0", DoBrushRotateRight],
                ["Left 1\xB0", "9", DoBrushRotateLeft],
                ["Set to 0\xB0", "shift-0", DoBrushSet0],
                ["Shear X", " ", DoBrushShearX],
                ["Shear Y", " ", DoBrushShearY],
                ]],
            ["Change Color", [
                ["BG -> FG", " ", DoBrushBG2FG],
                ["BG <-> FG", " ", DoBrushBGxFG],
                ["Remap", " ", DoBrushRemap],
                ["Change Transp", " ",DoBrushChangeTransp],
                ]],
            ["Bend", [
                ["Horiz", " ", DoBrushBendX],
                ["Vert", " ", DoBrushBendY],
                ]],
            ["Handle", [
                ["Center","alt-s", DoBrushHandleCenter],
                ["Corner","alt-x", DoBrushHandleCorner],
                ["Place","alt-z", DoBrushHandlePlace],
                ]],
        ]])
    menubar.add_menu(
        ["Mode", [
            ["!/Matte", "F1", DoMode],
            ["\\Color", "F2", DoMode],
            ["!/Repl", "F3", DoMode],
            ["/Smear", "F4", DoMode],
            ["/Shade", "F5", DoMode],
            ["/Blend", "F6", DoMode],
            ["/Cycle", "F7", DoMode],
            ["/Smooth","F8", DoMode],
            ["/Tint", "F9", DoMode],
            ["!/HBrite"],
        ]])

    menubar.add_menu(
        ["Anim", [
            ["Open...", " ", DoAnimOpen],
            ["!Save...", " ", DoAnimSave],
            ["Move..."],
            ["Frames", [
                ["Import...", " ", DoAnimFrameImport],
                ["Export...", " ", DoAnimFrameExport],
                ["Render Cycle", " ", DoAnimFrameRenderCycle],
                ["Set #...", " ", DoAnimFrameSetNumber],
                ["Copy to All", " ", DoAnimFrameCopyAll],
                ["Add Frames", " ", DoAnimFrameAdd],
                ["Delete Frames", " ", DoAnimFrameDelete],
                ["Delete All", " ", DoAnimFrameDeleteAll],
            ]],
            ["Control", [
                ["Set Rate...", " ", DoAnimControlSetRate],
                ["Previous", "1", DoAnimControlPrevious],
                ["Next", "2", DoAnimControlNext],
                ["Go to...", "3", DoAnimControlGoto],
                ["Play", "4", DoAnimControlPlay],
                ["Play once", "5", DoAnimControlPlayOnce],
                ["Ping-pong", "6", DoAnimControlPingPong],
            ]],
            ["Anim Brush", [
                ["Open...", " ", DoAnimBrushOpen],
                ["Save...", " ", DoAnimBrushSave],
                ["Grab Frames", "alt-b", DoAnimBrushGrabFrames],
                ["Grab Grid...", "alt-g", DoAnimBrushGrabGrid],
                ["Settings...", " ", DoAnimBrushSettings],
                ["Previous", "7", DoAnimBrushPrevious],
                ["Next", "8", DoAnimBrushNext],
            ]],
        ]])

    menubar.add_menu(
        ["Effect", [
            ["Stencil", [
                ["Make...", "~", DoStencilMake],
                ["Remake", " ", DoStencilRemake],
                ["Lock FG", " ", DoStencilLockFG],
                ["Reverse", " ", DoStencilReverse],
                ["On/Off", "`", DoStencilOnOff],
                ["Free", " ", DoStencilFree],
            ]],
            ["Background", [
                ["Fix", " ", DoBackgroundFix],
                ["Open...", " ", DoBackgroundOpen],
                ["On/Off", "ctrl-b", DoBackgroundOnOff],
                ["Free", " ", DoBackgroundFree],
            ]],
            ["Layers", [
                ["Panel", "ctrl-l", DoLayerPanel],
                ["---"],
                ["Add", " ", DoAddLayer],
                ["Clone", " ", DoClone],
                ["Merge Down", " ", DoMerge],
                ["Delete", " ", DoDelLayer],
                ["Move Up", " ", DoMoveLayer],
            ]],
            ["Perspective", [
                ["Do", " ", DoPerspectiveDo],
                ["FillScreen", " ", DoPerspectiveFillScreen],
                ["Reset", " ", DoPerspectiveReset],
                ["Center", " ", DoPerspectiveCenter],
                ["Settings...", " ", DoPerspectiveSettings],
            ]],
        ]])

    menubar.add_menu(
        ["Prefs", [
            ["/AutoGrid", " ", DoPrefsAutoGrid],
            ["/AutoTransp", " ", DoPrefsAutoTransp],
            ["/MultiCycle", " ", DoPrefsMultiCycle],
            ["/ExclBrush", " ", DoPrefsExclBrush],
            ["/Hide Menus", " ", DoPrefsHideMenus],
            ["/Force 1:1 Pixels", " ", DoPrefsForce1To1Pixels],
            ["/True Symmetry", " ", DoPrefsTrueSymmetry],
            ["/Sys File Dialog", " ", DoPrefsSysFileDialog],
            ["/CTRL Pick Override", " ", DoPrefsCtrlPickOverride],
            ["/Toolbars Outside", " ", DoPrefsToolbarsOutside],
            ["/Coords", [
                ["/Show", "|", DoPrefsCoords],
                ["/Flip", " ", DoPrefsFlipCoords],
                ["/1-Based", " ", DoPrefs1BasedCoords],
            ]],
            [" Save Config", " ", DoPrefsSave],
        ]])

    return menubar
