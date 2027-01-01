#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4

import os.path, colorsys
import numpy as np

import libs.gadget
from libs.gadget import *

from libs.prim import *
from libs.grid import *

import contextlib
with contextlib.redirect_stdout(None):
    import pygame
    from pygame.locals import *

#Workaround for pygame timer bug:
#  https://github.com/pygame/pygame/issues/3128
#  https://github.com/pygame/pygame/pull/3062
TIMEROFF = int((2**31)-1)

config = None

def toolreq_set_config(config_in):
    global config
    config = config_in


class FontGadget(ListGadget):
    def __init__(self, type, label, rect, value=None, maxvalue=None, id=None):
        if label == "&":
            scaleX = rect[2] // 8
            scaleY = rect[3] // 8
            self.arrowup = np.array([[0,16], [16,0], [32,16]]) * np.array([scaleX/4,scaleY/4])
            self.arrowdown = np.array([[0,24], [32,24], [16,40]]) * np.array([scaleX/4,scaleY/4])
            self.font_sizeg = None
        super(FontGadget, self).__init__(type, label, rect, value, maxvalue, id)

    def draw(self, screen, font, offset=(0,0), fgcolor=(0,0,0), bgcolor=(160,160,160), hcolor=(208,208,224)):
        self.visible = True
        x,y,w,h = self.rect
        xo, yo = offset
        self.offsetx = xo
        self.offsety = yo
        self.screenrect = (x+xo,y+yo,w,h)
        px = font.xsize//8
        py = font.ysize//8

        if self.type == Gadget.TYPE_CUSTOM:
            if not self.need_redraw:
                return

            #List text
            if self.label == "&":
                self.need_redraw = False
                upcolor = fgcolor
                downcolor = fgcolor
                if self.state == 1:
                    upcolor = hcolor
                elif self.state == -1:
                    downcolor = hcolor
                pygame.draw.polygon(screen, upcolor, self.arrowup + np.array([x+xo,y+yo]))
                pygame.draw.polygon(screen, downcolor, self.arrowdown + np.array([x+xo,y+yo]))
            else:
                super(FontGadget, self).draw(screen, font, offset)
        else:
            super(FontGadget, self).draw(screen, font, offset)

    def process_event(self, screen, event, mouse_pixel_mapper):
        ge = []
        x,y = mouse_pixel_mapper()
        g = self
        gx,gy,gw,gh = g.screenrect
        handled = False

        #disabled gadget
        if not g.enabled:
            return ge

        if self.type == Gadget.TYPE_CUSTOM:
            #Size up/down arrows
            if event.type == MOUSEBUTTONUP and event.button == 1 and \
               g.label == "&" and g.state != 0:
                pygame.time.set_timer(config.TOOLEVENT, TIMEROFF)
                g.state = 0
                g.need_redraw = True
                handled = True

            if g.pointin((x,y), g.screenrect) and g.label == "&":
                handled = True

                #get number from size gadget
                if g.font_sizeg.value.isnumeric() and int(g.font_sizeg.value) > 0 and int(g.font_sizeg.value) <= 500:
                    fontsize = int(g.font_sizeg.value)
                else:
                    fontsize = 0

                #handle left button
                if event.type == MOUSEBUTTONDOWN and event.button == 1:
                    pygame.time.set_timer(config.TOOLEVENT, 500)
                    if y - gy < gh // 2:
                        #up arrow
                        g.state = 1
                        fontsize += 1
                    else:
                        #down arrow
                        g.state = -1
                        fontsize -= 1

                #handle mouse wheel
                elif event.type == MOUSEBUTTONDOWN and event.button in [4,5]:
                    #scroll up
                    if event.button == 4:
                        fontsize += 1
                    #scroll down
                    elif event.button == 5:
                        fontsize -= 1

                elif event.type == config.TOOLEVENT:
                    pygame.time.set_timer(config.TOOLEVENT, 100)
                    if y - gy < gh // 2:
                        #up arrow
                        g.state = 1
                        fontsize += 1
                    else:
                        #down arrow
                        g.state = -1
                        fontsize -= 1
                    
                #assign back to size gadget
                if fontsize > 0 and fontsize <= 500:
                    g.font_sizeg.value = str(fontsize)
                    g.font_sizeg.need_redraw = True
                    g.need_redraw = True

        if not handled:
            ge.extend(super(FontGadget, self).process_event(screen, event, mouse_pixel_mapper))

        return ge

#Simple filter to get rid of non-latin fonts from the font requester
def is_latin_font(fname):
    retval = True

    if fname[0:7] in ["mathjax","notosan","notoser","notocol","notonas","notomon","notokuf","notomus"]:
        retval = False
    elif fname[0:6] == "samyak":
        retval = False
    elif fname[0:5] in ["kacst","lohit"]:
        retval = False
    return retval

def font_req(screen):
    req = str2req("Choose Font", """
#################^^ [System]
#################@@ [AmigaFont]
#################@@ Size:____&
#################@@ Style:
#################@@ [Bold] [AA]
#################@@ [Italic]
#################^^ [Underline]
Preview
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
[Cancel][OK]
""", "%#^@&", mouse_pixel_mapper=config.get_mouse_pixel_pos, custom_gadget_type=FontGadget, font=config.font)
    req.center(screen)
    config.pixel_req_rect = req.get_screen_rect()

    #list items
    list_itemsg = req.gadget_id("0_0")
    list_itemsg.items = pygame.font.get_fonts()
    list_itemsg.items.sort()
    list_itemsg.items = list(filter(lambda fname: is_latin_font(fname), list_itemsg.items))
    if config.text_tool_font_name in list_itemsg.items:
        list_itemsg.top_item = list_itemsg.items.index(config.text_tool_font_name)
    else:
        list_itemsg.top_item = 0
    list_itemsg.value = list_itemsg.top_item
    last_list_itemsg_value = list_itemsg.value

    #list up/down arrows
    list_upg = req.gadget_id("17_0")
    list_upg.value = -1
    list_downg = req.gadget_id("17_6")
    list_downg.value = 1

    #list slider
    list_sliderg = req.gadget_id("17_1")
    list_sliderg.value = list_itemsg.top_item

    #all list item gadgets
    listg_list = [list_itemsg, list_upg, list_downg, list_sliderg]
    list_itemsg.listgadgets = listg_list
    list_upg.listgadgets = listg_list
    list_downg.listgadgets = listg_list
    list_sliderg.listgadgets = listg_list

    #font type
    system_fontg = req.gadget_id("20_0")
    amiga_fontg = req.gadget_id("20_1")
    amiga_fontg.enabled = False
    fonttype = config.text_tool_font_type
    if fonttype == 0:
        system_fontg.state = 1
        amiga_fontg.state = 0
    else:
        system_fontg.state = 0
        amiga_fontg.state = 1

    #font size
    font_sizeg = req.gadget_id("25_2")
    font_sizeg.value = str(config.text_tool_font_size)
    font_sizeg.numonly = True
    font_size_arrowsg = req.gadget_id("29_2")
    font_size_arrowsg.font_sizeg = font_sizeg

    #font attributes
    font_boldg = req.gadget_id("20_4")
    bold = config.text_tool_font_bold
    font_italicg = req.gadget_id("20_5")
    italic = config.text_tool_font_italic
    font_underlineg = req.gadget_id("20_6")
    underline = config.text_tool_font_underline
    if bold:
        font_boldg.state = 1
    if italic:
        font_italicg.state = 1
    if underline:
        font_underlineg.state = 1

    #antialias
    aa_fontg = req.gadget_id("27_4")
    aa = config.text_tool_font_antialias
    if aa:
        aa_fontg.state = 1

    #take care of non-square pixels
    fontmult = 1
    if config.aspectX != config.aspectY:
        fontmult = 2

    #font preview
    previewg = req.gadget_id("0_8")

    req.draw(screen)
    config.recompose()

    running = 1
    while running:
        event = config.xevent.wait()
        gevents = req.process_event(screen, event)

        if event.type == KEYDOWN and event.key == K_ESCAPE:
            running = 0

        for ge in gevents:
            if ge.gadget.type == Gadget.TYPE_BOOL:
                if ge.gadget.label == "OK" and not req.has_error():
                    config.text_tool_font_antialias = aa
                    config.text_tool_font_name = list_itemsg.items[list_itemsg.value]
                    config.text_tool_font_type = fonttype
                    config.text_tool_font_size = int(font_sizeg.value)
                    config.text_tool_font_antialias = aa
                    config.text_tool_font_bold = bold
                    config.text_tool_font_italic = italic
                    config.text_tool_font_underline = underline
                    config.text_tool_font = pygame.font.Font(pygame.font.match_font(config.text_tool_font_name, bold=config.text_tool_font_bold, italic=config.text_tool_font_italic), config.text_tool_font_size*fontmult)
                    config.text_tool_font.set_underline(config.text_tool_font_underline)
                    running = 0
                elif ge.gadget.label == "Cancel":
                    running = 0
                elif ge.gadget.label == "System":
                    fonttype = 0
                elif ge.gadget.label == "AmigaFont":
                    fonttype = 1
                elif ge.gadget.label == "AA":
                    aa = not aa
                elif ge.gadget.label == "Bold":
                    bold = not bold
                elif ge.gadget.label == "Italic":
                    italic = not italic
                elif ge.gadget.label == "Underline":
                    underline = not underline

        if fonttype == 0:
            system_fontg.state = 1
        else:
            amiga_fontg.state = 1

        if aa:
            aa_fontg.state = 1

        if bold:
            font_boldg.state = 1
        if italic:
            font_italicg.state = 1
        if underline:
            font_underlineg.state = 1

        if not config.xevent.peek((KEYDOWN, KEYUP, MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION, VIDEORESIZE)):
            req.draw(screen)
            #Font preview
            screen.set_clip(previewg.screenrect)
            pygame.draw.rect(screen, (0,0,0), previewg.screenrect, 0)
            if font_sizeg.value.isnumeric() and int(font_sizeg.value) > 0 and int(font_sizeg.value) <= 500:
                try:
                    prefont = pygame.font.Font(pygame.font.match_font(list_itemsg.items[list_itemsg.value], bold=bold, italic=italic), int(font_sizeg.value)*fontmult)
                    prefont.set_underline(underline)
                    surf = prefont.render("The quick brown fox jumps over the lazy dog", aa, (255,255,255))
                    if config.aspectX != config.aspectY:
                        sx,sy = surf.get_size()
                        if config.aspectX == 2:
                            sy //= 2
                        else:
                            sx //= 2
                        if aa:
                            surf = pygame.transform.smoothscale(surf, (sx,sy))
                        else:
                            surf = pygame.transform.scale(surf, (sx,sy))

                    screen.blit(surf, (previewg.screenrect[0], previewg.screenrect[1]))
                    last_list_itemsg_value = list_itemsg.value
                except:
                    #revert back to known good font
                    list_itemsg.value = last_list_itemsg_value
                    list_itemsg.need_redraw = True
                    screen.fill((255,0,0))

            screen.set_clip(None)
 
            config.recompose()

    config.pixel_req_rect = None
    config.recompose()

    return


