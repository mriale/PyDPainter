# Brush Menu

A brush is a rectangle of pixels grabbed from the screen, which can in turn be
used in all drawing tools, animation tools, or certain fill modes. To define a
brush, first click the `Brush` tool in the toolbar then drag a rectangle around
the desired area on screen. After releasing the mouse button, you will see the
brush follows the mouse cursor and you can draw with it on the screen. The
current `background color` (black by default) will be interpreted as a
transparent color.

- [Open...](#open)
- [Generate...](#generate)
- [Save as...](#save-as)
- [Restore](#restore)
- [Size](#size)
- [Flip](#flip)
- [Edge](#edge)
- [Rotate](#rotate)
- [Change Color](#change-color)
- [Bend](#bend)
- [Handle](#handle)

## Open...

Shows a file requestor to allow you to choose a file to
load as a brush. The `Scale: [1x~2x~4x~6x]` row downscales the loaded brush by
the chosen factor with nearest-neighbor sampling.

_You can load these examples in `docs/menus/src directory`. Starting Earth
brush is `original.png`_

## Generate...

When running from Python, set `PYDPAINTER_BRUSH_GENERATOR` to an absolute
path to a **trusted** Python script before starting PyDPainter to show this
command. The script runs with your permissions in its own directory, using
the current Python interpreter with isolated mode. No canvas is passed to it.
Print the absolute path of a PNG, JPEG or WebP beside the script to standard
output, or exit successfully without output to cancel.

The result fits within 128 × 128 pixels and uses the current palette.
The background color becomes transparent. If you switch canvases or replace
the brush while waiting, load the saved file yourself with Open instead.
Closing PyDPainter does not cancel the external script.

## Save as...

Shows a file requestor to allow you to save current brush to a file as a brush.
This is mostly used with iff/ilbm file types. The `Scale: [1x~2x~4x~6x]` row
writes a scaled copy of the brush; the open brush is unchanged.

## Restore

Restore the brush as you defined it the first time you grabbed or loaded it. 

![original](original.png)<br>Key: `SHIFT-B`

- - -

## Size

### Stretch

Use the mouse to freely resize the brush. Proportions will be lost.   

![stretch](stretch.png)<br>Key: `SHIFT-Z`

### Realtime resizing with shortkeys
Please note you can use the `+` and `-` keys for resizing with an accuracy of 1 pixel for each press. Proportions are respected.
A reminder in % of the original size is displayed in the menu bar.
![resize ba](resize-bar.png)<br>
It will be updated realtime. This is useful in conjunction with the repeated use of the `+` and `-` keys to enlarge or reduce the size. This can also be useful for previewing your rotation settings so that you can use them in the new [Brush Trail](../../tools/src/brushtrails.md) functions (formerly Spacing).
Use **Restore Brush** if unhappy with the result.

### Halve

Reduces brush size by half, without any anti-aliasing. 

![Half](half.png)<br>Key: `h`

### Double

Double brush size, without any anti-aliasing.
_This can help create a highly pixelated retro effect on text or graphics._ 

![](double.png)<br>Key: `SHIFT-H`

### Double Horiz

Horizontally double the size of the brush. 

![](double-H.png)<br>Key: `SHIFT-X`

### Double Vert

Vertically double the size of the brush. 

![](double-V.png)<br>Key: `SHIFT-Y`

- - -

## Flip

### Horiz

Flips brush direction horizontally, right and left are reversed. 

![](flip-X.png)<br>Key: `x`

### Vert
Reverse brush direction vertically, top and bottom are flipped. 

![](flip-Y.png)<br>Key: `y` 

- - -

## Edge

### Outline

Adds an outline of the foreground color. This operation can be repeated for a
larger contour, including by changing the color. 

![](outline.png)<br>Key: `o`

Please note that as black (colour 0) is already the default transparency colour, adding an outline in this colour is not possible.
If you need a black outline, redefine your brush on a reserved background such as pink 255,0,255. This trick will allow you to catch a sprite with the Brush tool with this pink background as transparency, and then use **Outline** to define a black outline.

![](edge-pink-tip.png)

### Trim

Removes a one-pixel edge around the brush. If the brush has holes (background
color is transparency) or irregularities inside, this will also alter them. If
this operation is repeated, the brush will eventually be completely trimmed. 

![](trim.png) ![](trim-2.png)<br>Key: `O` 

- - -

## Rotate

### 90 Degrees

Turn the brush 90 degrees. If repeated, the brush will be rotated 180 then 270
degrees, and finally back to its original position.

_Please note that this is not the same as `FLIP X or Y`. Very useful for adding
some variety using the same brush._  

![](rotate-90.png) ![](rotate-90-2.png) ![](rotate-90-3.png)<br>Key: `z` 

### Any Angle

Use your mouse to rotate the brush freely. The brush rotates around its centre.

![](rotate-any.png) _Use 23.4&deg; for Earth_ :smile:

### Right 1°
Rotate the Brush 1° clockwise around current handle. Note that the handle serves as the rotation point.
Key: `0`

### Left 1°
Rotate the Brush 1° anticlockwise around current handle. Note that the handle serves as the rotation point.
Key: `9`

**New in 2.2**

![](rotate-bar.png)<br>
A reminder in degrees of the current rotation is displayed in the menu bar. It will be updated realtime. This is useful in conjunction with the repeated use of the `0` and `9` keys for rotation right or left. This can also be useful for previewing your rotation settings so that you can use them in the new [Brush Trail](../../tools/src/brushtrails.md) functions (formerly **Spacing**).

### Set to 0°
Reset the brush rotation to 0° (as grabbed, or loaded)
Key: `SHIFT-0`

### Shear X

Slant the brush horizontally with the mouse. _Think italics!_

![](shear.png) ![](shear2.png) 

### Shear Y

Slant the brush vertically with the mouse.

![](shear_y.png) ![](shear_y2.png)
- - -

## Change Color

### BG -> FG

Changes one color to another in the brush. This makes everything that is the
current `Background (BG) color` into the current `Foreground color (FG)`.
Carefully select each color in the toolbar before using this function. 

![](BG-ex-FG.png) _(orange has been changed to yellow)_

### BG <-> FG

Exchanges two colors in the brush. This is the current `Background (BG) color`
and the current `Foreground color (FG)`. Carefully select each color in the
toolbar before using this function. 

### Remap

Try to `remap`, _to approximate as closely as possible,_ the original brush
colors in the context of the new palette colors. This only makes sense if:

* loaded a brush with a color palette that doesn't match the current image
* you've edited the color palette
* you've loaded a new image that has changed colors

### Change Transp

Changes the brush `transparency` from the current background color.
Note: if you want a brush with no transparency, just use `Repl MODE` (F3). 

![](USE-BG-as-transp.png)

_Only one color can be transparent. If you had transparent black and wanted
orange to be transparent too, you couldn't. In this case, fill the orange with
black before redefining your brush._

- - -

## Bend

### Horiz

Deforms brush horizontally along a curve. 

![](bend-H.png) 

### Vert

Deforms brush vertically along a curve. 

![](bend-V.png) 

- - -

## Handle

Defines the handle point (shown as a crosshair). This point is used for all
on-screen drawing and animation tools. It cannot "leave" the screen.

### Center

Defines the handle point in the center of the brush. It's by default. 

![](handle-center.png)<br>Key: `ALT-s`

### Corner

Sets the cross at a `corner` of the brush, starting with the top left corner.
If you repeat, the corner changes around the imaginary square that surrounds
the brush. 

![](handle-corner-1.png) ![](handle-corner-2.png)
![](handle-corner-3.png) ![](handle-corner-4.png)<br>Key: `ALT-x`

_Drawing with a brush held by a corner allows you to draw close to the edges of
the screen and change the behavior of drawing tools._ 

### Place

Use the mouse to freely define the brush's handle point.  

![](handle-place.png)<br>Key: `ALT-z`

###### Documentation written by Stephane Anquetil
