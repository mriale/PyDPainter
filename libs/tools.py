#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4

import contextlib
import random
import sys

with contextlib.redirect_stdout(None):
    import pygame
    from pygame.locals import *

import numpy as np

from libs.toolbar import *
from libs.toolreq import *
from libs.gadget import *
from libs.tiptext import *
from libs.clipboard import *

config = None

#Workaround for pygame timer bug:
#  https://github.com/pygame/pygame/issues/3128
#  https://github.com/pygame/pygame/pull/3062
TIMEROFF = int((2**31)-1)
DBL_CLICK = 500

def cycle():
    if config.drawmode.value == DrawMode.CYCLE:
        color = config.color
        for crange in config.cranges:
           color = crange.next_color(color)
        config.color = color

class ToolAction(Action):
    def hide(self):
        config.clear_pixel_draw_canvas()

    def get_tip(self):
        if self.gadget.id in tiptext:
            if self.gadget.id == "palette":
                palrgb_tip = list(tiptext[self.gadget.id])
                x,y = config.get_mouse_pointer_pos()
                #check for color in palette
                palg = self.gadget
                color = -1
                for i in range(len(palg.palette_bounds)):
                    x1,y1,x2,y2,colorindex = palg.palette_bounds[i]
                    if x >= x1 and x <= x1+x2-1 and y >= y1 and y <= y1+y2-1:
                        color = colorindex
                if color >= 0 and color < config.NUM_COLORS:
                    r,g,b = config.truepal[color]
                    palrgb_tip.append("Color: %d  RGB: #%02x%02x%02x (%d,%d,%d)" % (color,r,g,b,r,g,b))
                self.gadget.live_tip = True
                return palrgb_tip
            elif self.gadget.id == "swatch":
                palrgb_tip = list(tiptext[self.gadget.id])
                r,g,b = config.truepal[config.color]
                palrgb_tip.append("FG color: %d  RGB: #%02x%02x%02x (%d,%d,%d)" % (config.color,r,g,b,r,g,b))
                r,g,b = config.truepal[config.bgcolor]
                palrgb_tip.append("BG color: %d  RGB: #%02x%02x%02x (%d,%d,%d)" % (config.bgcolor,r,g,b,r,g,b))
                self.gadget.live_tip = True
                return palrgb_tip
            return tiptext[self.gadget.id]
        else:
            return [self.gadget.id]

class ToolActionMulti(ToolAction):
    def get_name(self):
        return ""

    def selected(self, attrs):
        if config.anim.num_frames > 1:
            self.gadget.state = 0
            frame_range = config.anim.ask_apply_multi(self.get_name())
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

class ToolSingleAction(ToolAction):
    pass

class ToolDragAction(ToolAction):
    """
    Generic drag tool
    """
    def drawbefore(self, coords):
        config.brush.draw(config.pixel_canvas, config.color, coords)

    def drawrubber(self, coords, buttons):
        if self.p1 == None:
            return
        if buttons[0]:
            drawline_symm(config.pixel_canvas, config.color, self.p1, coords, interrupt=True)
        elif buttons[2]:
            drawline_symm(config.pixel_canvas, config.bgcolor, self.p1, coords, interrupt=True, erase=True)

    def drawfinal(self, coords, button, set_brush=True):
        if self.p1 == None:
            return
        if button == 1:
            drawline_symm(config.pixel_canvas, config.color, self.p1, coords)
        elif button == 3:
            drawline_symm(config.pixel_canvas, config.bgcolor, self.p1, coords, erase=True)
        config.save_undo()

    def selected(self, attrs):
        config.brush.pen_down = False
        if attrs["rightclick"]:
            spacing_req(config.pixel_req_canvas)
        else:
            config.tool_selected = self.id
            if attrs["subtool"]:
                config.subtool_selected = 1
            else:
                config.subtool_selected = 0
        self.p1 = config.get_mouse_pixel_pos()

    def move(self, coords):
        config.clear_pixel_draw_canvas()
        self.drawbefore(coords)

    def mousedown(self, coords, button):
        if not button in [1,3]:
            return
        config.brush.pen_down = True
        config.cycle_handled = True
        self.p1 = coords
        config.p1 = coords
        buttons = [button==1, button==2, button==3]
        config.clear_pixel_draw_canvas()
        if buttons[0] or buttons[2]:
            self.drawrubber(coords, buttons)

    def drag(self, coords, buttons):
        if self.p1 == None:
            return
        config.cycle_handled = True
        config.clear_pixel_draw_canvas()
        if buttons[0] or buttons[2]:
            self.drawrubber(coords, buttons)

    def mouseup(self, coords, button):
        if not button in [1,3]:
            return
        if self.p1 == None:
            return
        config.p1 = None
        config.cycle_handled = True
        if config.drawing_interrupted:
            config.clear_pixel_draw_canvas()
            self.drawfinal(coords, button)
        else:
            config.save_undo()
            config.brush.pen_down = False
            self.move(coords)
            config.brush.set_framei(config.brush.endframe, doAction=False)

    def keydown(self, key, mod, unicode):
        if key == K_ESCAPE:
            config.clear_pixel_draw_canvas()
            config.brush.pen_down = False
            self.p1 = None
            self.button = None
            return True
        return False

    def leave_trace(self, coords, buttons):
        if config.ctrl_pick_override:
            return False
        t = pygame.time.get_ticks()
        if "last_trace_time" in dir(self):
            if t - self.last_trace_time > 60:
                if pygame.key.get_mods() & pygame.KMOD_CTRL:
                        button = 1 if buttons[0] else 3 if buttons[2] else 0
                        if button != 0:
                            self.drawfinal(coords, button, set_brush=False)
                            self.last_trace_time = t
                            return True
        else:
            self.last_trace_time = t
        return False

    def constrain_square(self, coords):
        coords_out = list(coords)
        if pygame.key.get_mods() & KMOD_SHIFT:
            scaleX = config.sm.scaleX
            scaleY = config.sm.scaleY
            xdiff = self.p1[0] - coords[0]
            ydiff = self.p1[1] - coords[1]
            if abs(xdiff // scaleX) > abs(ydiff // scaleY):
                coords_out[1] = self.p1[1] + int(math.copysign(scaleY * xdiff / scaleX, -ydiff))
            else:
                coords_out[0] = self.p1[0] + int(math.copysign(scaleX * ydiff / scaleY, -xdiff))
        return coords_out

class DoBIBrush(ToolAction):
    """
    Built-In brushes
    """
    brushnames = {}
    brushnames["circle"] = 1
    brushnames["square"] = 2
    brushnames["spray"] = 3
    def selected(self, attrs):
        if attrs["rightclick"]:
            return
        if config.brush.type == Brush.CUSTOM:
            was_custom = True
        else:
            was_custom = False
        config.brush.pen_down = False
        size = int(self.id[-1:])
        name = self.id[0:-1]
        btype = DoBIBrush.brushnames[name]
        config.brush.size = size
        config.brush.type = btype
        config.brush.rotate = 0
        if was_custom:
            config.setDrawMode(DrawMode.COLOR)
            config.brush.handle_type = config.brush.CENTER
            config.brush.animbrush = False

class DoDot(ToolSingleAction):
    """
    Dotted freehand tool
    """
    def hide(self):
        super().hide()

    def selected(self, attrs):
        config.brush.pen_down = False
        if attrs["rightclick"]:
            return
        config.tool_selected = self.id
        config.subtool_selected = 0

    def move(self, coords):
        config.clear_pixel_draw_canvas()
        config.brush.draw(config.pixel_canvas, config.color, coords)

    def mousedown(self, coords, button):
        if button == 1:
            config.brush.pen_down = True
            config.clear_pixel_draw_canvas()
            config.brush.draw(config.pixel_canvas, config.color, coords)
        elif button == 3:
            config.brush.pen_down = True
            config.clear_pixel_draw_canvas()
            config.brush.draw(config.pixel_canvas, config.bgcolor, coords, erase=True)
        if config.anim.num_frames > 1 and \
           button in [1,3] and \
           config.xevent.is_key_down(config.xevent.ANIM_KEYS):
            config.save_undo()
            config.anim.next_frame(doAction=False)

    def drag(self, coords, buttons):
        if buttons[0]:
            config.brush.draw(config.pixel_canvas, config.color, coords)
        elif buttons[2]:
            config.brush.draw(config.pixel_canvas, config.bgcolor, coords, erase=True)
        if config.anim.num_frames > 1 and \
           (buttons[0] or buttons[2]) and \
           config.xevent.is_key_down(config.xevent.ANIM_KEYS):
            config.save_undo()
            config.anim.next_frame(doAction=False)

    def mouseup(self, coords, button):
        if button in [1,3]:
            config.save_undo()
            config.brush.pen_down = False
            config.brush.reset_pressure_size()
            self.move(coords)

class DoDraw(ToolSingleAction):
    """
    Continuous freehand drawing/filled tool
    """
    def __init__(self, *args, **kwargs):
        self.outline = False
        super(DoDraw, self).__init__(*args, **kwargs)

    def selected(self, attrs):
        config.brush.pen_down = False
        self.outline = False
        if attrs["rightclick"]:
            if attrs["subtool"]:
                fill_req(config.pixel_req_canvas)
            return
        config.tool_selected = self.id
        if attrs["subtool"]:
            config.subtool_selected = 1
            self.polylist = [config.get_mouse_pixel_pos()]
            if pygame.key.get_mods() & pygame.KMOD_ALT:
                self.outline = True
        else:
            config.subtool_selected = 0
        self.last_coords = config.get_mouse_pixel_pos()

    def move(self, coords):
        config.clear_pixel_draw_canvas()
        if config.subtool_selected:
            drawline_symm(config.pixel_canvas, config.color, coords, coords, xormode=1, handlesymm=True)
        else:
            config.brush.draw(config.pixel_canvas, config.color, coords)

    def mousedown(self, coords, button):
        if config.subtool_selected:
            if button in [1,3]:
                drawline_symm(config.pixel_canvas, config.color, coords, coords, xormode=1)
                self.polylist = [coords]
        else:
            if button == 1:
                config.brush.pen_down = True
                config.clear_pixel_draw_canvas()
                config.brush.draw(config.pixel_canvas, config.color, coords)
                self.last_coords = coords
            elif button == 3:
                config.brush.pen_down = True
                config.clear_pixel_draw_canvas()
                config.brush.draw(config.pixel_canvas, config.bgcolor, coords, erase=True)
                self.last_coords = coords
            if config.anim.num_frames > 1 and \
               button in [1,3] and \
               config.xevent.is_key_down(config.xevent.ANIM_KEYS):
                config.save_undo()
                config.anim.next_frame(doAction=False)

    def drag(self, coords, buttons):
        if config.subtool_selected:
            if self.polylist == None:
                return
            if buttons[0] or buttons[2]:
                if self.polylist[-1] != coords:
                    drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], coords, xormode=1, handlesymm=True, skiplast=True)
                    self.polylist.append(coords)
                config.cycle_handled = True
        else:
            if buttons[0]:
                drawmode = config.drawmode.value
                if drawmode == DrawMode.CYCLE:
                    if config.brush.type != Brush.CUSTOM or config.multicycle == False:
                        drawmode = DrawMode.COLOR
                drawline_symm(config.pixel_canvas, config.color, self.last_coords, coords, drawmode=drawmode, animpaint=False)
                self.last_coords = coords
            elif buttons[2]:
                drawline_symm(config.pixel_canvas, config.bgcolor, self.last_coords, coords, erase=True, animpaint=False)
                self.last_coords = coords
            if config.anim.num_frames > 1 and \
               (buttons[0] or buttons[2]) and \
               config.xevent.is_key_down(config.xevent.ANIM_KEYS):
                config.save_undo()
                config.anim.next_frame(doAction=False)

    def mouseup(self, coords, button):
        if button in [1,3]:
            if config.subtool_selected:
                if self.polylist == None:
                    return

                config.brush.pen_down = True
                config.clear_pixel_draw_canvas()
                closed_poly = list(self.polylist)
                if len(closed_poly) > 0:
                    closed_poly.append(closed_poly[0])

                if button == 1:
                    fillpoly(config.pixel_canvas, config.color, self.polylist)
                    if self.outline:
                        drawpoly(config.pixel_canvas, config.color, closed_poly)
                elif button == 3:
                    fillpoly(config.pixel_canvas, config.bgcolor, self.polylist, erase=True)
                    if self.outline:
                        drawpoly(config.pixel_canvas, config.bgcolor, closed_poly, erase=True)
                self.polylist = [coords]

            config.save_undo()
            config.brush.pen_down = False
            config.brush.reset_pressure_size()
            self.move(coords)

    def keydown(self, key, mod, unicode):
        if config.subtool_selected:
            if key == K_ESCAPE:
                config.clear_pixel_draw_canvas()
                config.brush.pen_down = False
                self.polylist = None
                self.button = None
                return True
        return False