def place_point(symm_center):
    pixel_req_rect_bak = config.pixel_req_rect
    config.pixel_req_rect = None
    config.recompose()
    ret_coords = list(symm_center)
    point_placed = False
    first_time = True
    while not point_placed:
        event = config.xevent.poll()
        while event.type == pygame.MOUSEMOTION and config.xevent.peek((MOUSEMOTION)):
            #get rid of extra mouse movements
            event = config.xevent.poll()

        if event.type == pygame.NOEVENT and not first_time:
            event = config.xevent.wait()

        mouseX, mouseY = config.get_mouse_pixel_pos(event, ignore_grid=True)
        if event.type == MOUSEMOTION:
            pass
        elif event.type == MOUSEBUTTONUP:
            ret_coords = (mouseX, mouseY)
            point_placed = True
        elif event.type == KEYDOWN:
            if event.key == K_ESCAPE:
                point_placed = True

        config.clear_pixel_draw_canvas()
        #old center
        scx,scy = symm_center
        ph = config.pixel_canvas.get_height()
        pw = config.pixel_canvas.get_width()
        drawline(config.pixel_canvas, 1,
            (scx,scy-(ph//10)), (scx,scy+(ph//10)),
            xormode=True)
        drawline(config.pixel_canvas, 1,
            (scx-int(ph/(10*config.pixel_aspect)),scy), (scx+int(ph/(10*config.pixel_aspect)),scy),
            xormode=True)
        #current center
        drawline(config.pixel_canvas, 1,
            (mouseX,0), (mouseX,config.pixel_canvas.get_height()),
            xormode=True)
        drawline(config.pixel_canvas, 1,
            (0,mouseY), (config.pixel_canvas.get_width(),mouseY),
            xormode=True)
        config.menubar.title_right = config.xypos_string((mouseX,mouseY))
        config.recompose()
        first_time = False

    config.menubar.title_right = ""
    config.pixel_req_rect = pixel_req_rect_bak
    config.clear_pixel_draw_canvas()
    config.recompose()

    return ret_coords

def place_grid(gcoords):
    w = gcoords[2]
    ow = w
    h = gcoords[3]
    oh = h
    ret_coords = list(gcoords)
    if len(ret_coords) < 6:
        ret_coords.append(4)
        ret_coords.append(4)
    nx = ret_coords[4]
    ny = ret_coords[5]
    p0 = (0,0)
    p1 = (0,0)
    pixel_req_rect_bak = config.pixel_req_rect
    config.pixel_req_rect = None
    config.recompose()
    dragging = False
    point_placed = False
    first_time = True
    while not point_placed:
        event = config.xevent.poll()
        while event.type == pygame.MOUSEMOTION and config.xevent.peek((MOUSEMOTION)):
            #get rid of extra mouse movements
            event = config.xevent.poll()

        if event.type == pygame.NOEVENT and not first_time:
            event = config.xevent.wait()

        if event.type == KEYDOWN:
            if event.key == K_ESCAPE:
                point_placed = True
            elif event.key == K_x:
                if event.mod & KMOD_SHIFT:
                    if nx > 1:
                        nx -= 1
                else:
                    nx += 1
            elif event.key == K_y:
                if event.mod & KMOD_SHIFT:
                    if ny > 1:
                        ny -= 1
                else:
                    ny += 1

        mouseX, mouseY = config.get_mouse_pixel_pos(event, ignore_grid=True)
        if dragging:
            p1 = (mouseX, mouseY)
            w = int(round((p1[0] - p0[0]) / nx))
            h = int(round((p1[1] - p0[1]) / ny))
            if h <= 0:
                h = 1
            if w <= 0:
                w = 1
        else:
            p0 = (mouseX-(nx*w), mouseY-(ny*h))
        if event.type == MOUSEBUTTONDOWN:
            dragging = True
        elif event.type == MOUSEBUTTONUP:
            point_placed = True
            wnew = int(abs(w))
            hnew = int(abs(h))
            wsnap = wnew * 2 if config.grid_iso else wnew
            ret_coords = list([p0[0]%wsnap, p0[1]%hnew, wnew, hnew, nx, ny])

        config.clear_pixel_draw_canvas()

        pcx,pcy = p0
        if config.grid_iso:
            weff = w * 2
            for p0iso, p1iso in grid_iso_segments((pcx,pcy), (weff,h), nx, ny):
                drawline(config.pixel_canvas, 1, p0iso, p1iso, xormode=True)
        else:
            for x in range(0,nx+1):
                drawline(config.pixel_canvas, 1,
                    (pcx+(x*w),pcy), (pcx+(x*w),pcy+(ny*h)),
                    xormode=True)
            for y in range(0,ny+1):
                drawline(config.pixel_canvas, 1,
                    (pcx+(nx*w),pcy+(y*h)), (pcx,pcy+(y*h)),
                    xormode=True)

        config.menubar.title_right = str(pcx%w) + "," + str(pcy%h) + " " + str(w) + "x" + str(h)
        config.recompose()
        first_time = False

    config.menubar.title_right = ""
    config.pixel_req_rect = pixel_req_rect_bak
    config.clear_pixel_draw_canvas()
    config.recompose()

    return ret_coords

class BrushReqProps(object):
    A_LEFT = 0
    A_RIGHT = 1
    A_CENTER_X = 2
    A_TOP = 3
    A_BOTTOM = 4
    A_CENTER_Y = 5

    A_STR = ["\x97", "\x94", "\x8C\x8D", "\x95", "\x96", "\x99\x9A"]
    A_NAME = ["A_LEFT", "A_RIGHT", "A_CENTER_X", "A_TOP", "A_BOTTOM", "A_CENTER_Y"]

    H_CENTER, H_TOP_LEFT, H_TOP, H_TOP_RIGHT, H_RIGHT, H_BOTTOM_RIGHT, H_BOTTOM, H_BOTTOM_LEFT, H_LEFT = range(9)

    def __init__(self):
        self.offset = [10,20]
        self.size = [16,16]
        self.number = [3,1]
        self.flex = [False,False]
        self.align = [self.A_LEFT, self.A_TOP]
        self.numbersg = []
        self.gadgets = {}
        self.handles = []
        self.bcoords = None
        self.last_brp = None
        self.last_handle_num = -1
        self.bsize_max = [16,16]

    def __repr__(self):
        return f"BrushReqProps <{hex(id(self))}: offset={self.offset} size={self.size} number={self.number} flex={self.flex} align=[{self.A_NAME[self.align[0]]}, {self.A_NAME[self.align[1]]}]>"

    def __eq__(self, other):
        if not isinstance(other, BrushReqProps):
            return False

        return self.offset == other.offset and \
               self.size == other.size and \
               self.number == other.number and \
               self.flex == other.flex and \
               self.align == other.align

    def copy(self):
        brp = BrushReqProps()
        brp.offset = list(self.offset)
        brp.size = list(self.size)
        brp.number = list(self.number)
        brp.flex = list(self.flex)
        brp.align = list(self.align)
        return brp

    def next_align(self, xy):
        jx,jy = self.align
        if xy == 0:
            jx += 1
            if jx > self.A_CENTER_X:
                jx = self.A_LEFT
            self.align[0] = jx
        else:
            jy += 1
            if jy > self.A_CENTER_Y:
                jy = self.A_TOP
            self.align[1] = jy

    def get_handle_num(self, x, y):
        handle_num = -1
        for i in range(len(self.handles)):
            handle = self.handles[i]
            if x >= handle[0][0] and x <= handle[1][0] and \
               y >= handle[0][1] and y <= handle[1][1]:
                   handle_num = i
                   break
        return handle_num

    def valid_number(self, g):
        if re.fullmatch(r'^-?\d+$', g.value):
            if g.spinnerg is None:
                return True
            elif int(g.value) >= g.spinnerg.minvalue and \
                 int(g.value) <= g.spinnerg.maxvalue:
                    return True
        return False

    def get_req_numbers(self):
        if len(self.numbersg) > 0:
            if self.valid_number(self.numbersg[0]):
                self.offset[0] = int(self.numbersg[0].value)
            if self.valid_number(self.numbersg[1]):
                self.offset[1] = int(self.numbersg[1].value)
            if self.valid_number(self.numbersg[2]):
                self.size[0] = int(self.numbersg[2].value)
            if self.valid_number(self.numbersg[3]):
                self.size[1] = int(self.numbersg[3].value)
            if self.valid_number(self.numbersg[4]):
                self.number[0] = int(self.numbersg[4].value)
            if self.valid_number(self.numbersg[5]):
                self.number[1] = int(self.numbersg[5].value)

    def set_req_values(self):
        self.gadgets["offset"][0].value = str(self.offset[0])
        self.gadgets["offset"][1].value = str(self.offset[1])
        self.gadgets["size"][0].value = str(self.size[0])
        self.gadgets["size"][0].spinnerg.minvalue = 1
        self.gadgets["size"][1].value = str(self.size[1])
        self.gadgets["size"][1].spinnerg.minvalue = 1
        self.gadgets["number"][0].value = str(self.number[0])
        self.gadgets["number"][0].spinnerg.minvalue = 1
        self.gadgets["number"][1].value = str(self.number[1])
        self.gadgets["number"][1].spinnerg.minvalue = 1
        self.gadgets["flex"][0].label = "Yes" if self.flex[0] else "No"
        self.gadgets["flex"][1].label = "Yes" if self.flex[1] else "No"
        self.gadgets["align"][0].label = self.A_STR[self.align[0]]
        self.gadgets["align"][1].label = self.A_STR[self.align[1]]
        for gl in self.gadgets:
            for g in self.gadgets[gl]:
                g.need_redraw = True

    def clip_bcoords(self, bcoord, size):
        x1,y1,x2,y2 = bcoord[:]
        w,h = size
        #clip coords
        if x1 < 0:
            x1 = 0
        if x2 >= w:
            x2 = w-1
        if y1 < 0:
            y1 = 0
        if y2 >= h:
            y2 = h-1
        return [x1,y1,x2,y2]

    def calc_bcoords(self):
        w,h = config.pixel_canvas.get_size()
        ox,oy = self.offset
        sx,sy = self.size
        nx,ny = self.number
        bcoords = np.zeros((nx,ny,4), dtype=np.int32)

        #calculate starting brush grid coords
        gw = sx*nx
        gh = sy*ny
        yi = 0
        for y in range(oy, oy+gh, sy):
            xi = 0
            for x in range(ox, ox+gw, sx):
                bcoords[xi,yi,:] = [x,y, x+sx, y+sy]
                xi += 1
            yi += 1

        surf_array = pygame.surfarray.pixels2d(config.pixel_canvas)

        #calculate flex grid X coords
        if self.flex[0]:
            for yi in range(ny):
                for xi in range(nx):
                    x1,y1,x2,y2 = self.clip_bcoords(bcoords[xi,yi,:], [w,h])

                    #trim space on right side
                    x = x2
                    while x > x1 and not np.all(surf_array[x,y1:y2] == config.bgcolor):
                        x -= 1
                    while x > x1 and np.all(surf_array[x,y1:y2] == config.bgcolor):
                        x -= 1
                    if x > x1:
                        x += 1
                        bcoords[xi,yi,2] = x
                        if xi < nx-1:
                            bcoords[xi+1,yi,0] = x

                        #trim space on left side
                        x = x1
                        while x < x2 and not np.all(surf_array[x,y1:y2] == config.bgcolor):
                            x += 1
                        while x < x2 and np.all(surf_array[x,y1:y2] == config.bgcolor):
                            x += 1
                        if x < x2:
                            x -= 1
                            bcoords[xi,yi,0] = x

        #calculate flex grid Y coords
        if self.flex[1]:
            for xi in range(nx):
                for yi in range(ny):
                    x1,y1,x2,y2 = self.clip_bcoords(bcoords[xi,yi,:], [w,h])

                    #trim space on bottom
                    y = y2
                    while y > y1 and not np.all(surf_array[x1:x2,y] == config.bgcolor):
                        y -= 1
                    while y > y1 and np.all(surf_array[x1:x2,y] == config.bgcolor):
                        y -= 1
                    if y > y1:
                        y += 1
                        bcoords[xi,yi,3] = y
                        if yi < ny-1:
                            bcoords[xi,yi+1,1] = y

                        #trim space on top
                        y = y1
                        while y < y2 and not np.all(surf_array[x1:x2,y] == config.bgcolor):
                            y += 1
                        while y < y2 and np.all(surf_array[x1:x2,y] == config.bgcolor):
                            y += 1
                        if y < y2:
                            y -= 1
                            bcoords[xi,yi,1] = y

        surf_array = None
        self.bcoords = bcoords

    def draw(self, handle_num=-1):
        if handle_num == self.last_handle_num:
            if self == self.last_brp:
                return

        self.last_handle_num = handle_num

        sm = config.display_info.get_id(config.display_mode)
        px = sm.scaleX
        py = sm.scaleY

        self.last_brp = self.copy()
        w,h = config.pixel_canvas.get_size()
        ox,oy = self.offset
        sx,sy = self.size
        nx,ny = self.number
        gw = sx*nx
        gh = sy*ny

        config.clear_pixel_draw_canvas()
        self.calc_bcoords()
        bcoords = self.bcoords

        #draw vertical grid lines
        if self.flex[0]:
            surf_array = pygame.surfarray.pixels2d(config.pixel_canvas)
            for yi in range(ny):
                for xi in range(nx):
                    x1,y1,x2,y2 = self.clip_bcoords(bcoords[xi,yi,:], [w,h])
                    vline_XOR(surf_array, x1, y1, y2, step=2)
                    vline_XOR(surf_array, x2, y1+1, y2, step=2)
            surf_array = None
        else:
            nx0 = 0
            if handle_num == self.H_LEFT:
                nx0 = 1
            for xi in range(nx0, nx):
                x = bcoords[xi,0,0]
                y1 = bcoords[xi,0,1]
                y2 = bcoords[xi,ny-1,3]
                drawline(config.pixel_canvas, 1, (x,y1), (x,y2), xormode=True)
            if handle_num != self.H_RIGHT:
                x = bcoords[nx-1,0,2]
                y1 = bcoords[nx-1,0,1]
                y2 = bcoords[nx-1,ny-1,3]
                drawline(config.pixel_canvas, 1, (x,y1), (x,y2), xormode=True)

        #draw horizontal grid lines
        if self.flex[1]:
            surf_array = pygame.surfarray.pixels2d(config.pixel_canvas)
            for yi in range(ny):
                for xi in range(nx):
                    x1,y1,x2,y2 = self.clip_bcoords(bcoords[xi,yi,:], [w,h])
                    hline_XOR(surf_array, y1, x1, x2, step=2)
                    hline_XOR(surf_array, y2, x1+1, x2, step=2)
            surf_array = None
        else:
            ny0 = 0
            if handle_num == self.H_TOP:
                ny0 = 1
            for yi in range(ny0, ny):
                y = bcoords[0,yi,1]
                x1 = bcoords[0,yi,0]
                x2 = bcoords[nx-1,yi,2]
                drawline(config.pixel_canvas, 1, (x1,y), (x2,y), xormode=True)
            if handle_num != self.H_BOTTOM:
                y = bcoords[0,ny-1,3]
                x1 = bcoords[0,ny-1,0]
                x2 = bcoords[nx-1,ny-1,2]
                drawline(config.pixel_canvas, 1, (x1,y), (x2,y), xormode=True)

        #draw handles
        self.handles = [
            [(ox, oy), (ox+gw, oy+gh)], #H_CENTER
            [(ox-8*px, oy-8*py),(ox, oy)], #H_TOP_LEFT
            [(ox, oy-8*py), (ox+gw, oy)], #H_TOP
            [(ox+gw, oy-8*py), (ox+gw+8*px, oy)], #H_TOP_RIGHT
            [(ox+gw, oy), (ox+gw+8*px, oy+gh)], #H_RIGHT
            [(ox+gw, oy+gh), (ox+gw+8*px, oy+gh+8*py)], #H_BOTTOM_RIGHT
            [(ox, oy+gh), (ox+gw, oy+gh+8*py)], #H_BOTTOM
            [(ox-8*px, oy+gh), (ox, oy+gh+8*py)], #H_BOTTOM_LEFT
            [(ox-8*px, oy), (ox, oy+gh)], #H_LEFT
        ]

        if handle_num in [self.H_TOP, self.H_RIGHT, self.H_BOTTOM, self.H_LEFT]:
            handle = self.handles[handle_num]
            drawrect(config.pixel_canvas, 1, handle[0], handle[1], handlesymm=False, xormode=True)
        else:
            for i in [self.H_TOP_LEFT, self.H_TOP_RIGHT, self.H_BOTTOM_RIGHT, self.H_BOTTOM_LEFT]:
                handle = self.handles[i]
                drawrect(config.pixel_canvas, 1, handle[0], handle[1], handlesymm=False, xormode=True)

        self.bcoords = bcoords
        self.bsize_max = [np.amax(bcoords[:,:,2] - bcoords[:,:,0]),
                          np.amax(bcoords[:,:,3] - bcoords[:,:,1])]

    def align_image(self, image):
        sx,sy = self.bsize_max
        w,h = image.get_size()
        if (sx,sy) == (w,h):
            return image

        #create larger image
        aimage = pygame.Surface((sx, sy),0, config.pixel_canvas)
        aimage.set_palette(config.pal)
        aimage.fill(config.bgcolor)
        aimage.set_colorkey(config.bgcolor)

        #calculate offsets of smaller image into larger one
        ox = 0
        oy = 0
        if self.align[0] == self.A_RIGHT:
            ox = sx-w
        elif self.align[0] == self.A_CENTER_X:
            ox = (sx-w) // 2

        if self.align[1] == self.A_BOTTOM:
            oy = sy-h
        elif self.align[1] == self.A_CENTER_Y:
            oy = (sy-h) // 2

        #blit smaller image onto larger one
        aimage.blit(image, (ox,oy))

        return aimage

    def pickup(self):
        ox,oy = self.offset
        sx,sy = self.size
        nx,ny = self.number
        gw = sx*nx
        gh = sy*ny

        config.clear_pixel_draw_canvas()

        #Initial image for brush
        brush = Brush()
        image = brush.get_image_from_screen(config.pixel_canvas, coordfrom=self.bcoords[0,0,0:2].tolist(), bgcolor=config.bgcolor, coordto=(self.bcoords[0,0,2:4]-[1,1]).tolist())
        image = self.align_image(image)
 
        brush = Brush(type=Brush.CUSTOM, screen=config.pixel_canvas, bgcolor=config.bgcolor, image=image)
        brush.animbrush = True

        yi = 0
        while yi < ny:
            xi = 0
            if yi == 0:
                xi = 1
            while xi < nx:
                brush.add_frame(self.align_image(brush.get_image_from_screen(config.pixel_canvas, coordfrom=self.bcoords[xi,yi,0:2].tolist(), bgcolor=config.bgcolor, coordto=(self.bcoords[xi,yi,2:4]-[1,1]).tolist())))
                xi += 1
            yi += 1

        return brush


def brush_req(screen):
    req = str2req("Brush Grid", """
[Reset]   X      Y
Offset: _____~ _____~
Size:   _____~ _____~
Number: _____~ _____~
Flex:   [Yes  ][Yes  ]
Align:  [<>   ][^v   ]

[Cancel][OK][Grab]
""", "", mouse_pixel_mapper=config.get_mouse_pixel_pos, font=config.font)
    req.center(screen)
    config.pixel_req_rect = req.get_screen_rect()
    req.draggable = True
    (rx,ry,rw,rh) = req.rect

    offsetXg = req.find_gadget("Offset:", 1)
    offsetYg = req.find_gadget("Offset:", 3)
    sizeXg = req.find_gadget("Size:", 1)
    sizeYg = req.find_gadget("Size:", 3)
    numberXg = req.find_gadget("Number:", 1)
    numberYg = req.find_gadget("Number:", 3)
    flexXg = req.find_gadget("Flex:", 1)
    flexYg = req.find_gadget("Flex:", 2)
    alignXg = req.find_gadget("Align:", 1)
    alignYg = req.find_gadget("Align:", 2)

    brp = config.brush_req_props.copy()
    brp_numbersg = [offsetXg, offsetYg, sizeXg, sizeYg, numberXg, numberYg]
    brp.numbersg = brp_numbersg
    brp_gadgets = {"offset": [offsetXg,offsetYg],
                   "size":   [sizeXg,sizeYg],
                   "number": [numberXg,numberYg],
                   "flex":   [flexXg,flexYg],
                   "align":  [alignXg,alignYg],
                  }
    brp.gadgets = brp_gadgets
    brp.set_req_values()

    clickXY = [-1,-1]
    click_offset = [-1,-1]
    click_size = [-1,-1]
    handle_num = -1

    req.draw(screen)
    brp.draw(0)
    config.recompose()

    running = 1
    while running:
        event = config.xevent.wait()
        gevents = req.process_event(screen, event)

        if event.type == KEYDOWN and event.key == K_ESCAPE:
            running = 0 

        #Manipulate grid
        buttons = config.get_mouse_pressed(event)
        if len(gevents) == 0 and event.type == MOUSEBUTTONDOWN:
            x,y = config.get_mouse_pixel_pos(event)
            if x < rx or y < ry or x > rx+rw or y > ry+rh:
                x1,y1 = config.get_mouse_pixel_pos(event, ignore_req=True)
                handle_num = brp.get_handle_num(x1, y1)
                if handle_num >= 0:
                    clickXY = (x1-brp.handles[handle_num][0][0],y1-brp.handles[handle_num][0][1])
                    click_offset = list(brp.offset)
                    click_size = list(brp.size)
                else:
                    clickXY = (-1,-1)
                    click_offset = [-1,-1]
                    click_size = [-1,-1]

        if len(gevents) == 0 and event.type == MOUSEMOTION:
            if config.xevent.peek(MOUSEMOTION):
                continue
            x1,y1 = config.get_mouse_pixel_pos(event, ignore_req=True)
            if buttons[0]:
                ox,oy = brp.offset
                sx,sy = brp.size
                nx,ny = brp.number
                gw,gh = brp.bcoords[nx-1,ny-1,2:4]
                if handle_num == brp.H_CENTER:
                    offsetXg.value = str(max(0, x1-clickXY[0]))
                    offsetXg.need_redraw = True
                    offsetYg.value = str(max(0, y1-clickXY[1]))
                    offsetYg.need_redraw = True
                if handle_num in [brp.H_TOP_LEFT, brp.H_LEFT, brp.H_BOTTOM_LEFT]:
                    x_offset = x1+clickXY[0]-click_offset[0]
                    sx = click_size[0] - (x_offset // nx)
                    if sx >= 1:
                        ox = click_offset[0] + (x_offset // nx * nx)
                    offsetXg.value = str(max(0, ox))
                    offsetXg.need_redraw = True
                    sizeXg.value = str(max(1, sx))
                    sizeXg.need_redraw = True
                if handle_num in [brp.H_TOP_LEFT, brp.H_TOP, brp.H_TOP_RIGHT]:
                    y_offset = y1+clickXY[1]-click_offset[1]
                    sy = click_size[1] - (y_offset // ny)
                    if sy >= 1:
                        oy = click_offset[1] + (y_offset // ny * ny)
                    offsetYg.value = str(max(0, oy))
                    offsetYg.need_redraw = True
                    sizeYg.value = str(max(1, sy))
                    sizeYg.need_redraw = True
                if handle_num in [brp.H_TOP_RIGHT, brp.H_RIGHT, brp.H_BOTTOM_RIGHT]:
                    sizeXg.value = str(max(1, (x1-clickXY[0]-ox) // nx))
                    sizeXg.need_redraw = True
                if handle_num in [brp.H_BOTTOM_LEFT, brp.H_BOTTOM, brp.H_BOTTOM_RIGHT]:
                    sizeYg.value = str(max(1, (y1-clickXY[1]-oy) // ny))
                    sizeYg.need_redraw = True
                brp.get_req_numbers()
            else:
                handle_num = brp.get_handle_num(x1, y1)

        if event.type == MOUSEBUTTONUP:
            handle_num = -1
            clickXY = (-1,-1)

        for ge in gevents:
            if ge.gadget.type == Gadget.TYPE_BOOL:
                if ge.gadget.label == "Grab" and not req.has_error():
                    config.brush_req_props = brp.copy()
                    config.brush = brp.pickup()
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
                    running = 0
                elif ge.gadget.label == "OK" and not req.has_error():
                    config.brush_req_props = brp.copy()
                    running = 0
                elif ge.gadget.label == "Cancel":
                    running = 0 
                elif ge.gadget.label == "Reset":
                    brp = BrushReqProps()
                    brp.numbersg = brp_numbersg
                    brp.gadgets = brp_gadgets
                    brp.set_req_values()
                elif ge.gadget == alignXg:
                    brp.next_align(0)
                    alignXg.label = brp.A_STR[brp.align[0]]
                    alignXg.need_redraw = True
                    req.draw(screen)
                elif ge.gadget == alignYg:
                    brp.next_align(1)
                    alignYg.label = brp.A_STR[brp.align[1]]
                    alignYg.need_redraw = True
                    req.draw(screen)
                elif ge.gadget == flexXg:
                    brp.flex[0] = not brp.flex[0]
                    flexXg.label = "Yes" if brp.flex[0] else "No"
                    flexXg.need_redraw = True
                elif ge.gadget == flexYg:
                    brp.flex[1] = not brp.flex[1]
                    flexYg.label = "Yes" if brp.flex[1] else "No"
                    flexYg.need_redraw = True

        if len(gevents) > 0:
            brp.get_req_numbers()

        brp.draw(handle_num)

        if not config.xevent.peek((KEYDOWN, KEYUP, MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION, VIDEORESIZE)):
            #keep requestor within screen
            (rx,ry,rw,rh) = req.rect
            if ry < 14:
                ry = 14
            if ry > screen.get_height()-20:
                ry = screen.get_height()-20
            if rx < -rw+20:
                rx = -rw+20
            if rx > screen.get_width()-40:
                rx = screen.get_width()-40
            req.rect = (rx,ry,rw,rh)
            config.pixel_req_rect = req.get_screen_rect()
            req.draw(screen)
            config.recompose()

    config.pixel_req_rect = None
    config.clear_pixel_draw_canvas()
    config.recompose()

    return

class GridColorGadget(Gadget):
    """
    Gadget that displays a row of color swatches to choose
    the color of the grid overlay
    """
    grid_colors = [(0,0,0), (85,85,85), (170,170,170), (255,255,255),
                   (255,0,0), (255,255,0), (0,255,0), (0,255,255),
                   (0,0,255), (255,0,255)]

    def __init__(self, type, label, rect, value=None, maxvalue=None, id=None, enabled=True, minvalue=None):
        super(GridColorGadget, self).__init__(type, label, rect, value, maxvalue, id, enabled, minvalue)
        if type == Gadget.TYPE_CUSTOM and label == "#":
            #find the swatch that matches the current grid color
            self.value = -1
            for i in range(len(self.grid_colors)):
                if tuple(self.grid_colors[i]) == tuple(config.grid_color):
                    self.value = i
                    break

    def draw(self, screen, font, offset=(0,0), fgcolor=(0,0,0), bgcolor=(160,160,160), hcolor=(208,208,224)):
        if self.type == Gadget.TYPE_CUSTOM and self.label == "#":
            if not self.need_redraw:
                return
            self.need_redraw = False
            self.visible = True
            x,y,w,h = self.rect
            xo, yo = offset
            self.offsetx = xo
            self.offsety = yo
            self.screenrect = (x+xo,y+yo,w+1,h)
            #draw border and color swatches
            pygame.draw.rect(screen, fgcolor, self.screenrect, 0)
            numcolors = len(self.grid_colors)
            color_width = w // numcolors
            for i in range(numcolors):
                swrect = (x+xo+1+i*color_width, y+yo+1, color_width-1, h-2)
                pygame.draw.rect(screen, self.grid_colors[i], swrect, 0)
                if i == self.value:
                    #highlight the selected color
                    pygame.draw.rect(screen, (255,255,255), (x+xo+i*color_width, y+yo, color_width+1, h), 1)
        else:
            super(GridColorGadget, self).draw(screen, font, offset, fgcolor, bgcolor, hcolor)

    def process_event(self, screen, event, mouse_pixel_mapper):
        ge = []
        if self.type == Gadget.TYPE_CUSTOM and self.label == "#":
            x,y = mouse_pixel_mapper()
            if event.type == MOUSEBUTTONDOWN and event.button == 1 and \
               self.pointin((x,y), self.screenrect):
                numcolors = len(self.grid_colors)
                i = (x - self.screenrect[0]) * numcolors // self.screenrect[2]
                if i >= numcolors:
                    i = numcolors - 1
                if self.value != i:
                    self.value = i
                    self.need_redraw = True
                    config.grid_color = tuple(self.grid_colors[i])
                    ge.append(GadgetEvent(GadgetEvent.TYPE_GADGETUP, event, self))
        else:
            ge.extend(super(GridColorGadget, self).process_event(screen, event, mouse_pixel_mapper))
        return ge

def grid_req(screen):
    req = str2req("Grid", """
          X     Y
Size:   ____~ ____~
Offset: ____~ ____~
[Visual][From Brush][Iso]

Snap:    [Off~On]
Visible: [Off~On]
Style:   [Dotted~Solid]
Color:   ##########
Alpha:   ----------
[Cancel][OK]
""", "#", mouse_pixel_mapper=config.get_mouse_pixel_pos, custom_gadget_type=GridColorGadget, font=config.font)
    req.center(screen)
    config.pixel_req_rect = req.get_screen_rect()

    sizeXg = req.find_gadget("Size:", 1)
    sizeYg = req.find_gadget("Size:", 3)
    offsetXg = req.find_gadget("Offset:", 1)
    offsetYg = req.find_gadget("Offset:", 3)
    visualg = req.find_gadget("Visual")
    isog = req.find_gadget("Iso")
    #retag the existing button as a toggle so its selected state is latched
    #in value instead of the bool hover/press states
    isog.type = Gadget.TYPE_TOGGLE
    isog.value = 1 if config.grid_iso else 0
    isog.state = 0
    isog.need_redraw = True
    snapoffg = req.find_gadget("Snap:", 1)
    snapong = req.find_gadget("Snap:", 2)
    offg = req.find_gadget("Visible:", 1)
    ong = req.find_gadget("Visible:", 2)
    dottedg = req.find_gadget("Dotted")
    solidg = req.find_gadget("Solid")
    colorg = req.find_gadget("#")
    alphag = req.find_gadget("Alpha:", 1)

    sizeXg.value = str(config.grid_size[0])
    sizeXg.spinnerg.minvalue = 1
    sizeYg.value = str(config.grid_size[1])
    sizeYg.spinnerg.minvalue = 1
    offsetXg.value = str(config.grid_offset[0])
    offsetXg.numonly = True
    offsetYg.value = str(config.grid_offset[1])
    offsetYg.numonly = True
    alphag.maxvalue = 256
    alphag.scrolldelta = 8
    alphag.value = config.grid_alpha

    #set initial button states
    snapong.state = 1 if config.grid_on else 0
    snapoffg.state = 0 if config.grid_on else 1
    ong.state = 1 if config.grid_visible else 0
    offg.state = 0 if config.grid_visible else 1
    dottedg.state = 1 if config.grid_style == GRID_DOTTED else 0
    solidg.state = 0 if config.grid_style == GRID_DOTTED else 1

    #save grid settings to restore if the requestor is canceled
    grid_backup = (config.grid_size, config.grid_offset, config.grid_visible,
                   config.grid_style, config.grid_color, config.grid_alpha,
                   config.grid_on, config.grid_iso)

    def get_grid_values():
        """Read size and offset from the requestor, or None if invalid"""
        try:
            sx = int(sizeXg.value)
            sy = int(sizeYg.value)
            if sx > 0 and sy > 0:
                return ((sx, sy), (int(offsetXg.value) % sx, int(offsetYg.value) % sy))
        except ValueError:
            pass
        return None

    req.draw(screen)
    config.recompose()

    running = 1
    canceled = False
    while running:
        event = config.xevent.wait()
        gevents = req.process_event(screen, event)

        if event.type == KEYDOWN and event.key == K_ESCAPE:
            running = 0
            canceled = True

        for ge in gevents:
            if ge.gadget.type in (Gadget.TYPE_BOOL, Gadget.TYPE_TOGGLE):
                if ge.gadget.label == "OK" and not req.has_error():
                    grid_values = get_grid_values()
                    if grid_values != None:
                        config.grid_size, config.grid_offset = grid_values
                        running = 0
                elif ge.gadget.label == "Cancel":
                    running = 0
                    canceled = True
                elif ge.gadget in [snapong, snapoffg]:
                    config.grid_on = (ge.gadget == snapong)
                elif ge.gadget in [ong, offg]:
                    config.grid_visible = (ge.gadget == ong)
                elif ge.gadget in [dottedg, solidg]:
                    config.grid_style = GRID_DOTTED if ge.gadget == dottedg else GRID_SOLID
                elif ge.gadget == isog:
                    config.grid_iso = isog.value == 1
                elif ge.gadget.label == "From Brush":
                    sizeXg.value = str(config.brush.rect[2])
                    sizeXg.need_redraw = True
                    sizeYg.value = str(config.brush.rect[3])
                    sizeYg.need_redraw = True
                elif ge.gadget == visualg and not req.has_error():
                    grid_values = get_grid_values()
                    if grid_values != None:
                        (sizeX, sizeY), (offsetX, offsetY) = grid_values
                        gcoords = place_grid((offsetX % sizeX, offsetY % sizeY, sizeX, sizeY))
                        offsetXg.value = str(gcoords[0])
                        offsetXg.need_redraw = True
                        offsetYg.value = str(gcoords[1])
                        offsetYg.need_redraw = True
                        sizeXg.value = str(gcoords[2])
                        sizeXg.need_redraw = True
                        sizeYg.value = str(gcoords[3])
                        sizeYg.need_redraw = True
                        req.draw(screen)

        #live-apply current settings so the grid preview updates
        grid_values = get_grid_values()
        if grid_values != None:
            config.grid_size, config.grid_offset = grid_values
        config.grid_alpha = alphag.value

        if not config.xevent.peek((KEYDOWN, KEYUP, MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION, VIDEORESIZE)):
            #update radio button states - only re-assert the selected one so
            #that a button click between MOUSEBUTTONDOWN and MOUSEBUTTONUP is
            #not interrupted
            if config.grid_on:
                snapong.state = 1
            else:
                snapoffg.state = 1

            if config.grid_visible:
                ong.state = 1
            else:
                offg.state = 1

            if config.grid_style == GRID_DOTTED:
                dottedg.state = 1
            else:
                solidg.state = 1

            req.draw(screen)
            config.recompose()

    config.pixel_req_rect = None

    if canceled:
        #restore the grid settings from before the requestor was opened
        (config.grid_size, config.grid_offset, config.grid_visible,
         config.grid_style, config.grid_color, config.grid_alpha,
         config.grid_on, config.grid_iso) = grid_backup
    else:
        #keep the grid tool button in sync with the Snap setting
        gridg = config.toolbar.tool_id("grid")
        if (gridg.state != 0) != config.grid_on:
            config.toolbar.click(gridg, MOUSEBUTTONDOWN)

    config.recompose()

    return

def symmetry_tile_req(screen):
    #keep this requestor the same size as the Point one
    req = str2req("Symmetry", """
[Point ][ Tile ]

Tile Size:
Width:   ____
Height:  ____

Symmetry:[Off~On]
[Cancel][OK]
""", "", mouse_pixel_mapper=config.get_mouse_pixel_pos, font=config.font)
    req.center(screen)
    config.pixel_req_rect = req.get_screen_rect()

    #the mode button labels include padding spaces
    pointg = req.find_gadget("Point ")
    tileg = req.find_gadget(" Tile ")

    widthl = req.find_gadget("Width:")
    widthg = req.find_gadget("Width:", 1)

    heightl = req.find_gadget("Height:")
    heightg = req.find_gadget("Height:", 1)

    symmoffg = req.find_gadget("Symmetry:", 1)
    symmong = req.find_gadget("Symmetry:", 2)

    widthg.value = str(config.symm_width)
    widthg.numonly = True
    heightg.value = str(config.symm_height)
    heightg.numonly = True
    tileg.state = 1
    symmong.state = 1 if config.symm_on else 0
    symmoffg.state = 0 if config.symm_on else 1
    req.draw(screen)
    config.recompose()

    running = 1
    canceled = False
    while running:
        event = config.xevent.wait()
        gevents = req.process_event(screen, event)

        if event.type == KEYDOWN and event.key == K_ESCAPE:
            running = 0
            canceled = True

        for ge in gevents:
            if ge.gadget.type == Gadget.TYPE_BOOL:
                if ge.gadget.label == "OK" and not req.has_error():
                    config.symm_mode = 1
                    config.symm_width = int(widthg.value)
                    config.symm_height = int(heightg.value)
                    running = 0
                elif ge.gadget.label == "Cancel":
                    running = 0
                    canceled = True
                elif ge.gadget in [symmong, symmoffg]:
                    config.symm_on = (ge.gadget == symmong)
                elif ge.gadget == pointg:
                    return 0

        tileg.state = 1
        if config.symm_on:
            symmong.state = 1
        else:
            symmoffg.state = 1

        if not config.xevent.peek((KEYDOWN, KEYUP, MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION, VIDEORESIZE)):
            req.draw(screen)
            config.recompose()
    return -2 if canceled else -1

def symmetry_point_req(screen):
    req = str2req("Symmetry", """
[Point ][ Tile ]
[Cyclic][Mirror]
Order:   ___
X:_____  Y:_____
[Center] [Center]
     [Place]
Symmetry:[Off~On]
[Cancel][OK]
""", "", mouse_pixel_mapper=config.get_mouse_pixel_pos, font=config.font)
    req.center(screen)
    config.pixel_req_rect = req.get_screen_rect()

    #the mode button labels include padding spaces
    pointg = req.find_gadget("Point ")
    tileg = req.find_gadget(" Tile ")

    cyclicg = req.find_gadget("Cyclic")
    mirrorg = req.find_gadget("Mirror")

    orderl = req.find_gadget("Order:")
    orderg = req.find_gadget("Order:", 1)

    centerxvalg = req.find_gadget("X:", 1)
    centeryvalg = req.find_gadget("Y:", 1)

    centerxg = req.find_gadget("Center")
    centeryg = req.find_gadget("Center", 1)

    placeg = req.find_gadget("Place")

    symmoffg = req.find_gadget("Symmetry:", 1)
    symmong = req.find_gadget("Symmetry:", 2)

    orderg.value = str(config.symm_num)
    orderg.numonly = True
    pointg.state = 1
    centerxvalg.value = str(config.xpos_display(config.symm_center[0]))
    centerxvalg.numonly = True
    centeryvalg.value = str(config.ypos_display(config.symm_center[1]))
    centeryvalg.numonly = True

    if config.symm_type == 0:
        cyclicg.state = 1
    elif config.symm_type == 1:
        mirrorg.state = 1
    symmong.state = 1 if config.symm_on else 0
    symmoffg.state = 0 if config.symm_on else 1

    symm_center = list(config.symm_center)

    req.draw(screen)
    config.recompose()

    running = 1
    canceled = False
    while running:
        event = config.xevent.wait()
        gevents = req.process_event(screen, event)

        if event.type == KEYDOWN and event.key == K_ESCAPE:
            running = 0
            canceled = True

        for ge in gevents:
            if ge.gadget.type == Gadget.TYPE_BOOL:
                if ge.gadget.label == "OK" and not req.has_error():
                    config.symm_mode = 0
                    config.symm_num = int(orderg.value)
                    config.symm_center = [config.xpos_undisplay(int(centerxvalg.value)), config.ypos_undisplay(int(centeryvalg.value))]
                    running = 0
                elif ge.gadget.label == "Cancel":
                    running = 0
                    canceled = True
                elif ge.gadget in [symmong, symmoffg]:
                    config.symm_on = (ge.gadget == symmong)
                elif ge.gadget == tileg:
                    return 1
                elif ge.gadget == cyclicg:
                    config.symm_type = 0
                elif ge.gadget == mirrorg:
                    config.symm_type = 1
                elif ge.gadget == placeg:
                    if not req.has_error():
                        symm_center = [config.xpos_undisplay(int(centerxvalg.value)), config.ypos_undisplay(int(centeryvalg.value))]
                    symm_center = list(place_point(symm_center))
                    centerxvalg.value = str(config.xpos_display(symm_center[0]))
                    centerxvalg.need_redraw = True
                    centeryvalg.value = str(config.ypos_display(symm_center[1]))
                    centeryvalg.need_redraw = True
                elif ge.gadget == centerxg:
                    symm_center[0] = config.pixel_width // 2
                    centerxvalg.value = str(config.xpos_display(symm_center[0]))
                    centerxvalg.need_redraw = True
                elif ge.gadget == centeryg:
                    symm_center[1] = config.pixel_height // 2
                    centeryvalg.value = str(config.ypos_display(symm_center[1]))
                    centeryvalg.need_redraw = True

        pointg.state = 1

        if config.symm_type == 0:
            cyclicg.state = 1
        elif config.symm_type == 1:
            mirrorg.state = 1

        if config.symm_on:
            symmong.state = 1
        else:
            symmoffg.state = 1

        if not config.xevent.peek((KEYDOWN, KEYUP, MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION, VIDEORESIZE)):
            req.draw(screen)
            config.recompose()
    return -2 if canceled else -1


def symmetry_req(screen):
    symm_on_backup = config.symm_on
    symm_mode = config.symm_mode
    result = -1

    while symm_mode >= 0:
        if symm_mode == 0:
            result = symmetry_point_req(screen)
        elif symm_mode == 1:
            result = symmetry_tile_req(screen)
        symm_mode = result

    config.pixel_req_rect = None

    if result == -2:
        #restore the symmetry setting from before the requestor was opened
        config.symm_on = symm_on_backup
    else:
        #keep the symmetry tool button in sync with the On/Off setting
        symmg = config.toolbar.tool_id("symm")
        if (symmg.state != 0) != config.symm_on:
            config.toolbar.click(symmg, MOUSEBUTTONDOWN)

    config.recompose()

class EaseGadget(Gadget):
    def __init__(self, type, label, rect, value=None, minvalue=None, maxvalue=None, id=None):
        super(EaseGadget, self).__init__(type, label, rect, value, maxvalue, id)

    def ease_in_coords(self, rect, value=None):
        if value is None:
            value = self.value

        rx,ry,rw,rh = rect
        rx += 1
        ry += 1
        rw -= 2
        rh -= 2
        
        coords = []
        if value > 0.0:
            t = value
            x = 0.0
            while x <= 1.0:
                y = x**t
                coords.append([int(round(rx+(x*rw))), int(round(ry+((1-y)*rh)))])
                x += 1.0/rw
        else:
            x = 0.0
            while x <= 1.0:
                y = x
                coords.append([int(round(rx+(x*rw))), int(round(ry+((1-y)*rh)))])
                x += 1.0/rw

        return coords

    def ease_out_coords(self, rect, value=None):
        if value is None:
            value = self.value

        rx,ry,rw,rh = rect
        rx += 1
        ry += 1
        rw -= 2
        rh -= 2
        
        coords = []
        if value > 0.0:
            t = value
            x = 1.0
            while x >= 0.0:
                y = x**t
                coords.append([int(round(rx+((1-x)*rw))), int(round(ry+(y*rh)))])
                x -= 1.0/rw
        else:
            x = 0.0
            while x <= 1.0:
                y = x
                coords.append([int(round(rx+((1-x)*rw))), int(round(ry+(y*rh)))])
                x += 1.0/rw

        return coords

    def ease_in_out_coords(self, rect, value=None):
        if value is None:
            value = self.value

        if self.value == 1:
            return self.ease_in_coords(self.screenrect, 1)

        rx,ry,rw,rh = rect
        rect_in = [rx,ry+rh//2-1, rw//2+2, rh//2+2]
        p_in = self.ease_in_coords(rect_in, value)
        rect_out = [rx+rw//2,ry, rw//2, rh//2]
        p_out = self.ease_out_coords(rect_out, value)
        p_all = list(p_in)
        p_all.extend(p_out)
        return p_all

    def draw_points(self, screen, coords, colori):
        surf_array = pygame.surfarray.pixels2d(screen)
        for i in range(len(coords)):
            if i > 0:
                y0 = coords[i-1][1]
            else:
                y0 = coords[0][1]
            x,y = coords[i]
            if y0 > y:
                surf_array[x,y:y0] = colori
            else:
                surf_array[x,y] = colori
        surf_array = None

    def draw_spiral(self, screen, color, arc_start, arc_end):
        x,y,w,h = self.screenrect
        win = w-2
        hin = h-2
        c = np.array([x+w/2.0,y+h/2.0])
        xf = win/2.0
        yf = 0.0
        q = math.radians(-arc_start)
        q1 = math.radians(1)
        init_scale1   = np.matrix([[1/win, 0, 0],
                                   [0, 1/hin, 0],
                                   [0, 0, 1]])
        init_rot0     = np.matrix([[ math.cos(q), math.sin(q), 0],
                                   [-math.sin(q), math.cos(q), 0],
                                   [           0,           0, 1]])
        init_scale2   = np.matrix([[win, 0, 0],
                                   [0, hin, 0],
                                   [0, 0, 1]])
        init_trans2   = np.matrix([[ 1, 0, 0],
                                   [ 0, 1, 0],
                                   [ c[0],  c[1], 1]])
        init_spiral_mat = init_scale1 @ init_rot0 @ init_scale2 @ init_trans2

        deg1_trans1   = np.matrix([[ 1, 0, 0],
                                   [ 0, 1, 0],
                                   [-c[0], -c[1], 1]])
        deg1_scale1   = np.matrix([[1/win, 0, 0],
                                   [0, 1/hin, 0],
                                   [0, 0, 1]])
        deg1_rot1     = np.matrix([[ math.cos(q1), math.sin(q1), 0],
                                   [-math.sin(q1), math.cos(q1), 0],
                                   [           0,           0, 1]])
        deg1_scale2   = np.matrix([[win*0.9997, 0, 0],
                                   [0, hin*0.9997, 0],
                                   [0, 0, 1]])
        deg1_trans2   = np.matrix([[ 1, 0, 0],
                                   [ 0, 1, 0],
                                   [ c[0],  c[1], 1]])
        deg1_spiral_mat = deg1_trans1 @ deg1_scale1 @ deg1_rot1 @ deg1_scale2 @ deg1_trans2

        xyvect = np.matmul(np.matrix([[xf,yf,1]]),init_spiral_mat)
        xf = xyvect[0,0]
        yf = xyvect[0,1]
        x = int(round(xf))
        y = int(round(yf))
        screen.set_at((x,y), color)
        coords = [(x,y)]
        for i in range(arc_end, arc_start):
            xyvect = np.matmul(np.matrix([[xf,yf,1]]),deg1_spiral_mat)
            xf = xyvect[0,0]
            yf = xyvect[0,1]
            x = int(round(xf))
            y = int(round(yf))
            if i % 8 == 0:
                pygame.draw.aaline(screen, color, coords[-1], (x,y))
                coords.append((x,y))
            if config.has_event():
                self.need_redraw = True
                return
        pygame.draw.aaline(screen, color, coords[-1], (x,y))
        
    def draw_rotate(self, screen, color, rotate, size, linewidth):
        arrowcoords = np.array([[0,4],[4,0],[1,0],[1,-4],[-1,-4],[-1,0],[-4,0]], dtype=np.float64)
        newcoords = np.zeros(shape=(7,2), dtype=np.float64)
        x,y,w,h = self.screenrect
        c = np.array([x+w/2.0,y+h/2.0])

        #initial scale
        arrowcoords *= np.array([w/16.0,-h/10.0])

        q = math.radians(rotate)
        scale1   = np.matrix([[1/config.aspectX, 0, 0],
                              [0, 1/config.aspectY, 0],
                              [0, 0, 1]])
        rot      = np.matrix([[ math.cos(q), math.sin(q), 0],
                              [-math.sin(q), math.cos(q), 0],
                              [           0,           0, 1]])
        scale2   = np.matrix([[config.aspectX*size/100, 0, 0],
                              [0, config.aspectY*size/100, 0],
                              [0, 0, 1]])
        trans2   = np.matrix([[ 1, 0, 0],
                              [ 0, 1, 0],
                              [ c[0],  c[1], 1]])
        arrow_mat = scale1 @ rot @ scale2 @ trans2

        for i in range(arrowcoords.shape[0]):
            xf,yf = arrowcoords[i]
            xyvect = np.matmul(np.matrix([[xf,yf,1]]),arrow_mat)
            xf = xyvect[0,0]
            yf = xyvect[0,1]
            newcoords[i] = [int(round(xf)),int(round(yf))]

        pygame.draw.polygon(screen, color, newcoords, linewidth)

    def draw(self, screen, font, offset=(0,0), fgcolor=(0,0,0), bgcolor=(160,160,160), hcolor=(208,208,224)):
        self.visible = True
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
            if not self.need_redraw:
                return

            self.need_redraw = False
            if self.label == "#":
                pygame.draw.rect(screen, bgcolor, self.screenrect)
                if self.ease_in:
                    if self.ease_out:
                        coords = self.ease_in_out_coords(self.screenrect)
                        self.draw_points(screen, coords, 0)
                    else:
                        coords = self.ease_in_coords(self.screenrect)
                        self.draw_points(screen, coords, 0)
                else:
                    if self.ease_out:
                        coords = self.ease_out_coords(self.screenrect)
                        self.draw_points(screen, coords, 0)
                    else:
                        coords = self.ease_in_coords(self.screenrect, 1)
                        self.draw_points(screen, coords, 0)

                if self.enabled == False:
                    self.draw_ghost(screen, fgcolor, bgcolor)
            elif self.label == "@":
                screen.set_clip(self.screenrect)
                pygame.draw.rect(screen, bgcolor, self.screenrect)
                self.draw_rotate(screen, fgcolor, self.rotate_from, self.size_from, 0)
                self.draw_rotate(screen, hcolor, self.rotate_to, self.size_to, 1)
                arc_start = 90 - self.rotate_from
                arc_end = 90 - self.rotate_to
                if self.rotate_from > self.rotate_to:
                    arc_start, arc_end = arc_end, arc_start
                self.draw_spiral(screen, fgcolor, arc_start, arc_end)
                screen.set_clip(None)
        else:
            super(EaseGadget, self).draw(screen, font, offset)

    def process_event(self, screen, event, mouse_pixel_mapper):
        global palette_page
        ge = []
        x,y = mouse_pixel_mapper()
        g = self
        gx,gy,gw,gh = g.screenrect

        if self.type == Gadget.TYPE_CUSTOM:
            if g.pointin((x,y), g.screenrect):
                #handle left button
                if event.type == MOUSEBUTTONDOWN and event.button == 1:
                    if g.label == "^":
                        g.state = 1
                        g.need_redraw = True
            if event.type == MOUSEBUTTONUP and event.button == 1:
                if g.label == "^":
                    if g.pointin((x,y), g.screenrect) and g.state == 1:
                        if abs(g.value) == 1:
                            g.value = -g.value
                    g.state = 0
                    g.need_redraw = True
                    ge.append(GadgetEvent(GadgetEvent.TYPE_GADGETUP, event, g))
        else:
            ge.extend(super(EaseGadget, self).process_event(screen, event, mouse_pixel_mapper))
        return ge

def spacing_req(screen):
    req = str2req("Brush Trails", """
[Continuous]
[Every Nth dot]____~
[Airbrush]     ____~
[N Total]      ____~
###### Ease  @@@@@@@
###### [In ] @@@@@@@
###### [Out] @@@@@@@
###### ___~  @@@@@@@
       Start  End
Size  %_____~ _____~
Rotate\xB0_____~ _____~
[Cancel][OK]  [Reset]
""", "@#", mouse_pixel_mapper=config.get_mouse_pixel_pos, custom_gadget_type=EaseGadget, font=config.font)
    req.center(screen)
    config.pixel_req_rect = req.get_screen_rect()

    continuousg = req.find_gadget("Continuous")

    every_ng = req.find_gadget("Every Nth dot")
    every_n_valueg = req.find_gadget("Every Nth dot",1)
    every_n_valueg.spinnerg.minvalue = 1
    every_n_valueg.value = str(config.primprops.drawmode.every_n_value)

    airbrushg = req.find_gadget("Airbrush")
    airbrush_valueg = req.find_gadget("Airbrush",1)
    airbrush_valueg.spinnerg.numprecision = 2
    airbrush_valueg.spinnerg.minvalue = 0.01
    airbrush_valueg.value = airbrush_valueg.format_float(config.primprops.drawmode.airbrush_value,2)

    n_totalg = req.find_gadget("N Total")
    n_total_valueg = req.find_gadget("N Total", 1)
    n_total_valueg.spinnerg.minvalue = 2
    n_total_valueg.value = str(config.primprops.drawmode.n_total_value)

    ease_graphg = req.find_gadget("N Total", 3)
    ease_graphg.value = config.primprops.ease_value
    ease_graphg.ease_in = config.primprops.ease_in
    ease_graphg.ease_out = config.primprops.ease_out

    ease_ing = req.find_gadget("In ",0)
    ease_ing.label = "In"
    if ease_graphg.ease_in:
        ease_ing.state = 1
    ease_outg = req.find_gadget("Out",0)
    if ease_graphg.ease_out:
        ease_outg.state = 1
    ease_valg = req.find_gadget("Out",1)
    ease_valg.value = str(config.primprops.ease_value)
    ease_valg.spinnerg.minvalue = 1
    ease_valg.spinnerg.maxvalue = 10

    def ease_enable(enable):
        ease_graphg.enabled = enable
        ease_graphg.need_redraw = True
        ease_ing.enabled = enable
        ease_ing.need_redraw = True
        ease_outg.enabled = enable
        ease_outg.need_redraw = True
        ease_valg.enabled = enable
        ease_valg.need_redraw = True
        ease_valg.spinnerg.enabled = enable
        ease_valg.spinnerg.need_redraw = True

    size0_valueg = req.find_gadget("Size", 2)
    size0_valueg.spinnerg.minvalue = 1
    size0_valueg.value = str(config.primprops.size_from)
    size1_valueg = req.find_gadget("Size", 4)
    size1_valueg.spinnerg.minvalue = 1
    size1_valueg.value = str(config.primprops.size_to)

    rot_graphg = req.find_gadget("Ease", 1)
    rot0_valueg = req.find_gadget("Rotate\xB0", 1)
    rot0_valueg.spinnerg.minvalue = -999
    rot0_valueg.value = str(config.primprops.rotate_from)
    rot1_valueg = req.find_gadget("Rotate\xB0", 3)
    rot1_valueg.spinnerg.minvalue = -999
    rot1_valueg.value = str(config.primprops.rotate_to)
    rot_graphg.rotate_from = config.primprops.rotate_from
    rot_graphg.rotate_to = config.primprops.rotate_to
    rot_graphg.size_from = config.primprops.size_from
    rot_graphg.size_to = config.primprops.size_to

    spacing = config.primprops.drawmode.spacing
    button_list = [continuousg, n_totalg, every_ng, airbrushg]
    button_list[spacing].state = 1

    if spacing != 1:
        ease_enable(False)

    req.draw(screen)
    config.recompose()

    running = 1
    accepted = False
    while running:
        event = config.xevent.wait()
        gevents = req.process_event(screen, event)

        if event.type == KEYDOWN and event.key == K_ESCAPE:
            running = 0 

        button_list[spacing].state = 1

        for ge in gevents:
            if ge.gadget.type == Gadget.TYPE_BOOL:
                if ge.gadget.label == "OK" and not req.has_error():
                    config.primprops.drawmode.spacing = spacing
                    config.primprops.drawmode.n_total_value = int(float(n_total_valueg.value))
                    config.primprops.drawmode.every_n_value = int(float(every_n_valueg.value))
                    config.primprops.drawmode.airbrush_value = float(airbrush_valueg.value)
                    config.primprops.ease_in = ease_graphg.ease_in
                    config.primprops.ease_out = ease_graphg.ease_out
                    config.primprops.ease_value = int(ease_valg.value)
                    config.primprops.rotate_from = int(rot0_valueg.value)
                    config.primprops.rotate_to = int(rot1_valueg.value)
                    config.primprops.size_from = int(size0_valueg.value)
                    config.primprops.size_to = int(size1_valueg.value)
                    accepted = True
                    running = 0
                elif ge.gadget.label == "Reset":
                    new_primprops = PrimProps()
                    spacing = new_primprops.drawmode.spacing
                    every_n_valueg.value = str(new_primprops.drawmode.every_n_value)
                    airbrush_valueg.value = airbrush_valueg.format_float(new_primprops.drawmode.airbrush_value,2)
                    n_total_valueg.value = str(new_primprops.drawmode.n_total_value)
                    ease_graphg.value = new_primprops.ease_value
                    ease_graphg.ease_in = new_primprops.ease_in
                    ease_graphg.ease_out = new_primprops.ease_out
                    if ease_graphg.ease_in:
                        ease_ing.state = 1
                    if ease_graphg.ease_out:
                        ease_outg.state = 1
                    ease_valg.value = str(new_primprops.ease_value)
                    size0_valueg.value = str(new_primprops.size_from)
                    size1_valueg.value = str(new_primprops.size_to)
                    rot0_valueg.value = str(new_primprops.rotate_from)
                    rot1_valueg.value = str(new_primprops.rotate_to)
                    rot_graphg.rotate_from = int(rot0_valueg.value)
                    rot_graphg.rotate_to = int(rot1_valueg.value)
                    rot_graphg.size_from = int(size0_valueg.value)
                    rot_graphg.size_to = int(size1_valueg.value)
                    ease_enable(False)
                    rot_graphg.need_redraw = True
                    for g in button_list:
                        g.state = 0
                    button_list[spacing].state = 1
                    req.need_redraw = True
                elif ge.gadget.label == "Cancel":
                    running = 0 
                elif ge.gadget.label == "In":
                    ease_graphg.ease_in = not ease_graphg.ease_in
                    ease_graphg.need_redraw = True
                elif ge.gadget.label == "Out":
                    ease_graphg.ease_out = not ease_graphg.ease_out
                    ease_graphg.need_redraw = True
                elif ge.gadget in button_list:
                    button_list[spacing].state = 0
                    button_list[spacing].need_redraw = True
                    spacing = button_list.index(ge.gadget)
                    ge.gadget.state = 1
                    ge.gadget.need_redraw = True
                    if spacing == 1:
                        ease_enable(True)
                    else:
                        ease_enable(False)
            if ge.gadget in [ease_valg, ease_valg.spinnerg]:
                if re.fullmatch(r'^\d+$', ease_valg.value) and \
                   int(ease_valg.value) >= 1 and \
                   int(ease_valg.value) <= 10:
                    ease_graphg.value = int(ease_valg.value)
                    ease_graphg.need_redraw = True
            elif ge.gadget in [rot0_valueg, rot0_valueg.spinnerg,
                               rot1_valueg, rot1_valueg.spinnerg,
                               size0_valueg, size0_valueg.spinnerg,
                               size1_valueg, size1_valueg.spinnerg]:
                if re.fullmatch(r'^-?\d+$', rot0_valueg.value) and \
                   re.fullmatch(r'^-?\d+$', rot1_valueg.value) and \
                   re.fullmatch(r'^-?\d+$', size0_valueg.value) and \
                   re.fullmatch(r'^-?\d+$', size1_valueg.value):
                    rot_graphg.rotate_from = int(rot0_valueg.value)
                    rot_graphg.rotate_to = int(rot1_valueg.value)
                    rot_graphg.size_from = int(size0_valueg.value)
                    rot_graphg.size_to = int(size1_valueg.value)
                    rot_graphg.need_redraw = True

        if ease_graphg.ease_in:
            ease_ing.state = 1
            ease_ing.need_redraw = 1
        if ease_graphg.ease_out:
            ease_outg.state = 1
            ease_outg.need_redraw = 1

        if not config.xevent.peek((KEYDOWN, KEYUP, MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION, VIDEORESIZE)):
            req.draw(screen)
            config.recompose()

    config.pixel_req_rect = None
    config.recompose()

    return accepted


class FillGadget(Gadget):
    ROT_ARROW = np.array([[-0.5,0.0], [0.5,0.0], [0,1]])
    CONTROL_MODE_NONE = 0
    CONTROL_MODE_ANGLE = 1
    CONTROL_MODE_XY = 2

    def __init__(self, type, label, rect, value=None, maxvalue=None, id=None, minvalue=None):
        if label == "^":
            scaleX = rect[2] // 16
            scaleY = rect[3] // 8
            scaledown = 4 // min(scaleX,scaleY)
            self.crng_arrows = imgload('crng_arrows.png', scaleX=scaleX, scaleY=scaleY, scaledown=scaledown)
            value = 0
        super(FillGadget, self).__init__(type, label, rect, value, maxvalue, id, minvalue=minvalue)

    def get_control_mode(self):
        control_mode = self.CONTROL_MODE_NONE
        if "fillmode_value" in dir(self):
            if self.fillmode_value in [FillMode.LINEAR]:
                control_mode = self.CONTROL_MODE_ANGLE
            elif self.fillmode_value in [FillMode.CIRCULAR]:
                control_mode = self.CONTROL_MODE_XY
        return control_mode

    def draw_arrow(self, screen, color, bgcolor):
        rx,ry,rw,rh = self.screenrect
        cw = rw//2
        ch = rh//2
        cx = rx + cw
        cy = ry + ch
        arrowcoords = self.ROT_ARROW.copy()
        arrowcoords *= np.array([cw/8,ch/8])

        #initial scale
        arrowcoords += np.array([cx,ry])
        newcoords = np.zeros(shape=(3,2), dtype=np.float64)

        q = math.radians(self.fillmode_angle)
        trans1   = np.matrix([[ 1, 0, 0],
                              [ 0, 1, 0],
                              [-cx, -cy, 1]])
        scale1   = np.matrix([[1.0/config.aspectX, 0, 0],
                              [0, 1.0/config.aspectY, 0],
                              [0, 0, 1]])
        rot      = np.matrix([[ math.cos(q), math.sin(q), 0],
                              [-math.sin(q), math.cos(q), 0],
                              [           0,           0, 1]])
        scale2   = np.matrix([[config.aspectX, 0, 0],
                              [0, config.aspectY, 0],
                              [0, 0, 1]])
        trans2   = np.matrix([[ 1, 0, 0],
                              [ 0, 1, 0],
                              [ cx,  cy, 1]])
        arrow_mat = trans1 @ scale1 @ rot @ scale2 @ trans2

        for i in range(arrowcoords.shape[0]):
            xf,yf = arrowcoords[i]
            xyvect = np.matmul(np.matrix([[xf,yf,1]]),arrow_mat)
            xf = xyvect[0,0]
            yf = xyvect[0,1]
            newcoords[i] = [int(round(xf)),int(round(yf))]

        pygame.draw.polygon(screen, color, newcoords, 0)

    def draw(self, screen, font, offset=(0,0), fgcolor=(0,0,0), bgcolor=(160,160,160), hcolor=(208,208,224)):
        self.visible = True
        x,y,w,h = self.rect
        xo, yo = offset
        self.offsetx = xo
        self.offsety = yo
        self.screenrect = (x+xo,y+yo,w,h)
        px = config.font.xsize // 8
        py = config.font.ysize // 8

        if self.maxvalue == None:
            current_range = 1
        else:
            current_range = self.maxvalue

        if self.type == Gadget.TYPE_CUSTOM:
            if not self.need_redraw:
                return

            self.need_redraw = False
            if self.label == "#":
                screen_dbuff = pygame.Surface((screen.get_size()), 0, screen)
                pygame.draw.rect(screen_dbuff, bgcolor, self.screenrect, 0)
                if self.value != None:
                    self.fillmode_angle %= 360
                    primprops = copy.copy(config.primprops)
                    primprops.fillmode = copy.copy(config.primprops.fillmode)
                    primprops.fillmode.dither = self.fillmode_dither
                    primprops.fillmode.angle = self.fillmode_angle
                    primprops.fillmode.xy = self.fillmode_xy
                    primprops.fillmode.gradient_dither = self.value
                    primprops.fillmode.value = self.fillmode_value
                    primprops.fillmode.predraw = False
                    primprops.handlesymm = False
                    rx,ry,rw,rh = self.screenrect
                    cw = rw//2
                    ch = rh//2
                    cx = rx + cw
                    cy = ry + ch
                    if primprops.fillmode.value in [FillMode.ANTIALIAS, FillMode.SMOOTH]:
                        pygame.draw.rect(screen_dbuff, (160,160,160), (rx,ry,rw+1,rh+1))
                        iw,ih = config.smooth_example_image.get_size()
                        ix = rx + ((rw - iw) // 2)
                        iy = ry + ((rh - ih) // 2)
                        screen_dbuff.blit(config.smooth_example_image, (ix,iy))
                        tw = font.xsize * len(str(primprops.fillmode))
                        tx = rx + ((rw - tw) // 2)
                        ty = iy + ih
                        font.blitstring(screen_dbuff, (tx,ty), str(primprops.fillmode).upper(), (0,0,0), (255,255,255))
                    fillellipse(screen_dbuff, config.color, (cx,cy), cw*7//8, ch*7//8, primprops=primprops, interrupt=True)
                    if primprops.fillmode.value == FillMode.PERSPECTIVE:
                        tw = font.xsize * 5
                        tx = rx + ((rw - tw) // 2)
                        ty = ry + ((rh - font.ysize) // 2)
                        font.blitstring(screen_dbuff, (tx,ty), "PERSP", (0,0,0), (255,255,255))
                    control_mode = self.get_control_mode()
                    if control_mode == self.CONTROL_MODE_ANGLE:
                        self.draw_arrow(screen_dbuff, fgcolor, bgcolor)
                        draw_half_str_color(screen_dbuff, (rx+rw-16*px, ry+rh-8*py), "%3do" % (self.fillmode_angle), fgcolor, bgcolor)
                    if control_mode == self.CONTROL_MODE_XY:
                        # draw crosshair
                        chx = rx + int(self.fillmode_xy[0]*rw)
                        chy = ry + int(self.fillmode_xy[1]*rh)
                        surf_array = pygame.surfarray.pixels2d(screen_dbuff)
                        surf_array[chx-4*px:chx+5*px:2*px,chy] = 0x00000000
                        surf_array[chx-3*px:chx+4*px:2*px,chy] = 0x00ffffff
                        surf_array[chx,chy-4*py:chy+5*py:2*py] = 0x00000000
                        surf_array[chx,chy-3*py:chy+4*py:2*py] = 0x00ffffff
                        surf_array = None
                    if config.has_event():
                        #Got interrupted so still needs to redraw
                        self.need_redraw = True
                    else:
                        screen.blit(screen_dbuff, self.screenrect, self.screenrect)

                    if control_mode == self.CONTROL_MODE_ANGLE:
                        for g in self.other_gadgets:
                            g.enabled = True
                            g.need_redraw = True
                            g.draw(screen, font, offset, fgcolor, bgcolor, hcolor)
                    else:
                        for g in self.other_gadgets:
                            g.enabled = False
                            g.need_redraw = False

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

                ah = self.crng_arrows.get_height()
                aw = self.crng_arrows.get_width() // 4

                if self.value == 1:
                    screen.blit(self.crng_arrows, (x+xo+4,y+yo+1), (aw*0,0,aw,ah))
                else:
                    screen.blit(self.crng_arrows, (x+xo+4,y+yo+1), (aw*1,0,aw,ah))

                if self.enabled == False:
                    self.draw_ghost(screen, fgcolor, bgcolor)

        else:
            super(FillGadget, self).draw(screen, font, offset)

    def inFillPreview(self, g, pointxy):
        for arrowg in self.other_gadgets:
            if arrowg.enabled and g.pointin(pointxy, arrowg.screenrect):
                return False
        return True

    def process_event(self, screen, event, mouse_pixel_mapper):
        global palette_page
        ge = []
        x,y = mouse_pixel_mapper()
        g = self
        gx,gy,gw,gh = g.screenrect

        #disabled gadget
        if not g.enabled:
            return ge

        control_mode = self.get_control_mode()
        if self.type == Gadget.TYPE_CUSTOM:
            if g.pointin((x,y), g.screenrect):
                #handle left button
                if event.type == MOUSEBUTTONDOWN and event.button == 1:
                    if g.label == "^":
                        g.state = 1
                        g.need_redraw = True
                    elif g.label == "#":
                        if self.inFillPreview(g, (x,y)) and control_mode == self.CONTROL_MODE_ANGLE:
                            g.state = 1
                            angle = math.degrees(math.atan2((gy+(gh/2)-y)*config.aspectX, (gx+(gw/2)-x)*config.aspectY) - math.pi/2)
                            g.fillmode_angle = int(angle)
                            g.need_redraw = True
                        elif control_mode == self.CONTROL_MODE_XY:
                            g.state = 1
                            g.fillmode_xy = [(x-gx)/gw, (y-gy)/gh]
                            g.need_redraw = True
                elif event.type == MOUSEBUTTONDOWN and event.button == 4:
                    if g.label == "#" and control_mode == self.CONTROL_MODE_ANGLE:
                        g.fillmode_angle += 1
                        g.need_redraw = True
                elif event.type == MOUSEBUTTONDOWN and event.button == 5:
                    if g.label == "#" and control_mode == self.CONTROL_MODE_ANGLE:
                        g.fillmode_angle -= 1
                        g.need_redraw = True
            if event.type == MOUSEMOTION and event.buttons[0]:
                if g.label == "#" and g.state == 1:
                    if control_mode == self.CONTROL_MODE_ANGLE:
                        angle = math.degrees(math.atan2((gy+(gh/2)-y)*config.aspectX, (gx+(gw/2)-x)*config.aspectY) - math.pi/2)
                        g.fillmode_angle = int(angle)
                        g.need_redraw = True
                    elif control_mode == self.CONTROL_MODE_XY:
                        g.fillmode_xy = [(x-gx)/gw, (y-gy)/gh]
                        g.need_redraw = True
            if event.type == MOUSEBUTTONUP and event.button == 1:
                if g.label == "^":
                    if g.pointin((x,y), g.screenrect) and g.state == 1:
                        if abs(g.value) == 1:
                            g.value = -g.value
                    g.state = 0
                    g.need_redraw = True
                    ge.append(GadgetEvent(GadgetEvent.TYPE_GADGETUP, event, g))
                elif g.label == "#":
                    g.state = 0
        else:
            ge.extend(super(FillGadget, self).process_event(screen, event, mouse_pixel_mapper))
        return ge

prev_fillmode = None
prev_color = -1
prev_fill_image = None
def draw_fill_indicator(screen):
    global prev_fillmode
    global prev_color
    global prev_fill_image

    if screen == None:
        #initialize
        prev_fillmode = None
        prev_color = -1
        prev_fill_image = None
        return

    fillmode_changed = False
    color_changed = False
    image_changed = False
    px = config.font.xsize // 8
    py = config.font.ysize // 8

    #check for change in fill mode
    if prev_fillmode != None and \
       prev_fillmode.value == config.fillmode.value and \
       prev_fillmode.gradient_dither == config.fillmode.gradient_dither:
        pass
    else:
        prev_fillmode = copy.copy(config.fillmode)
        fillmode_changed = True

    #check for change in color range
    if prev_color != config.color:
        color_changed = True
        for crange in config.cranges:
            if crange.is_active() and \
               prev_color >= crange.low and prev_color <= crange.high and \
               config.color >= crange.low and config.color <= crange.high:
                color_changed = False
        prev_color = config.color

    if prev_fill_image == None:
        prev_fill_image = pygame.Surface((px*16,py*9), 0, 8)
        prev_fill_image.set_palette(config.pal)
        image_changed = True

    if fillmode_changed or color_changed or image_changed:
        if config.fillmode.value in [FillMode.ANTIALIAS, FillMode.SMOOTH, FillMode.PERSPECTIVE]:
            if config.fillmode.value == FillMode.ANTIALIAS:
                ind_text = "AA"
            elif config.fillmode.value == FillMode.PERSPECTIVE:
                ind_text = "PERSP"
            else:
                ind_text = str(config.fillmode).upper()

            config.font.blitstring(prev_fill_image, (0,0), ind_text, (255,255,255))
        if config.fillmode.value == FillMode.PERSPECTIVE:
            pygame.draw.rect(prev_fill_image, config.color, (0,0, px*16, py*9))
        else:
            fillrect(prev_fill_image, config.color, (0,0), (px*16, py*9), interrupt=False)

    if config.fillmode.value != config.fillmode.SOLID:
        prev_fill_image.set_palette(config.pal)
        screen.blit(prev_fill_image, (px*180, py))

def get_dither_dir():
    crange = config.get_range(config.color)
    if crange is None:
        return 0
    return crange.get_dir()

def range_enable(req):
    ditherdir = get_dither_dir()

    dithersampleg = req.find_gadget("Solid", 2)
    ditherbuttonsg = list()
    for i in range(1,12):
        ditherbuttonsg.append(req.find_gadget("Dither:", i))

    renabled = False
    if ditherdir != 0 and \
       dithersampleg.fillmode_value in [FillMode.CIRCULAR, FillMode.VERT_FIT,
                           FillMode.LINEAR, FillMode.HORIZ_FIT,
                           FillMode.BOTH_FIT]:
        renabled = True

    for g in ditherbuttonsg:
        g.enabled = renabled
        g.need_redraw = True

def fill_req(screen):
    config.stop_cycling()
    px = config.font.xsize // 8
    py = config.font.ysize // 8

    req = str2req("Fill Type", """
[Solid]   [\x9e]###########[\x9f]
[Brush]      ###########
[Wrap]       ###########
[Pattern]    ###########
[Perspective]###########
[Antialias]  ###########
[Smooth]     ###########
Gradient: [\x88\x89~\x8a\x8b~\x8c\x8d~\x8e\x8f~\x90\x91]
Dither:--------------00^^
[Random~Check~2x2~4x4~8x8]
[HTone~VertBar~HorizBar]
[Cancel][OK]
""", "^#", mouse_pixel_mapper=config.get_mouse_pointer_pos, custom_gadget_type=FillGadget, font=config.font)
    req.center(screen)
    req.draggable = True
    config.pixel_req_rect = req.get_screen_rect()

    for g in req.gadgets:
        #print("%s: %s" % (g.id, g.label))
        if g.label == str(config.fillmode):
            g.state = 1

    angleminusg = req.find_gadget("Solid", 1)
    angleminusg.rect = list(angleminusg.rect)
    angleminusg.rect[0] += 24*px
    angleplusg = req.find_gadget("Solid", 3)
    angleplusg.rect = list(angleplusg.rect)
    angleplusg.rect[0] -= 16*px
    dither_default = [4,10,10,10,10,4,4,4,4]

    ditherg = req.find_gadget("Dither:", 1)
    ditherg.maxvalue = 21
    ditherg.value = config.fillmode.gradient_dither
    ditherg.need_redraw = True

    dithervalg = req.find_gadget("Dither:", 2)
    dithervalg.label = "%d " % (ditherg.value)
    dithervalg.need_redraw = True

    ditherdirg = req.find_gadget("Dither:", 3)
    ditherdirg.value = get_dither_dir()
    ditherdirg.need_redraw = True

    dither = copy.copy(config.fillmode.dither)
    dithersampleg = req.find_gadget("Solid", 2)
    dithersampleg.value = config.fillmode.gradient_dither
    dithersampleg.fillmode_value = config.fillmode.value
    dithersampleg.fillmode_dither = dither
    dithersampleg.fillmode_angle = config.fillmode.angle
    dithersampleg.fillmode_xy = config.fillmode.xy
    dithersampleg.other_gadgets = [angleminusg, angleplusg]
    dithersampleg.need_redraw = True

    dithertypeg = list()
    for i in range(8):
        dithertypeg.append(req.find_gadget("Random", i))

    fillmode_value = config.fillmode.value
    dithertypeg[dither.type].state = 1
    range_enable(req)
    req.draw(screen)
    config.recompose()

    def update_gradient(gradient_value):
        ditherg.value = gradient_value
        ditherg.need_redraw = True
        dithervalg.label = "%d " % (gradient_value)
        dithervalg.need_redraw = True
        dithersampleg.value = gradient_value
        dithersampleg.need_redraw = True

    running = 1
    accepted = False
    while running:
        event = config.xevent.wait()
        gevents = req.process_event(screen, event)

        if event.type == KEYDOWN and event.key == K_ESCAPE:
            running = 0

        for ge in gevents:
            if ge.gadget.type == Gadget.TYPE_BOOL:
                if ge.gadget.label == "OK" and not req.has_error():
                    config.fillmode.value = fillmode_value
                    config.fillmode.dither = dither
                    config.fillmode.gradient_dither = ditherg.value
                    config.fillmode.angle = int(dithersampleg.fillmode_angle)
                    config.fillmode.xy = dithersampleg.fillmode_xy
                    config.menubar.indicators["fillmode"] = draw_fill_indicator
                    draw_fill_indicator(None)
                    accepted = True
                    running = 0
                elif ge.gadget.label == "Cancel":
                    running = 0
                elif ge.gadget == angleminusg:
                    angle = int(dithersampleg.fillmode_angle)
                    angle = ((angle+44) // 45 * 45 - 45) % 360
                    dithersampleg.fillmode_angle = angle
                    dithersampleg.need_redraw = True
                elif ge.gadget == angleplusg:
                    angle = int(dithersampleg.fillmode_angle)
                    angle = (angle // 45 * 45 + 45) % 360
                    dithersampleg.fillmode_angle = angle
                    dithersampleg.need_redraw = True
                elif ge.type == GadgetEvent.TYPE_GADGETUP and ge.gadget.label in FillMode.LABEL_STR:
                    fillmode_value = FillMode.LABEL_STR.index(ge.gadget.label)
                    dithersampleg.fillmode_value = fillmode_value
                    dithersampleg.need_redraw = True
                    range_enable(req)
                elif ge.gadget in dithertypeg:
                    i = dithertypeg.index(ge.gadget)
                    dither.set_type(i)
                    update_gradient(dither_default[i])
            elif ge.gadget == ditherg:
                update_gradient(ditherg.value)
            elif ge.gadget == ditherdirg:
                crange = config.get_range(config.color)
                if not crange is None:
                    crange.set_dir(ditherdirg.value)
                    dithersampleg.need_redraw = True

        if len(gevents) == 0:
            if event.type == MOUSEBUTTONDOWN:
                mouseX, mouseY = config.get_mouse_pointer_pos(event)
                if config.toolbar.is_inside((mouseX, mouseY)):
                    palg = config.toolbar.tool_id("palette")
                    palg.process_event(screen, event, config.get_mouse_pointer_pos)
                    dithersampleg.need_redraw = True
                    ditherdirg.value = get_dither_dir()
                    ditherdirg.need_redraw = True
                    range_enable(req)
                elif not req.is_inside((mouseX, mouseY)):
                    mouseX2, mouseY2 = config.get_mouse_pixel_pos(event)
                    config.color = config.pixel_canvas.get_at_mapped((mouseX2, mouseY2))
                    dithersampleg.need_redraw = True
                    ditherdirg.value = get_dither_dir()
                    ditherdirg.need_redraw = True
                    range_enable(req)

        for g in req.gadgets:
            if g.label == FillMode.LABEL_STR[fillmode_value]:
                g.state = 1

        dithertypeg[dither.type].state = 1
        dithertypeg[dither.type].need_redraw = True

        if not config.xevent.peek((KEYDOWN, KEYUP, MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION, VIDEORESIZE)):
            #keep requestor within screen
            (rx,ry,rw,rh) = req.rect
            if ry < 14:
                ry = 14
            if ry > screen.get_height()-20:
                ry = screen.get_height()-20
            if rx < -rw+20:
                rx = -rw+20
            if rx > screen.get_width()-40:
                rx = screen.get_width()-40
            req.rect = (rx,ry,rw,rh)
            config.pixel_req_rect = req.get_screen_rect()

            req.draw(screen)
            config.recompose()

    config.pixel_req_rect = None
    config.recompose()

    return accepted

def perspective_settings_req(screen):
    """Deluxe Paint III Perspective Settings requestor."""
    config.stop_cycling()
    p = config.perspective
    req = str2req("Perspective", """
            X     Y     Z
Grid:   ____~ ____~ ____~
        [From Brush]
Angle Step: ____~
Type:     [Screen~Brush]
AntiAlias:[None~Low~High]
Depth:    ____~
Lighting: [None~Low~High]
Display:  [Angle~Pos]
[Cancel][OK]
""", "", mouse_pixel_mapper=config.get_mouse_pointer_pos, font=config.font)
    req.center(screen)
    req.draggable = True
    config.pixel_req_rect = req.get_screen_rect()

    gx = req.find_gadget("Grid:", 1)
    gy = req.find_gadget("Grid:", 3)
    gz = req.find_gadget("Grid:", 5)
    def bool_gadget(label):
        for g in req.gadgets:
            if g.type == Gadget.TYPE_BOOL and g.label == label:
                return g
        return None

    def bool_gadgets(label):
        return [g for g in req.gadgets if g.type == Gadget.TYPE_BOOL and g.label == label]

    frombrushg = bool_gadget("From Brush")
    stepg = req.find_gadget("Step:", 1)
    depthg = req.find_gadget("Depth:", 1)
    screeng = bool_gadget("Screen")
    brushg = bool_gadget("Brush")
    none_all = bool_gadgets("None")
    low_all = bool_gadgets("Low")
    high_all = bool_gadgets("High")
    noneg, light_noneg = none_all[0], none_all[1]
    lowg, light_lowg = low_all[0], low_all[1]
    highg, light_highg = high_all[0], high_all[1]
    angleg = bool_gadget("Angle")
    posg = bool_gadget("Pos")

    for g in (gx, gy, gz):
        g.spinnerg.minvalue = 1
        g.spinnerg.maxvalue = 1000
    stepg.spinnerg.minvalue = 1
    stepg.spinnerg.maxvalue = 360
    depthg.spinnerg.minvalue = 0
    depthg.spinnerg.maxvalue = 999

    gx.value = str(int(round(p.grid[0])))
    gy.value = str(int(round(p.grid[1])))
    gz.value = str(int(round(p.grid[2])))
    stepg.value = str(p.angle_step)
    depthg.value = str(int(p.depth))

    backup = (list(p.grid), p.angle_step, p.angle_type, p.aa, p.display_mode, int(p.depth), int(p.light))
    z_manual = False

    def read_values():
        try:
            gxv, gyv, gzv = int(gx.value), int(gy.value), int(gz.value)
            step = int(stepg.value)
            depth = int(depthg.value)
        except ValueError:
            return None
        if gxv < 1 or gyv < 1 or gzv < 1 or step < 1 or step > 360 or depth < 0 or depth > 999:
            return None
        return ([float(gxv), float(gyv), float(gzv)], step, depth)

    screeng.state = 1 if p.angle_type == "screen" else 0
    brushg.state = 0 if p.angle_type == "screen" else 1
    noneg.state = 1 if p.aa == 0 else 0
    lowg.state = 1 if p.aa == 1 else 0
    highg.state = 1 if p.aa == 2 else 0
    light_noneg.state = 1 if p.light == 0 else 0
    light_lowg.state = 1 if p.light == 1 else 0
    light_highg.state = 1 if p.light == 2 else 0
    angleg.state = 1 if p.display_mode == "angle" else 0
    posg.state = 0 if p.display_mode == "angle" else 1

    req.draw(screen)
    config.recompose()

    running = 1
    accepted = False
    while running:
        event = config.xevent.wait()
        gevents = req.process_event(screen, event)

        if event.type == KEYDOWN and event.key == K_ESCAPE:
            running = 0

        for ge in gevents:
            if ge.gadget == gz and ge.type in (GadgetEvent.TYPE_KEY, GadgetEvent.TYPE_GADGETUP, GadgetEvent.TYPE_GADGETDOWN):
                z_manual = True
            if ge.gadget.type not in (Gadget.TYPE_BOOL, Gadget.TYPE_TOGGLE):
                # sync Z with Y when Y is edited, unless Z was manually changed
                if ge.gadget == gy and not z_manual:
                    gz.value = gy.value
                    gz.need_redraw = True
                continue
            g = ge.gadget
            if g == frombrushg:
                bw, bh = config.brush.image.get_size() if config.brush.image is not None else (40, 40)
                gx.value, gy.value, gz.value = str(bw), str(bh), str(bh)
                gx.need_redraw = gy.need_redraw = gz.need_redraw = True
                z_manual = False
            elif g == gy and not z_manual:
                gz.value = gy.value
                gz.need_redraw = True
            elif g in [screeng, brushg]:
                p.angle_type = "brush" if g == brushg else "screen"
            elif g in [noneg, lowg, highg]:
                p.aa = 2 if g == highg else (1 if g == lowg else 0)
            elif g in [light_noneg, light_lowg, light_highg]:
                p.light = 2 if g == light_highg else (1 if g == light_lowg else 0)
            elif g in [angleg, posg]:
                p.display_mode = "pos" if g == posg else "angle"
            elif g.label == "OK" and not req.has_error():
                vals = read_values()
                if vals is not None:
                    p.grid, p.angle_step, p.depth = vals
                    accepted = True
                    running = 0
            elif g.label == "Cancel":
                running = 0

        if not config.xevent.peek((KEYDOWN, KEYUP, MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION, VIDEORESIZE)):
            # update radio buttons
            if p.angle_type == "brush":
                brushg.state = 1
            else:
                screeng.state = 1

            if p.aa == 0:
                noneg.state = 1
            elif p.aa == 1:
                lowg.state = 1
            elif p.aa == 2:
                highg.state = 1

            if p.light == 0:
                light_noneg.state = 1
            elif p.light == 1:
                light_lowg.state = 1
            elif p.light == 2:
                light_highg.state = 1
        
            if p.display_mode == "angle":
                angleg.state = 1
            else:
                posg.state = 1

            req.draw(screen)
            config.recompose()

    if not accepted:
        p.grid, p.angle_step, p.angle_type, p.aa, p.display_mode, p.depth, p.light = backup
    config.pixel_req_rect = None
    config.recompose()
    return accepted

