#!/usr/bin/python3
# vim: tabstop=8 expandtab shiftwidth=4 softtabstop=4

import hashlib
import math
import os.path
import random
import re
import io
import zipfile
import xml.etree.ElementTree as ET

import numpy as np

from struct import pack, unpack, error as StructError
from operator import attrgetter

from libs.colorrange import *
from libs.prim import *
from libs.animation import *
import libs.animation
from libs.layer import Layer, LayerStack
from libs.gifparser import *
from libs.gifwriter import *
from libs.pngwriter import surface_png_bytes, save_indexed_png
from libs.pngreader import decode_indexed_png

import contextlib
with contextlib.redirect_stdout(None):
    import pygame
    from pygame.locals import *

config = None

def picio_set_config(config_in):
    global config
    config = config_in

#width to bytes
def w2b(w):
    return (w+15)//16*2

#shrink a loaded picture by an integer factor using nearest-neighbor sampling
def downscale_pic(pic, factor):
    if factor <= 1:
        return pic
    w, h = pic.get_size()
    # array2d slices below keep one sample per factor-sized step, including
    # the last partial step, so round up to match that shape exactly.
    nw, nh = (w + factor - 1)//factor, (h + factor - 1)//factor
    if nw < 1 or nh < 1:
        return pic
    if pic.get_bytesize() == 1:
        arr = np.ascontiguousarray(pygame.surfarray.array2d(pic)[0::factor, 0::factor])
        newpic = pygame.Surface((nw, nh), 0, 8)
        newpic.set_palette(pic.get_palette())
        pygame.surfarray.blit_array(newpic, arr)
    else:
        newpic = pygame.transform.scale(pic, (nw, nh))
    return newpic

#check to see if a file is an IFF file
def pic_type(filename):
    retval = ""

    if filename.lower().endswith(".ora"):
        return "ORA"

    try:
        pic_file = open(filename,'rb')
        header = pic_file.read(4)
        if header == b'FORM':
            pic_file.seek(8)
            ilbm_header = pic_file.read(4)
            if ilbm_header == b'ILBM':
                retval = "ILBM"
            elif ilbm_header == b'PBM ':
                retval = "PBM"
            elif ilbm_header == b'ANIM':
                retval = "ANIM"
        elif header == b'GIF8':
            retval = "GIF"
        pic_file.close()
    except:
        retval = "NONE"

    return retval

#planar to chunky using numpy
def p2c(planes_in, surf_array):
    #get dimensions of bitplanes
    h, nPlanes, w = planes_in.shape

    #loop through 8 bits
    for bit in range(7,-1,-1):
        #pick off one bit through all the planes
        planes = np.copy(planes_in)
        for i in range(nPlanes):
            planes[:,i,:] &= 1<<bit

            #shift bits into proper place for the plane
            shift = bit - i
            if shift > 0:
                planes[:,i,:] >>= shift
            elif shift < 0:
                planes[:,i,:] <<= -shift

        #flatten shifted bits into bytes
        flatten = np.zeros((h,w), dtype=np.uint8)
        for i in range(nPlanes):
            flatten |= planes[:,i,:]

        #copy flattened bytes into surface 8 apart
        surf_array[7-bit::8,:] = flatten.transpose()

#decode byterun1 ILBM encoding
def byterun_decode(bytes_in, bytes_out):
    #LOOP until produced the desired number of bytes
    bin=0
    bout=0
    while bout < len(bytes_out) and bin < len(bytes_in):
        # Read the next source byte into n
        n = bytes_in[bin] - 256 if bytes_in[bin] > 127 else bytes_in[bin]
        # SELECT n FROM
        if n >= 0:
            # [0..127] => copy the next n+1 bytes literally
            bytes_out[bout:bout+n+1] = bytes_in[bin+1:bin+n+2]
            bin += n+2
            bout += n+1
        elif n > -128:
            # [-1..-127] => replicate the next byte -n+1 times
            n = -n
            bytes_out[bout:bout+n+1] = [bytes_in[bin+1]] * (n+1)
            bin += 2
            bout += n+1
        else:
            # -128 => no operation
            bin += 1

#read bytes into bitmap
def decode_ilbm_body(body_bytes, compression, nPlanes, surf_array):
    w = len(surf_array)
    h = len(surf_array[0])

    if compression:
        raw_array = bytearray(w2b(w)*h*nPlanes)
        byterun_decode(body_bytes, raw_array)
        planes_in = np.asarray(raw_array,dtype=np.uint8).reshape(h,nPlanes,w2b(w))
    else:
        planes_in = np.frombuffer(body_bytes,dtype=np.uint8).reshape(h,nPlanes,w2b(w))

    p2c(planes_in, surf_array)

#read bytes into bitmap
def decode_pbm_body(body_bytes, compression, nPlanes, surf_array):
    w = len(surf_array)
    h = len(surf_array[0])

    if compression:
        raw_array = bytearray(w*h)
        byterun_decode(body_bytes, raw_array)
        surf_array[:,:] = np.asarray(raw_array,dtype=np.uint8).reshape(h,w).transpose()
    else:
        surf_array[:,:] = np.frombuffer(body_bytes,dtype=np.uint8).reshape(h,w).transpose()

class Chunk(object):
    """This class implements IFF chunk reading"""
    def __init__(self, iff_file):
        self.iff_file = iff_file
        self.name = iff_file.read(4)
        if len(self.name) == 0:
            raise EOFError
        len_bytes = iff_file.read(4)
        if len(len_bytes) == 0:
            raise EOFError
        len_tuple = unpack(">I", len_bytes)
        self.length = len_tuple[0]

    def getname(self):
        return self.name

    def read(self):
        retval = self.iff_file.read(self.length)
        if self.length & 1 == 1:
            self.iff_file.seek(1, 1) #make sure word-aligned
        return retval

    def skip(self):
        self.iff_file.seek(self.length, 1)
        if self.length & 1 == 1:
            self.iff_file.seek(1, 1) #make sure word-aligned