class DoLine(ToolDragAction):
    """
    Line tool
    """
    def drawbefore(self, coords):
        config.brush.draw(config.pixel_canvas, config.color, coords)

    def drawrubber(self, coords, buttons):
        if self.leave_trace(coords, buttons):
            return
        if buttons[0]:
            drawline_symm(config.pixel_canvas, config.color, self.p1, coords, interrupt=True)
        elif buttons[2]:
            drawline_symm(config.pixel_canvas, config.bgcolor, self.p1, coords, interrupt=True, erase=True)

    def drawfinal(self, coords, button, set_brush=True):
        config.brush.pen_down = True
        if button == 1:
            drawline_symm(config.pixel_canvas, config.color, self.p1, coords)
        elif button == 3:
            drawline_symm(config.pixel_canvas, config.bgcolor, self.p1, coords, erase=True)
        config.save_undo()
        config.brush.pen_down = False
        self.move(coords)
        if set_brush:
            config.brush.set_framei(config.brush.endframe, doAction=False)

class DoCurve(ToolSingleAction):
    """
    Curve tool
    """
    def selected(self, attrs):
        config.brush.pen_down = False
        if attrs["rightclick"]:
            spacing_req(config.pixel_req_canvas)
        else:
            config.tool_selected = self.id
        self.line_start = config.get_mouse_pixel_pos()
        self.line_end = None
        self.button = None

    def move(self, coords):
        interrupt = True
        if pygame.key.get_mods() & pygame.KMOD_CTRL:
            interrupt = False
        config.clear_pixel_draw_canvas()
        if self.line_end == None:
            config.brush.draw(config.pixel_canvas, config.color, coords)
        else:
            if self.button == 1:
                drawcurve(config.pixel_canvas, config.color, self.line_start, self.line_end, coords, interrupt=interrupt)
            elif self.button == 3:
                drawcurve(config.pixel_canvas, config.bgcolor, self.line_start, self.line_end, coords, interrupt=interrupt, erase=True)
            self.leave_trace(coords, [self.button==1, self.button==2, self.button==3])

    def mousedown(self, coords, button):
        if not button in [1,3]:
            return

        config.cycle_handled = True

        if self.line_end == None:
            config.brush.pen_down = True
            self.line_start = coords
            config.clear_pixel_draw_canvas()
            if button == 1:
                config.brush.draw(config.pixel_canvas, config.color, coords)
                config.brush.prev_frame(doAction=False)
            elif button == 3:
                config.brush.draw(config.pixel_canvas, config.bgcolor, coords, erase=True)
                config.brush.prev_frame(doAction=False)
            self.button = button
        else:
            if config.drawing_interrupted:
                config.clear_pixel_draw_canvas()
                if button == 1:
                    drawcurve(config.pixel_canvas, config.color, self.line_start, self.line_end, coords)
                elif button == 3:
                    drawcurve(config.pixel_canvas, config.bgcolor, self.line_start, self.line_end, coords, erase=True)
            config.save_undo()
            self.line_start = None
            self.line_end = None
            config.brush.pen_down = False
            self.move(coords)

    def leave_trace(self, coords, buttons):
        if config.ctrl_pick_override:
            return False
        t = pygame.time.get_ticks()
        if "last_trace_time" in dir(self):
            if t - self.last_trace_time > 60:
                if pygame.key.get_mods() & pygame.KMOD_CTRL:
                        button = 1 if buttons[0] else 3 if buttons[2] else 0
                        if button != 0:
                            if config.drawing_interrupted:
                                return False
                            config.save_undo()
                            self.last_trace_time = t
                            return True
        else:
            self.last_trace_time = t
        return False

    def drag(self, coords, buttons):
        if not (buttons[0] or buttons[2]):
            return

        interrupt = True
        if pygame.key.get_mods() & pygame.KMOD_CTRL:
            interrupt = False

        config.cycle_handled = True
        if self.line_start:
            config.clear_pixel_draw_canvas()
            if buttons[0]:
                drawline_symm(config.pixel_canvas, config.color, self.line_start, coords, interrupt=interrupt)
            elif buttons[2]:
                drawline_symm(config.pixel_canvas, config.bgcolor, self.line_start, coords, interrupt=interrupt, erase=True)
            self.leave_trace(coords, buttons)

    def mouseup(self, coords, button):
        if not button in [1,3]:
            return

        config.cycle_handled = True
        if self.line_start:
            config.clear_pixel_draw_canvas()
            if button == 1:
                drawline_symm(config.pixel_canvas, config.color, self.line_start, coords, interrupt=True)
            elif button == 3:
                drawline_symm(config.pixel_canvas, config.bgcolor, self.line_start, coords, interrupt=True, erase=True)
            self.line_end = coords

    def keydown(self, key, mod, unicode):
        if key == K_ESCAPE:
            config.clear_pixel_draw_canvas()
            config.brush.pen_down = False
            self.line_start = None
            self.line_end = None
            self.button = None
            return True
        return False

class DoFill(ToolSingleAction):
    """
    Flood Fill tool
    """
    def hide(self):
        super().hide()

    def selected(self, attrs):
        config.brush.pen_down = False
        if attrs["rightclick"]:
            fill_req(config.pixel_req_canvas)
        else:
            config.tool_selected = self.id
            config.subtool_selected = 0

    def move(self, coords):
        config.clear_pixel_draw_canvas()

    def drag(self, coords, buttons):
        config.cycle_handled = True

    def mousedown(self, coords, button):
        bounds_color = -1
        if pygame.key.get_mods() & pygame.KMOD_ALT:
            bounds_color = config.bgcolor
        if button == 1:
            floodfill(config.pixel_canvas, config.color, coords, bounds_color=bounds_color)
        elif button == 3:
            floodfill(config.pixel_canvas, config.bgcolor, coords, erase=True, bounds_color=bounds_color)

    def mouseup(self, coords, button):
        if button in [1,3]:
            config.save_undo()

class DoAirbrush(ToolSingleAction):
    """
    Airbrush tool
    """
    def draw(self, color, coords, erase=False):
        cycle()
        max_spray = 5
        if pygame.key.get_mods() & pygame.KMOD_CTRL:
            max_spray = 1
        spray = max_spray * config.get_pressure()
        count = int(spray)
        if random.random() < spray - count:
            count += 1
        count = max(1, count)
        for i in range(0,count):
            config.brush.draw(config.pixel_canvas, color, config.airbrush_coords(coords[0],coords[1]), erase=erase)

    def hide(self):
        super().hide()

    def selected(self, attrs):
        config.brush.pen_down = False
        if attrs["rightclick"]:
            self.size_airbrush()
        else:
            config.tool_selected = self.id
            config.subtool_selected = 0

    def move(self, coords):
        config.clear_pixel_draw_canvas()
        config.brush.draw(config.pixel_canvas, config.color, coords)

    def mousedown(self, coords, button):
        if button == 1:
            config.brush.pen_down = True
            config.clear_pixel_draw_canvas()
            self.draw(config.color, coords)
            pygame.time.set_timer(config.TOOLEVENT, 15)
        elif button == 3:
            config.brush.pen_down = True
            config.clear_pixel_draw_canvas()
            self.draw(config.bgcolor, coords, erase=True)
            pygame.time.set_timer(config.TOOLEVENT, 15)

    def drag(self, coords, buttons):
        if buttons[0]:
            self.draw(config.color, coords)
        elif buttons[2]:
            self.draw(config.bgcolor, coords, erase=True)

    def mouseup(self, coords, button):
        if button in [1,3]:
            pygame.time.set_timer(config.TOOLEVENT, TIMEROFF)
            config.save_undo()
            config.brush.pen_down = False
            config.brush.reset_pressure_size()
            self.move(coords)

    def size_airbrush(self):
        ax = config.aspectX
        ay = config.aspectY
        #Convert radius to lower right corner (45 degrees)
        w = int(math.sin(math.pi/4) * config.airbrush_size / ax)
        ow = w
        h = int(math.sin(math.pi/4) * config.airbrush_size / ay)
        oh = h
        point_coords = (0,0)
        mpoint_coords = point_coords
        pixel_req_rect_bak = config.pixel_req_rect
        config.pixel_req_rect = None
        config.recompose()
        dragging = False
        point_placed = False
        first_time = True
        xor_props = PrimProps()
        xor_props.xor = True

        while not point_placed:
            config.cursor.shape = config.cursor.RESIZE
            event = config.xevent.poll()
            while event.type == pygame.MOUSEMOTION and config.xevent.peek((MOUSEMOTION)):
                #get rid of extra mouse movements
                event = config.xevent.poll()

            if event.type == pygame.NOEVENT and not first_time:
                event = config.xevent.wait()

            mouseX, mouseY = config.get_mouse_pixel_pos(event, ignore_grid=True)
            if not dragging:
                point_coords = (mouseX-w, mouseY-h)
                mpoint_coords = (mouseX, mouseY)
            if event.type == MOUSEMOTION:
                if dragging:
                    diffX = (mouseX - mpoint_coords[0]) // ax
                    diffY = (mouseY - mpoint_coords[1]) // ay
                    h = oh + diffY
                    if h == 0:
                        h = 1
                    w = ow + diffX
                    if w == 0:
                        w = 1
            elif event.type == MOUSEBUTTONDOWN:
                dragging = True
            elif event.type == MOUSEBUTTONUP and dragging:
                point_placed = True
                config.airbrush_size = radius
            elif event.type == KEYDOWN:
                if event.key == K_ESCAPE:
                    point_placed = True

            config.clear_pixel_draw_canvas()

            pcx,pcy = point_coords
            radius = int(math.sqrt(w*w + h*h))
            if ax == ay:
                fillcircle(config.pixel_canvas, 1, (pcx, pcy), radius, primprops=xor_props)
            else:
                fillellipse(config.pixel_canvas, 1, (pcx, pcy), radius*ax, radius*ay, primprops=xor_props)

            config.menutitle_extra = str(pcx) + ", " + str(pcy) + ", " + str(w) + ", " + str(h)
            config.recompose()
            first_time = False

        config.menutitle_extra = ""
        config.pixel_req_rect = pixel_req_rect_bak
        config.clear_pixel_draw_canvas()
        config.recompose()


