#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4
#gadget.py
"""
xevent.py
Library for extending pygame events
"""

import os

import pygame
from pygame.locals import *

from libs.tablet import (
    pointer_from_syswm_event,
    poll_native_pressure,
    pressure_from_event,
    wintab_pressure_from_syswm_event,
)

config = None
DEBUG_PRESSURE = bool(os.environ.get("PYDPAINTER_DEBUG_PRESSURE"))

def xevent_set_config(config_in):
    global config
    config = config_in

class Xevent(object):
    MOD_KEYS = [K_NUMLOCK, K_CAPSLOCK, K_SCROLLOCK, K_RSHIFT, K_LSHIFT,
                K_RCTRL, K_LCTRL, K_RALT, K_LALT, K_RMETA, K_LMETA,
                K_LSUPER, K_RSUPER,
               ]

    ANIM_KEYS = [K_RALT, K_LALT, K_RMETA, K_LMETA, K_LSUPER, K_RSUPER]

    NOMOD_KEYS = ["[","]","{","}"]

    MOD_BITS = [KMOD_LSHIFT, KMOD_RSHIFT, KMOD_SHIFT,
                KMOD_LCTRL, KMOD_RCTRL, KMOD_CTRL, KMOD_LALT, KMOD_RALT,
                KMOD_ALT, KMOD_LMETA, KMOD_RMETA, KMOD_META, KMOD_CAPS,
                KMOD_NUM, KMOD_MODE]

    MOD_BIT_STRINGS = ["KMOD_LSHIFT", "KMOD_RSHIFT", "KMOD_SHIFT",
            "KMOD_LCTRL", "KMOD_RCTRL", "KMOD_CTRL", "KMOD_LALT", "KMOD_RALT",
            "KMOD_ALT", "KMOD_LMETA", "KMOD_RMETA", "KMOD_META", "KMOD_CAPS",
            "KMOD_NUM", "KMOD_MODE"]

    FINGER_EVENTS = [FINGERDOWN, FINGERMOTION, FINGERUP]
    TOUCH_MOUSE_EVENTS = [MOUSEMOTION, MOUSEBUTTONDOWN, MOUSEBUTTONUP]
    TOUCH_PENDING_TIMEOUT = 3
    NATIVE_PRESSURE_TIMEOUT = 1000

    def __init__(self):
        self.last_key = None
        self.xq = []
        self.keys_down = []
        # Pressure is 1.0 for mouse input so existing behavior is unchanged.
        self.pressure = 1.0
        self.touch_pressures = {}
        self.pointer_pressure = None
        self._pointer_ids = set()
        self.native_pressure = None
        self._native_pressure_time = 0
        self._native_contact = False
        self.pen_pos = None
        self._pen_fingers = set()
        self._pen_button_down = False
        self._finger_seen = False
        self.touch_pending = []
        self._dedup_count = 0
        self._last_debug_pressure = None

    def _update_pressure(self, e):
        key = (e.touch_id, e.finger_id)
        p = pressure_from_event(e)
        if p is not None:
            self.touch_pressures[key] = p
        if e.type == FINGERUP:
            self.touch_pressures.pop(key, None)

        if self.touch_pressures:
            self.pressure = min(1.0, max(0.0, max(self.touch_pressures.values())))
        else:
            self.pressure = 1.0

    def get_pressure(self):
        # Once a pen stroke is recognized, keep using its last native pressure
        # even if the pen stops moving: tablet drivers only emit on change.
        # The value is cleared on pen-up, and mouse strokes never get here.
        if (self._pen_button_down or self.touch_pressures) and \
                self.native_pressure is not None:
            value = min(1.0, max(0.0, self.native_pressure))
        elif self.pointer_pressure is not None:
            value = self.pointer_pressure
        else:
            value = self.pressure

        if DEBUG_PRESSURE:
            shown = round(value, 3)
            if shown != self._last_debug_pressure:
                print(
                    f"pressure={shown:.3f} pen={self._pen_button_down} "
                    f"native={self.native_pressure} "
                    f"contact={self._native_contact} "
                    f"touch={bool(self.touch_pressures)}",
                    flush=True,
                )
                self._last_debug_pressure = shown
        return value

    def _native_pen_active(self):
        """True while the native reader reports the pen touching the tablet."""
        if not self._native_contact or self.native_pressure is None:
            return False
        return pygame.time.get_ticks() - self._native_pressure_time < \
            self.NATIVE_PRESSURE_TIMEOUT

    def _update_native_pressure(self, p, contact=None):
        if p is None:
            return
        self.native_pressure = p
        if contact is None:
            contact = p > 0.0
        self._native_contact = bool(contact)
        self._native_pressure_time = pygame.time.get_ticks()

    def _update_pointer_pressure(self, e):
        state = pointer_from_syswm_event(e)
        if state is None:
            return
        pointer_id, p = state
        if p is None:
            self._pointer_ids.discard(pointer_id)
            if not self._pointer_ids:
                self.pointer_pressure = None
        else:
            self._pointer_ids.add(pointer_id)
            self.pointer_pressure = p

    def _finger_screen_pos(self, e):
        """Convert SDL's normalized finger coordinates to window pixels."""
        surface = pygame.display.get_surface()
        if surface is None:
            return None
        width, height = surface.get_size()
        x = min(width - 1, max(0, int(round(e.x * width))))
        y = min(height - 1, max(0, int(round(e.y * height))))
        return (x, y)

    def _hold_touch_mouse(self, e):
        """Return True for pen events that need a matching finger event."""
        if e.type not in self.TOUCH_MOUSE_EVENTS:
            return False
        if e.type in (MOUSEBUTTONDOWN, MOUSEBUTTONUP):
            return getattr(e, "touch", False)
        if not any(getattr(e, "buttons", (0, 0, 0))):
            return False
        # With CXO_SYSTEM, SDL reports the pen as ordinary mouse events and
        # never sends finger events; those motions are the real position source
        # and must not be delayed. Only hold plain motions when finger events
        # are in use, so cross-batch touch/mouse pairing still works.
        return getattr(e, "touch", False) or \
            (self._pen_button_down and self._finger_seen)

    def _range_start(self, events, index):
        for i in range(index - 1, -1, -1):
            if events[i].type in self.FINGER_EVENTS:
                return i + 1
        return 0

    def _next_finger_index(self, events, start):
        for i in range(start, len(events)):
            if events[i].type in self.FINGER_EVENTS:
                return i
        return len(events)

    def _fix_motion_range(self, events, start, end, pos, rel):
        for i in range(start, end):
            m = events[i]
            if m.type != MOUSEMOTION or getattr(m, "_finger_fixed", False):
                continue
            if not getattr(m, "touch", False) and not any(getattr(m, "buttons", (0, 0, 0))):
                continue
            m.pos = pos
            m.rel = rel
            m._finger_fixed = True

    def _fix_touch_positions(self, events):
        """Replace stale synthesized mouse positions with real finger positions.

        On Windows, SDL can post MouseButtonDown before FingerDown using the
        previous cursor position. The following MouseMotion then jumps to the
        pen's actual position while the button is down, drawing an unwanted
        line. Finger events have the real coordinates, so use them.
        """
        last_pos = {}

        for i, e in enumerate(events):
            if e.type not in self.FINGER_EVENTS:
                continue

            pos = self._finger_screen_pos(e)
            if pos is None:
                continue
            key = (e.touch_id, e.finger_id)
            prev_pos = last_pos.get(key, pos)
            self._pen_fingers.add(key)
            self.pen_pos = pos

            # Mouse events can arrive before or after the finger event, even in
            # different batches. Fix the pending run on both sides.
            back_rel = (0, 0) if e.type != FINGERMOTION else \
                       (pos[0] - prev_pos[0], pos[1] - prev_pos[1])
            self._fix_motion_range(events, self._range_start(events, i), i, pos, back_rel)

            if e.type == FINGERDOWN:
                for j in range(i - 1, -1, -1):
                    m = events[j]
                    if m.type == MOUSEBUTTONDOWN and getattr(m, "touch", False) and not getattr(m, "_finger_fixed", False):
                        m.pos = pos
                        m._finger_fixed = True
                        break
                end = self._next_finger_index(events, i + 1)
                self._fix_motion_range(events, i + 1, end, pos, (0, 0))
                last_pos[key] = pos

            elif e.type == FINGERMOTION:
                end = self._next_finger_index(events, i + 1)
                self._fix_motion_range(events, i + 1, end, pos,
                                       (pos[0] - prev_pos[0], pos[1] - prev_pos[1]))
                last_pos[key] = pos

            elif e.type == FINGERUP:
                for j in range(i - 1, -1, -1):
                    m = events[j]
                    if m.type == MOUSEBUTTONUP and getattr(m, "touch", False) and not getattr(m, "_finger_fixed", False):
                        m.pos = pos
                        m._finger_fixed = True
                        break
                self._pen_fingers.discard(key)
                self._pen_button_down = False
                self.pointer_pressure = None
                self.native_pressure = None
                self._native_contact = False
                self._pointer_ids.clear()
                last_pos.pop(key, None)
                if self._pen_fingers:
                    self.pen_pos = last_pos.get(next(iter(self._pen_fingers)), pos)
                else:
                    self.pen_pos = None

        return events

    def dedup_new(self, new_xevents):
        self._dedup_count += 1

        # Consume raw pressure messages for pressure; do not pass the rest of
        # the SysWMEvent traffic on to the application.
        if new_xevents:
            filtered = []
            for e in new_xevents:
                if e.type == pygame.SYSWMEVENT:
                    self._update_pointer_pressure(e)
                    self._update_native_pressure(
                        wintab_pressure_from_syswm_event(e)
                    )
                else:
                    filtered.append(e)
            new_xevents = filtered

        # Linux evdev pressure arrives outside pygame's event queue.
        samples = poll_native_pressure()
        if samples:
            for pressure, contact in samples:
                self._update_native_pressure(pressure, contact)

        for e in new_xevents:
            if e.type == MOUSEBUTTONDOWN:
                # Native-cursor modes can send ordinary mouse events for the
                # pen. A fresh native contact identifies them as pen input.
                if getattr(e, "touch", False) or self._native_pen_active():
                    self._pen_button_down = True
            elif e.type == MOUSEBUTTONUP and (getattr(e, "touch", False) or self._pen_button_down):
                self._pen_button_down = False
                self.native_pressure = None
                self._native_contact = False
            elif e.type == MOUSEMOTION and not self._pen_button_down:
                # Evdev can report pressure just before BTN_TOUCH, so a
                # MOUSEBUTTONDOWN may arrive while contact still looks false.
                # Recover on the first drawn motion once contact is confirmed.
                if any(getattr(e, "buttons", (0, 0, 0))) and self._native_pen_active():
                    self._pen_button_down = True

        # Hold synthesized touch mouse events until their matching finger event
        # arrives. SDL can deliver the two in separate event batches. Hover
        # motions are passed through immediately so the cursor does not lag.
        pending = list(self.touch_pending)
        expired = []
        held = []
        for item in pending:
            if self._dedup_count - item[1] >= self.TOUCH_PENDING_TIMEOUT:
                expired.append(item)
            else:
                held.append(item)

        finger_present = any(e.type in self.FINGER_EVENTS for e in new_xevents)
        if finger_present:
            self._finger_seen = True
        events = []
        if finger_present:
            events.extend(e for e, _ in pending)
            self.touch_pending = []
            events.extend(new_xevents)
        else:
            events.extend(e for e, _ in expired)
            self.touch_pending = held
            for e in new_xevents:
                if self._hold_touch_mouse(e):
                    self.touch_pending.append((e, self._dedup_count))
                else:
                    events.append(e)

        self._fix_touch_positions(events)

        out = events
        for e in list(out):
            if e.type in self.FINGER_EVENTS:
                self._update_pressure(e)
            if e.type == KEYDOWN:
                if e.mod & KMOD_META:
                    e.mod = (e.mod & ~KMOD_META) | KMOD_LCTRL
                if config.debug:
                    print(e)
                    i=0
                    for modb in self.MOD_BITS:
                        if e.mod & modb == modb:
                            print(self.MOD_BIT_STRINGS[i])
                        i += 1
                if e.unicode in self.NOMOD_KEYS:
                    e.mod = KMOD_NONE
                if not e.key in self.keys_down:
                    self.keys_down.append(e.key)
                if e.key == self.last_key and e.key in self.MOD_KEYS:
                    out.remove(e)
                    continue
                self.last_key = e.key
            elif e.type == KEYUP:
                if e.key in self.keys_down:
                    self.keys_down.remove(e.key)
                self.last_key = None
        return out

    def pump(self):
        new_xevents = pygame.event.get()
        self.xq.extend(self.dedup_new(new_xevents))

    def custom_type(self):
        return pygame.event.custom_type()

    def is_key_down(self, keylist):
        if not type(keylist) is list:
            keylist = [keylist]
        for item in keylist:
            if item in self.keys_down:
                return True
        return False

    def get(self):
        self.pump()
        xevents = self.xq
        self.xq = list()
        return xevents

    def peek(self, types=None):
        self.pump()
        for e in self.xq:
            if types is None:
                return True
            elif isinstance(types, list) and e.type in types:
                return True
            elif isinstance(types, tuple) and e.type in types:
                return True
            elif isinstance(types, int) and e.type == types:
                return True
        return False

    def poll(self):
        self.pump()
        xevent = lambda: None
        xevent.type = pygame.NOEVENT
        if len(self.xq) > 0:
            xevent = self.xq.pop(0)
        return xevent

    def wait(self):
        xevent = lambda: None
        xevent.type = pygame.NOEVENT
        while xevent.type == pygame.NOEVENT:
            self.pump()
            if len(self.xq) > 0:
                xevent = self.xq.pop(0)
            else:
                self.xq.extend(self.dedup_new([pygame.event.wait()]))
        return xevent

    def intl_backtick_press(self, e):
        #return:
        #  0 for not pressed
        #  1 for US backtick
        #  2 for US tilde (shifted)

        if e.scancode == 53 and not (e.mod & KMOD_SHIFT) and e.unicode != "`" and e.unicode != "|":
            return 1
        if e.scancode == 53 and e.mod & KMOD_SHIFT and e.unicode != "~":
            return 2

        return 0
