#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4
"""
zoom.py
Implement a class for the magnify feature
"""
import contextlib
import math
with contextlib.redirect_stdout(None):
    import pygame
    from pygame.locals import *

config = None

import contextlib
with contextlib.redirect_stdout(None):
    import pygame
    from pygame.locals import *

class Zoom:
    """This class handles the magnify feature"""
    def __init__(self, config_in):
        global config
        config = config_in

        self.on = False
        self.center = [0,0]
        self.left_rect = (0,0,0,0)
        self.right_rect = (0,0,0,0)
        self.pixel_rect = (0,0,0,0)
        self.border_rect = (0,0,0,0)
        self.mousedown_side = 1
        self.xoffset = 0
        self.yoffset = 0
        self.factor = 4
        self.factor_min = 2
        self.factor_max = 8
        self.box_on = False

    def calc_view(self, center=None):
        """Return the geometry of the magnified view for a center point.

        recompose() and the Magnifier's preview rectangle both use this so
        that the preview outlines exactly the pixels that will be magnified.
        The returned ``center`` is clamped to the valid range, just as
        recompose() clamps ``self.center``.
        """
        if center is None:
            center = self.center
        zxc, zyc = center
        factor = self.factor
        screen_width = config.screen_width
        screen_height = config.screen_height
        w = screen_width // 3
        zoom_width = w*2 // factor
        zoom_height = screen_height // factor

        menu_bar_height = 0
        atbh = 0
        if config.toolbar.visible:
            zoom_width -= config.toolbar.rect[2] // factor
        if config.menubar.visible:
            zoom_height -= config.menubar.rect[3] // factor
            menu_bar_height = config.menubar.rect[3]
        if config.animtoolbar.visible and config.anim.num_frames > 1:
            atbh = config.animtoolbar.rect[3] + 3*(config.fonty // 12)
            zoom_height -= int(math.ceil(atbh / factor))

        # The layer panel overlaps the left (unzoomed) half of the view.
        # Allow that half to scroll far enough left that the page's left
        # edge appears to the right of the panel instead of under it.
        panel_rect = config.layout.get_rect("layertoolbar")
        left_inset = panel_rect[0] + panel_rect[2]

        xoffset = zxc - (w//2)
        yoffset = zyc - ((screen_height-menu_bar_height) // 2)

        if xoffset < -left_inset:
            xoffset = -left_inset
        if xoffset > config.pixel_width - w + 6:
            xoffset = config.pixel_width - w + 6

        if yoffset < -menu_bar_height:
            yoffset = -menu_bar_height
        elif yoffset > config.pixel_height - screen_height + atbh:
            yoffset = config.pixel_height - screen_height + atbh

        zx0 = zxc-(zoom_width//2)
        zy0 = zyc-(zoom_height//2)

        if zx0+zoom_width > config.pixel_width:
            zx0 = config.pixel_width - zoom_width
        # At low zoom factors the magnified region is wide enough that
        # its center cannot otherwise scroll the unzoomed half past the
        # page edge.  Let it show a small gray margin so both halves can
        # reach the left edge of the page.
        zx0_min = min(0, -left_inset + (w//2) - (zoom_width//2))
        if zx0 < zx0_min:
            zx0 = zx0_min

        if zy0+zoom_height > config.pixel_height:
            zy0 = config.pixel_height - zoom_height
        if zy0 < 0:
            zy0 = 0

        # Fix zoom center to be back in range
        zxc = zx0+(zoom_width//2)
        zyc = zy0+(zoom_height//2)

        return {
            "center": (zxc, zyc),
            "w": w,
            "menu_bar_height": menu_bar_height,
            "atbh": atbh,
            "xoffset": xoffset,
            "yoffset": yoffset,
            "pixel_rect": (zx0, zy0, zoom_width, zoom_height),
            "left_rect": (0, menu_bar_height, w, screen_height),
            "border_rect": (w-6, 0, 6, screen_height),
            "right_rect": (w, menu_bar_height, zoom_width*factor, zoom_height*factor),
        }

    def process_event(self, screen, e):
        gotkey = False
        x,y = self.center
        if e.key == K_n:
            gotkey = True
            x,y = config.get_mouse_pixel_pos(e)
        elif e.key == K_UP:
            gotkey = True
            y -= 20 // self.factor
        elif e.key == K_DOWN:
            gotkey = True
            y += 20 // self.factor
        elif e.key == K_LEFT:
            gotkey = True
            x -= 20 // self.factor
        elif e.key == K_RIGHT:
            gotkey = True
            x += 20 // self.factor
        self.center = [x,y]
        return gotkey

    def region(self, coords):
        if self.on:
            #check regions
            return 0
        else:
            return 0