class DoRect(ToolDragAction):
    """
    Rectangle tool
    """
    def selected(self, attrs):
        config.brush.pen_down = False
        if attrs["rightclick"]:
            if attrs["subtool"]:
                accepted = fill_req(config.pixel_req_canvas)
            else:
                accepted = spacing_req(config.pixel_req_canvas)
            if accepted:
                config.toolbar.click(self.gadget, MOUSEBUTTONDOWN,
                                     subtool=attrs["subtool"])
            return
        config.enable_constrain = False
        super().selected(attrs)

    def deselected(self, attrs):
        config.enable_constrain = True
        super().deselected(attrs)

    def drawbefore(self, coords):
        mouseX, mouseY = coords
        drawxorcross(config.pixel_canvas, mouseX, mouseY)
        if config.subtool_selected == 0:
            config.brush.draw(config.pixel_canvas, config.color, coords)

    def drawrubber(self, coords, buttons):
        coords = self.constrain_square(coords)
        if self.leave_trace(coords, buttons):
            return
        if buttons[0]:
            drawrect(config.pixel_canvas, config.color, self.p1, coords, filled=config.subtool_selected, interrupt=True)
        elif buttons[2]:
            drawrect(config.pixel_canvas, config.bgcolor, self.p1, coords, filled=config.subtool_selected, interrupt=True, erase=True)

    def drawfinal(self, coords, button, set_brush=True):
        config.brush.pen_down = True
        coords = self.constrain_square(coords)
        if button == 1:
            drawrect(config.pixel_canvas, config.color, self.p1, coords, filled=config.subtool_selected)
        elif button == 3:
            drawrect(config.pixel_canvas, config.bgcolor, self.p1, coords, filled=config.subtool_selected, erase=True)
        config.save_undo()
        config.brush.pen_down = False
        if config.subtool_selected:
            cycle()
        if set_brush:
            config.brush.set_framei(config.brush.endframe, doAction=False)

class DoCircle(ToolDragAction):
    """
    Circle tool
    """
    def selected(self, attrs):
        config.brush.pen_down = False
        if attrs["rightclick"]:
            if attrs["subtool"]:
                accepted = fill_req(config.pixel_req_canvas)
            else:
                accepted = spacing_req(config.pixel_req_canvas)
            if accepted:
                config.toolbar.click(self.gadget, MOUSEBUTTONDOWN,
                                     subtool=attrs["subtool"])
            return
        super().selected(attrs)

    def drawbefore(self, coords):
        mouseX, mouseY = coords
        drawxorcross(config.pixel_canvas, mouseX, mouseY)
        if config.subtool_selected == 0:
            config.brush.draw(config.pixel_canvas, config.color, coords)

    def drawrubber(self, coords, buttons):
        if self.leave_trace(coords, buttons):
            return
        mouseX, mouseY = coords
        startX, startY = self.p1
        ax = config.aspectX
        ay = config.aspectY
        dx = (mouseX-startX)//ax
        dy = (mouseY-startY)//ay
        radius = int(math.sqrt(dx*dx + dy*dy))
        if buttons[0]:
            if ax == ay:
                drawcircle(config.pixel_canvas, config.color, self.p1, radius, filled=config.subtool_selected, interrupt=True)
            else:
                drawellipse(config.pixel_canvas, config.color, self.p1, radius*ax, radius*ay, filled=config.subtool_selected, interrupt=True)
        elif buttons[2]:
            if ax == ay:
                drawcircle(config.pixel_canvas, config.bgcolor, self.p1, radius, filled=config.subtool_selected, interrupt=True, erase=True)
            else:
                drawellipse(config.pixel_canvas, config.bgcolor, self.p1, radius*ax, radius*ay, filled=config.subtool_selected, interrupt=True, erase=True)

    def drawfinal(self, coords, button, set_brush=True):
        config.brush.pen_down = True
        mouseX, mouseY = coords
        startX, startY = self.p1
        ax = config.aspectX
        ay = config.aspectY
        dx = (mouseX-startX)//ax
        dy = (mouseY-startY)//ay
        radius = int(math.sqrt(dx*dx + dy*dy))
        if button == 1:
            if ax == ay:
                drawcircle(config.pixel_canvas, config.color, self.p1, radius, filled=config.subtool_selected)
            else:
                drawellipse(config.pixel_canvas, config.color, self.p1, radius*ax, radius*ay, filled=config.subtool_selected)
        elif button == 3:
            if ax == ay:
                drawcircle(config.pixel_canvas, config.bgcolor, self.p1, radius, filled=config.subtool_selected, erase=True)
            else:
                drawellipse(config.pixel_canvas, config.bgcolor, self.p1, radius*ax, radius*ay, filled=config.subtool_selected, erase=True)
        config.save_undo()
        config.brush.pen_down = False
        if config.subtool_selected:
            cycle()
        if set_brush:
            config.brush.set_framei(config.brush.endframe, doAction=False)

class DoEllipse(ToolDragAction):
    """
    Ellipse tool
    """
    ST_CENTER = 0
    ST_XY = 1
    ST_ROTATE = 2
    def selected(self, attrs):
        config.brush.pen_down = False
        if attrs["rightclick"]:
            if attrs["subtool"]:
                accepted = fill_req(config.pixel_req_canvas)
            else:
                accepted = spacing_req(config.pixel_req_canvas)
            if accepted:
                config.toolbar.click(self.gadget, MOUSEBUTTONDOWN,
                                     subtool=attrs["subtool"])
        else:
            super().selected(attrs)
        self.p1 = config.get_mouse_pixel_pos()
        self.p2 = None
        self.p3 = None
        self.button = None
        self.state = self.ST_CENTER

    def move(self, coords):
        mouseX, mouseY = coords
        interrupt = True
        if pygame.key.get_mods() & pygame.KMOD_CTRL:
            interrupt = False
        config.clear_pixel_draw_canvas()
        if self.state == self.ST_CENTER:
            drawxorcross(config.pixel_canvas, mouseX, mouseY)
            if config.subtool_selected == 0:
                config.brush.draw(config.pixel_canvas, config.color, coords)
        elif self.state == self.ST_XY:
            startX, startY = self.p1
            radiusX = int(abs(mouseX-startX))
            radiusY = int(abs(mouseY-startY))
            if self.button == 1:
                drawellipse(config.pixel_canvas, config.color, self.p1, radiusX, radiusY, filled=config.subtool_selected, interrupt=interrupt)
            elif self.button == 3:
                drawellipse(config.pixel_canvas, config.bgcolor, self.p1, radiusX, radiusY, filled=config.subtool_selected, interrupt=interrupt, erase=True)
            self.leave_trace(coords, [self.button==1, self.button==2, self.button==3])

    def leave_trace(self, coords, buttons):
        if config.ctrl_pick_override:
            return False
        t = pygame.time.get_ticks()
        if "last_trace_time" in dir(self):
            if t - self.last_trace_time > 60:
                if pygame.key.get_mods() & pygame.KMOD_CTRL:
                        button = 1 if buttons[0] else 3 if buttons[2] else 0
                        if button != 0:
                            if config.drawing_interrupted:
                                return False
                            config.save_undo()
                            self.last_trace_time = t
                            return True
        else:
            self.last_trace_time = t
        return False

    def mousedown(self, coords, button):
        if not button in [1,3]:
            return

        config.cycle_handled = True
        interrupt = True
        if pygame.key.get_mods() & pygame.KMOD_CTRL:
            interrupt = False

        if self.state == self.ST_CENTER:
            config.brush.pen_down = True
            self.p1 = coords
            config.p1 = coords
            config.clear_pixel_draw_canvas()
            if button == 1:
                config.brush.draw(config.pixel_canvas, config.color, coords)
                config.brush.prev_frame(doAction=False)
            elif button == 3:
                config.brush.draw(config.pixel_canvas, config.bgcolor, coords, erase=True)
                config.brush.prev_frame(doAction=False)
            self.button = button
            self.state = self.ST_XY
        elif self.state == self.ST_XY:
            self.p2 = coords
            mouseX, mouseY = coords
            startX, startY = self.p1
            radiusX = int(abs(mouseX-startX))
            radiusY = int(abs(mouseY-startY))
            if config.drawing_interrupted:
                config.clear_pixel_draw_canvas()
                if button == 1:
                    drawellipse(config.pixel_canvas, config.color, self.p1, radiusX, radiusY, filled=config.subtool_selected, interrupt=interrupt)
                elif button == 3:
                    drawellipse(config.pixel_canvas, config.bgcolor, self.p1, radiusX, radiusY, filled=config.subtool_selected, interrupt=interrupt, erase=True)
            self.state = self.ST_ROTATE
        elif self.state == self.ST_ROTATE:
            if config.drawing_interrupted:
                if button == 1:
                    drawellipse(config.pixel_canvas, config.color, self.p1, radiusX, radiusY, filled=config.subtool_selected)
                elif button == 3:
                    drawellipse(config.pixel_canvas, config.bgcolor, self.p1, radiusX, radiusY, filled=config.subtool_selected, erase=True)
            config.save_undo()
            self.p1 = None
            self.p2 = None
            self.p3 = None
            config.p1 = None
            config.brush.pen_down = False
            self.move(coords)

    def drag(self, coords, buttons):
        if not (buttons[0] or buttons[2]):
            return

        if self.leave_trace(coords, buttons):
            return

        interrupt = True
        if pygame.key.get_mods() & pygame.KMOD_CTRL:
            interrupt = False

        config.cycle_handled = True
        if self.state == self.ST_XY:
            config.clear_pixel_draw_canvas()
            mouseX, mouseY = coords
            startX, startY = self.p1
            radiusX = int(abs(mouseX-startX))
            radiusY = int(abs(mouseY-startY))
            if buttons[0]:
                drawellipse(config.pixel_canvas, config.color, self.p1, radiusX, radiusY, filled=config.subtool_selected, interrupt=interrupt)
            elif buttons[2]:
                drawellipse(config.pixel_canvas, config.bgcolor, self.p1, radiusX, radiusY, filled=config.subtool_selected, interrupt=interrupt, erase=True)
        elif self.state == self.ST_ROTATE:
            config.clear_pixel_draw_canvas()
            ax = config.aspectX
            ay = config.aspectY
            p2x, p2y = self.p2
            p1x, p1y = self.p1
            radiusX = int(abs(p2x-p1x))
            radiusY = int(abs(p2y-p1y))
            mouseX, mouseY = coords
            angle0 = math.atan2((p2y-p1y)/ay, (p2x-p1x)/ax) * (180.0/math.pi)
            angle = math.atan2((mouseY-p1y)/ay, (mouseX-p1x)/ax) * (180.0/math.pi) - angle0
            config.menubar.title_right = ("%d"+chr(0xB0))%((angle))
            if buttons[0]:
                drawellipse(config.pixel_canvas, config.color, self.p1, radiusX, radiusY, filled=config.subtool_selected, interrupt=interrupt, angle=angle)
            elif buttons[2]:
                drawellipse(config.pixel_canvas, config.bgcolor, self.p1, radiusX, radiusY, filled=config.subtool_selected, interrupt=interrupt, angle=angle, erase=True)

    def mouseup(self, coords, button):
        if not button in [1,3]:
            return

        interrupt = True
        if pygame.key.get_mods() & pygame.KMOD_CTRL:
            interrupt = False

        config.cycle_handled = True
        if self.state == self.ST_XY:
            if config.drawing_interrupted:
                config.clear_pixel_draw_canvas()
                mouseX, mouseY = coords
                startX, startY = self.p1
                radiusX = int(abs(mouseX-startX))
                radiusY = int(abs(mouseY-startY))
                if button == 1:
                    drawellipse(config.pixel_canvas, config.color, self.p1, radiusX, radiusY, filled=config.subtool_selected, interrupt=interrupt)
                elif button == 3:
                    drawellipse(config.pixel_canvas, config.bgcolor, self.p1, radiusX, radiusY, filled=config.subtool_selected, interrupt=interrupt, erase=True)
        elif self.state == self.ST_ROTATE:
            ax = config.aspectX
            ay = config.aspectY
            p2x, p2y = self.p2
            p1x, p1y = self.p1
            radiusX = int(abs(p2x-p1x))
            radiusY = int(abs(p2y-p1y))
            mouseX, mouseY = coords
            angle0 = math.atan2((p2y-p1y)/ay, (p2x-p1x)/ax) * (180.0/math.pi)
            angle = math.atan2((mouseY-p1y)/ay, (mouseX-p1x)/ax) * (180.0/math.pi) - angle0
            if config.drawing_interrupted:
                config.clear_pixel_draw_canvas()
                if button == 1:
                    drawellipse(config.pixel_canvas, config.color, self.p1, radiusX, radiusY, filled=config.subtool_selected, angle=angle)
                elif button == 3:
                    drawellipse(config.pixel_canvas, config.bgcolor, self.p1, radiusX, radiusY, filled=config.subtool_selected, angle=angle, erase=True)
            self.p1 = None
            self.p2 = None
            self.p3 = None
            config.p1 = None
            self.state = self.ST_CENTER
            config.save_undo()
            config.brush.pen_down = False
            self.move(coords)
            if config.subtool_selected:
                cycle()

    def keydown(self, key, mod, unicode):
        if key == K_ESCAPE:
            config.clear_pixel_draw_canvas()
            config.brush.pen_down = False
            self.p1 = None
            self.p2 = None
            self.p3 = None
            config.p1 = None
            self.button = None
            self.state = self.ST_CENTER
            return True
        return False

