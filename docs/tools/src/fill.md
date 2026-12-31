# Fill Type

- [Fill Type](#fill-type)
  - [Solid](#solid)
  - [Brush](#brush)
  - [Wrap](#wrap)
  - [Pattern](#pattern)
  - [Perspective](#perspective)
  - [AntiAlias \& Smooth](#antialias--smooth)
  - [Gradient](#gradient)
    - [Circular fill](#circular-fill)
    - [Vertical Line](#vertical-line)
    - [Linear Fill](#linear-fill)
    - [Horizontal Line](#horizontal-line)
    - [Vertical and Horizontal Fill](#vertical-and-horizontal-fill)
  - [Gradient direction](#gradient-direction)
  - [Dither](#dither)
    - [No dithering](#no-dithering)
    - [Random](#random)
    - [Check](#check)
    - [Dithering slider on all new patterns.](#dithering-slider-on-all-new-patterns)
    - [2x2](#2x2)
    - [4x4](#4x4)
    - [8x8](#8x8)
    - [Halftone](#halftone)
    - [VertBar](#vertbar)
    - [HorizBar](#horizbar)
  - [Status bar](#status-bar)


Right-clicking the **Fill tool** <img src="t-fill.png" width="32"> or the lower-right half of most drawing tools displays this **Fill Type** requester: 

<img src="fill-defaut.png">

Some buttons are ghosted until you select one of the 5 **Gradient** and most importantly a color which is already in a [range](palette.md#range). Select one of the gray color to be sure.
The options in the requester are explained in the following paragraphs.

## Solid

**Solid** fills with the current color with no added effects. If you paint or fill your shape using the left button, the shape is filled with the foreground color. If you paint or fill your shape using the right mouse button, it is filled with the background color (often black). It's the mode by default, if you never open **Fill Type** or use a basic Pixel Art program, you've seen it.
| ![solid fill](solid-fill-ex.png) |
| :----: |
| *Filled rectangle, filled circle, filled ellipse, filled polygon, and Fill tool.* |

Key: `SHIFT-F2`
## Brush

**Brush** fills with the current custom brush and sizes it to fit the filled area.

| <img src="fill-brush-ex.png" width="500"> |
| :----: |
| *Three examples of defined brush are on the very left : checkerboard, vertical lines, A letter. Examples of fills in a variety of shapes, from rectangles on the left, to polygons on the right, to circles and inclined ellipses.* |

## Wrap
**Wrap** fills with the current custom brush and adjusts it to the horizontal and vertical shape of the filled area. This gives the illusion of wrapping the brush around a 3D solid. The effect is most pronounced if you use it to fill a shape that is very different from the shape of the custom brush.

*See the comparative examples below.*

## Pattern
**Pattern** fills with a pattern made from current custom brush. It's a "wallpaper" type of filling. There's no stretching, no distortion. It's the patterned fill of early monochrome drawing software.

| <img src="brush-warp-pattern-fill.jpg" width="600"> |
| :----: |
| ***Brush*** *respects the original image of the brush.* ***Warp*** *gives interesting effects on rounded shapes. There are no predefined rules: it's up to you to experiment! You can try yourself loading this example file in:* `iff_pics/fill-wrap-comp-ex.iff` |

Key: `SHIFT-F1`

## Perspective

**Perspective** fills shapes using the current brush tiled on the active perspective plane (as configured in `Effect > Perspective`). It uses the same perspective orientation/center settings as Perspective mode and FillScreen.

## AntiAlias & Smooth

The following two modes are new to **PyDPainter**:
* **Smooth** allows you to use the drawing mode of the same name (that of the F8 key) with fill tools. It's a brutal softening, which can give interesting  effects (blur, textures). Key: `SHIFT-F8`
* **AntiAliasing** is a more modern mode, which really smoothes the sharp borders of pixels. It's perfect for lettering, diagonal lines or softening the contrast.

*Note that you need an existing design to have a visible effect.*

| ![](AA-ex1.png) ![](AA-ex2.png) |
| :----: |
| *Some **AntiAliasing** and **Smooth** examples. **Original** here, can be quickly redone with the Airbrush tool; 5-points random brush in various colors.* |

Note that with a limited palette of 16 or less, the performance of these two modes will depend on the color values available in the palette.
If you're smoothing red on a black background, but no dark red/brown color is available, **PyDPainter** will do its best by using purple and dark grays. Under no circumstances will it alter the palette for you. 

## Gradient

**Gradient** Fills offer a host of creative uses. Their rendering will depend as much on the colors range chosen in the [palette](palette.md), the shapes drawn, as on the options selected here.

| ![](fill-ex.png) |
| :----: |
| *Examples with a suite of 6 colors (3 bright yellow, cyan, blue and 3 white), a 7-color orange gradient and the default grayscale (12 colors).* |

**Remember to select one of the [Range](palette.md#range) colors as foreground color to select your gradient and get this type of preview.**
| ![fill](fill-type.png) |
| :----: |
| *Select one of the **Gradient** options by clicking its icon with the left mouse button. Select yellow of any gray on default to choose one of default color range. Preview will update automatically.* |

### Circular fill
**Circular fill** paints the gradient as concentric circles, from center to borders with an even distribution without regard to the shape of the object.

![circular](gradient-fill-circular.png)

You can adjust the center of circular dragging the crosshair. It can achieve a nice 3D "ball" effect.
![circular](3d-ball-fx.png)

Key: `SHIFT-F3`

### Vertical Line
**Vertical Line** fill paints the gradient top-to-bottom adjusting the gradient so that it follows the contours of the shape being filled.

![circular](gradient-fill-v-line.png)

Key: `SHIFT-F4`
### Linear Fill
**Linear fill** paints the gradient in a line, **according to the angle defined**, with an even distribution without regard to the shape of the object.

![](gradient-linear-fill.png)

Introduced in PyDPainter 2.2.1, the 2 square-shaped arrows above allow you to quickly rotate by 45° clockwise or counterclockwise. Also you can rotate freely by dragging the triangular arrow.

Key: `SHIFT-F5`
### Horizontal Line
**Horizontal Line** fill paints the gradient left-to-right adjusting the gradient so that it follows the contours of the shape being filled.

![](gradient-fill-h-line.png)

Key: `SHIFT-F6`

### Vertical and Horizontal Fill 
**Vertical and Horizontal** fill paints the gradient from the inside out adjusting the gradient so that it follows the contours of the shape being filled.

![](gradient-fill-hv-line.png)

*The preview uses the shape of a circle, but remember that the fill tools can fill the whole screen and any type of shape.*
Key: `SHIFT-F7`

## Gradient direction
**New in PyDPainter 2.1.0**: right to the Dither bar, there is an new black arrow that toggles the order of the order of the colors inside a range.

![direction](gradient-direction.png)

This direction is first defined by the color order in the **Palette** (`P`). It can now be reversed with a click directly from here. If you have a light to dark gray range in the Palette, and want to use a dark to light gray gradient, just click that arrow.

## Dither

Dithering is the blending of pixels within a **Range** defined in Palette. Usually, it's a gradient, but it doesn't have to be. It can be ordered dithering or a random dithering setting from none to increasingly blended. **PyDPainter 2.2.1** introduces a lot of **new dithering patterns**.

### No dithering

If you don't want to use dithering, set the **Dither** slider to **0**. Pull the **Dither** slider all the way to the left to use this quasi-geometric rasterization. It works with any dithering type selected.

<img src="Dithering-0.png" width="500">

### Random
It's a legacy from Deluxe Paint.
The further the **Dither** slider is pulled to the right, the stronger the blend. Values range from 1 (very light) to 20 (a mishmash of colors).

<img src="Dithering-2.png" width="500">

Dither 2. The beginning of natural randomness.

<img src="Dithering-8.png" width="500">

Dither at 8. More of a mixture, it can be used as a base for coloring rocks or plants.

<img src="Dithering-20.png" width="500">

Max dithering is 20. The gradient is barely recognizable. Can be used as a noise base before using other drawing modes such as Smooth or Blend.

### Check
![](dither-check.png)

A basic checkerboard pattern.

### Dithering slider on all new patterns.
The Dither slider adjust the pattern size between the colors. 0 is always no dithering,1 the minimum, 20 the max. 10 is the new default. It is a relative value, the real pattern is drawn when you fill an actual shape. So a small shape will not render the same gradient as the whole screen.
### 2x2
![](dither-2x2.png)

A elegant Bayer diffusion.

### 4x4

It's another legacy from Deluxe Paint. If you search for the same pattern as DPaint or previous versions of PyDPainter, use 4x4 with a 13 Dither value. 

![](dither-4x4.png)
### 8x8

The more complex Bayer diffusion 8x8 pattern. It needs a large area to draw its pixel pattern entirely.

![](dither-8x8.png)
### Halftone

A well-known and recognizable pattern from the printing industry. May require a large area to be nice-looking. Produce nice aquatic effect when stretched out to large Dither value. *Experiment !*

![](dither-htone.png)

### VertBar
May look strange. It's a pattern designed for a horizontal gradient. So click to Linear Fill and choose a 90° or 270° angle. Of course, you can use it as a creative way with other fill or angle, if you like these sawtooth shapes.

![](dither-vertbar.png)

### HorizBar
May look strange. It's a pattern designed for a vertical gradient, like a sky. So click to Linear Fill and choose a 0° or 180° angle. Of course, you can use it in a creative way with other fill or angle, if you like these sawtooth shapes.

![](dither-horizbar.png)

*Tip: Set **Dither** value at 2 to produce a basic line alternate with Vert or Horiz Bar which is interesting in any Gradient type.*

![](bar-2-ex.png)
## Status bar
When you return to the painting screen after choosing a fill type :
- the current **Gradient** and its orientation,
- and it's dithering pattern or
- current brush fill, if **Pattern** or **Wrap** are selected
- **Perspective** (**PERSP**) if chosen
- **AntiAlias** or **Smooth** (**AA** or **SM**) type if chosen
are shown in the Color Fill box in the menu bar:

| ![](fill-status.png) |
| :----: |
| *Bar fill status examples.* |

Documentation written by Stephane Anquetil
