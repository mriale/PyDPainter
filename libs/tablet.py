#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4
"""
tablet.py
Read stylus pressure from Wintab, evdev, Quartz, and SDL2.

pygame-ce 2.5.2 has a copy/paste bug in src_c/event.c: finger event
``pressure`` is populated from ``tfinger.dy`` instead of
``tfinger.pressure``. This module reads SDL's real ``tfinger.pressure``
directly. On Windows, SDL routes pen input through legacy WM_TOUCH, so Wintab
packets are the primary pressure source there. On Linux, evdev devices that
advertise ABS_PRESSURE are read directly. On macOS, a Quartz CGEventTap
listens for tablet pressure. In all native-backend modes, SDL still supplies
position and buttons. Windows Ink pointers remain diagnostic-only.
"""

import ctypes
import ctypes.util
import os
import sys
import threading
from collections import deque

if sys.platform.startswith("linux"):
    import fcntl
    import glob

import pygame
from pygame.locals import *

# SDL 2.30's SDL_Finger is:
#     SDL_FingerID id;   /* Sint64 */
#     float x;
#     float y;
#     float pressure;
# Older SDL 2 releases only had { id, pressure }, so define the current
# layout explicitly: the field we read as pressure must be at offset 16.
class SDL_Finger(ctypes.Structure):
    _fields_ = [
        ("id", ctypes.c_longlong),
        ("x", ctypes.c_float),
        ("y", ctypes.c_float),
        ("pressure", ctypes.c_float),
    ]


# Linux evdev backend. We read only devices that advertise ABS_PRESSURE, so
# keyboard/mouse event streams are never consumed from SDL. Position and
# buttons still come from SDL; this reader supplies pressure only. BTN_TOUCH
# is tracked for diagnostics, but nonzero pressure is the contact signal
# because some tablets report pressure before BTN_TOUCH.
EV_ABS = 0x03
EV_KEY = 0x01
ABS_PRESSURE = 0x18
BTN_TOUCH = 0x14A
EVDEV_BITS_SIZE = 8  # 64 bits covers every ABS_* code
EVDEV_READ_COUNT = 64


class input_absinfo(ctypes.Structure):
    _fields_ = [
        ("value", ctypes.c_int32),
        ("minimum", ctypes.c_int32),
        ("maximum", ctypes.c_int32),
        ("fuzz", ctypes.c_int32),
        ("flat", ctypes.c_int32),
        ("resolution", ctypes.c_int32),
    ]


class input_event(ctypes.Structure):
    _fields_ = [
        ("tv_sec", ctypes.c_long),
        ("tv_usec", ctypes.c_long),
        ("type", ctypes.c_uint16),
        ("code", ctypes.c_uint16),
        ("value", ctypes.c_int32),
    ]


_evdev_devices = []
_evdev_errors = []


def _evdev_ioctl_request(direction, nr, size):
    return (direction << 30) | (size << 16) | (ord("E") << 8) | nr


def _eviocgbit(evtype, size):
    return _evdev_ioctl_request(2, 0x20 + evtype, size)


def _eviocgabs(abs_code, size):
    return _evdev_ioctl_request(2, 0x40 + abs_code, size)


def _decode_evdev_events(data):
    """Yield input_event records from a non-blocking evdev read."""
    size = ctypes.sizeof(input_event)
    for offset in range(0, len(data) - size + 1, size):
        yield input_event.from_buffer_copy(data[offset:offset + size])


