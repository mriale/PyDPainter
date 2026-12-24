#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4
"""
layer.py
Implement a class for layers
"""
import contextlib
with contextlib.redirect_stdout(None):
    import pygame
    from pygame.locals import *

from libs.gadget import GadgetEvent

config = None

def layer_set_config(config_in):
    global config
    config = config_in

class Layer:
    """This class is one layer in a stack of bitmaps"""
    def __init__(self, image, priority=0, visible=True, parent=None, indicator="", opacity=255, kind="user", transparent_index=0):
        self.image = image
        self.visible = visible
        self.priority = priority
        self.parent = parent
        self.indicator = indicator
        self.opacity = opacity
        self.kind = kind
        self.transparent_index = transparent_index

    def __repr__(self):
        return f"Layer {hex(id(self))}: visible={self.visible} priority={self.priority} image={self.image} indicator={self.indicator} opacity={self.opacity} kind={self.kind}"

    def copy(self, parent=None):
        img = None
        if not self.image is None:
            if isinstance(self.image, pygame.Surface):
                img = self.image.copy()
            elif "copy" in dir(self.image):
                img = self.image.copy()
        if parent is None:
            parent = self.parent
        newlayer = Layer(img, priority=self.priority, visible=self.visible, parent=parent,
                         indicator=self.indicator, opacity=self.opacity, kind=self.kind,
                         transparent_index=self.transparent_index)
        return newlayer

    def blit(self, screen, offset=(0,0), rect=None):
        """Draw this layer. Only used for non-surface layers such as the stencil."""
        if self.visible:
            if isinstance(self.image, pygame.Surface):
                screen.blit(self.image, offset, rect)
            elif not screen is None and not self.image is None and "draw" in dir(self.image):
                self.image.draw(screen, offset, rect)