class DoPoly(ToolSingleAction):
    """
    Polygon tool dispatcher
    """
    def __init__(self, id=None, gadget=None):
        self.polylist = []
        self.hidden = False
        self.p1w,self.p1h = (2,2)
        self.do_poly_line = DoPolyLine(id=id, gadget=gadget)
        self.do_poly_fill = DoPolyFill(id=id, gadget=gadget)
        super(ToolSingleAction, self).__init__(id=id, gadget=gadget)

    def draw_p1(self):
        if len(self.polylist) == 0:
            return
        p1x,p1y = self.polylist[0]
        w,h = (self.p1w,self.p1h)
        drawrect(config.pixel_canvas, config.color, (p1x-w,p1y-h), (p1x+w,p1y+h), xormode=True, handlesymm=False)

    def in_p1_rect(self, coords):
        if len(self.polylist) == 0:
            return False
        p1x,p1y = self.polylist[0]
        w,h = (self.p1w,self.p1h)
        x,y = coords
        return x >= p1x-w and x <= p1x+w and y >= p1y-h and y <= p1y+h

    def selected(self, attrs):
        config.brush.pen_down = False
        if attrs["rightclick"]:
            if attrs["subtool"]:
                accepted = fill_req(config.pixel_req_canvas)
            else:
                accepted = spacing_req(config.pixel_req_canvas)
            if accepted:
                config.toolbar.click(self.gadget, MOUSEBUTTONDOWN,
                                     subtool=attrs["subtool"])
            return

        config.tool_selected = self.id
        if attrs["subtool"]:
            config.subtool_selected = 1
        else:
            config.subtool_selected = 0
        self.do_poly_line.polylist = []
        self.do_poly_fill.polylist = []
        self.do_poly_line.last_coords = config.get_mouse_pixel_pos()
        self.do_poly_fill.last_coords = config.get_mouse_pixel_pos()
        self.do_poly_line.hidden = False
        self.do_poly_fill.hidden = False

    def hide(self):
        if config.subtool_selected:
            self.do_poly_fill.hide()
        else:
            self.do_poly_line.hide()

    def move(self, coords):
        if config.subtool_selected:
            self.do_poly_fill.move(coords)
        else:
            self.do_poly_line.move(coords)

    def mousedown(self, coords, button):
        if config.subtool_selected:
            self.do_poly_fill.mousedown(coords, button)
        else:
            self.do_poly_line.mousedown(coords, button)

    def drag(self, coords, buttons):
        if config.subtool_selected:
            self.do_poly_fill.drag(coords, buttons)
        else:
            self.do_poly_line.drag(coords, buttons)

    def mouseup(self, coords, button):
        if config.subtool_selected:
            self.do_poly_fill.mouseup(coords, button)
        else:
            self.do_poly_line.mouseup(coords, button)

    def keydown(self, key, mod, unicode):
        if key == K_ESCAPE:
            config.clear_pixel_draw_canvas()
            self.do_poly_line.polylist = []
            self.do_poly_fill.polylist = []
            self.do_poly_line.last_coords = config.get_mouse_pixel_pos()
            self.do_poly_fill.last_coords = config.get_mouse_pixel_pos()
            self.do_poly_line.hidden = False
            self.do_poly_fill.hidden = False
            return True
        return False

class DoPolyLine(DoPoly):
    """
    Polygon tool - lines
    """
    def __init__(self, id=None, gadget=None):
        self.polylist = []
        self.hidden = False
        self.p1w,self.p1h = (2,2)
        self.click_ticks = [[0,0]] * 10
        super(ToolSingleAction, self).__init__(id=id, gadget=gadget)

    def hide(self):
        if self.hidden:
            return
        config.clear_pixel_draw_canvas()
        self.hidden = True

    def move(self, coords):
        self.p1w,self.p1h = (config.brush.rect[2]//2+2, config.brush.rect[3]//2+2)
        config.clear_pixel_draw_canvas()
        if len(self.polylist) > 0:
            drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], coords, handlesymm=True, interrupt=True)
            self.draw_p1()
        else:
            config.brush.draw(config.pixel_canvas, config.color, coords)
        self.hidden = False

    def mousedown(self, coords, button):
        self.click_ticks[button] = [self.click_ticks[button][1], pygame.time.get_ticks()]
        if button in [1,3]:
            if len(self.polylist) == 0:
                if button == 1:
                    config.brush.pen_down = True
                    config.brush.draw(config.pixel_canvas, config.color, coords)
                    config.brush.prev_frame(doAction=False)
                    self.polylist.append(coords)
                    self.last_coords = coords
                    self.draw_p1()
                elif button == 3:
                    config.brush.pen_down = True
                    config.brush.draw(config.pixel_canvas, config.bgcolor, coords, erase=True)
                    config.brush.prev_frame(doAction=False)
                    self.polylist.append(coords)
                    self.last_coords = coords
                    self.draw_p1()
        self.hidden = False

    def drag(self, coords, buttons):
        if buttons[0]:
            config.clear_pixel_draw_canvas()
            if len(self.polylist) > 0:
                drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], coords, handlesymm=True, interrupt=True)
                self.draw_p1()
            else:
                config.brush.draw(config.pixel_canvas, config.color, coords)
            self.last_coords = coords
        elif buttons[2]:
            config.clear_pixel_draw_canvas()
            if len(self.polylist) > 0:
                drawline_symm(config.pixel_canvas, config.bgcolor, self.polylist[-1], coords, handlesymm=True, interrupt=True, erase=True)
                self.draw_p1()
            else:
                config.brush.draw(config.pixel_canvas, config.bgcolor, coords, erase=True)
            self.last_coords = coords
        self.hidden = False

    def mouseup(self, coords, button):
        if button in [1,3]:
            if self.in_p1_rect(coords) and len(self.polylist) > 2:
                coords = self.polylist[0]
            if button == 1:
                if config.drawing_interrupted:
                    config.clear_pixel_draw_canvas()
                    if len(self.polylist) > 0:
                        drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], coords, handlesymm=True)
                    else:
                        config.brush.draw(config.pixel_canvas, config.color, coords)
                else:
                    self.draw_p1()
                config.save_undo()
                self.polylist.append(coords)
                self.last_coords = coords
                if (self.in_p1_rect(coords) and len(self.polylist) > 2) or \
                    self.click_ticks[button][1] - self.click_ticks[button][0] < DBL_CLICK:
                    config.brush.pen_down = False
                    self.polylist = []
                config.brush.set_framei(config.brush.endframe, doAction=False)
            elif button == 3:
                if config.drawing_interrupted:
                    config.clear_pixel_draw_canvas()
                    if len(self.polylist) > 0:
                        drawline_symm(config.pixel_canvas, config.bgcolor, self.polylist[-1], coords, handlesymm=True, erase=True)
                    else:
                        config.brush.draw(config.pixel_canvas, config.bgcolor, coords, erase=True)
                else:
                    self.draw_p1()
                config.save_undo()
                self.polylist.append(coords)
                self.last_coords = coords
                if (self.in_p1_rect(coords) and len(self.polylist) > 2) or \
                    self.click_ticks[button][1] - self.click_ticks[button][0] < DBL_CLICK:
                    config.brush.pen_down = False
                    self.polylist = []
                config.brush.set_framei(config.brush.endframe, doAction=False)
            self.move(coords)
        self.hidden = False

class DoPolyFill(DoPoly):
    """
    Polygon tool - filled
    """
    def __init__(self, id=None, gadget=None):
        self.polylist = []
        self.hidden = False
        self.p1w,self.p1h = (2,2)
        self.click_ticks = [[0,0]] * 10
        super(ToolSingleAction, self).__init__(id=id, gadget=gadget)

    def hide(self):
        if self.hidden:
            return
        if len(self.polylist) > 0:
            drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], self.last_coords, xormode=1, handlesymm=True, skiplast=True)
        else:
            config.clear_pixel_draw_canvas()
        self.hidden = True

    def move(self, coords):
        self.p1w,self.p1h = (2,2)
        if len(self.polylist) > 0:
            if self.hidden:
                drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], coords, xormode=1, handlesymm=True, skiplast=True)
            else:
                drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], self.last_coords, xormode=1, handlesymm=True, skiplast=True)
                drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], coords, xormode=1, handlesymm=True, skiplast=True)
        else:
            config.clear_pixel_draw_canvas()
            drawline_symm(config.pixel_canvas, config.color, coords, coords, xormode=1, handlesymm=True)
        self.last_coords = coords
        self.hidden = False

    def mousedown(self, coords, button):
        self.click_ticks[button] = [self.click_ticks[button][1], pygame.time.get_ticks()]
        if button in [1,3]:
            if len(self.polylist) == 0:
                drawline_symm(config.pixel_canvas, config.color, self.last_coords, self.last_coords, xormode=1, handlesymm=True)
                self.polylist.append(coords)
                self.last_coords = coords
                self.draw_p1()
        self.hidden = False
        config.cycle_handled = True

    def drag(self, coords, buttons):
        if (buttons[0] or buttons[2]) and len(self.polylist) > 1:
            drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], self.last_coords, xormode=1, handlesymm=True, skiplast=True)
            drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], coords, xormode=1, handlesymm=True, skiplast=True)
            self.last_coords = coords
        self.hidden = False
        config.cycle_handled = True

    def mouseup(self, coords, button):
        if button in [1,3]:
            drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], self.last_coords, xormode=1, handlesymm=True, skiplast=True)
            if self.in_p1_rect(coords) and len(self.polylist) > 2:
                coords = self.polylist[0]
            drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], coords, xormode=1, handlesymm=True, skiplast=True)
            self.polylist.append(coords)
            self.last_coords = coords
            if (self.in_p1_rect(coords) and len(self.polylist) > 2) or \
                self.click_ticks[button][1] - self.click_ticks[button][0] < DBL_CLICK:
                if button == 1:
                    config.clear_pixel_draw_canvas()
                    fillpoly(config.pixel_canvas, config.color, self.polylist)
                    self.polylist = []
                    config.save_undo()
                    cycle()
                elif button == 3:
                    config.clear_pixel_draw_canvas()
                    fillpoly(config.pixel_canvas, config.bgcolor, self.polylist, erase=True)
                    self.polylist = []
                    config.save_undo()
            else:
                if button == 1:
                    #config.clear_pixel_draw_canvas()
                    if len(self.polylist) > 0:
                        drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], coords, xormode=1, handlesymm=True, skiplast=True)
                    else:
                        drawline_symm(config.pixel_canvas, config.color, coords, coords, xormode=1, handlesymm=True, skiplast=True)
                    #config.save_undo()
                    self.polylist.append(coords)
                    self.last_coords = coords
                elif button == 3:
                    #config.clear_pixel_draw_canvas()
                    if len(self.polylist) > 0:
                        drawline_symm(config.pixel_canvas, config.bgcolor, self.polylist[-1], coords, xormode=1, handlesymm=True, skiplast=True)
                    else:
                        drawline_symm(config.pixel_canvas, config.bgcolor, coords, coords, xormode=1, handlesymm=True, skiplast=True)
                    #config.save_undo()
                    self.polylist.append(coords)
                    self.last_coords = coords
        self.hidden = False