def open_evdev_context():
    """Open Linux tablet event devices that report absolute pressure."""
    global _evdev_devices, _evdev_errors
    close_evdev_context()
    if not sys.platform.startswith("linux"):
        return None
    if os.environ.get("PYDPAINTER_NO_EVDEV"):
        return None

    devices = []
    errors = []
    bits = bytearray(EVDEV_BITS_SIZE)
    abs_request = _eviocgabs(ABS_PRESSURE, ctypes.sizeof(input_absinfo))
    try:
        paths = sorted(glob.glob("/dev/input/event*"))
    except OSError as exc:
        errors.append(str(exc))
        paths = []

    for path in paths:
        fd = None
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            fcntl.ioctl(fd, _eviocgbit(EV_ABS, EVDEV_BITS_SIZE), bits)
            if not (bits[ABS_PRESSURE // 8] & (1 << (ABS_PRESSURE % 8))):
                os.close(fd)
                fd = None
                continue
            # fcntl.ioctl() needs a Python buffer, not ctypes.byref().
            info_bytes = bytearray(ctypes.sizeof(input_absinfo))
            fcntl.ioctl(fd, abs_request, info_bytes)
            info = input_absinfo.from_buffer_copy(info_bytes)
            # Discard anything queued before startup.
            while True:
                try:
                    queued = os.read(fd, ctypes.sizeof(input_event) * EVDEV_READ_COUNT)
                except BlockingIOError:
                    break
                if not queued:
                    break
            devices.append({
                "fd": fd,
                "path": path,
                "min": int(info.minimum),
                "max": int(info.maximum),
                "btn_touch": None,
            })
            fd = None
        except OSError as exc:
            errors.append(f"{path}: {exc}")
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass

    _evdev_devices = devices
    _evdev_errors = errors
    return [d["path"] for d in devices] or None


def close_evdev_context():
    global _evdev_devices, _evdev_errors
    for device in _evdev_devices:
        try:
            os.close(device["fd"])
        except OSError:
            pass
    _evdev_devices = []
    _evdev_errors = []


def _evdev_pressure_sample(device, e):
    span = max(1, device["max"] - device["min"])
    pressure = (int(e.value) - device["min"]) / float(span)
    pressure = max(0.0, min(1.0, pressure))
    # Some tablets emit ABS_PRESSURE before BTN_TOUCH on pen-down. Treat any
    # nonzero pressure as contact so an immediately following mouse-down is
    # not mistaken for an ordinary mouse stroke.
    return (pressure, pressure > 0.0)


def poll_evdev_pressure():
    """Return [(pressure, contact), ...] samples seen since the last poll."""
    if not _evdev_devices:
        return None
    samples = []
    size = ctypes.sizeof(input_event) * EVDEV_READ_COUNT
    for device in _evdev_devices:
        try:
            data = os.read(device["fd"], size)
        except (BlockingIOError, OSError):
            continue
        for e in _decode_evdev_events(data):
            if e.type == EV_KEY and e.code == BTN_TOUCH:
                device["btn_touch"] = e.value != 0
                continue
            if e.type != EV_ABS or e.code != ABS_PRESSURE:
                continue
            samples.append(_evdev_pressure_sample(device, e))
    return samples or None


def evdev_status():
    """Return a short description of the Linux pressure reader."""
    return {
        "backend": "evdev" if sys.platform.startswith("linux") else None,
        "devices": [d["path"] for d in _evdev_devices],
        "pressure_min": min([d["min"] for d in _evdev_devices], default=0),
        "pressure_max": max([d["max"] for d in _evdev_devices], default=0),
        "errors": list(_evdev_errors),
    }


# macOS Quartz backend. SDL2 has no pen-pressure API on macOS, so we listen
# for tablet/mouse events through a CGEventTap and poll samples from the main
# thread. Position and buttons still come from SDL; this supplies pressure.
_QUARTZ_EVENT_MASK_MOUSE = (
    (1 << 1) |   # leftMouseDown
    (1 << 2) |   # leftMouseUp
    (1 << 5) |   # mouseMoved
    (1 << 6) |   # leftMouseDragged
    (1 << 3) |   # rightMouseDown
    (1 << 4) |   # rightMouseUp
    (1 << 7) |   # rightMouseDragged
    (1 << 25) |  # otherMouseDown
    (1 << 26) |  # otherMouseUp
    (1 << 27)    # otherMouseDragged
)
_QUARTZ_EVENT_MASK_TABLET = (1 << 23) | (1 << 24)  # tabletPointer, tabletProximity
_QUARTZ_EVENT_MASK = _QUARTZ_EVENT_MASK_MOUSE | _QUARTZ_EVENT_MASK_TABLET

_K_CG_SESSION_EVENT_TAP = 1
_K_CG_HEAD_INSERT_EVENT_TAP = 0
_K_CG_EVENT_TAP_OPTION_LISTEN_ONLY = 1

_K_CG_EVENT_TABLET_POINTER = 23
_K_CG_EVENT_TABLET_PROXIMITY = 24
_K_CG_EVENT_LEFT_MOUSE_DOWN = 1
_K_CG_EVENT_LEFT_MOUSE_UP = 2
_K_CG_EVENT_RIGHT_MOUSE_DOWN = 3
_K_CG_EVENT_RIGHT_MOUSE_UP = 4
_K_CG_EVENT_OTHER_MOUSE_DOWN = 25
_K_CG_EVENT_OTHER_MOUSE_UP = 26

_K_CG_MOUSE_EVENT_PRESSURE = 2
_K_CG_MOUSE_EVENT_SUBTYPE = 7
_K_CG_MOUSE_EVENT_SUBTYPE_TABLET_POINT = 1
_K_CG_MOUSE_EVENT_SUBTYPE_TABLET_PROXIMITY = 2

_K_CG_TABLET_EVENT_POINT_PRESSURE = 4
_K_CG_TABLET_PROXIMITY_EVENT_POINTER_TYPE = 9
_K_CG_TABLET_PROXIMITY_EVENT_ENTER_PROXIMITY = 10
_K_CG_TABLET_POINTER_TYPE_PEN = 1
_K_CG_TABLET_POINTER_TYPE_ERASER = 3

_quartz_lock = threading.Lock()
_quartz_samples = deque()
_quartz_thread = None
_quartz_run_loop = None
_quartz_tap = None
_quartz_source = None
_quartz_errors = []
_quartz_in_proximity = False
_quartz_pointer_type = 0
_quartz_callback = None


def _quartz_append_sample(pressure, contact):
    pressure = max(0.0, min(1.0, float(pressure)))
    with _quartz_lock:
        _quartz_samples.append((pressure, bool(contact)))


def _quartz_load():
    cg = ctypes.cdll.LoadLibrary(
        "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
    )
    cf = ctypes.cdll.LoadLibrary(
        "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
    )

    c_void_p = ctypes.c_void_p
    c_uint32 = ctypes.c_uint32
    c_uint64 = ctypes.c_uint64
    c_int32 = ctypes.c_int32
    c_double = ctypes.c_double

    CGEventTapCallBack = ctypes.CFUNCTYPE(
        c_void_p, c_void_p, c_uint32, c_void_p, c_void_p
    )

    cg.CGEventTapCreate.argtypes = [
        c_uint32, c_uint32, c_uint32, c_uint64, CGEventTapCallBack, c_void_p
    ]
    cg.CGEventTapCreate.restype = c_void_p
    cg.CFMachPortCreateRunLoopSource.argtypes = [c_void_p, c_void_p, c_int32]
    cg.CFMachPortCreateRunLoopSource.restype = c_void_p
    cg.CGEventTapEnable.argtypes = [c_void_p, ctypes.c_bool]
    cg.CGEventTapEnable.restype = None
    cg.CGEventGetDoubleValueField.argtypes = [c_void_p, c_uint32]
    cg.CGEventGetDoubleValueField.restype = c_double
    cg.CGEventGetIntegerValueField.argtypes = [c_void_p, c_uint32]
    cg.CGEventGetIntegerValueField.restype = c_int32

    cf.CFRunLoopGetCurrent.argtypes = []
    cf.CFRunLoopGetCurrent.restype = c_void_p
    cf.CFRunLoopAddSource.argtypes = [c_void_p, c_void_p, c_void_p]
    cf.CFRunLoopAddSource.restype = None
    cf.CFRunLoopRun.argtypes = []
    cf.CFRunLoopRun.restype = None
    cf.CFRunLoopStop.argtypes = [c_void_p]
    cf.CFRunLoopStop.restype = None
    cf.CFRelease.argtypes = [c_void_p]
    cf.CFRelease.restype = None

    kCFRunLoopCommonModes = c_void_p.in_dll(cf, "kCFRunLoopCommonModes")
    return cg, cf, CGEventTapCallBack, kCFRunLoopCommonModes


def _quartz_event_callback(proxy, event_type, event, refcon):
    global _quartz_in_proximity, _quartz_pointer_type
    try:
        cg = refcon
        if event_type == _K_CG_EVENT_TABLET_PROXIMITY:
            _quartz_pointer_type = int(
                cg.CGEventGetIntegerValueField(
                    event, _K_CG_TABLET_PROXIMITY_EVENT_POINTER_TYPE
                )
            )
            _quartz_in_proximity = bool(
                cg.CGEventGetIntegerValueField(
                    event, _K_CG_TABLET_PROXIMITY_EVENT_ENTER_PROXIMITY
                )
            )
            if not _quartz_in_proximity:
                _quartz_append_sample(0.0, False)
            return event

        pen_like = _quartz_in_proximity and _quartz_pointer_type in (
            _K_CG_TABLET_POINTER_TYPE_PEN,
            _K_CG_TABLET_POINTER_TYPE_ERASER,
        )

        if event_type == _K_CG_EVENT_TABLET_POINTER:
            pressure = float(
                cg.CGEventGetDoubleValueField(
                    event, _K_CG_TABLET_EVENT_POINT_PRESSURE
                )
            )
            _quartz_append_sample(pressure, pressure > 0.0)
            return event

        # Mouse events can carry tablet pressure when subtype is tablet point.
        subtype = int(cg.CGEventGetIntegerValueField(event, _K_CG_MOUSE_EVENT_SUBTYPE))
        if subtype in (
            _K_CG_MOUSE_EVENT_SUBTYPE_TABLET_POINT,
            _K_CG_MOUSE_EVENT_SUBTYPE_TABLET_PROXIMITY,
        ) or pen_like:
            pressure = float(
                cg.CGEventGetDoubleValueField(event, _K_CG_MOUSE_EVENT_PRESSURE)
            )
            is_down = event_type in (
                _K_CG_EVENT_LEFT_MOUSE_DOWN,
                _K_CG_EVENT_RIGHT_MOUSE_DOWN,
                _K_CG_EVENT_OTHER_MOUSE_DOWN,
            )
            is_up = event_type in (
                _K_CG_EVENT_LEFT_MOUSE_UP,
                _K_CG_EVENT_RIGHT_MOUSE_UP,
                _K_CG_EVENT_OTHER_MOUSE_UP,
            )
            contact = pressure > 0.0
            if is_up:
                contact = False
                pressure = 0.0
            elif is_down:
                contact = True
            _quartz_append_sample(pressure, contact)
    except Exception:
        # Never let exceptions escape into the system event tap.
        pass
    return event


def open_quartz_context():
    """Open a macOS CGEventTap for tablet pressure."""
    global _quartz_thread, _quartz_run_loop, _quartz_tap, _quartz_source
    global _quartz_errors, _quartz_in_proximity, _quartz_pointer_type
    global _quartz_callback

    close_quartz_context()
    if sys.platform != "darwin":
        return None
    if os.environ.get("PYDPAINTER_NO_QUARTZ"):
        return None

    errors = []
    try:
        cg, cf, CGEventTapCallBack, kCFRunLoopCommonModes = _quartz_load()
    except Exception as exc:
        _quartz_errors = [str(exc)]
        return None

    # The callback must stay alive for the lifetime of the tap.
    _quartz_callback = CGEventTapCallBack(
        lambda proxy, etype, event, refcon: _quartz_event_callback(
            proxy, etype, event, cg
        )
    )

    tap = cg.CGEventTapCreate(
        _K_CG_SESSION_EVENT_TAP,
        _K_CG_HEAD_INSERT_EVENT_TAP,
        _K_CG_EVENT_TAP_OPTION_LISTEN_ONLY,
        _QUARTZ_EVENT_MASK,
        _quartz_callback,
        None,
    )
    if not tap:
        _quartz_errors = [
            "CGEventTapCreate failed; grant Input Monitoring/Accessibility permission"
        ]
        _quartz_callback = None
        return None

    source = cg.CFMachPortCreateRunLoopSource(None, tap, 0)
    if not source:
        cf.CFRelease(tap)
        _quartz_errors = ["CFMachPortCreateRunLoopSource failed"]
        _quartz_callback = None
        return None

    ready = threading.Event()

    def run():
        global _quartz_run_loop
        try:
            loop = cf.CFRunLoopGetCurrent()
            _quartz_run_loop = loop
            cf.CFRunLoopAddSource(loop, source, kCFRunLoopCommonModes)
            cg.CGEventTapEnable(tap, True)
            ready.set()
            cf.CFRunLoopRun()
        except Exception as exc:
            with _quartz_lock:
                _quartz_errors.append(str(exc))
                ready.set()
        finally:
            _quartz_run_loop = None

    thread = threading.Thread(target=run, name="pydpainter-quartz", daemon=True)
    _quartz_tap = tap
    _quartz_source = source
    _quartz_thread = thread
    _quartz_errors = errors
    _quartz_in_proximity = False
    _quartz_pointer_type = 0
    with _quartz_lock:
        _quartz_samples.clear()
    thread.start()
    ready.wait(timeout=2.0)
    return True


def close_quartz_context():
    global _quartz_thread, _quartz_run_loop, _quartz_tap, _quartz_source
    global _quartz_in_proximity, _quartz_pointer_type, _quartz_callback
    thread = _quartz_thread
    loop = _quartz_run_loop
    tap = _quartz_tap
    source = _quartz_source
    _quartz_thread = None
    _quartz_run_loop = None
    _quartz_tap = None
    _quartz_source = None
    _quartz_in_proximity = False
    _quartz_pointer_type = 0

    if loop is not None:
        try:
            cf = ctypes.cdll.LoadLibrary(
                "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
            )
            cf.CFRunLoopStop.argtypes = [ctypes.c_void_p]
            cf.CFRunLoopStop.restype = None
            cf.CFRunLoopStop(loop)
        except Exception:
            pass
    if thread is not None:
        thread.join(timeout=2.0)
    if tap is not None or source is not None:
        try:
            cf = ctypes.cdll.LoadLibrary(
                "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
            )
            cf.CFRelease.argtypes = [ctypes.c_void_p]
            cf.CFRelease.restype = None
            if source is not None:
                cf.CFRelease(source)
            if tap is not None:
                cf.CFRelease(tap)
        except Exception:
            pass
    _quartz_callback = None
    with _quartz_lock:
        _quartz_samples.clear()


def poll_quartz_pressure():
    """Return [(pressure, contact), ...] samples seen since the last poll."""
    if not _quartz_thread:
        return None
    with _quartz_lock:
        if not _quartz_samples:
            return None
        samples = list(_quartz_samples)
        _quartz_samples.clear()
    return samples


def quartz_status():
    return {
        "backend": "quartz" if sys.platform == "darwin" else None,
        "active": bool(_quartz_thread),
        "in_proximity": bool(_quartz_in_proximity),
        "pointer_type": int(_quartz_pointer_type),
        "errors": list(_quartz_errors),
    }


# Windows Pointer Messages expose real pen pressure. SDL forwards the raw
# window messages as SDL_SYSWMEVENT when that event state is enabled.
SDL_ENABLE = 1
WM_POINTERUPDATE = 0x0245
WM_POINTERDOWN = 0x0246
WM_POINTERUP = 0x0247
PT_PEN = 2


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class POINTER_INFO(ctypes.Structure):
    _fields_ = [
        ("pointerType", ctypes.c_uint32),
        ("pointerId", ctypes.c_uint32),
        ("frameId", ctypes.c_uint32),
        ("pointerFlags", ctypes.c_uint32),
        ("sourceDevice", ctypes.c_void_p),
        ("hwndTarget", ctypes.c_void_p),
        ("ptPixelLocation", POINT),
        ("ptHimetricLocation", POINT),
        ("ptPixelLocationRaw", POINT),
        ("ptHimetricLocationRaw", POINT),
        ("dwTime", ctypes.c_uint32),
        ("historyCount", ctypes.c_uint32),
        ("InputData", ctypes.c_int32),
        ("dwKeyStates", ctypes.c_uint32),
        ("PerformanceCount", ctypes.c_ulonglong),
        ("ButtonChangeType", ctypes.c_int32),
    ]


class POINTER_PEN_INFO(ctypes.Structure):
    _fields_ = [
        ("pointerInfo", POINTER_INFO),
        ("penFlags", ctypes.c_uint32),
        ("penMask", ctypes.c_uint32),
        ("pressure", ctypes.c_uint32),
        ("rotation", ctypes.c_uint32),
        ("tiltX", ctypes.c_int32),
        ("tiltY", ctypes.c_int32),
    ]


_pointer_api = None
_sdl = None
_sdl_path = None
_unavailable = False

# Wintab is the reliable pressure source on Windows drivers that report the
# tablet to SDL as legacy WM_TOUCH events. Those events have no pressure field.
# Open a read-only context in parallel and read pkNormalPressure from packets.
WTI_DEFCONTEXT = 3
WTI_DEFSYSCTX = 4
WTI_DEVICES = 100
DVC_NPRESSURE = 15

PK_X = 0x0080
PK_Y = 0x0100
PK_NORMAL_PRESSURE = 0x0400

CXO_SYSTEM = 0x0001
CXO_MESSAGES = 0x0004

WT_DEFBASE = 0x7FF0
WT_PACKET_OFFSET = 0

# Keep the packet minimal so its ctypes layout matches pktdef.h exactly:
# x (LONG), y (LONG), normal pressure (UINT, absolute mode).
WINTAB_PACKET_DATA = PK_X | PK_Y | PK_NORMAL_PRESSURE


class AXIS(ctypes.Structure):
    _fields_ = [
        ("axMin", ctypes.c_long),
        ("axMax", ctypes.c_long),
        ("axUnits", ctypes.c_uint),
        ("axResolution", ctypes.c_uint32),
    ]


class LOGCONTEXTA(ctypes.Structure):
    _fields_ = [
        ("lcName", ctypes.c_char * 40),
        ("lcOptions", ctypes.c_uint),
        ("lcStatus", ctypes.c_uint),
        ("lcLocks", ctypes.c_uint),
        ("lcMsgBase", ctypes.c_uint),
        ("lcDevice", ctypes.c_uint),
        ("lcPktRate", ctypes.c_uint),
        ("lcPktData", ctypes.c_uint),
        ("lcPktMode", ctypes.c_uint),
        ("lcMoveMask", ctypes.c_uint),
        ("lcBtnDnMask", ctypes.c_uint32),
        ("lcBtnUpMask", ctypes.c_uint32),
        ("lcInOrgX", ctypes.c_long),
        ("lcInOrgY", ctypes.c_long),
        ("lcInOrgZ", ctypes.c_long),
        ("lcInExtX", ctypes.c_long),
        ("lcInExtY", ctypes.c_long),
        ("lcInExtZ", ctypes.c_long),
        ("lcOutOrgX", ctypes.c_long),
        ("lcOutOrgY", ctypes.c_long),
        ("lcOutOrgZ", ctypes.c_long),
        ("lcOutExtX", ctypes.c_long),
        ("lcOutExtY", ctypes.c_long),
        ("lcOutExtZ", ctypes.c_long),
        ("lcSensX", ctypes.c_uint32),
        ("lcSensY", ctypes.c_uint32),
        ("lcSensZ", ctypes.c_uint32),
        ("lcSysMode", ctypes.c_int),
        ("lcSysOrgX", ctypes.c_int),
        ("lcSysOrgY", ctypes.c_int),
        ("lcSysExtX", ctypes.c_int),
        ("lcSysExtY", ctypes.c_int),
        ("lcSysSensX", ctypes.c_uint32),
        ("lcSysSensY", ctypes.c_uint32),
    ]


class WintabPressurePacket(ctypes.Structure):
    _fields_ = [
        ("pkX", ctypes.c_long),
        ("pkY", ctypes.c_long),
        ("pkNormalPressure", ctypes.c_uint32),
    ]


_wintab = None
_wintab_unavailable = False
_wintab_context = None
_wintab_hwnd = None
_wintab_msg = None
_wintab_options = None
_wintab_pressure_min = 0
_wintab_pressure_max = 1024
_wintab_last_raw = None
_wintab_raw_min = None
_wintab_raw_max = None


def _library_names():
    if sys.platform == "win32":
        return ["SDL2.dll"]
    elif sys.platform == "darwin":
        return ["libSDL2.dylib", "SDL2.dll"]
    return ["libSDL2-2.0.so.0", "libSDL2.so"]


def _sdl_candidates():
    """Return SDL2 paths to try, including the system library on Linux."""
    pygame_dir = os.path.dirname(pygame.__file__)
    paths = [os.path.join(pygame_dir, name) for name in _library_names()]
    if not sys.platform == "win32":
        system_sdl = ctypes.util.find_library("SDL2")
        if system_sdl:
            paths.append(system_sdl)
    return paths


def get_sdl():
    """Return the loaded (and configured) SDL2 library, or None."""
    global _sdl, _sdl_path, _unavailable

    if _sdl is not None:
        return _sdl
    if _unavailable:
        return None

    for path in _sdl_candidates():
        try:
            # CDLL is correct for SDL's cdecl exports on Windows.
            sdl = ctypes.CDLL(path)
            sdl.SDL_GetNumTouchFingers.argtypes = [ctypes.c_longlong]
            sdl.SDL_GetNumTouchFingers.restype = ctypes.c_int
            sdl.SDL_GetTouchFinger.argtypes = [ctypes.c_longlong, ctypes.c_int]
            sdl.SDL_GetTouchFinger.restype = ctypes.POINTER(SDL_Finger)
            sdl.SDL_SetRelativeMouseMode.argtypes = [ctypes.c_int]
            sdl.SDL_SetRelativeMouseMode.restype = ctypes.c_int
            sdl.SDL_GetRelativeMouseMode.argtypes = []
            sdl.SDL_GetRelativeMouseMode.restype = ctypes.c_int
            sdl.SDL_EventState.argtypes = [ctypes.c_uint32, ctypes.c_int]
            sdl.SDL_EventState.restype = ctypes.c_int
        except (OSError, AttributeError):
            continue

        _sdl = sdl
        _sdl_path = path
        return sdl

    _unavailable = True
    return None


def get_sdl_path():
    """Return the SDL2 path used by get_sdl(), if any."""
    get_sdl()
    return _sdl_path


def pressure(touch_id, finger_id):
    """Return real SDL pressure for a finger, or None if unavailable."""
    sdl = get_sdl()
    if sdl is None:
        return None

    try:
        count = sdl.SDL_GetNumTouchFingers(ctypes.c_longlong(touch_id))
        if count <= 0:
            return None
        for index in range(count):
            finger = sdl.SDL_GetTouchFinger(ctypes.c_longlong(touch_id), index)
            if finger and finger.contents.id == finger_id:
                return float(finger.contents.pressure)
    except (OSError, ValueError):
        return None

    return None


def pressure_from_event(e):
    """Return SDL pressure for a FINGER* event, or None for other events."""
    if e.type not in (FINGERDOWN, FINGERMOTION, FINGERUP):
        return None
    return pressure(e.touch_id, e.finger_id)


def relative_mouse_mode():
    """Return SDL's current relative mouse mode (1/0), or None if unavailable."""
    sdl = get_sdl()
    if sdl is None:
        return None
    try:
        return int(sdl.SDL_GetRelativeMouseMode())
    except (OSError, ValueError):
        return None


def set_relative_mouse_mode(enabled):
    """Set SDL relative mouse mode directly, bypassing pygame's grab behavior."""
    sdl = get_sdl()
    if sdl is None:
        return None
    try:
        return int(sdl.SDL_SetRelativeMouseMode(1 if enabled else 0))
    except (OSError, ValueError):
        return None


def enable_pointer_events():
    """Ask SDL to forward raw window messages as SysWMEvent."""
    sdl = get_sdl()
    if sdl is None:
        return None
    try:
        return int(sdl.SDL_EventState(pygame.SYSWMEVENT, SDL_ENABLE))
    except (OSError, ValueError):
        return None


def _get_pointer_api():
    global _pointer_api
    if sys.platform != "win32":
        return None
    if _pointer_api is not None:
        return _pointer_api if _pointer_api is not False else None
    try:
        user32 = ctypes.windll.user32
        user32.GetPointerPenInfo.argtypes = [
            ctypes.c_uint32, ctypes.POINTER(POINTER_PEN_INFO)
        ]
        user32.GetPointerPenInfo.restype = ctypes.c_int
        _pointer_api = user32
    except (AttributeError, OSError):
        _pointer_api = False
    return _pointer_api if _pointer_api is not False else None


def pointer_from_syswm_event(e):
    """Return (pointer_id, pressure) for a pen SysWMEvent.

    pressure is None for WM_POINTERUP. Other messages return None.
    """
    if e.type != pygame.SYSWMEVENT:
        return None

    msg = int(getattr(e, "msg", 0))
    if msg not in (WM_POINTERDOWN, WM_POINTERUPDATE, WM_POINTERUP):
        return None

    pointer_id = int(getattr(e, "wparam", 0)) & 0xFFFF
    if msg == WM_POINTERUP:
        return (pointer_id, None)

    user32 = _get_pointer_api()
    if user32 is None:
        return None

    info = POINTER_PEN_INFO()
    try:
        ok = user32.GetPointerPenInfo(
            ctypes.c_uint32(pointer_id), ctypes.byref(info)
        )
    except (OSError, ValueError):
        return None
    if not ok or info.pointerInfo.pointerType != PT_PEN:
        return None

    return (pointer_id, max(0.0, min(1.0, info.pressure / 1024.0)))


def get_hwnd():
    """Return the pygame window's Win32 HWND, or None."""
    try:
        info = pygame.display.get_wm_info()
    except (AttributeError, pygame.error):
        return None
    if not info or "window" not in info:
        return None
    return int(info["window"])


def _user32():
    if sys.platform != "win32":
        return None
    try:
        user32 = ctypes.windll.user32
        user32.IsTouchWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        user32.IsTouchWindow.restype = ctypes.c_int
        user32.UnregisterTouchWindow.argtypes = [ctypes.c_void_p]
        user32.UnregisterTouchWindow.restype = ctypes.c_int
        user32.EnableMouseInPointer.argtypes = [ctypes.c_int]
        user32.EnableMouseInPointer.restype = ctypes.c_int
        user32.IsMouseInPointerEnabled.argtypes = []
        user32.IsMouseInPointerEnabled.restype = ctypes.c_int
        return user32
    except (AttributeError, OSError):
        return None


def is_touch_window(hwnd=None):
    """Return True if SDL's window is registered for legacy WM_TOUCH."""
    if hwnd is None:
        hwnd = get_hwnd()
    if hwnd is None:
        return False
    user32 = _user32()
    if user32 is None:
        return False
    try:
        return bool(user32.IsTouchWindow(ctypes.c_void_p(hwnd), None))
    except (OSError, ValueError):
        return False


def unregister_touch_window(hwnd=None):
    """Switch the window from WM_TOUCH to Windows Ink WM_POINTER messages.

    This is diagnostic-only for now. The app keeps SDL's touch routing so
    position and mouse behavior do not change.
    """
    if hwnd is None:
        hwnd = get_hwnd()
    if hwnd is None:
        return False
    user32 = _user32()
    if user32 is None:
        return False
    try:
        return bool(user32.UnregisterTouchWindow(ctypes.c_void_p(hwnd)))
    except (OSError, ValueError):
        return False


def enable_mouse_in_pointer(enabled=True):
    """Enable/disable WM_POINTER messages for the mouse (Windows 8+)."""
    user32 = _user32()
    if user32 is None:
        return None
    try:
        wanted = 1 if enabled else 0
        if int(user32.IsMouseInPointerEnabled()) == wanted:
            return True
        return bool(user32.EnableMouseInPointer(wanted))
    except (OSError, ValueError):
        return None


def _get_wintab():
    global _wintab, _wintab_unavailable
    if sys.platform != "win32":
        return None
    if _wintab is not None:
        return _wintab if _wintab is not False else None
    if _wintab_unavailable:
        return None

    try:
        wintab = ctypes.WinDLL("wintab32.dll")
        wintab.WTInfoA.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p]
        wintab.WTInfoA.restype = ctypes.c_uint
        wintab.WTOpenA.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(LOGCONTEXTA), ctypes.c_int
        ]
        wintab.WTOpenA.restype = ctypes.c_void_p
        wintab.WTGetA.argtypes = [ctypes.c_void_p, ctypes.POINTER(LOGCONTEXTA)]
        wintab.WTGetA.restype = ctypes.c_int
        wintab.WTClose.argtypes = [ctypes.c_void_p]
        wintab.WTClose.restype = ctypes.c_int
        wintab.WTEnable.argtypes = [ctypes.c_void_p, ctypes.c_int]
        wintab.WTEnable.restype = ctypes.c_int
        wintab.WTOverlap.argtypes = [ctypes.c_void_p, ctypes.c_int]
        wintab.WTOverlap.restype = ctypes.c_int
        wintab.WTPacketsGet.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p
        ]
        wintab.WTPacketsGet.restype = ctypes.c_int
        wintab.WTPacket.argtypes = [
            ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p
        ]
        wintab.WTPacket.restype = ctypes.c_int
        _wintab = wintab
        return wintab
    except OSError:
        _wintab = False
        _wintab_unavailable = True
        return None