class LayerStack:
    """This class composites a stack of Layer bitmaps"""
    def __init__(self, layers=None, indicatorx=0, current_layer_name=""):
        if layers is None:
            self.layers = {}
        else:
            self.layers = layers
        self.indicatorx = indicatorx
        self.repeat = False
        self.current_layer_name = current_layer_name
        self.config = config

    def copy(self):
        ls = LayerStack(indicatorx=self.indicatorx, current_layer_name=self.current_layer_name)
        ls.config = self.config
        for name in self.layers:
            ls.layers[name] = self.layers[name].copy(ls)
        return ls

    def __repr__(self):
        outstr = f"LayerStack {hex(id(self))} current_layer_name=\"{self.current_layer_name}\":\n"
        for key in self.layers:
            outstr += f"[\"{key}\"] " + str(self.layers[key]) + "\n"
        outstr = outstr.strip()
        return outstr

    def has_key(self, name):
        return name in self.layers

    def get(self, name=None):
        if name is None:
            if self.has_key(self.current_layer_name):
                return self.layers[self.current_layer_name]
            else:
                return None
        else:
            return self.layers.get(name)

    def set(self, name, image=None, priority=None, visible=None, parent=None, indicator=None,
            opacity=None, kind=None, transparent_index=None):
        if name in self.layers.keys():
            l = self.layers[name]
            if not image is None:
                l.image = image
            if not priority is None:
                l.priority = priority
            if not visible is None:
                l.visible = visible
            if not parent is None:
                l.parent = parent
            if not indicator is None:
                l.indicator = indicator
            if not opacity is None:
                l.opacity = opacity
            if not kind is None:
                l.kind = kind
            if not transparent_index is None:
                l.transparent_index = transparent_index
        else:
            if priority is None:
                priority = 0
            if visible is None:
                visible = True
            if parent is None:
                parent = self
            if indicator is None:
                indicator = ""
            if opacity is None:
                opacity = 255
            if kind is None:
                kind = "user"
            if transparent_index is None:
                transparent_index = 0
            self.layers[name] = Layer(image, priority, visible, parent=parent, indicator=indicator,
                                      opacity=opacity, kind=kind, transparent_index=transparent_index)

    def delete(self, name):
        if name in self.layers:
            del self.layers[name]

    def get_priority_name(self, priority):
        for key in self.layers:
            if self.layers[key].priority == priority:
                return key
        return None

    def sorted_layers(self):
        return [self.layers[key] for key in sorted(self.layers, key=lambda l: self.layers[l].priority)]

    def names(self):
        return [key for key in sorted(self.layers, key=lambda l: self.layers[l].priority)]

    def user_layer_names(self):
        return [name for name in self.names() if self.layers[name].kind == "user"]

    def has_user_layers(self):
        return len(self.user_layer_names()) > 0

    def get_page_size(self):
        # Prefer the stack's own config.  Scaled animation exports use a
        # detached config with larger page dimensions; the module-level
        # config still describes the live, unscaled document.
        for cfg in (getattr(self, "config", None), config):
            if cfg is not None:
                w = getattr(cfg, "pixel_width", 0)
                h = getattr(cfg, "pixel_height", 0)
                if w > 0 and h > 0:
                    return (w, h)
        for layer in self.layers.values():
            if isinstance(layer.image, pygame.Surface):
                return layer.image.get_size()
        return (1, 1)

    def _layer_array(self, layer, size, pal):
        """Return an indexed 8-bit array for a layer, remapping RGB images."""
        img = layer.image
        if img.get_size() != size:
            tmp = pygame.Surface(size, 0, 8)
            tmp.set_palette(pal)
            tmp.blit(img, (0, 0))
            return pygame.surfarray.array2d(tmp)
        if img.get_bytesize() != 1:
            tmp = pygame.Surface(size, 0, 8)
            tmp.set_palette(pal)
            tmp.blit(img, (0, 0))
            return pygame.surfarray.array2d(tmp)
        return pygame.surfarray.array2d(img)

    @staticmethod
    def _is_reference(layer):
        """True for a reference picture layer (the 24-bit tracing image)."""
        return layer.kind == "reference" or layer.indicator == "R"

    def composite(self, exclude=[]):
        """Flatten all visible picture layers into a new indexed surface.

        Reference layers are not part of the indexed picture: they are only
        shown on screen and are never included in a saved image or animation.
        Layer opacity is deliberately ignored while flattening; a layer is
        written at full (255) alpha even when the on-screen slider shows a
        lower value.
        """
        pal = self.get_palette()
        if pal is None and config is not None:
            pal = getattr(config, "pal", None)
        size = self.get_page_size()
        pic = pygame.Surface(size, 0, 8)
        if pal is not None:
            pic.set_palette(pal)
        else:
            pal = pic.get_palette()
        # Start from a defined (transparent/background) image; untouched
        # pixels would otherwise be uninitialized surface memory.
        pic.fill(0)

        layers_data = []
        overlays = []
        for layer in self.sorted_layers():
            if not layer.visible or layer.indicator in exclude:
                continue
            if self._is_reference(layer):
                continue
            if isinstance(layer.image, pygame.Surface):
                # Layer opacity is a display-only setting: flattening always
                # writes the layer at full (255) alpha, even at opacity 0.
                arr = self._layer_array(layer, size, pal)
                layers_data.append((arr, layer.transparent_index))
            elif layer.image is not None and "draw" in dir(layer.image):
                overlays.append(layer)

        if layers_data:
            dst = pygame.surfarray.pixels2d(pic)
            try:
                for arr, transparent_index in layers_data:
                    mask = arr != transparent_index
                    dst[mask] = arr[mask]
            finally:
                del dst
        else:
            pic.fill(0)

        # Non-surface layers (the stencil) are overlays and drawn last.
        if overlays:
            for layer in overlays:
                layer.blit(pic, (0, 0))
        return pic

    def _blit_indexed_layer(self, screen, layer):
        """Draw an indexed layer with real transparency, not a dither."""
        src = layer.image.copy()
        if layer.transparent_index is not None:
            src.set_colorkey(layer.transparent_index)
        if layer.opacity < 255:
            src.set_alpha(layer.opacity)
        screen.blit(src, (0, 0))

    def _blit_reference_layer(self, screen, layer):
        """Draw a reference layer as a truecolor image."""
        img = layer.image
        if img.get_bytesize() == 1:
            # Older files may still contain an indexed reference; promote it
            # to truecolor so it is never quantized on screen.
            rgb = pygame.Surface(img.get_size(), 0)
            rgb.blit(img, (0, 0))
            img = rgb
        if layer.opacity < 255:
            img = img.copy()
            img.set_alpha(layer.opacity)
        screen.blit(img, (0, 0))

    def _composite_display(self, exclude=[]):
        """Composite the stack for on-screen display in truecolor.

        The reference picture is drawn first as a 24-bit image, then the
        indexed layers are alpha-blended over it using their real opacity.
        """
        pal = self.get_palette()
        if pal is None and config is not None:
            pal = getattr(config, "pal", None)
        size = self.get_page_size()
        pic = pygame.Surface(size, 0)
        if pal is not None and len(pal) > 0:
            pic.fill(tuple(pal[0][:3]))
        else:
            pic.fill((0, 0, 0))

        overlays = []
        for layer in self.sorted_layers():
            if not layer.visible or layer.indicator in exclude:
                continue
            if isinstance(layer.image, pygame.Surface):
                if layer.opacity <= 0:
                    continue
                if self._is_reference(layer):
                    self._blit_reference_layer(pic, layer)
                else:
                    self._blit_indexed_layer(pic, layer)
            elif layer.image is not None and "draw" in dir(layer.image):
                overlays.append(layer)

        # Non-surface layers (the stencil) are overlays and drawn last.
        for layer in overlays:
            layer.blit(pic, (0, 0))
        return pic

    def blit(self, screen, offset=(0,0), rect=None, exclude=[]):
        pic = self._composite_display(exclude=exclude)
        if rect is None:
            screen.blit(pic, offset)
        else:
            screen.blit(pic, offset, rect)

    def get_at(self, coords):
        image = self._composite_display()
        return tuple(image.get_at(coords))[0:3]

    def _pixel_index(self, img, x, y, pal):
        """Return the palette index of one pixel of a layer image."""
        if img.get_bytesize() == 1:
            return img.get_at_mapped((x, y))
        tmp = pygame.Surface((1, 1), 0, 8)
        if pal is not None:
            tmp.set_palette(pal)
        tmp.blit(img, (0, 0), (x, y, 1, 1))
        return tmp.get_at_mapped((0, 0))

    def get_at_index(self, coords):
        """Return the composited palette index at one pixel.

        This resolves the pixel directly instead of compositing the whole
        page, because the dropper calls it for every mouse motion event.
        """
        x, y = int(coords[0]), int(coords[1])
        pal = self.get_palette()
        if pal is None and config is not None:
            pal = getattr(config, "pal", None)
        for layer in reversed(self.sorted_layers()):
            if not layer.visible or self._is_reference(layer):
                continue
            img = layer.image
            if not isinstance(img, pygame.Surface) or layer.opacity <= 0:
                continue
            if x < 0 or y < 0 or x >= img.get_width() or y >= img.get_height():
                continue
            idx = self._pixel_index(img, x, y, pal)
            if idx == layer.transparent_index:
                continue
            return idx
        return 0

    def get_palette(self):
        for key in self.layers:
            layer = self.layers[key]
            if isinstance(layer.image, pygame.Surface) and \
               "get_palette" in dir(layer.image) and \
               "get_bytesize" in dir(layer.image) and layer.image.get_bytesize() == 1:
                pal = layer.image.get_palette()
                if not pal is None:
                    return(pal)
        return None

    def set_palette(self, pal):
        for key in self.layers:
            layer = self.layers[key]
            if isinstance(layer.image, pygame.Surface) and \
               "set_palette" in dir(layer.image) and \
               "get_bytesize" in dir(layer.image) and layer.image.get_bytesize() == 1:
                layer.image.set_palette(pal)

    def draw_indicator(self, screen):
        xpos = self.indicatorx
        px = config.font.xsize // 8
        py = config.font.ysize // 8
        pw = config.font.xsize
        for key in sorted(self.layers, key=lambda l: self.layers[l].priority):
            layer = self.layers[key]
            if layer.visible and len(layer.indicator) > 0:
                config.font.blitstring(screen, (px*xpos, py*2), layer.indicator, (255,255,255), (0,0,0))
                xpos += pw*len(layer.indicator)

    def get_flattened(self, exclude=[]):
        pic = self.composite(exclude=exclude)
        pal = self.get_palette()
        if not pal is None:
            pic.set_palette(pal)
        return pic

    def merge_down(self, name=None):
        """Merge a layer onto the layer immediately below it."""
        if name is None:
            name = self.current_layer_name
        layer = self.get(name)
        if layer is None:
            return False
        below = None
        for other in self.sorted_layers():
            if other.priority >= layer.priority:
                break
            below = other
        if below is None or not isinstance(below.image, pygame.Surface) or \
           not isinstance(layer.image, pygame.Surface):
            return False
        # A reference picture is not part of the indexed picture, so it can
        # never be an indexed merge target.
        if self._is_reference(below) or self._is_reference(layer):
            return False
        # Merge onto an indexed copy of the lower layer so the result stays
        # in the palette model.
        below_image = below.image
        if below_image.get_bytesize() != 1:
            converted = pygame.Surface(below_image.get_size(), 0, 8)
            converted.set_palette(config.pal)
            converted.blit(below_image, (0, 0))
            below_image = converted
        # Flattening ignores the layer opacity, so the merged pixels are
        # written at full opacity just like a saved picture would be.
        result = below_image.copy()
        top = layer.image.copy()
        top.set_colorkey(layer.transparent_index)
        result.blit(top, (0,0))
        below.image = result
        below.image.set_palette(config.pal)
        self.delete(name)
        self.current_layer_name = self.get_priority_name(below.priority) or ""
        return True

    def process_layertoolbar_events(self, mta_list, event):
        for ge in mta_list:
            if ge.gadget.id == "opacityslider":
                if self.has_key(self.current_layer_name):
                    opacity = max(0, min(255, ge.gadget.value * 17))
                    # Opacity is shared by all animation frames.
                    if config is not None and hasattr(config, "set_layer_opacity"):
                        config.set_layer_opacity(self.current_layer_name, opacity)
                    else:
                        self.get(self.current_layer_name).opacity = opacity
                    if ge.type == GadgetEvent.TYPE_GADGETUP and config is not None:
                        # Record the completed drag so it can be undone.
                        config.save_undo()
                        config.doKeyAction()