class DoText(ToolSingleAction):
    """
    Text tool
    """
    def __init__(self, id=None, gadget=None):
        self.pos = None
        self.text = ""
        self.font = config.text_tool_font
        self.fontsize = self.font.size("M")
        self.baseline = self.font.get_ascent()
        self.lastblink = 0
        self.box_on = False
        super(ToolSingleAction, self).__init__(id=id, gadget=gadget)

    def hide(self):
        if self.box_on:
            self.drawbox(self.pos)
            self.box_on = False

    def selected(self, attrs):
        config.brush.pen_down = False
        if attrs["rightclick"]:
            font_req(config.pixel_req_canvas)
            return

        config.tool_selected = self.id
        config.subtool_selected = 0
        self.cleartext()
        config.stop_cycling()
        fontmult = 1
        if config.aspectX != config.aspectY:
            fontmult = 2
        config.text_tool_font = pygame.font.Font(pygame.font.match_font(config.text_tool_font_name, bold=config.text_tool_font_bold, italic=config.text_tool_font_italic), config.text_tool_font_size * fontmult)

    def deselected(self, attrs):
        self.stamptext()
        pygame.time.set_timer(config.TOOLEVENT, TIMEROFF)

    def drawbox(self, coords):
        if coords == None:
            return
        self.font = config.text_tool_font
        self.fontsize = self.font.size("M")
        self.baseline = self.font.get_ascent()
        ax = 1
        ay = 1
        if config.aspectX != config.aspectY:
            if config.aspectX == 2:
                ay = 2
            else:
                ax = 2
        mx, my = coords
        fw,fh = self.fontsize
        fw //= ax
        fh //= ay
        fb = self.baseline
        fb //= ay
        ssx,ssy = self.font.size(self.text)
        ssx //= ax
        ssy //= ay
        mx += ssx
        drawrect(config.pixel_canvas, config.color,
            (mx, my-fh), (mx+fw, my-fb+fh), xormode=True, handlesymm=False)
        drawline(config.pixel_canvas, config.color,
            (mx+1,my), (mx+fw-1,my), xormode=True, handlesymm=False)

    def drawtext(self, coords):
        config.stop_cycling()
        if coords != None and self.text != "":
            ax = 1
            ay = 1
            if config.aspectX != config.aspectY:
                if config.aspectX == 2:
                    ay = 2
                else:
                    ax = 2
            self.font = config.text_tool_font
            self.fontsize = self.font.size("M")
            self.baseline = self.font.get_ascent()
            mx, my = coords
            my -= self.baseline // ay
            surf = self.font.render(self.text, config.text_tool_font_antialias, config.pixel_canvas.unmap_rgb(config.color))
            if config.aspectX != config.aspectY:
                sx,sy = surf.get_size()
                if config.aspectX == 2:
                    sy //= 2
                else:
                    sx //= 2
                if config.text_tool_font_antialias:
                    surf = pygame.transform.smoothscale(surf, (sx,sy))
                else:
                    surf = pygame.transform.scale(surf, (sx,sy))

            w, h = config.pixel_canvas.get_size()
            x0 = max(0, mx)
            y0 = max(0, my)
            x1 = min(w, mx + surf.get_width())
            y1 = min(h, my + surf.get_height())
            if x1 <= x0 or y1 <= y0:
                return
            sub = surf.subsurface((x0 - mx, y0 - my, x1 - x0, y1 - y0))

            # Work out which pixels belong to the glyphs so only those get
            # written to the layer; the rest of the box stays untouched.
            if sub.get_flags() & pygame.SRCALPHA:
                alpha = pygame.surfarray.array_alpha(sub)
                mask = alpha > 0
            else:
                key = sub.get_colorkey()
                glyph_rgb = pygame.surfarray.array3d(sub)
                if key is None:
                    mask = np.ones(glyph_rgb.shape[:2], dtype=bool)
                else:
                    mask = np.any(glyph_rgb != np.array(key[:3], dtype=glyph_rgb.dtype),
                                  axis=2)
            if not mask.any():
                return

            # Anti-alias against the composite, not the active layer, so
            # transparent layers do not produce fringes.
            composite = config.layers.composite()
            region = composite.subsurface((x0, y0, x1 - x0, y1 - y0)).copy()
            backdrop = pygame.Surface(region.get_size(), 0)
            backdrop.blit(region, (0, 0))
            backdrop.blit(sub, (0, 0))
            text_img = convert8(backdrop, config.pal)

            src = pygame.surfarray.array2d(text_img)
            dst = pygame.surfarray.pixels2d(config.pixel_canvas)
            try:
                dst[x0:x1, y0:y1][mask] = src[mask]
            finally:
                del dst

    def stamptext(self):
        config.clear_pixel_draw_canvas()
        if self.text != "":
            self.drawtext(self.pos)
            config.save_undo()
            self.text = ""
        self.pos = None

    def move(self, coords):
        if self.pos == None:
            pygame.time.set_timer(config.TOOLEVENT, TIMEROFF)
            config.clear_pixel_draw_canvas()
            self.drawbox(coords)
            self.box_on = True
        else:
            if pygame.time.get_ticks() - self.lastblink >= 500:
                self.drawbox(self.pos)
                self.box_on = not self.box_on
                self.lastblink = pygame.time.get_ticks()

    def drag(self, coords, button):
        config.clear_pixel_draw_canvas()
        self.drawbox(coords)
        self.box_on = True
        pygame.time.set_timer(config.TOOLEVENT, TIMEROFF)

    def mousedown(self, coords, button):
        if button in [1,3]:
            if self.pos == None:
                self.drawbox(coords)
                self.box_on = True
            else:
                self.stamptext()
                self.drawbox(coords)
                self.box_on = True

    def mouseup(self, coords, button):
        if button in [1,3]:
            config.clear_pixel_draw_canvas()
            self.text = ""
            pygame.time.set_timer(config.TOOLEVENT, 100)
            self.pos = coords
            self.drawbox(coords)
            self.box_on = True
            self.lastblink = pygame.time.get_ticks()

    def keydown(self, key, mod, unicode):
        if self.pos == None:
            return False

        if (mod & KMOD_CTRL and key == K_v) or (mod & KMOD_SHIFT and key == K_INSERT):
            clipboard_text = clipboard_get_text()

            if clipboard_text:
                ay = 1
                if config.aspectX != config.aspectY and config.aspectX == 2:
                    ay = 2
                lines = clipboard_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
                for i, line in enumerate(lines):
                    self.text += line
                    if i < len(lines) - 1:
                        pos = self.pos
                        self.stamptext()
                        self.pos = [pos[0], pos[1] + (self.fontsize[1] // ay)]
        elif mod & KMOD_CTRL or mod & KMOD_ALT or mod & KMOD_META:
            return False
        else:
            ax = 1
            ay = 1
            if config.aspectX != config.aspectY:
                if config.aspectX == 2:
                    ay = 2
                else:
                    ax = 2

            if key == K_BACKSPACE:
                self.text = self.text[:-1]
            elif key == K_RETURN:
                pos = self.pos
                self.stamptext()
                self.pos = [pos[0], pos[1]+(self.fontsize[1]//ay)]
            elif key == K_ESCAPE:
                self.stamptext()
                config.toolbar.click(config.toolbar.tool_id("draw"), MOUSEBUTTONDOWN)
                return True
            elif key == K_TAB:
                pass
            elif key == K_DELETE:
                pass
            else:
                self.text += unicode

        config.clear_pixel_draw_canvas()
        self.drawtext(self.pos)
        self.drawbox(self.pos)
        self.box_on = True
        self.lastblink = pygame.time.get_ticks()
        return True

    def cleartext(self):
        self.pos = None
        self.text = ""
        self.box_on = False

class DoBrush(ToolSingleAction):
    """
    Brush tool dispatcher
    """
    def __init__(self, id=None, gadget=None):
        self.polylist = []
        self.hidden = False
        self.p1w,self.p1h = (2,2)
        self.do_brush_rect = DoBrushRect(id=id, gadget=gadget)
        self.do_brush_poly = DoBrushPoly(id=id, gadget=gadget)
        self.animbrush = False
        super(ToolSingleAction, self).__init__(id=id, gadget=gadget)

    def draw_p1(self):
        if len(self.polylist) == 0:
            return
        p1x,p1y = self.polylist[0]
        w,h = (self.p1w,self.p1h)
        drawrect(config.pixel_canvas, config.color, (p1x-w,p1y-h), (p1x+w,p1y+h), xormode=True, handlesymm=False)

    def in_p1_rect(self, coords):
        if len(self.polylist) == 0:
            return False
        p1x,p1y = self.polylist[0]
        w,h = (self.p1w,self.p1h)
        x,y = coords
        return x >= p1x-w and x <= p1x+w and y >= p1y-h and y <= p1y+h

    def selected(self, attrs):
        if attrs["rightclick"]:
            config.menubar.menu_id("brush").menu_id("restore").action.selected("")
            return

        config.brush.pen_down = False
        if config.tool_selected == self.id:
            config.subtool_selected = 0 if config.subtool_selected else 1
        else:
            config.subtool_selected = 0

        # Animbrush
        if "animbrush" in attrs or \
           config.xevent.is_key_down(config.xevent.ANIM_KEYS):
            self.animbrush = True
        else:
            self.animbrush = False
        self.do_brush_rect.animbrush = self.animbrush
        self.do_brush_poly.animbrush = self.animbrush

        config.tool_selected = self.id
        self.gadget.state = config.subtool_selected + 1
        self.gadget.need_redraw = True
        self.p1 = config.get_mouse_pixel_pos()

        self.do_brush_poly.polylist = []
        self.do_brush_rect.last_coords = config.get_mouse_pixel_pos()
        self.do_brush_poly.last_coords = config.get_mouse_pixel_pos()
        self.do_brush_rect.hidden = False
        self.do_brush_poly.hidden = False
        self.do_brush_rect.p1 = self.p1
        if not config.subtool_selected:
            config.enable_constrain = False

    def deselected(self, attrs):
        config.enable_constrain = True
        pygame.time.set_timer(config.TOOLEVENT, TIMEROFF)
        super().deselected(attrs)

    def hide(self):
        if config.subtool_selected:
            self.do_brush_poly.hide()
        else:
            self.do_brush_rect.hide()

    def move(self, coords):
        if config.subtool_selected:
            self.do_brush_poly.move(coords)
        else:
            self.do_brush_rect.move(coords)

    def mousedown(self, coords, button):
        if config.xevent.is_key_down(config.xevent.ANIM_KEYS):
            self.animbrush = True
        self.do_brush_rect.animbrush = self.animbrush
        self.do_brush_poly.animbrush = self.animbrush
        if config.subtool_selected:
            self.do_brush_poly.mousedown(coords, button)
        else:
            self.do_brush_rect.mousedown(coords, button)

    def drag(self, coords, buttons):
        if config.subtool_selected:
            self.do_brush_poly.drag(coords, buttons)
        else:
            self.do_brush_rect.drag(coords, buttons)

    def mouseup(self, coords, button):
        if config.subtool_selected:
            self.do_brush_poly.mouseup(coords, button)
        else:
            self.do_brush_rect.mouseup(coords, button)

    def keydown(self, key, mod, unicode):
        if key == K_ESCAPE:
            config.clear_pixel_draw_canvas()
            self.do_brush_poly.polylist = []
            self.do_brush_rect.last_coords = config.get_mouse_pixel_pos()
            self.do_brush_poly.last_coords = config.get_mouse_pixel_pos()
            self.do_brush_rect.hidden = False
            self.do_brush_poly.hidden = False
            return True
        return False

ant_offset = 0

class DoBrushRect(ToolDragAction):
    """
    Brush tool - rectangle
    """
    def drawbefore(self, coords):
        global ant_offset
        mouseX, mouseY = coords
        if self.animbrush:
            pygame.time.set_timer(config.TOOLEVENT, 100)
            drawxorcross(config.pixel_canvas, mouseX, mouseY, step=4, offset=ant_offset)
            ant_offset = (ant_offset + 1) % 4
            drawxorcross(config.pixel_canvas, mouseX, mouseY, step=4, offset=ant_offset)
        else:
            drawxorcross(config.pixel_canvas, mouseX, mouseY)

    def drawrubber(self, coords, buttons):
        global ant_offset
        coords = self.constrain_square(coords)
        if buttons[0] or buttons[2]:
            if self.animbrush:
                pygame.time.set_timer(config.TOOLEVENT, 100)
                draw_ants(config.pixel_canvas, self.p1, coords, offset=ant_offset)
                ant_offset = (ant_offset + 1) % 4
            else:
                drawrect(config.pixel_canvas, config.color, self.p1, coords, xormode=True, handlesymm=False)
            config.drawing_interrupted = True

    def drawfinal(self, coords, button, set_brush=True):
        config.brush.pen_down = True
        coords = self.constrain_square(coords)
        if button == 1 or button == 3:
            config.clear_pixel_draw_canvas()
            pygame.time.set_timer(config.TOOLEVENT, TIMEROFF)
            bgcolor = config.bgcolor
            if config.auto_transp_on:
                x1,y1 = self.p1
                x2,y2 = coords
                col = config.pixel_canvas.get_at_mapped((x1,y1))
                if config.pixel_canvas.get_at_mapped((x2,y1)) == col and \
                   config.pixel_canvas.get_at_mapped((x2,y2)) == col and \
                   config.pixel_canvas.get_at_mapped((x1,y2)) == col:
                    bgcolor = col
            config.brush = Brush(type=Brush.CUSTOM, screen=config.pixel_canvas, bgcolor=bgcolor, coordfrom=self.p1, coordto=coords, animbrush=self.animbrush)
            if self.animbrush:
                i = config.anim.curr_frame
                while i < config.anim.num_frames:
                    config.brush.add_frame(config.brush.get_image_from_screen(config.anim.frame[i].image, bgcolor=bgcolor, coordfrom=self.p1, coordto=coords, animbrush=self.animbrush))
                    i += 1
                i = 0
                while i < config.anim.curr_frame-1:
                    config.brush.add_frame(config.brush.get_image_from_screen(config.anim.frame[i].image, bgcolor=bgcolor, coordfrom=self.p1, coordto=coords, animbrush=self.animbrush))
                    i += 1
        if button == 1:
            pass
        elif button == 3:
            fillrect(config.pixel_canvas, config.bgcolor, self.p1, coords, primprops=PrimProps())
        if button == 1 or button == 3:
            config.save_undo()
            config.toolbar.click(config.toolbar.tool_id("dot"), MOUSEBUTTONDOWN)
            config.toolbar.tool_id("circle1").state = 0
            config.toolbar.tool_id("circle2").state = 0
            config.toolbar.tool_id("circle3").state = 0
            config.toolbar.tool_id("circle4").state = 0
            config.toolbar.tool_id("square2").state = 0
            config.toolbar.tool_id("square3").state = 0
            config.toolbar.tool_id("square4").state = 0
            config.toolbar.tool_id("square5").state = 0
            config.toolbar.tool_id("spray2").state = 0
            config.toolbar.tool_id("spray3").state = 0
            config.setDrawMode(DrawMode.MATTE)
        if set_brush:
            config.brush.set_framei(config.brush.endframe, doAction=False)

class DoBrushPoly(DoBrush):
    """
    Brush tool - filled
    """
    def __init__(self, id=None, gadget=None):
        self.polylist = []
        self.hidden = False
        self.p1w,self.p1h = (2,2)
        self.click_ticks = [[0,0]] * 10
        super(ToolSingleAction, self).__init__(id=id, gadget=gadget)

    def hide(self):
        if self.hidden:
            return
        if len(self.polylist) > 0:
            drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], self.last_coords, xormode=1, handlesymm=False, skiplast=True)
        else:
            config.clear_pixel_draw_canvas()
        self.hidden = True

    def move(self, coords):
        self.p1w,self.p1h = (2,2)
        if len(self.polylist) > 0:
            if self.hidden:
                drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], coords, xormode=1, handlesymm=False, skiplast=True)
            else:
                drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], self.last_coords, xormode=1, handlesymm=False, skiplast=True)
                drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], coords, xormode=1, handlesymm=False, skiplast=True)
        else:
            config.clear_pixel_draw_canvas()
            drawline_symm(config.pixel_canvas, config.color, coords, coords, xormode=1, handlesymm=False)
        self.last_coords = coords
        self.hidden = False

    def mousedown(self, coords, button):
        self.click_ticks[button] = [self.click_ticks[button][1], pygame.time.get_ticks()]
        if button in [1,3]:
            if len(self.polylist) == 0:
                drawline_symm(config.pixel_canvas, config.color, self.last_coords, self.last_coords, xormode=1, handlesymm=False)
                self.polylist.append(coords)
                self.last_coords = coords
                self.draw_p1()
        self.hidden = False
        config.cycle_handled = True

    def drag(self, coords, buttons):
        if (buttons[0] or buttons[2]) and len(self.polylist) > 1:
            drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], self.last_coords, xormode=1, handlesymm=False, skiplast=True)
            drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], coords, xormode=1, handlesymm=False, skiplast=True)
            self.last_coords = coords
        self.hidden = False
        config.cycle_handled = True

    def mouseup(self, coords, button):
        if button in [1,3] and len(self.polylist) > 0:
            drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], self.last_coords, xormode=1, handlesymm=False, skiplast=True)
            if self.in_p1_rect(coords) and len(self.polylist) > 2:
                coords = self.polylist[0]
            drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], coords, xormode=1, handlesymm=False, skiplast=True)
            self.polylist.append(coords)
            self.last_coords = coords
            if (self.in_p1_rect(coords) and len(self.polylist) > 2) or \
                self.click_ticks[button][1] - self.click_ticks[button][0] < DBL_CLICK:
                if self.animbrush:
                    print("pick up animbrush")
                if button == 1:
                    config.clear_pixel_draw_canvas()
                    config.brush = Brush(type=Brush.CUSTOM, screen=config.pixel_canvas, bgcolor=config.bgcolor, polylist=self.polylist, animbrush=self.animbrush)
                    self.polylist = []
                    config.save_undo()
                    cycle()
                elif button == 3:
                    config.clear_pixel_draw_canvas()
                    config.brush = Brush(type=Brush.CUSTOM, screen=config.pixel_canvas, bgcolor=config.bgcolor, polylist=self.polylist, animbrush=self.animbrush)
                    fillpoly(config.pixel_canvas, config.bgcolor, self.polylist, handlesymm=False, erase=True)
                    self.polylist = []
                    config.save_undo()

                config.toolbar.click(config.toolbar.tool_id("dot"), MOUSEBUTTONDOWN)
                config.toolbar.tool_id("circle1").state = 0
                config.toolbar.tool_id("circle2").state = 0
                config.toolbar.tool_id("circle3").state = 0
                config.toolbar.tool_id("circle4").state = 0
                config.toolbar.tool_id("square2").state = 0
                config.toolbar.tool_id("square3").state = 0
                config.toolbar.tool_id("square4").state = 0
                config.toolbar.tool_id("square5").state = 0
                config.toolbar.tool_id("spray2").state = 0
                config.toolbar.tool_id("spray3").state = 0
                config.setDrawMode(DrawMode.MATTE)
            else:
                if button == 1:
                    #config.clear_pixel_draw_canvas()
                    if len(self.polylist) > 0:
                        drawline_symm(config.pixel_canvas, config.color, self.polylist[-1], coords, xormode=1, handlesymm=False, skiplast=True)
                    else:
                        drawline_symm(config.pixel_canvas, config.color, coords, coords, xormode=1, handlesymm=False, skiplast=True)
                    #config.save_undo()
                    self.polylist.append(coords)
                    self.last_coords = coords
                elif button == 3:
                    #config.clear_pixel_draw_canvas()
                    if len(self.polylist) > 0:
                        drawline_symm(config.pixel_canvas, config.bgcolor, self.polylist[-1], coords, xormode=1, handlesymm=False, skiplast=True)
                    else:
                        drawline_symm(config.pixel_canvas, config.bgcolor, coords, coords, xormode=1, handlesymm=False, skiplast=True)
                    #config.save_undo()
                    self.polylist.append(coords)
                    self.last_coords = coords
        self.hidden = False