def _wintab_pressure_axis(wintab, device):
    axis = AXIS()
    for category in (WTI_DEVICES + int(device), WTI_DEVICES):
        try:
            size = int(wintab.WTInfoA(
                ctypes.c_uint(category),
                ctypes.c_uint(DVC_NPRESSURE),
                ctypes.byref(axis),
            ))
        except (OSError, ValueError):
            return None
        if size >= ctypes.sizeof(AXIS) and axis.axMax > axis.axMin:
            return (int(axis.axMin), int(axis.axMax))
    return None


def open_wintab_context(hwnd=None):
    """Open a Wintab context for pressure packets, if the driver supports it."""
    global _wintab_context, _wintab_hwnd, _wintab_msg, _wintab_options
    global _wintab_pressure_min, _wintab_pressure_max
    global _wintab_last_raw, _wintab_raw_min, _wintab_raw_max

    # Emergency fallback if a driver behaves badly with a second system
    # context: the rest of the input path works exactly as it did before.
    if os.environ.get("PYDPAINTER_NO_WINTAB"):
        return None

    if hwnd is None:
        hwnd = get_hwnd()
    if hwnd is None:
        return None
    hwnd = int(hwnd)
    if _wintab_context is not None and hwnd == _wintab_hwnd:
        return _wintab_context

    close_wintab_context()
    wintab = _get_wintab()
    if wintab is None:
        return None

    context = LOGCONTEXTA()
    try:
        if int(wintab.WTInfoA(
            ctypes.c_uint(WTI_DEFSYSCTX), ctypes.c_uint(0),
            ctypes.byref(context)
        )) < ctypes.sizeof(LOGCONTEXTA):
            if int(wintab.WTInfoA(
                ctypes.c_uint(WTI_DEFCONTEXT), ctypes.c_uint(0),
                ctypes.byref(context)
            )) < ctypes.sizeof(LOGCONTEXTA):
                return None
    except (OSError, ValueError):
        return None

    # Keep CXO_SYSTEM: without it Wintab stops moving the Windows cursor, so
    # SDL receives no synthesized mouse/finger events and drawing breaks.
    # CXO_MESSAGES adds the WT_PACKET stream used to read real pressure.
    context.lcOptions |= CXO_SYSTEM | CXO_MESSAGES
    context.lcPktData = WINTAB_PACKET_DATA
    context.lcPktMode = 0
    context.lcMoveMask = WINTAB_PACKET_DATA

    try:
        handle = int(wintab.WTOpenA(
            ctypes.c_void_p(hwnd), ctypes.byref(context), 1
        ))
    except (OSError, ValueError):
        return None
    if not handle:
        return None

    current = LOGCONTEXTA()
    if wintab.WTGetA(ctypes.c_void_p(handle), ctypes.byref(current)):
        msg_base = int(current.lcMsgBase)
        device = int(current.lcDevice)
        options = int(current.lcOptions)
    else:
        msg_base = int(context.lcMsgBase)
        device = int(context.lcDevice)
        options = int(context.lcOptions)
    axis = _wintab_pressure_axis(wintab, device)

    try:
        wintab.WTEnable(ctypes.c_void_p(handle), 1)
        wintab.WTOverlap(ctypes.c_void_p(handle), 1)
    except (OSError, ValueError):
        pass

    _wintab_context = handle
    _wintab_hwnd = hwnd
    _wintab_msg = msg_base + WT_PACKET_OFFSET
    _wintab_options = options
    if axis is None:
        _wintab_pressure_min, _wintab_pressure_max = 0, 1024
    else:
        _wintab_pressure_min, _wintab_pressure_max = axis
    _wintab_last_raw = None
    _wintab_raw_min = None
    _wintab_raw_max = None
    return handle