#read in an IFF file
def load_iff(filename, config, ifftype, pic=None, is_brush=False):
    cranges = []
    display_mode = -1
    try:
        iff_file = open(filename,'rb')
        iff_file.seek(12)
        chunk = Chunk(iff_file)

        while chunk:
            if chunk.getname() == b'CRNG':
                #create color range from chunk
                crng_bytes = chunk.read()
                (pad, rate, flags, low, high) = unpack(">HHHBB", crng_bytes)
                if len(cranges) < 6:
                    cranges.append(colorrange(rate,flags,low,high))
            elif chunk.getname() == b'CCRT':
                #Graphicraft color range
                ccrt_bytes = chunk.read()
                (dir, low, high, sec, micro, pad) = unpack(">hBBiih", ccrt_bytes)
                flags = 1
                if dir > 0:
                    flags |= 2
                cranges.append(colorrange(273067//(micro//1000+sec*1000),flags,low,high))
            elif chunk.getname() == b'CAMG':
                #Amiga graphics mode
                camg_bytes = chunk.read()
                display_mode = unpack(">I", camg_bytes)[0]
                if display_mode & config.MODE_HAM:
                    iff_file.close()
                    pic = load_pygame_pic(filename, config)
                    display_mode &= ~config.MODE_HAM
                    if display_mode >= 0 and display_mode & config.MONITOR_ID_MASK == 0:
                        display_mode |= config.NTSC_MONITOR_ID
                    config.display_mode = display_mode
                    return pic
            elif chunk.getname() == b'BMHD':
                #bitmap header
                bmhd_bytes = chunk.read()
                (w,h,x,y,nPlanes,masking,compression,pad1,transparentColor,xAspect,yAspect,pageWidth,pageHeight) = unpack(">HHhhBBBBHBBhh", bmhd_bytes)
                config.pal = config.pal[0:1<<nPlanes]
                if is_brush and masking == 2:
                    config.bgcolor = transparentColor
                #load 24-bit IFF using PyGame loader
                if nPlanes > 8:
                    iff_file.close()
                    return load_pygame_pic(filename, config)
            elif chunk.getname() == b'CMAP':
                #color map header
                cmap_bytes = chunk.read()
                ncol = len(cmap_bytes)//3
                while len(config.pal) < ncol:
                    config.pal.append((0,0,0))
                for i in range(ncol):
                    config.pal[i] = unpack(">BBB", cmap_bytes[i*3:(i+1)*3])
                config.color_depth = config.guess_color_depth(config.pal)
                config.truepal = config.quantize_palette(config.pal, config.color_depth)
                config.pal = config.unique_palette(config.truepal)
                config.loadpal = list(config.pal)
            elif chunk.getname() == b'BODY':
                #bitmap (interleaved)
                body_bytes = chunk.read()
                if ifftype == "ILBM":
                    pic = pygame.Surface((w2b(w)*8, h),0, depth=8)
                    surf_array = pygame.surfarray.pixels2d(pic)  # Create an array from the surface.
                    decode_ilbm_body(body_bytes, compression, nPlanes, surf_array)
                elif ifftype == "PBM":
                    if w & 1:
                        we = w + 1   # make sure width is even
                    else:
                        we = w       # width is already even
                    pic = pygame.Surface((we, h),0, depth=8)
                    surf_array = pygame.surfarray.pixels2d(pic)  # Create an array from the surface.
                    decode_pbm_body(body_bytes, compression, nPlanes, surf_array)
                surf_array = None

                if display_mode > 0 and display_mode & config.MODE_EXTRA_HALFBRIGHT:
                    for i in range(32):
                        config.pal[i+32] = (config.pal[i][0]//2, config.pal[i][1]//2, config.pal[i][2]//2)

                pic.set_palette(config.pal)
            else:
                chunk.skip()
            chunk = Chunk(iff_file)
    except EOFError:
        pass

    if display_mode >= 0 and display_mode & config.MONITOR_ID_MASK == 0:
        display_mode |= config.NTSC_MONITOR_ID
    config.display_mode = display_mode

    while len(cranges) < 6:
        cranges.append(colorrange(0,1,0,0))

    config.cranges = cranges

    #crop image to actual bitmap size
    if w != w2b(w)*8:
        newpic = pygame.Surface((w, h), 0, pic)
        newpic.set_palette(config.pal)
        newpic.blit(pic, (0,0))
        pic = newpic

    return pic

#read in FORM header
def read_form(file):
    form_length = 0
    form_name = b''
    form_id = file.read(4)
    if len(form_id) == 0:
        raise EOFError

    #Skip over random chunks
    while form_id != b'FORM':
        len_bytes = file.read(4)
        chunk_len = unpack(">I", len_bytes)[0]
        if chunk_len & 1: #word align chunk
           chunk_len += 1
        file.seek(chunk_len, 1) #skip chunk
        form_id = file.read(4)
 
    if form_id == b'FORM':
        len_bytes = file.read(4)
        if len(len_bytes) == 0:
            raise EOFError
        len_tuple = unpack(">I", len_bytes)
        form_length = len_tuple[0]
        form_name = file.read(4)
        if len(form_name) == 0:
            raise EOFError

    return (str(form_name), form_length)

#read in an IFF ANIM file
def load_anim(filename, config, ifftype, status_func=None):
    cranges = []
    pic = None
    display_mode = -1
    num_CMAP = 0
    is_pal_key = False

    #initialize anim header
    anim_mode, anim_mask, anim_w, anim_h, anim_x, anim_y, anim_abstime, anim_reltime, anim_interleave, anim_pad0, anim_bits, anim_pad8a, anim_pad8b = (0,0,0,0,0,0,0,0,0,0,0,0,0)
    dpan_version, dpan_numframes, dpan_global_fps, dpan_global_delay = (0,0,0,0)
    xor_anim = False

    try:
        filesize = os.path.getsize(filename)
        iff_file = open(filename,'rb')
        iff_file.seek(12)
        form_name, form_len = read_form(iff_file)
        chunk = Chunk(iff_file)

        while chunk:
            #print(form_name + ": " + chunk.getname().decode(encoding='utf-8'))
            if chunk.getname() == b'FORM':
                iff_file.seek(-8,1) # seek before FORM header
                form_name, form_len = read_form(iff_file)
            elif chunk.getname() == b'CRNG':
                #create color range from chunk
                crng_bytes = chunk.read()
                (pad, rate, flags, low, high) = unpack(">HHHBB", crng_bytes)
                if len(cranges) < 6:
                    cranges.append(colorrange(rate,flags,low,high))
            elif chunk.getname() == b'CCRT':
                #Graphicraft color range
                ccrt_bytes = chunk.read()
                (dir, low, high, sec, micro, pad) = unpack(">hBBiih", ccrt_bytes)
                flags = 1
                if dir > 0:
                    flags |= 2
                cranges.append(colorrange(273067//(micro//1000+sec*1000),flags,low,high))
            elif chunk.getname() == b'CAMG':
                #Amiga graphics mode
                camg_bytes = chunk.read()
                display_mode = unpack(">I", camg_bytes)[0]
                if display_mode & config.MODE_HAM:
                    raise Exception("HAM mode not supported")
            elif chunk.getname() == b'GRAB':
                #brush specific chunk
                grab_bytes = chunk.read()
                xor_anim = True
            elif chunk.getname() == b'DPAN':
                #Deluxe Paint specific chunk
                dpan_bytes = chunk.read()
                (dpan_version, dpan_numframes, dpan_global_fps, d1,d2,d3) = unpack(">HHBBBB", dpan_bytes)
                #print(f"{(dpan_version, dpan_numframes, dpan_global_fps, d1,d2,d3)=}")
                if dpan_version < 3:
                    dpan_global_fps = 0
                if dpan_global_fps > 0:
                    dpan_global_delay = 60 // dpan_global_fps
            elif chunk.getname() == b'BMHD':
                #bitmap header
                bmhd_bytes = chunk.read()
                (w,h,x,y,nPlanes,masking,compression,pad1,transparentColor,xAspect,yAspect,pageWidth,pageHeight) = unpack(">HHhhBBBBHBBhh", bmhd_bytes)
                config.pal = config.pal[0:1<<nPlanes]
                if masking == 2:
                    config.bgcolor = transparentColor
            elif chunk.getname() == b'CMAP':
                #color map header
                num_CMAP += 1
                is_pal_key = True
                cmap_bytes = chunk.read()
                ncol = len(cmap_bytes)//3
                while len(config.pal) < ncol:
                    config.pal.append((0,0,0))
                for i in range(ncol):
                    config.pal[i] = unpack(">BBB", cmap_bytes[i*3:(i+1)*3])
                config.color_depth = config.guess_color_depth(config.pal)
                config.truepal = config.quantize_palette(config.pal, config.color_depth)
                config.pal = config.unique_palette(config.truepal)
                config.loadpal = list(config.pal)
            elif chunk.getname() == b'BODY':
                #bitmap (interleaved)
                body_bytes = chunk.read()
                if ifftype == "ANIM":
                    pic = pygame.Surface((w2b(w)*8, h),0, depth=8)
                    surf_array = pygame.surfarray.pixels2d(pic)  # Create an array from the surface.
                    decode_ilbm_body(body_bytes, compression, nPlanes, surf_array)
                    surf_array = None
                if display_mode > 0 and display_mode & config.MODE_EXTRA_HALFBRIGHT:
                    for i in range(32):
                        config.pal[i+32] = (config.pal[i][0]//2, config.pal[i][1]//2, config.pal[i][2]//2)

                pic.set_palette(config.pal)
                config.anim.curr_frame = 1
                config.anim.num_frames = 1
                if anim_reltime == 0:
                    anim_reltime = dpan_global_delay
                config.anim.frame = [Frame(pic, pal=config.pal, is_pal_key=True, delay=anim_reltime)]
                is_pal_key = False
            elif chunk.getname() == b'ANHD':
                #animation header
                anhd_bytes = chunk.read()
                (anim_mode, anim_mask, anim_w, anim_h, anim_x, anim_y, anim_abstime, anim_reltime, anim_interleave, anim_pad0, anim_bits, anim_pad8a, anim_pad8b) = unpack(">BBHHhhLLBBLQQ", anhd_bytes)
                #print(f"{anim_reltime=} {anim_abstime=}")
                if anim_abstime == 0 and dpan_global_delay != 0:
                    anim_reltime = dpan_global_delay
                if anim_bits & 0x02:
                    xor_anim = True
            elif chunk.getname() == b'DLTA':
                #Read in column pointers
                dlta_bytes = chunk.read()
                (p0,p1,p2,p3,p4,p5,p6,p7,p8,p9,p10,p11,p12,p13,p14,p15) = unpack(">LLLLLLLLLLLLLLLL", dlta_bytes[:64])
                pdelta = (p0,p1,p2,p3,p4,p5,p6,p7,p8,p9,p10,p11,p12,p13,p14,p15)
                #print(pdelta)
                if anim_mode == 5:
                    if config.anim.num_frames == 1:
                        config.anim.frame.append(Frame(pic.copy()))
                    else:
                        if anim_interleave == 0:
                            bframes = 2
                        else:
                            bframes = anim_interleave
                        config.anim.frame.append(config.anim.frame[config.anim.num_frames-bframes].copy())
                    if anim_reltime == 0:
                        anim_reltime = dpan_global_delay
                    config.anim.frame[-1].delay = anim_reltime
                    config.anim.frame[-1].pal = list(config.pal)
                    config.anim.frame[-1].truepal = list(config.truepal)
                    config.anim.frame[-1].loadpal = list(config.loadpal)
                    config.anim.frame[-1].is_pal_key = is_pal_key
                    config.anim.num_frames += 1
                    is_pal_key = False

                    #convert working frame to planes
                    surf_array = pygame.surfarray.pixels2d(config.anim.frame[-1].image)
                    #Convert image to height x depth x width array
                    planes = c2p(surf_array)
                    #print(f"{planes.shape=}")
                    ph, pd, pw = planes.shape

                    #print(f"{config.anim.num_frames=}")
                    for pli in range(len(pdelta)-1):
                        if pli > 7:
                            break
                        if pdelta[pli] == 0:
                            continue
                        #print(f"{pli=}")
                        p = pdelta[pli]
                        pn = pdelta[pli+1]
                        if pn == 0:
                            pn = len(dlta_bytes)
                        colno = 0
                        while p < pn and p < len(dlta_bytes) and colno < pw:
                            opcount = dlta_bytes[p]
                            #print(f"{colno=} {opcount=}")
                            p += 1
                            pp = 0
                            while opcount:
                                #Unique
                                if dlta_bytes[p] & 0x80:
                                    count = dlta_bytes[p] & 0x7f
                                    p+=1
                                    if p >= len(dlta_bytes):
                                        break
                                    if p+count >= len(dlta_bytes):
                                        count = len(dlta_bytes)-p
                                    #print(f"{p:5d}: {pp:5d} uniq {count=} {dlta_bytes[p:p+count]=}")
                                    if xor_anim:
                                        planes[pp:pp+count, pli, colno] ^= np.array(list(dlta_bytes[p:p+count]), dtype='uint8')
                                    else:
                                        planes[pp:pp+count, pli, colno] = list(dlta_bytes[p:p+count])
                                    p += count
                                    pp += count
                                #Skip
                                elif dlta_bytes[p] != 0:
                                    count = dlta_bytes[p]
                                    #print(f"{p:5d}: {pp:5d} skip {count=}")
                                    pp += count
                                    p+=1
                                #Same
                                else:
                                    p+=1
                                    if p >= len(dlta_bytes):
                                        break
                                    count = dlta_bytes[p]
                                    p+=1
                                    if p >= len(dlta_bytes):
                                        break
                                    value = dlta_bytes[p]
                                    #print(f"{p:5d}: {pp:5d} same {count=} {value=}")
                                    if xor_anim:
                                        planes[pp:pp+count, pli, colno] ^= value
                                    else:
                                        planes[pp:pp+count, pli, colno] = value
                                    pp += count
                                    p+=1
                                opcount -= 1
                            colno += 1

                    #Turn array back into image
                    p2c(planes, surf_array)
                    surf_array = None
                elif anim_mode == 7:
                    raise Exception(f"IFF ANIM mode {anim_mode} not supported")
                elif anim_mode == 8:
                    raise Exception(f"IFF ANIM mode {anim_mode} not supported")
                else:
                    raise Exception(f"IFF ANIM mode {anim_mode} not supported")
                if status_func != None:
                    status_func(iff_file.tell() / filesize)
            else:
                chunk.skip()
            chunk = Chunk(iff_file)
    except EOFError:
        pass

    if display_mode >= 0 and display_mode & config.MONITOR_ID_MASK == 0:
        display_mode |= config.NTSC_MONITOR_ID
    config.display_mode = display_mode

    while len(cranges) < 6:
        cranges.append(colorrange(0,1,0,0))

    config.cranges = cranges

    if dpan_numframes > 0:
        #take frame 0 delay from looping frame to be trimmed
        if config.anim.num_frames - dpan_numframes == 2:
            config.anim.frame[0].delay = config.anim.frame[-2].delay
        
        #trim final frames of looping animation
        while config.anim.num_frames > dpan_numframes:
            del config.anim.frame[-1]
            config.anim.num_frames -= 1

    config.anim.global_palette = (num_CMAP == 1)
    config.pal = config.anim.frame[0].pal

    #crop image to actual bitmap size
    if w != w2b(w)*8:
        newpic = pygame.Surface((w, h), 0, pic)
        newpic.set_palette(config.pal)
        newpic.blit(pic, (0,0))
        pic = newpic

        #crop anim images to actual bitmap size
        for i in range(config.anim.num_frames):
            pic2 = config.anim.frame[i].image
            newpic = pygame.Surface((w, h), 0, pic2)
            newpic.set_palette(pic2.get_palette())
            newpic.blit(pic2, (0,0))
            config.anim.frame[i].image = newpic

    return pic

def pal_power_2(palin):
    ncol = len(palin)
    #Copy palette to avoid tuple that we can't append to
    pal = []
    for color in palin:
        r,g,b = color
        pal.append((r,g,b))

    #Get default palette to append to end
    defpal = config.get_default_palette(256)

    #Add colors to bring count up to a power of 2
    while ncol < 2 or (math.ceil(math.log2(ncol)) != math.floor(math.log2(ncol))):
        pal.append(defpal[len(pal)])
        ncol += 1

    return pal

def load_pygame_pic(filename, config, status_func=None, force_pal=None):
    config.cranges = []
    pic = pygame.image.load(filename)
    if force_pal != None:
        pic = pic.convert() #convert to high color to change palette
    if pic.get_bitsize() > 8:
        if force_pal != None:
            config.pal = list(force_pal)
        else:
            config.pal = get_truecolor_palette(pic.convert(), 256)
            config.pal = pal_power_2(config.pal)
        pic = convert8(pic, config.pal, status_func=status_func)
    else:
        #Clone bitmap and blit back so colors can be added to palette
        newpic = pygame.Surface(pic.get_size(), 0, pic)
        if force_pal != None:
            config.pal = list(force_pal)
        else:
            config.pal = pal_power_2(pic.get_palette())
        pic.set_palette(config.pal)
        newpic.set_palette(config.pal)
        newpic.blit(pic,(0,0))
        pic = newpic
 
    config.color_depth = config.guess_color_depth(config.pal)

    iffinfo_file = re.sub(r"\.[^.]+$", ".iffinfo", filename)
    if pic_type(iffinfo_file) == "ILBM":
        load_iff(iffinfo_file, config, "ILBM", pic)
    else:
        config.display_mode = -1

    pal = config.quantize_palette(config.pal, config.color_depth)
    upal = config.unique_palette(pal)
    config.pal = list(upal)
    config.loadpal = list(upal)
    config.truepal = list(pal)
    pic.set_palette(config.pal)

    while len(config.cranges) < 6:
        config.cranges.append(colorrange(0,1,0,0))

    return pic


def _png_bytes(surface, palette=None, transparent_index=None):
    """Encode a Surface as an 8-bit indexed PNG (used by ORA archives)."""
    return surface_png_bytes(surface, palette=palette,
                             transparent_index=transparent_index)

def _surface_from_png(data, pal, index_aligned=False):
    # Read simple indexed PNGs directly: pygame's 8-bit blit maps colors
    # through the palette, which collapses duplicate palette entries (used by
    # color-cycled "animations") into the first matching index.
    decoded = decode_indexed_png(data)
    if decoded is not None:
        if pal is None or index_aligned:
            out_pal = pal if pal is not None else decoded.palette
        elif decoded.palette == pal:
            out_pal = decoded.palette
        else:
            out_pal = None  # let pygame remap foreign palettes by color
        if out_pal is not None:
            img = pygame.image.frombytes(decoded.indices,
                                         (decoded.width, decoded.height), "P")
            img.set_palette(out_pal)
            return img

    img = pygame.image.load(io.BytesIO(data), "layer.png")
    if img.get_bytesize() == 1:
        if pal is not None:
            imgpal = img.get_palette()
            current = [tuple(c) for c in imgpal] if imgpal is not None else None
            if current != pal:
                tmp = pygame.Surface(img.get_size(), 0, 8)
                tmp.set_palette(pal)
                tmp.fill(0)  # index 0 is transparent; skipped colorkey pixels
                tmp.blit(img, (0, 0))
                img = tmp
        return img

    # RGB(A) PNG: map to the indexed palette, keeping fully transparent
    # pixels on index 0.
    rgba = pygame.Surface(img.get_size(), pygame.SRCALPHA)
    rgba.blit(img, (0, 0))
    alpha = pygame.surfarray.array_alpha(rgba)
    rgb = pygame.Surface(img.get_size(), 0)
    rgb.blit(img, (0, 0))
    out = convert8(rgb, pal if pal is not None else config.pal)
    if alpha is not None:
        arr = pygame.surfarray.pixels2d(out)
        try:
            arr[alpha == 0] = 0
        finally:
            del arr
    out.set_palette(pal if pal is not None else config.pal)
    return out

def _truecolor_surface_from_png(data):
    """Decode a reference layer as a 24-bit truecolor surface.

    References are tracing images, not picture data, so they must never be
    palette-converted.  Indexed PNGs written by older versions are promoted.
    """
    img = pygame.image.load(io.BytesIO(data), "layer.png")
    if img.get_bytesize() == 1:
        rgb = pygame.Surface(img.get_size(), 0)
        rgb.blit(img, (0, 0))
        img = rgb
    if img.get_flags() & pygame.SRCALPHA:
        # Keep the 24-bit contract; the layer opacity is stored separately.
        rgb = pygame.Surface(img.get_size(), 0)
        rgb.blit(img, (0, 0))
        img = rgb
    return img

def _ora_layer_list_from_stack(stack):
    """Return (name, layer) pairs for a stack, bottom layer first."""
    layers = []
    if stack is None:
        return layers
    for name in stack.names():
        layer = stack.get(name)
        if layer is None or layer.kind == "stencil":
            continue
        if not isinstance(layer.image, pygame.Surface):
            continue
        layers.append((name, layer))
    return layers

def _ora_layer_list(config):
    return _ora_layer_list_from_stack(config.layers)

def _frame_ora_layers(frame):
    """Return the picture layers of one animation frame, bottom first."""
    layers = _ora_layer_list_from_stack(getattr(frame, "layers", None))
    if not layers:
        image = getattr(frame, "image", None)
        if isinstance(image, pygame.Surface):
            layers = [("canvas", Layer(image, priority=1, kind="canvas"))]
    return layers

def _frame_truepal(frame):
    pal = getattr(frame, "truepal", None)
    if not pal:
        pal = getattr(frame, "pal", None)
    return list(pal) if pal else None

def _ora_layer_png_bytes(layer, truepal):
    if _is_reference_layer(layer):
        # Reference images stay 24-bit and keep the layer opacity in
        # stack.xml; they are not part of the indexed picture.
        return _truecolor_png_bytes(layer.image)
    # The PNG carries the frame's exact palette so it is self-describing.
    # Index 0 is transparent on every PyDPainter layer.
    return _png_bytes(layer.image, palette=truepal,
                      transparent_index=getattr(layer, "transparent_index", 0))

def _ora_thumbnail_bytes(merged, max_size=256):
    """Encode a small preview PNG for the ORA Thumbnails folder."""
    w, h = merged.get_size()
    longest = max(w, h)
    if longest > max_size:
        scale = max_size / longest
        size = (max(1, int(round(w * scale))), max(1, int(round(h * scale))))
        thumb = merged
        if thumb.get_bytesize() == 1:
            # smoothscale only accepts 24/32-bit surfaces.
            rgb = pygame.Surface(thumb.get_size(), 0)
            rgb.blit(thumb, (0, 0))
            thumb = rgb
        thumb = pygame.transform.smoothscale(thumb, size)
    else:
        thumb = merged
    if thumb.get_bytesize() == 1:
        return _png_bytes(thumb)
    return _truecolor_png_bytes(thumb)

def _flattened_frame(frame, config, size):
    stack = getattr(frame, "layers", None)
    if stack is not None and hasattr(stack, "get_flattened"):
        pic = stack.get_flattened(exclude=["R"])
        if pic is not None:
            return pic
    pic = getattr(frame, "image", None)
    if pic is None:
        pic = pygame.Surface(size, 0, 8)
        pic.set_palette(config.pal)
        pic.fill(0)
    return pic

def save_ora_animation(filename, config, status_func=None):
    """Save an animation as an OpenRaster file with one group per frame.

    Each frame is an isolated nested <stack> containing that frame's layers.
    Frame 1 is written last (the bottom of the root stack) to match GIMP's
    animation convention.  Every frame group and layer keeps its real
    visibility so GIMP renders each frame while building the animation
    preview; PyDPainter specific animation metadata is stored in namespaced
    attributes.
    """
    pydns = "https://github.com/mriale/pydpainter"
    ET.register_namespace("pyd", pydns)

    anim = getattr(config, "anim", None)
    frames = list(getattr(anim, "frame", []) or [])
    if not frames:
        # Saving a single-frame document through the animation path should
        # still produce a valid (one group) ORA.
        image = getattr(config, "pixel_canvas", None)
        layers = getattr(config, "layers", None)
        frames = [libs.animation.Frame(image, delay=4, pal=list(config.pal),
                                       truepal=list(config.truepal), layers=layers)]
        anim = None

    num_frames = len(frames)
    try:
        current = int(getattr(anim, "curr_frame", 1))
    except (TypeError, ValueError):
        current = 1
    current = max(1, min(current, num_frames))

    w = getattr(config, "pixel_width", None)
    h = getattr(config, "pixel_height", None)
    if not w or not h:
        first = getattr(frames[current-1], "image", None)
        if first is not None:
            w, h = first.get_size()
        else:
            w, h = 1, 1
    w, h = int(w), int(h)

    fps = getattr(anim, "frame_rate", None)
    if fps is None:
        fps = 10
    try:
        fps = max(1, int(round(float(fps))))
    except (TypeError, ValueError):
        fps = 10
    # Record whether every frame really shares one palette.  The loader infers
    # palette keys from the per-frame palettes, so this flag must agree with
    # them rather than with a possibly stale in-memory animation setting.
    frame_palettes = [_frame_truepal(frame) for frame in frames]
    global_palette = all(pal == frame_palettes[0]
                         for pal in frame_palettes[1:])

    with zipfile.ZipFile(filename, "w", zipfile.ZIP_DEFLATED) as z:
        # The mimetype entry must be first and uncompressed.
        zi = zipfile.ZipInfo("mimetype")
        zi.compress_type = zipfile.ZIP_STORED
        z.writestr(zi, b"image/openraster")

        root = ET.Element("image", {
            "w": str(w), "h": str(h), "version": "0.0.6",
            "{%s}animation" % pydns: "1",
            "{%s}frame-count" % pydns: str(num_frames),
            "{%s}fps" % pydns: str(fps),
            "{%s}current-frame" % pydns: str(current),
            "{%s}global-palette" % pydns: "1" if global_palette else "0",
        })
        root_stack = ET.SubElement(root, "stack", {"name": "root"})

        written = set()
        merged = None

        # OpenRaster lists topmost children first, so write the last frame
        # first and frame 1 last: frame 1 ends up at the bottom, like GIMP.
        for frame_index in range(num_frames - 1, -1, -1):
            frame = frames[frame_index]
            is_current = (frame_index == current - 1)
            truepal = _frame_truepal(frame)
            try:
                delay = float(getattr(frame, "delay", 4))
            except (TypeError, ValueError):
                delay = 4.0
            delay_ms = max(1, int(round(1000.0 * delay / 60.0)))

            # Keep every frame group visible: GIMP turns these groups into
            # animation frames, and a hidden group becomes a blank frame.
            group = ET.SubElement(root_stack, "stack", {
                "name": f"Frame {frame_index + 1}",
                "visibility": "visible",
                "{%s}frame" % pydns: str(frame_index + 1),
                "{%s}delay-ms" % pydns: str(delay_ms),
            })

            layers = _frame_ora_layers(frame)
            # Inside a group the first layer is again the topmost one.
            for name, layer in reversed(layers):
                data = _ora_layer_png_bytes(layer, truepal)
                digest = hashlib.sha256(data).hexdigest()
                src = f"data/{digest}.png"
                if src not in written:
                    z.writestr(src, data)
                    written.add(src)

                visible = bool(getattr(layer, "visible", True))
                attrs = {
                    "name": name,
                    "src": src,
                    "x": "0", "y": "0",
                    # Use the layer's real visibility for every frame.  Hiding
                    # non-current frames made GIMP preview blank frames.
                    "visibility": "visible" if visible else "hidden",
                    "opacity": f"{getattr(layer, 'opacity', 255) / 255.0:.4f}",
                    "{%s}kind" % pydns: getattr(layer, "kind", "user"),
                    "{%s}indicator" % pydns: getattr(layer, "indicator", ""),
                    "{%s}visible" % pydns: "1" if visible else "0",
                }
                ET.SubElement(group, "layer", attrs)

            if is_current:
                merged = _flattened_frame(frame, config, (w, h))

            if status_func:
                status_func((num_frames - frame_index) / num_frames)

        if merged is None:
            merged = _flattened_frame(frames[current-1], config, (w, h))

        z.writestr("mergedimage.png", _png_bytes(merged))
        z.writestr("Thumbnails/thumbnail.png", _ora_thumbnail_bytes(merged))

        # Keep the IFF-style per-picture settings from the current frame.
        info = io.BytesIO()
        _write_iffinfo(info, config, include_palette=True)
        finish_iff(info, close=False)
        z.writestr("iffinfo", info.getvalue())

        z.writestr("stack.xml",
                   ET.tostring(root, encoding="UTF-8", xml_declaration=True))


def _is_reference_layer(layer):
    return layer.kind == "reference" or layer.indicator == "R"

def _truecolor_png_bytes(surface):
    """Encode a Surface as a 24-bit truecolor PNG (used for references)."""
    img = surface
    if img.get_bytesize() == 1:
        # Legacy indexed reference: promote it before saving so the ORA file
        # never stores the tracing image through the picture palette.
        rgb = pygame.Surface(img.get_size(), 0)
        rgb.blit(img, (0, 0))
        img = rgb
    if img.get_flags() & pygame.SRCALPHA:
        # Reference layers are 24-bit, so drop per-pixel alpha (the layer's
        # own opacity is preserved separately in stack.xml).
        rgb = pygame.Surface(img.get_size(), 0)
        rgb.blit(img, (0, 0))
        img = rgb
    out = io.BytesIO()
    pygame.image.save(img, out, "layer.png")
    return out.getvalue()

def save_ora(filename, config):
    layers = _ora_layer_list(config)
    merged = config.layers.get_flattened(exclude=["R"])
    w, h = config.pixel_width, config.pixel_height
    pydns = "https://github.com/mriale/pydpainter"
    ET.register_namespace("pyd", pydns)

    with zipfile.ZipFile(filename, "w", zipfile.ZIP_DEFLATED) as z:
        # The mimetype entry must be first and uncompressed.
        zi = zipfile.ZipInfo("mimetype")
        zi.compress_type = zipfile.ZIP_STORED
        z.writestr(zi, b"image/openraster")

        for i, (name, layer) in enumerate(layers):
            if _is_reference_layer(layer):
                # Reference images stay 24-bit and keep the layer opacity in
                # stack.xml; they are not part of the indexed merged image.
                z.writestr(f"data/layer{i}.png",
                           _truecolor_png_bytes(layer.image))
            else:
                # Index 0 is transparent on every PyDPainter layer.  Without a
                # tRNS chunk, PNG readers such as GIMP treat the layers as fully
                # opaque and only the topmost one is visible.
                z.writestr(f"data/layer{i}.png",
                           _png_bytes(layer.image,
                                      transparent_index=getattr(layer, "transparent_index", 0)))
        z.writestr("mergedimage.png", _png_bytes(merged))

        # Keep the IFF-style per-picture settings (palette size/color depth,
        # Amiga display mode, page size and color cycles) in a standard ILBM
        # "iffinfo" entry so an ORA round trip doesn't promote a 32-color
        # picture to 256 colors.
        info = io.BytesIO()
        _write_iffinfo(info, config, include_palette=True)
        finish_iff(info, close=False)
        z.writestr("iffinfo", info.getvalue())

        root = ET.Element("image", {
            "w": str(w), "h": str(h), "version": "0.0.1",
        })
        stack = ET.SubElement(root, "stack", {"name": "root"})
        # OpenRaster lists layers topmost first.
        for i in range(len(layers)-1, -1, -1):
            name, layer = layers[i]
            attrs = {
                "name": name,
                "src": f"data/layer{i}.png",
                "x": "0", "y": "0",
                "visibility": "visible" if layer.visible else "hidden",
                "opacity": f"{layer.opacity/255.0:.4f}",
            }
            attrs["{%s}kind" % pydns] = layer.kind
            attrs["{%s}indicator" % pydns] = layer.indicator
            ET.SubElement(stack, "layer", attrs)
        z.writestr("stack.xml",
                   ET.tostring(root, encoding="UTF-8", xml_declaration=True))

def _merge_keyed(dst, src):
    """Copy non-transparent pixels of an 8-bit surface onto another."""
    src_array = pygame.surfarray.array2d(src)
    dst_array = pygame.surfarray.pixels2d(dst)
    try:
        mask = src_array != 0
        dst_array[mask] = src_array[mask]
    finally:
        del dst_array

def _parse_iffinfo(data):
    """Read the metadata chunks written by _write_iffinfo()."""
    info = {
        "nplanes": None, "page": None, "display_mode": None,
        "cmap": None, "cranges": [], "color_depth": None,
        "num_colors": None,
    }
    f = io.BytesIO(data)
    f.seek(12)
    try:
        chunk = Chunk(f)
        while chunk:
            name = chunk.getname()
            payload = chunk.read()
            if name == b'BMHD':
                bmhd = unpack(">HHhhBBBBHBBhh", payload)
                info["nplanes"] = bmhd[4]
                info["page"] = (bmhd[11], bmhd[12])
            elif name == b'CMAP':
                info["cmap"] = [tuple(payload[i:i+3])
                                for i in range(0, len(payload) - 2, 3)]
            elif name == b'CAMG':
                info["display_mode"] = unpack(">I", payload)[0]
            elif name == b'CRNG':
                (pad, rate, flags, low, high) = unpack(">HHHBB", payload)
                if len(info["cranges"]) < 6:
                    info["cranges"].append(colorrange(rate, flags, low, high))
            elif name == b'PDPD' and payload[:4] == PDPD_MAGIC and len(payload) >= 10:
                (version, depth, num_colors) = unpack(">HHH", payload[4:10])
                info["color_depth"] = depth
                info["num_colors"] = num_colors
            chunk = Chunk(f)
    except (EOFError, StructError):
        # iffinfo is optional metadata; ignore a malformed or foreign entry.
        pass
    return info

def _ora_localname(tag):
    return tag.rsplit("}", 1)[-1]

def _decode_ora_frame_entries(z, names, node, pydns):
    """Decode the direct <layer> children of one animation frame group."""
    entries = []
    for child in list(node):
        if _ora_localname(child.tag) != "layer":
            continue
        src = child.get("src")
        if not src or src not in names:
            continue
        kind = child.get("{%s}kind" % pydns, "")
        indicator = child.get("{%s}indicator" % pydns, "")
        is_reference = kind == "reference" or indicator == "R"
        data = z.read(src)
        palette = None
        if is_reference:
            img = _truecolor_surface_from_png(data)
        else:
            decoded = decode_indexed_png(data)
            if decoded is not None:
                # Keep the exact per-frame palette from the PNG.  Duplicate
                # colors stay separate here; unique_palette() is applied later
                # for display, just like GIF loading does.
                palette = [tuple(c) for c in decoded.palette]
                img = pygame.image.frombytes(decoded.indices,
                                             (decoded.width, decoded.height), "P")
                img.set_palette(palette)
            else:
                img = _surface_from_png(data, None, index_aligned=False)
        visible_attr = child.get("{%s}visible" % pydns)
        if visible_attr is not None:
            visible = visible_attr not in ("0", "false", "False")
        else:
            visible = child.get("visibility", "visible") != "hidden"
        try:
            opacity = int(round(float(child.get("opacity", "1.0")) * 255))
        except (TypeError, ValueError):
            opacity = 255
        entries.append({
            "name": child.get("name") or "layer",
            "image": img,
            "visible": visible,
            "opacity": max(0, min(255, opacity)),
            "kind": kind,
            "indicator": indicator,
            "palette": palette,
        })
    return entries

def _frame_palette_from_entries(entries, fallback):
    for entry in entries:
        if entry.get("palette"):
            return list(entry["palette"])
    return list(fallback) if fallback else []

def _ora_build_frame_stack(entries, config, upal, w, h):
    """Build one frame's LayerStack from its XML entries.

    ``entries`` are in XML order (topmost first).  The frame own layers are
    kept separate from every other frame's stack.
    """
    bottom_up = list(reversed(entries))
    has_kinds = any(entry["kind"] for entry in entries)

    canvas_entry = None
    background_entries = []
    users = []
    if has_kinds:
        for entry in bottom_up:
            if entry["kind"] == "canvas" and canvas_entry is None:
                canvas_entry = entry
            elif entry["kind"] in ("background", "reference") or \
                    entry["indicator"] == "R":
                background_entries.append(entry)
            else:
                users.append(entry)
    elif bottom_up:
        canvas_entry = bottom_up[0]
        users = bottom_up[1:]

    # Reserve the slot names so a user layer can never displace the canvas,
    # the single background/reference slot or the stencil pseudo-layer.
    used = {"background", "fg"}

    def unique_name(name):
        name = name or "layer"
        while name in used:
            name += "_"
        used.add(name)
        return name

    stack = LayerStack(indicatorx=getattr(config, "LAYER_INDICATORX", 0))
    stack.config = config

    if canvas_entry is None:
        canvas_image = pygame.Surface((w, h), 0, 8)
        canvas_image.set_palette(upal)
        canvas_image.fill(0)
        canvas_visible = True
        canvas_opacity = 255
        canvas_indicator = ""
    else:
        canvas_image = canvas_entry["image"]
        canvas_visible = canvas_entry["visible"]
        canvas_opacity = canvas_entry["opacity"]
        canvas_indicator = canvas_entry["indicator"]
    stack.set("canvas", canvas_image, priority=1, visible=canvas_visible,
              opacity=canvas_opacity, kind="canvas",
              indicator=canvas_indicator)
    used.add("canvas")

    # Background/reference lives in slot 0.  Only one is supported by the
    # layer panel; any extra references have no slot and are skipped.
    for entry in background_entries:
        if stack.has_key("background"):
            continue
        bg_kind = entry["kind"] or "background"
        bg_indicator = entry["indicator"]
        if not bg_indicator:
            bg_indicator = "R" if bg_kind == "reference" else "B"
        stack.set("background", entry["image"], priority=0,
                  visible=entry["visible"], opacity=entry["opacity"],
                  kind=bg_kind, indicator=bg_indicator)

    slot = 2
    top_user = None
    for entry in users:
        if slot > 9:
            # The panel only has eight user slots; keep the picture intact
            # by merging any extra layers onto the topmost user layer.
            if entry["kind"] == "reference" or entry["indicator"] == "R":
                continue
            if top_user is None:
                top_user = canvas_image
            _merge_keyed(top_user, entry["image"])
            continue
        name = unique_name(entry["name"])
        stack.set(name, entry["image"], priority=slot,
                  visible=entry["visible"], opacity=entry["opacity"],
                  kind=entry["kind"] or "user",
                  indicator=entry["indicator"])
        top_user = entry["image"]
        slot += 1

    stack.current_layer_name = "canvas"
    return stack

def _pending_from_stack(stack):
    """Convert a frame stack into the pending list used by bootstrap_layers."""
    pending = []
    for name in stack.names():
        layer = stack.get(name)
        if layer is None or not isinstance(layer.image, pygame.Surface):
            continue
        if layer.kind == "stencil":
            continue
        pending.append({
            "name": name,
            "image": layer.image,
            "priority": layer.priority,
            "visible": layer.visible,
            "opacity": layer.opacity,
            "kind": layer.kind,
            "indicator": layer.indicator,
        })
    return pending

def _load_ora_animation(z, names, root, config, pydns, iffinfo, merged, pal, w, h):
    """Load an ORA that carries PyDPainter animation metadata."""
    root_stack = None
    for child in list(root):
        if _ora_localname(child.tag) == "stack":
            root_stack = child
            break
    if root_stack is None:
        raise Exception("OpenRaster animation contains no stack")

    frame_nodes = [child for child in list(root_stack)
                   if _ora_localname(child.tag) == "stack" and
                   child.get("{%s}frame" % pydns) is not None]
    if not frame_nodes:
        raise Exception("OpenRaster animation contains no frames")

    def frame_number(node):
        try:
            return int(node.get("{%s}frame" % pydns))
        except (TypeError, ValueError):
            return 0

    # Group children are stored topmost first; sorting by the frame index
    # gives frame 1 first, i.e. bottom to top.
    frame_nodes = sorted(frame_nodes, key=frame_number)

    def meta(name, default):
        key = "{%s}%s" % (pydns, name)
        value = root.get(key)
        if value is None:
            value = root_stack.get(key)
        return default if value is None else value

    frames = []
    previous_palette = None
    for index, node in enumerate(frame_nodes):
        entries = _decode_ora_frame_entries(z, names, node, pydns)
        if not entries:
            continue
        truepal = _frame_palette_from_entries(entries, pal or config.pal)
        if not truepal:
            truepal = list(config.pal)
        upal = config.unique_palette(truepal) if hasattr(config, "unique_palette") \
            else list(truepal)

        # Align every indexed layer with the display palette for this frame,
        # exactly as the ordinary ORA loader does.
        for entry in entries:
            if entry["image"].get_bytesize() == 1:
                entry["image"].set_palette(upal)

        stack = _ora_build_frame_stack(entries, config, upal, w, h)
        canvas = stack.get("canvas")
        frame_image = canvas.image if canvas is not None else None

        is_pal_key = (index == 0) or (truepal != previous_palette)
        previous_palette = truepal

        try:
            delay_ms = int(node.get("{%s}delay-ms" % pydns, "67"))
        except (TypeError, ValueError):
            delay_ms = 67
        delay = max(1, int(round(delay_ms * 60.0 / 1000.0)))

        frame = libs.animation.Frame(frame_image, delay=delay, pal=upal,
                                     truepal=truepal, is_pal_key=is_pal_key,
                                     layers=stack)
        frame.loadpal = list(upal)
        frames.append(frame)

    if not frames:
        raise Exception("OpenRaster animation contains no layers")

    fps = 10
    try:
        fps = max(1, int(round(float(meta("fps", "10")))))
    except (TypeError, ValueError):
        fps = 10
    current = 1
    try:
        current = int(meta("current-frame", "1"))
    except (TypeError, ValueError):
        current = 1
    current = max(1, min(current, len(frames)))

    anim = libs.animation.Animation()
    anim.frame = frames
    anim.num_frames = len(frames)
    anim.curr_frame = current
    anim.frame_rate = fps
    # A "global" palette means every frame shares the same palette, i.e. only
    # the first frame is a palette key.
    anim.global_palette = (sum(1 for f in frames if f.is_pal_key) == 1)
    config.anim = anim
    anim.update_menu_state()

    current_frame = frames[current - 1]
    config.pal = list(current_frame.pal)
    config.truepal = list(current_frame.truepal)
    config.loadpal = list(current_frame.pal)
    if hasattr(config, "backuppal"):
        config.backuppal = list(current_frame.pal)

    # Restore the current frame's full layer stack through the normal ORA
    # pending-layer path, so initialize_surfaces() rebuilds it instead of
    # replacing it with a single canvas.
    config.pending_ora_layers = _pending_from_stack(current_frame.layers)

    if iffinfo is not None:
        if iffinfo["color_depth"] is not None:
            config.color_depth = iffinfo["color_depth"]
        elif hasattr(config, "guess_color_depth"):
            config.color_depth = config.guess_color_depth(config.truepal)
        if iffinfo["num_colors"] is not None:
            config.NUM_COLORS = iffinfo["num_colors"]
        if iffinfo["display_mode"] is not None:
            config.display_mode = iffinfo["display_mode"]
        if iffinfo["page"] is not None:
            config.screen_width, config.screen_height = iffinfo["page"]
        cranges = list(iffinfo["cranges"])
        while len(cranges) < 6:
            cranges.append(colorrange(0, 1, 0, 0))
        config.cranges = cranges
        config.ora_iffinfo_loaded = True
    else:
        config.ora_iffinfo_loaded = False

    if merged is None:
        merged = current_frame.layers.get_flattened(exclude=["R"])
    merged.set_palette(current_frame.pal)
    return merged

def load_ora(filename, config):
    pydns = "https://github.com/mriale/pydpainter"
    merged = None
    pal = None
    entries = []
    iffinfo = None
    num_colors = None
    with zipfile.ZipFile(filename) as z:
        names = set(z.namelist())
        if "stack.xml" not in names:
            raise Exception("Not an OpenRaster file")
        if "iffinfo" in names:
            iffinfo = _parse_iffinfo(z.read("iffinfo"))
            num_colors = iffinfo["num_colors"]
            if num_colors is None and iffinfo["nplanes"] is not None:
                num_colors = 1 << iffinfo["nplanes"]
            if iffinfo["cmap"] is not None:
                cmap = list(iffinfo["cmap"])
                if num_colors is not None:
                    cmap = (cmap + [(0,0,0)] * num_colors)[:num_colors]
                pal = cmap
        if "mergedimage.png" in names:
            merged = pygame.image.load(io.BytesIO(z.read("mergedimage.png")), "mergedimage.png")
            if merged.get_bytesize() == 1:
                p = merged.get_palette()
                if p is not None and pal is None:
                    pal = [tuple(c) for c in p]

        root = ET.fromstring(z.read("stack.xml"))
        w = int(root.get("w") or config.pixel_width)
        h = int(root.get("h") or config.pixel_height)
        marker = root.get("{%s}animation" % pydns)
        if marker is None:
            # Older animation files may carry the marker on the root stack.
            for child in list(root):
                if _ora_localname(child.tag) == "stack" and \
                   child.get("{%s}animation" % pydns):
                    marker = child.get("{%s}animation" % pydns)
                    break
        if marker:
            # Frames are constructed through the animation module's Frame
            # class, so make sure it sees the same configuration object.
            if libs.animation.config is None:
                libs.animation.animation_set_config(config)
            return _load_ora_animation(z, names, root, config, pydns,
                                       iffinfo, merged, pal, w, h)
        for node in root.iter():
            if node.tag.rsplit("}", 1)[-1] != "layer":
                continue
            src = node.get("src")
            if not src or src not in names:
                continue
            kind = node.get("{%s}kind" % pydns, "")
            indicator = node.get("{%s}indicator" % pydns, "")
            is_reference = kind == "reference" or indicator == "R"
            if is_reference:
                # A reference layer is a 24-bit tracing image and must not be
                # palette-converted when the file is loaded.
                img = _truecolor_surface_from_png(z.read(src))
            else:
                # Our iffinfo CMAP and the PNG indices share the same ordering,
                # even when the PNG's own PLTE has padded/nudged colors.
                index_aligned = iffinfo is not None and iffinfo["cmap"] is not None
                img = _surface_from_png(z.read(src), pal, index_aligned=index_aligned)
                if pal is None and img.get_bytesize() == 1:
                    p = img.get_palette()
                    if p is not None:
                        pal = [tuple(c) for c in p]
            entries.append({
                "name": node.get("name") or "layer",
                "image": img,
                "visible": node.get("visibility", "visible") != "hidden",
                "opacity": max(0, min(255, int(round(float(node.get("opacity", "1.0")) * 255)))),
                "kind": kind,
                "indicator": indicator,
            })

    if not entries:
        raise Exception("OpenRaster file contains no layers")
    if pal is None:
        pal = [tuple(c) for c in config.pal]
    if num_colors is not None:
        pal = (list(pal) + [(0,0,0)] * num_colors)[:num_colors]
    if hasattr(config, "unique_palette"):
        upal = config.unique_palette(pal)
    else:
        upal = list(pal)
    for entry in entries:
        if entry["image"].get_bytesize() == 1:
            entry["image"].set_palette(upal)

    bottom_up = list(reversed(entries))
    has_kinds = any(entry["kind"] for entry in entries)
    canvas_entry = None
    background_entry = None
    users = []
    if has_kinds:
        for entry in bottom_up:
            if entry["kind"] == "canvas" and canvas_entry is None:
                canvas_entry = entry
            elif (entry["kind"] in ("background", "reference") or
                  entry["indicator"] == "R") and background_entry is None:
                background_entry = entry
            else:
                users.append(entry)
    else:
        canvas_entry = bottom_up[0]
        users = bottom_up[1:]
    if canvas_entry is None and users:
        canvas_entry = users.pop(0)

    pending = []
    used = {"canvas", "background", "fg"}
    def unique_name(name):
        name = name or "layer"
        while name in used:
            name += "_"
        used.add(name)
        return name

    if canvas_entry is None:
        blank = pygame.Surface((w, h), 0, 8)
        blank.set_palette(upal)
        blank.fill(0)
        canvas_entry = {"name": "canvas", "image": blank, "visible": True,
                        "opacity": 255, "kind": "canvas", "indicator": ""}
    pending.append({
        "name": "canvas", "image": canvas_entry["image"], "priority": 1,
        "visible": canvas_entry["visible"], "opacity": canvas_entry["opacity"],
        "kind": "canvas", "indicator": canvas_entry["indicator"],
    })
    if background_entry is not None:
        bg_kind = background_entry["kind"] or "background"
        bg_indicator = background_entry["indicator"]
        if not bg_indicator:
            bg_indicator = "R" if bg_kind == "reference" else "B"
        pending.append({
            "name": "background", "image": background_entry["image"],
            "priority": 0, "visible": background_entry["visible"],
            "opacity": background_entry["opacity"], "kind": bg_kind,
            "indicator": bg_indicator,
        })

    slot = 2
    top_user = None
    for entry in users:
        if slot > 9:
            # The panel only has eight user slots; keep the picture intact
            # by merging any extra layers onto the topmost user layer.
            if entry["kind"] == "reference" or entry["indicator"] == "R":
                # A second reference has no slot; it is not picture data, so
                # it cannot be merged into the indexed layer.
                continue
            if top_user is None:
                top_user = pending[0]["image"]
            _merge_keyed(top_user, entry["image"])
            continue
        name = unique_name(entry["name"])
        pending.append({
            "name": name, "image": entry["image"], "priority": slot,
            "visible": entry["visible"], "opacity": entry["opacity"],
            "kind": entry["kind"] or "user", "indicator": entry["indicator"],
        })
        top_user = entry["image"]
        slot += 1

    if merged is None:
        merged = pygame.Surface((w, h), 0, 8)
        merged.set_palette(upal)
        for entry in bottom_up:
            # Reference layers are truecolor tracing images and are never part
            # of the indexed picture.
            if entry["kind"] == "reference" or entry["indicator"] == "R":
                continue
            _merge_keyed(merged, entry["image"])
    else:
        merged.set_palette(upal)

    config.pal = list(upal)
    config.truepal = list(pal)
    config.loadpal = list(upal)
    config.backuppal = list(upal)
    config.pending_ora_layers = pending

    if iffinfo is not None:
        if iffinfo["color_depth"] is not None:
            config.color_depth = iffinfo["color_depth"]
        elif hasattr(config, "guess_color_depth"):
            config.color_depth = config.guess_color_depth(pal)
        if num_colors is not None:
            config.NUM_COLORS = num_colors
        if iffinfo["display_mode"] is not None:
            config.display_mode = iffinfo["display_mode"]
        if iffinfo["page"] is not None:
            config.screen_width, config.screen_height = iffinfo["page"]
        cranges = list(iffinfo["cranges"])
        while len(cranges) < 6:
            cranges.append(colorrange(0,1,0,0))
        config.cranges = cranges
        config.ora_iffinfo_loaded = True
    else:
        config.ora_iffinfo_loaded = False
    return merged

def load_pic(filename_in, config, status_func=None, is_anim=False, cmd_load=False, import_frames=False, is_brush=False):
    filename = filename_in
    pic = config.pixel_canvas
    config.ora_iffinfo_loaded = False

    if config.anim.num_frames > 1:
        #Get rid of animation
        config.anim = libs.animation.Animation()

    #Check for series of numbered files
    seq_matches = re.findall(r'[^0-9]([0-9]{3,})\.[a-zA-Z]+$', filename)

    frameno = -1
    firstframe = -1
    maxframe = -1
    global_palette = None
    pictype = pic_type(filename)
    if import_frames:
        if len(seq_matches) == 1 and import_frames and pictype != "NONE":
            frameno = int(seq_matches[0])
            firstframe = frameno
            maxframe = firstframe+1
            #Find number of frames
            while os.path.exists(filename_in.replace(seq_matches[0], (len(seq_matches[0]) - len(str(maxframe))) * "0" + str(maxframe))):
                maxframe += 1
            maxframe -= 1

            #Ask whether to use a global palette or a local one
            palette_type = config.anim.ask_global_palette(maxframe-firstframe+1)
            if palette_type == 0: # global palette
                # grab global palette from a frame 1/3 of the way through the sequence
                palframe = ((maxframe - firstframe) // 3) + firstframe
                answer = config.anim.num_req(config.pixel_req_canvas, "Palette From Frame", "Frame", palframe)
                if answer == None:
                    return config.pixel_canvas
                else:
                    palframe = answer
                palfilename = filename_in.replace(seq_matches[0], (len(seq_matches[0]) - len(str(palframe))) * "0" + str(palframe))
                pic = load_pygame_pic(palfilename, config)
                global_palette = list(config.pal)
            elif palette_type == 1: # local palette
                pass
            else: # cancel
                return config.pixel_canvas
        else:
            raise Exception("Load error")
    elif not cmd_load and ((is_anim and not pictype in ["ANIM", "GIF", "ORA"]) or (not is_anim and pictype == "ANIM")):
        raise Exception("Load error")

    while pictype != "NONE":
        if pictype in ["ILBM", "PBM"] and not import_frames:
            pic = load_iff(filename, config, pictype, is_brush=is_brush)
            config.pal = pal_power_2(config.pal)
            config.pal = config.quantize_palette(config.pal, config.color_depth)
            pic.set_palette(config.pal)
        elif pictype == "ANIM":
            pic = load_anim(filename, config, pictype, status_func=status_func)
            config.pal = pal_power_2(config.pal)
            config.pal = config.quantize_palette(config.pal, config.color_depth)
            pic.set_palette(config.pal)
        elif pictype == "GIF":
            num_CMAP = 0
            gif_status_func = status_func
            if import_frames:
                gif_status_func = None
                if status_func != None:
                    status_func(frameno / maxframe)
            gif = GIFParser(filename, status_func=gif_status_func)
            w = gif.header["width"]
            h = gif.header["height"]
            pic = pygame.Surface((w,h), 0, depth=8)
            if gif.frames[0]["local_palette"] != None:
                pal = gif.frames[0]["local_palette"]
            else:
                pal = gif.global_palette
            config.color_depth = config.guess_color_depth(pal)
            pal = config.quantize_palette(pal, config.color_depth)
            upal = config.unique_palette(pal)
            config.pal = list(upal)
            config.loadpal = list(upal)
            config.truepal = list(pal)
            pic.set_palette(config.pal)
            surf_array = pygame.surfarray.pixels2d(pic)
            surf_array[:] = gif.frames[0]["image_data"][:]
            surf_array = None
            if len(gif.frames) > 1:
                config.anim.frame = [Frame(pic, delay=int(round(gif.frames[0]["delay_time"]*60/100)), pal=config.pal, is_pal_key=True)]
            for i in range(1,len(gif.frames)):
                dx = gif.frames[i]["image_left_position"]
                dy = gif.frames[i]["image_top_position"]
                dw = gif.frames[i]["image_width"]
                dh = gif.frames[i]["image_height"]
                dm = gif.frames[i]["disposal_method"]
                is_trans = gif.frames[i]["transparency"]
                trans_color = gif.frames[i]["transparent_color_index"]

                diffpic = pygame.Surface((dw,dh), 0, depth=8)
                if gif.frames[i]["local_palette"] != None:
                    pal = gif.frames[i]["local_palette"]
                    num_CMAP += 1
                else:
                    pal = gif.global_palette
                diffpic.set_palette(pal)
                surf_array = pygame.surfarray.pixels2d(diffpic)
                surf_array[:] = gif.frames[i]["image_data"][:]
                surf_array = None

                if dm in [0,1]:
                    # Overlay previous frame
                    framepic = pygame.Surface((w,h), 0, depth=8)
                    framepic.set_palette(pal)
                    framepic.blit(config.anim.frame[i-1].image, (0,0))
                    if is_trans:
                        diffpic.set_colorkey(trans_color)
                    framepic.blit(diffpic, (dx,dy))
                elif dm == 2:
                    # Set to BG color
                    framepic = pygame.Surface((w,h), 0, depth=8)
                    framepic.set_palette(pal)
                    framepic.fill(gif.header["background_color_index"])
                    if is_trans:
                        diffpic.set_colorkey(trans_color)
                    framepic.blit(diffpic, (dx,dy))
                elif dm == 3:
                    # Overlay first frame
                    framepic = pygame.Surface((w,h), 0, depth=8)
                    framepic.set_palette(pal)
                    framepic.blit(config.anim.frame[0].image, (0,0))
                    if is_trans:
                        diffpic.set_colorkey(trans_color)
                    framepic.blit(diffpic, (dx,dy))
                else:
                    # Don't overlay previous frame
                    framepic = diffpic
                delay = int(round(gif.frames[i]["delay_time"]*60/100))
                upal = config.unique_palette(pal)
                is_pal_key = False
                pal1 = pal
                if gif.frames[i-1]["local_palette"] != None:
                    pal0 = gif.frames[i-1]["local_palette"]
                else:
                    pal0 = gif.global_palette
                if pal0 != pal1:
                    is_pal_key = True
                config.anim.frame.append(Frame(framepic, delay=delay, pal=upal, truepal=pal, is_pal_key=is_pal_key))
            if len(gif.frames) > 1:
                config.anim.curr_frame = 1
                config.anim.num_frames = len(gif.frames)
                config.anim.global_palette = (num_CMAP <= 1)
            if "comment" in gif.frames[0]:
                if gif.frames[0]['comment'].startswith("PyDPainter options:"):
                    options = gif.frames[0]['comment'].split(":")
                    for option in options[1:]:
                        optkey,optval = option.split("=")
                        if optkey == "bgcolor":
                            config.bgcolor = int(optval)
            elif is_brush and gif.frames[0]["transparency"]:
                config.bgcolor = gif.frames[0]["transparent_color_index"]
            config.display_mode = -1
            config.cranges = []
            for _ in range(6):
                config.cranges.append(colorrange(0,1,0,0))
        elif pictype == "ORA":
            pic = load_ora(filename, config)
            if not is_brush:
                config.layers_loaded = True
        elif pictype != "NONE":
            pic = load_pygame_pic(filename, config, force_pal=global_palette)
            if status_func != None:
                status_func(frameno / maxframe)

        if frameno >= 0:
            if config.anim.num_frames == 1:
                if pictype == "GIF":
                    delay = gif.frames[0]["delay_time"]
                else:
                    delay = 4
                config.anim.frame = [Frame(pic, delay=delay, is_pal_key=True)]
            else:
                is_pal_key = True
                config.anim.frame.append(Frame(pic))
                if config.anim.frame[-1].pal == config.anim.frame[-2].pal:
                    is_pal_key = False
                config.anim.frame[-1].is_pal_key = is_pal_key

            frameno += 1
            config.anim.num_frames += 1
            filename = filename_in.replace(seq_matches[0], (len(seq_matches[0]) - len(str(frameno))) * "0" + str(frameno))
            pictype = pic_type(filename)
        else:
            pictype = "NONE"

    if frameno >= 0:
        # Find max number of colors in the frames
        num_colors = 0
        for frame in config.anim.frame:
            num_colors = max(len(frame.pal), num_colors)

        # Extend number of colors to max number of colors
        for frame in config.anim.frame:
            pal = None
            if num_colors != len(frame.pal):
                if num_colors > len(frame.pal):
                    # extend palette
                    pal = list(frame.truepal)
                    pal.extend([[0,0,0]]*(num_colors-len(pal)))
                upal = config.unique_palette(pal)
                frame.truepal = list(pal)
                frame.loadpal = list(pal)
                frame.pal = list(upal)
                frame.image.set_palette(upal)
        config.anim.curr_frame = 1
        config.anim.num_frames = len(config.anim.frame)
        pic = config.anim.frame[0].image
        config.pal = config.anim.frame[0].pal
        config.truepal = config.anim.frame[0].truepal
        if config.anim.pal_key_range(1) == [1,config.anim.num_frames]:
            config.anim.global_palette = True
        else:
            config.anim.global_palette = False

    if config.anim.num_frames > 1:
        # Add layers to all frames
        for i in range(len(config.anim.frame)):
            config.anim.frame[i].layers.set("canvas", config.anim.frame[i].image,
                                            priority=1, kind="canvas")

    # An ORA iffinfo entry already carries the exact color depth and palette;
    # re-guessing here would promote a 32-color picture back to 256 colors.
    if not getattr(config, "ora_iffinfo_loaded", False):
        config.color_depth = config.guess_color_depth(config.truepal)
        config.truepal = config.quantize_palette(config.truepal, config.color_depth)
        config.pal = config.quantize_palette(config.pal, config.color_depth)

    #Guess display mode
    if config.display_mode < 0 or config.display_info.get_id(config.display_mode) == None:
        sm = config.display_info.match_resolution(pic.get_width(), pic.get_height())
        if sm != None:
            config.display_mode = sm.mode_id
        elif pic.get_width() > 320 or pic.get_height() > 200:
            #Assume square pixel VGA
            config.display_mode = config.VGA_MONITOR_ID | config.MODE_HIRES | config.MODE_LACE
            config.scanlines = config.SCANLINES_OFF
        else:
            config.display_mode = config.NTSC_MONITOR_ID # Low Res 320x200

    config.loadpal = list(config.pal)

    return pic

#write an IFF chunk to a file
def write_chunk(f,name,data):
    f.write(name + pack(">I", len(data)) + data)
    #pad odd bytes
    if len(data) & 1 == 1:
        f.write(b'\0')

#update the FORM length; caller owns the stream unless close=True
def finish_iff(f, close=True):
    f.seek(0,2) # seek to end
    fsize = f.tell() - 8
    f.seek(4) # seek until after FORM
    f.write(pack(">I", fsize)) # write length into FORM
    if close:
        f.close()

#close IFF file and update length
def close_iff(f):
    finish_iff(f, close=True)

#PyDPainter-specific settings that aren't covered by BMHD/CAMG/CRNG
PDPD_MAGIC = b'PYDP'
PDPD_VERSION = 1

def _write_iffinfo(f, cfg, include_palette=False):
    """Write IFF metadata chunks used by .iffinfo sidecars and ORA files."""
    pal = list(getattr(cfg, "pal", None) or [])
    ncolors = len(pal)
    if ncolors < 2:
        ncolors = 256
    nplanes = max(1, min(8, int(round(math.log2(ncolors)))))
    ncolors = 1 << nplanes
    pixel_width = getattr(cfg, "pixel_width", 0)
    pixel_height = getattr(cfg, "pixel_height", 0)
    screen_width = getattr(cfg, "screen_width", pixel_width)
    screen_height = getattr(cfg, "screen_height", pixel_height)

    f.write(b'FORM\0\0\0\0ILBM')
    write_chunk(f, b'BMHD', pack(">HHhhBBBBHBBhh", \
        pixel_width, pixel_height, \
        0,0, \
        nplanes, \
        0, \
        0, \
        0, \
        0, \
        10, 11, \
        screen_width, screen_height
        ))

    if include_palette:
        # IFF stores the real colors, not the nudged copies in pal.
        pal_out = list(getattr(cfg, "truepal", None) or pal)[:ncolors]
        while len(pal_out) < ncolors:
            pal_out.append((0,0,0))
        cmap = b''.join(pack(">BBB", c[0], c[1], c[2]) for c in pal_out)
        write_chunk(f, b'CMAP', cmap)

    write_chunk(f, b'CAMG',
                pack(">I", getattr(cfg, "display_mode", -1) & 0xFFFFFFFF))

    for crange in getattr(cfg, "cranges", []):
        write_chunk(f, b'CRNG', pack(">HHHBB", 0, crange.rate,
                                    crange.get_flags(), crange.low, crange.high))

    if include_palette:
        write_chunk(f, b'PDPD', pack(">4sHHH", PDPD_MAGIC, PDPD_VERSION,
                   getattr(cfg, "color_depth", 256),
                   getattr(cfg, "NUM_COLORS", ncolors)))

#save color ranges to a sidecar
def save_iffinfo(filename):
    crngfile = re.sub(r"\.[^.]+$", ".iffinfo", filename)
    newfile = open(crngfile, 'wb')
    _write_iffinfo(newfile, config)
    close_iff(newfile)

#encode byterun1 ILBM encoding
def byterun_encode(inarray):
    #Byte run encoding for IFF files
    ia = np.asarray(inarray,dtype=np.uint8)
    n = len(ia)
    if n == 0: 
        return None

    y = np.array(ia[1:] != ia[:-1])     # pairwise unequal (string safe)
    i = np.append(np.where(y), n - 1)   # must include last element position
    z = np.diff(np.append(-1, i))       # run lengths
    vals = ia[i]

    oa = np.array([], dtype=np.uint8)
    #print(z)
    #print(vals)

    z = np.append(z,0)
    j = 0
    while j < len(z):
        #repeated values of 128 or more
        if z[j] >= 128:
            oa = np.append(oa,[129,vals[j]])
            z[j] -= 128
        #repeated values > 2 and < 128
        elif z[j] > 2:
            oa = np.append(oa,[256-z[j]+1,vals[j]])
            j += 1
        #copy values verbatim up to 127
        elif z[j] in [1,2]:
            copy_count = 0
            copy_bytes = np.array([], dtype=np.uint8)
            while j < len(z) and z[j] in [1,2] and copy_count+z[j] <= 127:
                copy_count += z[j]
                copy_bytes = np.append(copy_bytes,[vals[j]])
                if z[j] == 2:
                    copy_bytes = np.append(copy_bytes,[vals[j]])
                j += 1
            oa = np.append(oa,[copy_count-1])
            oa = np.append(oa,copy_bytes)
        else:
            j += 1
    oa = np.asarray(oa,dtype=np.uint8)
    return(oa)

#chunky to planar using numpy
def c2p(surf_array):
    w = len(surf_array)
    h = len(surf_array[0])
    pic = np.array(surf_array).transpose()
    bits = np.unpackbits(pic, axis=0)
    return np.packbits(bits).reshape(h,8,w2b(w))[:,::-1,:]

#save IFF file
def save_iff(filename, config, ifftype, bgcolor=-1):
    nPlanes = int(math.log(len(config.pal),2))
    newfile = open(filename, 'wb')
    newfile.write(b'FORM\0\0\0\0')
    if ifftype == "PBM":
        newfile.write(b'PBM ')
        nplanes = 8
        pal = list(config.truepal)
        defpal = config.get_default_palette(256)
        while len(pal) < 256:
            pal.append(defpal[len(pal)])
    else:
        newfile.write(b'ILBM')
        pal = config.truepal
 
    write_chunk(newfile, b'BMHD', pack(">HHhhBBBBHBBhh", \
        config.pixel_width, config.pixel_height, \
        0,0, \
        nPlanes, \
        2 if bgcolor>=0 else 0, \
        1, \
        0, \
        max(0, bgcolor), \
        10, 11, \
        config.screen_width, config.screen_height
        ))

    cmap_chunk = b''
    for col in pal:
        cmap_chunk += pack(">BBB", col[0], col[1], col[2])
    write_chunk(newfile, b'CMAP', cmap_chunk)

    write_chunk(newfile, b'CAMG', pack(">I", config.display_mode))

    for crange in config.cranges:
        write_chunk(newfile, b'CRNG', pack(">HHHBB", 0, crange.rate, crange.get_flags(), crange.low, crange.high))

    body = b''
    out_canvas = config.pixel_canvas
    w,h = out_canvas.get_size()
    if ifftype == "ILBM":
        if w != w2b(w):   # make sure width is divisible by 16
            out_canvas = pygame.Surface((w2b(w)*8, h),0, depth=8)
            out_canvas.set_palette(config.pal)
            out_canvas.blit(config.pixel_canvas, (0,0))
        surf_array = pygame.surfarray.pixels2d(out_canvas)  # Create an array from the surface.
        planes_out = c2p(surf_array)

        # write out bitplanes interleaved one line at a time
        for y in range(0,len(planes_out)):
            for p in range(0,nPlanes):
                body += byterun_encode(planes_out[y,p,:].flatten()).tobytes()
    elif ifftype == "PBM":
        if w & 1:
            we = w + 1   # make sure width is even
            out_canvas = pygame.Surface((we, h),0, depth=8)
            out_canvas.set_palette(config.pal)
            out_canvas.blit(config.pixel_canvas, (0,0))
        else:
            we = w       # width is already even
        surf_array = pygame.surfarray.pixels2d(out_canvas)  # Create an array from the surface.
        chunky_out = surf_array.transpose()

        # write out chunky bitmap one line at a time
        for y in range(0,len(chunky_out)):
            body += byterun_encode(chunky_out[y,:].flatten()).tobytes()

    write_chunk(newfile, b'BODY', body)

    close_iff(newfile)


def save_gif(filename, config, bgcolor=-1):
    header = {
        "width": config.pixel_width,
        "height": config.pixel_height,
        "global_num_colors": len(config.pal),
        "global_color_table": 1,
    }
    surf_array = pygame.surfarray.pixels2d(config.pixel_canvas)
    frame = {"local_palette": None,
             "image_data": surf_array,
    }

    if bgcolor >= 0:
        frame["transparency"] = True
        frame["transparent_color_index"] = bgcolor

    gif = GIFWriter(filename, header, config.truepal)
    gif.write_frame(frame)
    surf_array = None

#save picture
def save_pic(filename, config, overwrite=True, bgcolor=-1):
    if '.' not in filename:
        filename += ".iff"

    # Check if file exists
    if overwrite == False and os.path.isfile(filename):
        return False

    if len(filename) > 4 and filename[-4:].lower() == ".ora":
        save_ora(filename, config)
    elif (len(filename) > 4 and filename[-4:].lower() == ".iff") or \
         (len(filename) > 5 and filename[-5:].lower() == ".ilbm"):
        save_iff(filename, config, "ILBM", bgcolor=bgcolor)
    elif len(filename) > 4 and filename[-4:].lower() == ".lbm":
        save_iff(filename, config, "PBM", bgcolor=bgcolor)
    elif len(filename) > 4 and filename[-4:].lower() == ".gif":
        save_gif(filename, config, bgcolor=bgcolor)
    elif len(filename) > 4 and filename[-4:].lower() == ".png":
        save_indexed_png(filename, config.pixel_canvas)
    else:
        pygame.image.save(config.pixel_canvas, filename)

    return True

FORM_pos=[]
def start_FORM(f, name):
    f.write(b'FORM\0\0\0\0' + bytearray(name, 'utf-8'))
    FORM_pos.append(f.tell()-4) # add position to stack

def end_FORM(f):
    fsize = f.tell() - FORM_pos[-1]
    f.seek(FORM_pos[-1] - 4) # seek to the size after FORM
    f.write(pack(">I", fsize)) # write length into FORM
    f.seek(0,2) # seek to end
    FORM_pos.pop() # remove position from stack

def image16(image):
    out_image = image
    w,h = out_image.get_size()

    # adjust canvas width to be divisible by 16
    if w != w2b(w)*8:
        out_image = pygame.Surface((w2b(w)*8, h),0, depth=8)
        out_image.set_palette(image.get_palette())
        out_image.blit(image, (0,0))

    return out_image

def vsame(col_data, start):
    count = 1
    cdata = col_data[start]
    col = start+1
    while col < len(col_data) and col_data[col] == cdata:
        count += 1
        col += 1
    return count

def anim5_col_diff(diffmap, col_data):
    MSKIP, MUNIQ, MSAME = range(3)
    MAXRUN = 127
    opcount = 0
    ops = b''
    row = 0
    start_row = row
    mode = MSKIP
    same_val = 0
    #print(f"{diffmap=}")
    while row < len(col_data):
        #print(f"{row=}")
        if mode == MSKIP:
            if diffmap[row]:
                if row != start_row:
                    #write out skip op
                    #print("SKIP " + str(row-start_row))
                    ops += pack(">b", row-start_row)
                    opcount += 1
                #what op is next?
                start_row = row
                if vsame(col_data, row) > 3:
                    mode = MSAME
                    same_val = col_data[row]
                else:
                    mode = MUNIQ
            else:
                if row-start_row >= MAXRUN:
                    #write out skip op and continue
                    #print("SKIP " + str(MAXRUN))
                    ops += pack(">b", MAXRUN)
                    opcount += 1
                    start_row += MAXRUN
        if mode == MUNIQ:
            if diffmap[row]:
                if vsame(col_data, row) > 3:
                    #end uniq and write out uniq op
                    #print("UNIQ " + str(row-start_row))
                    ops += pack(">B", 128 + (row-start_row))
                    ops += bytes(col_data[start_row:row])
                    opcount += 1
                    #switch to same op
                    start_row = row
                    mode = MSAME
                    same_val = col_data[row]
                else:
                    if row-start_row >= MAXRUN:
                        #write out uniq op and continue
                        #print("UNIQ " + str(MAXRUN))
                        ops += pack(">B", 128 + MAXRUN)
                        ops += bytes(col_data[start_row:row])
                        opcount += 1
                        start_row += MAXRUN
            else:
                #write out uniq op
                #print("UNIQ " + str(row-start_row))
                ops += pack(">B", 128 + (row-start_row))
                ops += bytes(col_data[start_row:row])
                opcount += 1
                start_row = row
                mode = MSKIP
        if mode == MSAME:
            if same_val != col_data[row]:
                #write out same op
                #print("SAME " + str(row-start_row) + " " + str(same_val))
                ops += pack(">bbB", 0, row-start_row, same_val)
                opcount += 1
                #what op is next?
                start_row = row
                if diffmap[row]:
                    mode = MUNIQ
                else:
                    mode = MSKIP
            else:
                if row-start_row >= MAXRUN:
                    #write out same op and continue
                    #print("SAME " + str(row-start_row) + " " + str(same_val))
                    ops += pack(">bbB", 0, MAXRUN, same_val)
                    opcount += 1
                    start_row += MAXRUN
        row += 1
    # write out final op
    if mode == MUNIQ:
        #write out uniq op
        #print("UNIQ " + str(row-start_row))
        ops += pack(">B", 128 + (row-start_row))
        ops += bytes(col_data[start_row:row])
        opcount += 1
    elif mode == MSAME:
        #write out same op
        #print("SAME " + str(row-start_row) + " " + str(same_val))
        ops += pack(">bbB", 0, row-start_row, same_val)
        opcount += 1

    return (opcount, ops)

def anim5_plane_diff(plane0, plane1, anim_xor):
    pl_diff = b''
    # set up column counts
    ncol = len(plane0[0])
    opcount_sum = 0
    col = 0

    diffmap = (plane0 != plane1)
    #print(f"{diffmap=}")

    # diff a column at a time
    while col < ncol:
        #print(f"{col=}")
        opcount = 0
        ops = b''
        if np.all(diffmap[:,col] == False):
            # no diffs in column
            pass
        else:
            #diff one column
            if anim_xor:
                opcount, ops = anim5_col_diff(diffmap[:,col], plane0[:,col] ^ plane1[:,col])
            else:
                opcount, ops = anim5_col_diff(diffmap[:,col], plane1[:,col])
        pl_diff += pack(">B", opcount)
        pl_diff += ops
        opcount_sum += opcount
        col += 1
            
    if opcount_sum == 0:
        # no diffs in plane
        return b''
    else:
        return pl_diff

def save_iff_anim(filename, config, status_func=None, animbrush=False, transparent_color=-1):
    nPlanes = int(math.log(len(config.pal),2))
    newfile = open(filename, 'wb')
    start_FORM(newfile, "ANIM")

    ####### Write first frame

    start_FORM(newfile, "ILBM")
    pal = config.truepal
    
    masking = 0
    if transparent_color >= 0:
        masking = 2
    else:
        transparent_color = 0

    write_chunk(newfile, b'BMHD', pack(">HHhhBBBBHBBhh", \
        config.pixel_width, config.pixel_height, \
        0,0, \
        nPlanes, \
        masking, \
        1, \
        0, \
        transparent_color, \
        10, 11, \
        config.sm.x, config.sm.y
        ))

    cmap_chunk = b''
    for col in pal:
        cmap_chunk += pack(">BBB", col[0], col[1], col[2])
    write_chunk(newfile, b'CMAP', cmap_chunk)

    if animbrush:
        write_chunk(newfile, b'GRAB', pack(">HH",
            config.pixel_width//2, config.pixel_height//2 # X,Y of center of brush
            ))

    for crange in config.cranges:
        write_chunk(newfile, b'CRNG', pack(">HHHBB", 0, crange.rate, crange.get_flags(), crange.low, crange.high))

    global_fps = 20
    mindelay = min(config.anim.frame, key=attrgetter('delay')).delay
    if mindelay > 0:
        global_fps = 60 // mindelay

    write_chunk(newfile, b'DPAN', pack(">HHBBBB",
        3, #version used in DPaint V
        config.anim.num_frames,
        global_fps,
        0,0,0 #flags
        ))

    anim_abstime = config.anim.frame[0].delay

    anim_interleave = 0
    anim_bits = 0
    anim_xor = False
    if animbrush:
        anim_interleave = 1
        anim_bits |= 0x02
        anim_xor = True

    if not animbrush:
        write_chunk(newfile, b'ANHD', pack(">BBHHhhLLBBLQQ",
            0, 0, # anim_mode, anim_mask
            config.pixel_width, config.pixel_height, # anim_w, anim_h
            0, 0, # anim_x, anim_y
            anim_abstime, config.anim.frame[0].delay, # anim_abstime, anim_reltime
            anim_interleave, 0, # anim_pad0
            anim_bits, 0, 0 # anim_pad8a, anim_pad8b
            ))

    write_chunk(newfile, b'CAMG', pack(">I", config.display_mode))

    body = b''
    out_canvas = image16(config.anim.frame[0].layers.get_flattened(exclude=["R"]))
    surf_array = pygame.surfarray.pixels2d(out_canvas)  # Create an array from the surface.
    planes_out = c2p(surf_array)

    # write out bitplanes interleaved one line at a time
    for y in range(0,len(planes_out)):
        for p in range(0,nPlanes):
            body += byterun_encode(planes_out[y,p,:].flatten()).tobytes()

    write_chunk(newfile, b'BODY', body)

    end_FORM(newfile)

    ####### Write animation diffs

    previ = 0
    for i in range(1,config.anim.num_frames+2):
        curri = i
        if i >= config.anim.num_frames:
            curri = i - config.anim.num_frames
        #print(f"{previ=} {curri=}")
        localpal = None
        if config.anim.global_palette:
            localpal = None
        elif config.anim.frame[curri].is_pal_key:
            localpal = config.anim.frame[curri].truepal

        anim_abstime += config.anim.frame[curri].delay

        start_FORM(newfile, "ILBM")

        write_chunk(newfile, b'ANHD', pack(">BBHHhhLLBBLQQ", \
            5, 0, # anim_mode, anim_mask
            config.pixel_width, config.pixel_height, # anim_w, anim_h
            0, 0, # anim_x, anim_y
            anim_abstime, config.anim.frame[curri].delay, # anim_abstime, anim_reltime
            anim_interleave, 0, # anim_pad0
            anim_bits, 0, 0 # anim_pad8a, anim_pad8b
            ))

        if localpal != None:
            cmap_chunk = b''
            for col in localpal:
                cmap_chunk += pack(">BBB", col[0], col[1], col[2])
            write_chunk(newfile, b'CMAP', cmap_chunk)

        dlta_bytes = b''
        pdelta = [0] * 16

        out_canvas1 = image16(config.anim.frame[curri].layers.get_flattened(exclude=["R"]))
        out_canvas0 = image16(config.anim.frame[previ].layers.get_flattened(exclude=["R"]))

        # make previous and current frames into bitplanes
        surf_array0 = pygame.surfarray.pixels2d(out_canvas0)
        planes0 = c2p(surf_array0)
        surf_array0 = None
        surf_array1 = pygame.surfarray.pixels2d(out_canvas1)
        planes1 = c2p(surf_array1)
        surf_array1 = None
        nplanes = len(planes1[0])

        # finds diffs between previous and current bitplane
        pl_diff = [b''] * 8
        for pli in range(nplanes):
            pl_diff[pli] = anim5_plane_diff(planes0[:,pli,:], planes1[:,pli,:], anim_xor)

        # set pdelta pointers
        p = 16*4 # past end of delta pointers
        for pli in range(nplanes):
            if len(pl_diff[pli]) > 0:
                pdelta[pli] = p
            else:
                pdelta[pli] = 0
            p += len(pl_diff[pli])

        # build DLTA chunk

        # plane pointers are at beginning of DLTA chunk
        for p in pdelta:
            dlta_bytes += pack(">L", p)

        # plane diffs are the rest of the DLTA chunk
        for pli in range(nplanes):
            dlta_bytes += pl_diff[pli]

        write_chunk(newfile, b'DLTA', dlta_bytes)

        end_FORM(newfile)

        if status_func:
            status_func(i / (config.anim.num_frames+2))

        if anim_interleave == 0:
            previ = curri - 1
        else:
            previ = curri - anim_interleave + 1

    ####### End of file

    end_FORM(newfile)
    newfile.close()

def save_gif_anim(filename, config, status_func=None, transparent_color=-1):
    header = {
        "width": config.pixel_width,
        "height": config.pixel_height,
        "global_num_colors": len(config.pal),
        "global_color_table": int(config.anim.global_palette),
    }
    pal = None
    if config.anim.global_palette:
        pal = config.truepal
    gif = GIFWriter(filename, header, pal)

    for i in range(config.anim.num_frames):
        if config.anim.global_palette:
            localpal = None
        else:
            localpal = config.anim.frame[i].truepal
        surf_array = pygame.surfarray.pixels2d(config.anim.frame[i].layers.get_flattened(exclude=["R"]))
        disposal_method = 0
        transparency = 0
        transparent_color_index = 0
        image_data_lzh = None
        xcoord = 0
        ycoord = 0
        image_width = config.pixel_width
        image_height = config.pixel_height
        # frame compression using differences
        if i > 0 and not config.anim.frame[i].is_pal_key:
            # Do difference from previous frame
            prev_array = pygame.surfarray.pixels2d(config.anim.frame[i-1].layers.get_flattened(exclude=["R"]))
            surf_diff = np.equal(prev_array, surf_array)
            surf_diff_ne = np.not_equal(prev_array, surf_array)

            # Find background color not in the difference
            all_256 = np.arange(256, dtype=np.uint8)
            surf_unique = np.unique(surf_array[surf_diff_ne])
            surf_notin = np.setdiff1d(all_256, surf_unique, assume_unique=True)
            surf_diff_array = surf_array.copy()
            if len(surf_notin) > 0:
                bgcolor = surf_notin[0]
                surf_diff_array[surf_diff] = bgcolor
                # find bounds of diff
                diff_indexes = np.argwhere(surf_diff_ne)
                if len(diff_indexes) == 0:
                    #frame has no differences so make it one pixel
                    minx,miny = (0,0)
                    maxx,maxy = (0,0)
                else:
                    minx,miny = diff_indexes.min(axis=0)
                    maxx,maxy = diff_indexes.max(axis=0)
                # trim to bounds
                surf_diff_array_cropped = surf_diff_array[minx:maxx+1,miny:maxy+1]
                surf_array_cropped = surf_array[minx:maxx+1,miny:maxy+1]
                # try compressing diff and overwrite to see which is smaller
                surf_diff_lzw = gif.encode_lzw_data(bytes(surf_diff_array_cropped.transpose().flatten()))
                surf_lzw = gif.encode_lzw_data(bytes(surf_array_cropped.transpose().flatten()))

                xcoord = minx
                ycoord = miny
                image_width = maxx - minx + 1
                image_height = maxy - miny + 1

                if len(surf_diff_lzw) < len(surf_lzw):
                    image_data_lzh = surf_diff_lzw
                    disposal_method = 1
                    transparency = 1
                    transparent_color_index = bgcolor
                else:
                    image_data_lzh = surf_lzw
            else:
                image_data_lzh = gif.encode_lzw_data(bytes(surf_diff_array.transpose().flatten()))

        frame = {"local_palette": localpal,
                 "image_data": surf_array,
                 "image_data_lzh": image_data_lzh,
                 "delay_time": int(round(100 * config.anim.frame[i].delay / 60)),
                 "disposal_method": disposal_method,
                 "transparency": transparency,
                 "transparent_color_index": transparent_color_index,
                 "image_left_position": xcoord,
                 "image_top_position": ycoord,
                 "image_width": image_width,
                 "image_height": image_height,
        }

        if i == 0 and transparent_color >= 0:
            frame["comment"] = f"PyDPainter options:bgcolor={transparent_color}"

        gif.write_frame(frame)
        surf_array = None
        if status_func:
            status_func(i / config.anim.num_frames)

def save_anim(filename, config, status_func=None, overwrite=True, transparent_color=-1):
    if '.' not in filename:
        filename += ".anim"

    # Check if file exists
    if overwrite == False and os.path.isfile(filename):
        return False

    if (len(filename) > 5 and filename[-5:].lower() == ".anim"):
        save_iff_anim(filename, config, status_func=status_func)
    elif (len(filename) > 5 and filename[-5:].lower() == ".anbr"):
        save_iff_anim(filename, config, status_func=status_func, animbrush=True, transparent_color=transparent_color)
    elif (len(filename) > 5 and filename[-5:].lower() == ".anmb"):
        save_iff_anim(filename, config, status_func=status_func, animbrush=True, transparent_color=transparent_color)
    elif len(filename) > 4 and filename[-4:].lower() == ".gif":
        save_gif_anim(filename, config, status_func=status_func, transparent_color=transparent_color)
    elif len(filename) > 4 and filename[-4:].lower() == ".ora":
        save_ora_animation(filename, config, status_func=status_func)
    else:
        raise Exception("Unrecognized anim format")

    return True