class DoGrid(ToolAction):
    """
    Grid toggle and grid requestor
    """
    def selected(self, attrs):
        if attrs["rightclick"]:
            grid_req(config.pixel_req_canvas)
        elif K_LALT in config.xevent.keys_down:
            config.toolbar.click(config.toolbar.tool_id("grid"), MOUSEBUTTONDOWN, attrs)
            return
        elif attrs["subtool"] and attrs["eventtype"] == KEYDOWN:
            config.grid_offset = config.get_mouse_pixel_pos()
            config.grid_on = True
        else:
            config.grid_on = True

    def deselected(self, attrs):
        config.grid_on = False

class DoSymm(ToolAction):
    """
    Symmetry toggle and symmetry requestor
    """
    def selected(self, attrs):
        if attrs["rightclick"]:
            symmetry_req(config.pixel_req_canvas)
        else:
            config.symm_on = True

    def deselected(self, attrs):
        config.symm_on = False

class DoMagnify(ToolAction):
    """
    Magnify toggle
    """
    def selected(self, attrs):
        if attrs["rightclick"]:
            return
        if "eventtype" in attrs and attrs["eventtype"] == KEYDOWN:
            config.zoom.center = config.get_mouse_pixel_pos()
            config.zoom.on = True
        else:
            config.zoom.box_on = True

        if config.tool_selected == "text":
            config.toolbar.click(config.toolbar.tool_id("draw"), MOUSEBUTTONDOWN)

    def deselected(self, attrs):
        config.zoom.on = False
        config.zoom.box_on = False

    def move(self, coords):
        config.clear_pixel_draw_canvas()
        zx0, zy0, zoom_width, zoom_height = config.zoom.calc_view(coords)["pixel_rect"]
        if zoom_width <= 0 or zoom_height <= 0:
            return
        drawrect(config.pixel_canvas, config.color, (zx0,zy0),
                 (zx0+zoom_width-1, zy0+zoom_height-1), xormode=True, handlesymm=False)

    def drag(self, coords, buttons):
        self.move(coords)

    def mouseup(self, coords, button):
        config.clear_pixel_draw_canvas()
        config.zoom.center = coords
        config.zoom.box_on = False
        config.zoom.on = True