def close_wintab_context():
    global _wintab_context, _wintab_hwnd, _wintab_msg, _wintab_options
    wintab = _get_wintab()
    if wintab is not None and _wintab_context:
        try:
            wintab.WTClose(ctypes.c_void_p(_wintab_context))
        except (OSError, ValueError):
            pass
    _wintab_context = None
    _wintab_hwnd = None
    _wintab_msg = None
    _wintab_options = None


def wintab_status():
    """Return a short description of the Wintab state for diagnostics."""
    global _wintab_last_raw, _wintab_raw_min, _wintab_raw_max
    wintab = _get_wintab()
    available = wintab is not None
    present = False
    if available:
        try:
            present = int(wintab.WTInfoA(
                ctypes.c_uint(0), ctypes.c_uint(0), None
            )) != 0
        except (OSError, ValueError):
            present = False
    return {
        "dll_available": available,
        "driver_present": present,
        "context": _wintab_context,
        "msg": _wintab_msg,
        "options": _wintab_options,
        "pressure_min": _wintab_pressure_min,
        "pressure_max": _wintab_pressure_max,
        "last_raw": _wintab_last_raw,
        "raw_min": _wintab_raw_min,
        "raw_max": _wintab_raw_max,
    }


def wintab_pressure_from_syswm_event(e):
    """Return normalized Wintab pressure for a WT_PACKET SysWMEvent."""
    global _wintab_last_raw, _wintab_raw_min, _wintab_raw_max
    if e.type != pygame.SYSWMEVENT:
        return None
    if _wintab_context is None or _wintab_msg is None:
        return None
    msg = int(getattr(e, "msg", 0))
    if msg != _wintab_msg:
        return None

    wintab = _get_wintab()
    if wintab is None:
        return None

    context = ctypes.c_void_p(_wintab_context)
    serial = int(getattr(e, "wparam", 0))
    lparam = int(getattr(e, "lparam", 0) or 0)
    if lparam and lparam != _wintab_context:
        return None

    packets = (WintabPressurePacket * 64)()
    try:
        count = int(wintab.WTPacketsGet(context, 64, ctypes.byref(packets)))
        if count > 0:
            raw = int(packets[count - 1].pkNormalPressure)
        else:
            packet = WintabPressurePacket()
            if not wintab.WTPacket(context, ctypes.c_uint(serial),
                                   ctypes.byref(packet)):
                return None
            raw = int(packet.pkNormalPressure)
    except (OSError, ValueError, IndexError):
        return None

    _wintab_last_raw = raw
    _wintab_raw_min = raw if _wintab_raw_min is None else min(_wintab_raw_min, raw)
    _wintab_raw_max = raw if _wintab_raw_max is None else max(_wintab_raw_max, raw)

    span = max(1, _wintab_pressure_max - _wintab_pressure_min)
    return max(0.0, min(1.0, (raw - _wintab_pressure_min) / float(span)))


def open_native_context(hwnd=None):
    """Open the platform's pressure reader."""
    if os.environ.get("PYDPAINTER_NO_TABLET"):
        return None
    if sys.platform == "win32":
        return open_wintab_context(hwnd)
    if sys.platform.startswith("linux"):
        return open_evdev_context()
    if sys.platform == "darwin":
        return open_quartz_context()
    return None


def close_native_context():
    """Close the platform's pressure reader."""
    if sys.platform == "win32":
        close_wintab_context()
    elif sys.platform.startswith("linux"):
        close_evdev_context()
    elif sys.platform == "darwin":
        close_quartz_context()


def native_status():
    """Return status for whichever native reader the platform uses."""
    if sys.platform == "win32":
        status = dict(wintab_status())
        status["backend"] = "wintab"
        return status
    if sys.platform.startswith("linux"):
        return evdev_status()
    if sys.platform == "darwin":
        return quartz_status()
    return {"backend": None}


def poll_native_pressure():
    """Return pressure samples from non-SDL backends, if any."""
    if sys.platform.startswith("linux"):
        return poll_evdev_pressure()
    if sys.platform == "darwin":
        return poll_quartz_pressure()
    return None