class DoZoom(ToolAction):
    """
    Zoom in or out
    """
    def selected(self, attrs):
        if attrs["rightclick"]:
            if config.zoom.factor > config.zoom.factor_min:
                config.zoom.factor -= 1
        else:
            if config.zoom.factor < config.zoom.factor_max:
                config.zoom.factor += 1
        if config.zoom.box_on:
            mag_action = config.toolbar.tool_id("magnify").action
            mag_action.move(config.get_mouse_pixel_pos())


class DoUndo(ToolAction):
    """
    Undo/Redo button
    """
    def selected(self, attrs):
        config.brush.pen_down = False
        config.toolbar.tool_id("text").action.cleartext()
        if attrs["rightclick"]:
            config.redo()
        else:
            config.undo()

class DoClear(ToolActionMulti):
    """
    Clear screen to background color
    """
    def get_name(self):
        return "Clear Canvas"

    def selectedMulti(self, attrs):
        config.brush.pen_down = False
        fill_color = config.bgcolor
        layer = config.layers.get()
        if layer is not None and layer.kind == "user":
            # Index 0 is transparent on user layers, so clearing must not
            # paint the background colour over the layers below.
            fill_color = layer.transparent_index
        config.pixel_canvas.fill(fill_color)
        config.toolbar.tool_id("text").action.cleartext()

class DoSwatch(ToolAction):
    pass

class DoPalette(ToolAction):
    pass

class PalGadget(ToolGadget):
    def __init__(self, type, label, rect, value=None, maxvalue=None, id=None, toolbar=None, action=None):
        self.group_list = []
        if label == "^":
            self.crng_arrows = pygame.image.load(os.path.join('data', 'crng_arrows.png'))
            value = 0
        if label == "#":
            scaleX = config.sm.scaleX
            scaleY = config.sm.scaleY
            scaledown = config.sm.scaledown
            self.palettearrows_image = imgload('palettearrows.png', scaleX=scaleX, scaleY=scaleY, scaledown=scaledown)
        super(PalGadget, self).__init__(type, label, rect, value, maxvalue, id, tool_type=ToolGadget.TT_CUSTOM, toolbar=toolbar, action=action)

    def draw(self, screen, font, offset=(0,0), fgcolor=(0,0,0), bgcolor=(160,160,160), hcolor=(208,208,224)):
        self.visible = True
        px = config.sm.scaleX
        py = config.sm.scaleY
        x,y,w,h = self.rect
        xo, yo = offset
        self.offsetx = xo
        self.offsety = yo
        self.screenrect = (x+xo,y+yo,w,h)
        if self.maxvalue == None:
            current_range = 1
        else:
            current_range = self.maxvalue

        if self.type == Gadget.TYPE_CUSTOM:
            #if not self.need_redraw:
            #    return

            self.need_redraw = False

            if self.label == "#":
                h = config.toolbar.rect[3] - y + py
                self.screenrect = (x+xo,y+yo,w,h)
                old_rect = list(self.rect)
                self.rect = (x,y,w,h)
                if old_rect != list(self.rect):
                    config.toolbar.readd_coords(self)
                pygame.draw.rect(screen, fgcolor, self.screenrect, 0)
                # Draw color palette
                numcolors = len(config.pal)
                if numcolors >= 32:
                    color_cols = 4
                elif numcolors == 16:
                    color_cols = 2
                elif numcolors == 8:
                    color_cols = 2
                elif numcolors <= 4:
                    color_cols = 1

                colors_shown = 32
                if numcolors < colors_shown:
                    colors_shown = numcolors

                color_rows = colors_shown // color_cols
                color_width = w // color_cols
                if numcolors <= 32:
                    color_height = int(math.floor(h*1.0 / color_rows))
                else:
                    color_height = int((h-self.palettearrows_image.get_height())*1.0 / color_rows)

                self.value = config.color
                if config.color < config.palette_page or config.color > config.palette_page + 31:
                    config.palette_page = config.color & 0xE0

                screen.set_clip(self.screenrect)
                curcolor = config.palette_page
                self.palette_bounds = []
                curr_rect = (0,0,0,0)
                for j in range(0,color_cols):
                    for i in range(0,color_rows):
                        self.palette_bounds.append((x+xo+1+j*color_width,y+yo+1+i*color_height,color_width,color_height, curcolor))
                        pygame.draw.rect(screen, config.pal[curcolor], (x+xo+1+j*color_width,y+yo+1+i*color_height,color_width,color_height), 0)
                        if curcolor == self.value:
                            curr_rect = (x+xo+j*color_width,y+yo+i*color_height,color_width+2,color_height+2)
                        curcolor += 1
                #highlight current color
                pygame.draw.rect(screen, (255,255,255), curr_rect, 1)

                #draw color pager if > 32 colors
                if numcolors > 32:
                    #draw palette arrows
                    ah = self.palettearrows_image.get_height()
                    aw = self.palettearrows_image.get_width() // 10
                    ax = x+xo+1
                    ay = y+yo+1+color_rows*color_height
                    self.palette_bounds.append((ax,ay,aw,ah,-1))
                    screen.blit(self.palettearrows_image, (ax,ay), (aw*8,0,aw,ah))
                    screen.blit(self.palettearrows_image, (ax+aw,ay), (aw*config.palette_page//32,0,aw,ah))
                    self.palette_bounds.append((ax+aw+aw,ay,aw,ah,-2))
                    screen.blit(self.palettearrows_image, (ax+aw+aw,ay), (aw*9,0,aw,ah))

                screen.set_clip(None)

            elif self.label == "%": # color swatch
                pygame.draw.rect(screen, config.pal[config.bgcolor], self.screenrect, 0)
                swx, swy, sww, swh = self.screenrect
                scx = sww // 2 + swx
                scy = swh // 2 + swy
                ry = swh * 4 // 10
                rx = sww * 4 // 24
                orect = [scx-rx, scy-ry, rx*2, ry*2]
                if config.color > len(config.pal):
                    config.color = 1
                pygame.draw.ellipse(screen, config.pal[config.color], orect, 0)
            elif self.label == "^": # direction arrow
                pygame.draw.rect(screen, bgcolor, self.screenrect, 0)
                if self.state == 0:
                    pygame.draw.rect(screen, fgcolor, (x+xo+1,y+yo,w-1,h), 1)
                    pygame.draw.line(screen, hcolor, (x+xo+1,y+yo), (x+xo+w-2,y+yo))
                    pygame.draw.line(screen, hcolor, (x+xo+1,y+yo), (x+xo+1,y+yo+h-1))
                else:
                    pygame.draw.rect(screen, hcolor, (x+xo+1,y+yo,w-1,h), 1)
                    pygame.draw.line(screen, fgcolor, (x+xo+1,y+yo), (x+xo+w-2,y+yo))
                    pygame.draw.line(screen, fgcolor, (x+xo+1,y+yo), (x+xo+1,y+yo+h-1))
                if self.value == 1:
                    screen.blit(self.crng_arrows, (x+xo+4,y+yo+1), (0,0,9,9))
                elif self.value == -1:
                    screen.blit(self.crng_arrows, (x+xo+4,y+yo+1), (9,0,9,9))
                elif self.value == -2:
                    screen.blit(self.crng_arrows, (x+xo+4,y+yo+1), (18,0,9,9))
                elif self.value == 2:
                    screen.blit(self.crng_arrows, (x+xo+4,y+yo+1), (27,0,9,9))
            if not self.enabled:
                for i in range(x+xo, x+xo+w+1, 2):
                    for j in range(y+yo, y+yo+h+1, 4):
                        pygame.draw.rect(screen, bgcolor, (i,j,1,1), 0)
                for i in range(x+xo+1, x+xo+w+1, 2):
                    for j in range(y+yo+2, y+yo+h+1, 4):
                        pygame.draw.rect(screen, bgcolor, (i,j,1,1), 0)
                fadesurf = pygame.Surface((w,h), SRCALPHA)
                fadesurf.fill((bgcolor[0],bgcolor[1],bgcolor[2],128))
                screen.blit(fadesurf, self.screenrect)
        else:
            super(PalGadget, self).draw(screen, font, offset)

    def pick_color(self):
        config.cursor.shape = config.cursor.PICK
        config.clear_pixel_draw_canvas()
        config.toolbar.tip_canvas = None
        config.recompose()
        color_picked = False
        first_time = True
        wait_for_mouseup = 1 + pygame.mouse.get_pressed()[0]
        while wait_for_mouseup:
            event = config.xevent.poll()
            while event.type == pygame.MOUSEMOTION and config.xevent.peek((MOUSEMOTION)):
                #get rid of extra mouse movements
                event = config.xevent.poll()

            if event.type == pygame.NOEVENT and not first_time:
                event = config.xevent.wait()

            if event.type == KEYDOWN:
                config.toolbar.process_event(config.screen, event, config.get_mouse_pointer_pos)
                if config.zoom.on:
                    config.zoom.process_event(config.screen, event)
                if event.key == K_ESCAPE:
                    # cancel pick without changing color selection
                    wait_for_mouseup = 0
                    config.pick_canvas = None
                    config.clear_pixel_draw_canvas()
                    break

            mouseX, mouseY = config.get_mouse_pixel_pos(event, ignore_grid=True)
            # Pick from the composite so transparent user layers do not hide
            # the colours visible underneath them.
            color_hover = config.layers.get_at_index((mouseX, mouseY))
            config.clear_pixel_draw_canvas()
            mouseXY = config.get_mouse_pointer_pos(event)
            config.draw_rgb_dropper(mouseXY, color_hover)
            if event.type == MOUSEMOTION and True in event.buttons and wait_for_mouseup:
                if event.buttons[0]:
                    config.color = color_hover
                elif event.buttons[2]:
                    config.bgcolor = color_hover
            elif event.type == MOUSEBUTTONDOWN:
                color_picked = True
                if event.button == 1:
                    config.color = color_hover
                elif event.button == 3:
                    config.bgcolor = color_hover
            elif event.type == MOUSEBUTTONUP and wait_for_mouseup:
                wait_for_mouseup -= 1

            config.recompose()
            first_time = False

        config.pick_canvas = None
        config.clear_pixel_draw_canvas()


    def process_event(self, screen, event, mouse_pixel_mapper):
        ge = []
        x,y = mouse_pixel_mapper()
        g = self
        gx,gy,gw,gh = g.screenrect

        #disabled gadget
        if not g.enabled:
            return ge

        if self.type == Gadget.TYPE_CUSTOM:
            if g.pointin((x,y), g.screenrect):
                #handle left button
                if event.type == MOUSEBUTTONDOWN and event.button in [1,3]:
                    if g.label == "#": #Color palette
                        for i in range(len(self.palette_bounds)):
                            x1,y1,x2,y2,colorindex = self.palette_bounds[i]
                            if x >= x1 and x <= x1+x2-1 and y >= y1 and y <= y1+y2-1:
                                g.need_redraw = True
                                if colorindex >= 0:
                                    g.value = colorindex
                                    if event.button == 1:
                                        config.color = colorindex
                                    else:
                                        config.bgcolor = colorindex
                                elif colorindex == -1: #palette page left
                                    if config.palette_page > 0:
                                        config.palette_page -= 32
                                        config.color -= 32
                                elif colorindex == -2: #palette page right
                                    if config.palette_page < config.NUM_COLORS-32:
                                        config.palette_page += 32
                                        config.color += 32
                                ge.append(GadgetEvent(GadgetEvent.TYPE_GADGETUP, event, g))
                    elif g.label == "%": #Current color swatch
                        if event.button == 1:
                            self.pick_color()
                        elif event.button == 3:
                            palette_req(config.pixel_req_canvas)
                    elif g.label == "^":
                        g.state = 1
                        g.need_redraw = True
                elif event.type == MOUSEMOTION and event.button:
                    tip_on = False
                    if "render_tip" in dir(g):
                        tip_on = True
                        if self.tipg != g:
                            g.render_tip()
                            self.wait_for_tip = True
                            self.tipg = g
                            pygame.time.set_timer(config.TOOLTIPEVENT, 1000)
                    if not tip_on:
                        self.tip_canvas = None
                elif event.type == config.TOOLTIPEVENT:
                    pygame.time.set_timer(config.TOOLTIPEVENT, TIMEROFF)
                    self.toolbar.wait_for_tip = False
            if event.type == MOUSEBUTTONUP and event.button == 1:
                if g.label == "^":
                    if g.pointin((x,y), g.screenrect) and g.state == 1 and abs(g.value) == 1:
                        g.value = -g.value
                    g.state = 0
                    g.need_redraw = True
                    ge.append(GadgetEvent(GadgetEvent.TYPE_GADGETUP, event, g))

        else:
            ge.extend(super(PalGadget, self).process_event(screen, event, mouse_pixel_mapper))
        return ge

def init_toolbar(config_in):
    global config
    config = config_in

    sm = config.sm
    scaleX = sm.scaleX
    scaleY = sm.scaleY
    scaledown = sm.scaledown

    tools_image = imgload('tools.png', scaleX=scaleX, scaleY=scaleY, scaledown=scaledown)
    h = config.screen_height
    w = tools_image.get_width()//3
    toolbar_canvas = pygame.Surface((w,h),0)
    toolbar = Toolbar(toolbar_canvas, config.cursor, (0,0,tools_image.get_width()//3, tools_image.get_height()), tools_image, width=3, tip_event=config.TOOLTIPEVENT)
    toolbar.add_grid((0,21*scaleY,tools_image.get_width()//3, tools_image.get_height()-21*scaleY), 2, 9, attr_list=[
        ["dot",      ToolGadget.TT_GROUP,  "s", DoDot],
        ["draw",     ToolGadget.TT_GROUP,  "dD", DoDraw],
        ["line",     ToolGadget.TT_GROUP,  "v V", DoLine],
        ["curve",    ToolGadget.TT_GROUP,  "q", DoCurve],
        ["fill",     ToolGadget.TT_GROUP,  "f F", DoFill],
        ["airbrush", ToolGadget.TT_GROUP,  "", DoAirbrush],
        ["rect",     ToolGadget.TT_GROUP,  "rR", DoRect],
        ["circle",   ToolGadget.TT_GROUP,  "cC", DoCircle],
        ["ellipse",  ToolGadget.TT_GROUP,  "eE", DoEllipse],
        ["poly",     ToolGadget.TT_GROUP,  "wW", DoPoly],
        ["brush",    ToolGadget.TT_GROUP,  "b", DoBrush],
        ["text",     ToolGadget.TT_GROUP,  "t", DoText],
        ["grid",     ToolGadget.TT_TOGGLE, "gG", DoGrid],
        ["symm",     ToolGadget.TT_TOGGLE, "/", DoSymm],
        ["magnify",  ToolGadget.TT_TOGGLE, "m", DoMagnify],
        ["zoom",     ToolGadget.TT_SINGLE, "> <", DoZoom],
        ["undo",     ToolGadget.TT_SINGLE, "u U", DoUndo],
        ["clear",    ToolGadget.TT_SINGLE, "K", DoClear]
    ])

    toolbar.add_corner_list([
        ( 2*scaleX,2*scaleY,  5*scaleX, 8*scaleY, "circle1", ".", DoBIBrush),
        ( 5*scaleX,2*scaleY, 10*scaleX, 8*scaleY, "circle2", "", DoBIBrush),
        ( 9*scaleX,2*scaleY, 16*scaleX, 8*scaleY, "circle3", "", DoBIBrush),
        (15*scaleX,2*scaleY, 24*scaleX, 8*scaleY, "circle4", "", DoBIBrush),

        (19*scaleX,9*scaleY, 23*scaleX,12*scaleY, "square2", "", DoBIBrush),
        (14*scaleX,9*scaleY, 19*scaleX,13*scaleY, "square3", "", DoBIBrush),
        ( 8*scaleX,9*scaleY, 14*scaleX,14*scaleY, "square4", "", DoBIBrush),
        ( 2*scaleX,9*scaleY,  8*scaleX,15*scaleY, "square5", "", DoBIBrush),

        ( 4*scaleX,15*scaleY, 9*scaleX,19*scaleY, "spray2", "", DoBIBrush),
        (14*scaleX,13*scaleY,23*scaleX,20*scaleY, "spray3", "", DoBIBrush),
        ], tool_type=ToolGadget.TT_GROUP)

    toolbar.tools.append(PalGadget(Gadget.TYPE_CUSTOM, "%",
                         (0, tools_image.get_height(),
                          tools_image.get_width()//3,
                          10 * scaleY), id="swatch", toolbar=toolbar,
                          action=DoSwatch))
    toolbar.add_coords(toolbar.tool_id("swatch"))

    toolbar.tools.append(PalGadget(Gadget.TYPE_CUSTOM, "#",
                         (0, tools_image.get_height() + 10 * scaleY,
                          tools_image.get_width()//3,
                          config.screen_height - tools_image.get_height() - 20*scaleY), id="palette", toolbar=toolbar, action=DoPalette))
    toolbar.add_coords(toolbar.tool_id("palette"))

    return toolbar

#Demo of toolbar
def tool_mouse_map():
    x,y = pygame.mouse.get_pos()
    x //= 3
    y //= 3
    return (x,y)

def main():
    #Initialize the configuration settings
    pygame.init()
    clock = pygame.time.Clock()

    sx,sy = 200,200

    scaled_screen = pygame.display.set_mode((sx*3,sy*3), RESIZABLE)
    screen = pygame.Surface((sx,sy),0)
    toolbar_screen = pygame.Surface((sx,sy),0,8)
    cursor_images = pygame.image.load(os.path.join('data', 'cursors.png'))
    cursor_layer = Cursor(cursor_images)
    cursor_layer.set_centers([(7,7), (1,1), (7,15), (0,15)])
    layer = Layer(screen, scaletype=1, sublayers=[Layer(toolbar_screen), cursor_layer])
    #Load toolbar image and scale it down
    surf_array = pygame.surfarray.pixels3d(pygame.image.load(os.path.join('data', 'tools.png')))
    scaled_array = surf_array[1::4, 1::4, ::]
    surf_array = None
    tools_image = pygame.surfarray.make_surface(scaled_array)

    scaleY = 1
    scaleX = 1
    mytoolbar = Toolbar(toolbar_screen, cursor_layer, (0,0,tools_image.get_width()//3, tools_image.get_height()), tools_image, width=3, tip_event=USEREVENT)
    mytoolbar.add_grid((0,22*scaleY,tools_image.get_width()//3, tools_image.get_height()-22*scaleY), 2, 9, attr_list=[
        ["dot",      ToolGadget.TT_GROUP,  "s"],
        ["draw",     ToolGadget.TT_GROUP,  "dD"],
        ["line",     ToolGadget.TT_GROUP,  "v V"],
        ["curve",    ToolGadget.TT_GROUP,  "q"],
        ["fill",     ToolGadget.TT_GROUP,  "f F"],
        ["airbrush", ToolGadget.TT_GROUP],
        ["rect",     ToolGadget.TT_GROUP,  "rR"],
        ["circle",   ToolGadget.TT_GROUP,  "cC"],
        ["ellipse",  ToolGadget.TT_GROUP,  "eE"],
        ["poly",     ToolGadget.TT_GROUP,  "wW"],
        ["brush",    ToolGadget.TT_GROUP,  "b"],
        ["text",     ToolGadget.TT_GROUP,  "t"],
        ["grid",     ToolGadget.TT_TOGGLE, "g", DoGrid],
        ["symm",     ToolGadget.TT_TOGGLE, "/"],
        ["magnify",  ToolGadget.TT_TOGGLE, "m"],
        ["zoom",     ToolGadget.TT_SINGLE, "> <"],
        ["undo",     ToolGadget.TT_SINGLE, "u U"],
        ["clear",    ToolGadget.TT_SINGLE, "K"]
    ])

    mytoolbar.add_corner_list([
        ( 2*scaleX,2*scaleY,  5*scaleX, 9*scaleY, "circle1", "."),
        ( 5*scaleX,2*scaleY, 10*scaleX, 9*scaleY, "circle2"),
        ( 9*scaleX,2*scaleY, 16*scaleX, 9*scaleY, "circle3"),
        (15*scaleX,2*scaleY, 24*scaleX, 9*scaleY, "circle4"),

        (19*scaleX,9*scaleY, 23*scaleX,13*scaleY, "square2"),
        (14*scaleX,9*scaleY, 19*scaleX,14*scaleY, "square3"),
        ( 8*scaleX,9*scaleY, 14*scaleX,15*scaleY, "square4"),
        ( 2*scaleX,9*scaleY,  8*scaleX,16*scaleY, "square5"),

        ( 4*scaleX,15*scaleY, 9*scaleX,20*scaleY, "spray2"),
        (14*scaleX,13*scaleY,23*scaleX,21*scaleY, "spray3"),
        ], tool_type=ToolGadget.TT_GROUP)

    mytoolbar.draw()

    pygame.display.set_caption('Toolbar Test')
    running = 1

    while running:
        
        #screen.fill((0,0,0))

        event = config.xevent.wait()
        if event.type == QUIT:
            running = 0

        #gevents = layer.process_event(screen, event)
        gevents = mytoolbar.process_event(screen, event, tool_mouse_map)

        mytoolbar.draw()
        #cursor_layer.offset = pygame.mouse.get_pos()
        layer.draw(scaled_screen)

        pygame.display.flip()
        #clock.tick(60)
        

if __name__ == '__main__': main()
