# Background Reference Tutorial

Use a picture you like as a reference, to get inspiration, to start drawing on top of it, and to pick reference colors. It works a bit like a sheet of tracing paper laid over a photo. In this tutorial, you will load a [reference image](../../../menus/src/effect.md#open) behind your canvas, build your palette from its colors with [RGB Pick](../../../tools/src/palette.md#rgb-pick), paint over it, and switch it [on and off](../../../menus/src/effect.md#onoff-1) to check your work.

The reference image is never part of your picture: it is only a guide shown behind it, and it can be any resolution or color depth.

Watch the video version on YouTube: [**PyDPainter** Background Reference](https://www.youtube.com/watch?v=EPPZ6MzUl8M)

1. Open the `Effect / Background` menu and choose `Open...`.

![Effect / Background / Open...](1-effect-background-open.jpg)

2. In the file requestor, select the picture you want to use as a reference, for example a photo or your favorite artwork, and click **Open**. This example uses an illustration by the Japanese artist Hiroshi Nagai.

![Open a reference picture](2-open-reference.jpg)

3. The picture appears behind your canvas, and an `R` (Reference) indicator appears in the title bar. The picture is not converted and not loaded as a regular picture: it is a background layer, behind your own drawing.

![Reference loaded](3-reference-loaded.jpg)

*The `R` indicator in the title bar shows that a reference image is loaded.*

4. Select the [Draw](../../../tools/src/toolbox.md#drawarea-tool) tool (active by default when you start **PyDPainter**, or press the `d` key) and paint over the picture with the left mouse button. Now paint over your stroke with the right mouse button: it paints with color zero, so the reference image reappears as if you were erasing.

![Draw and erase](4-draw-and-erase.jpg)

*The left button paints over the reference, the right button "erases" back to it.*

If you click [CLR](../../../tools/src/toolbox.md#clear-canvas) to clear the canvas, your drawing disappears but the reference stays: it is just a background.

5. Open the [Palette](../../../tools/src/palette.md) with the `p` key to build a palette from the reference. Select a color slot, click [RGB Pick](../../../tools/src/palette.md#rgb-pick), and click the color you want in the picture: the mouse pointer becomes a pipette and the slot takes the color under it. Repeat for each color you need: here, the light and dark blues of the sky gradient.

![Pick a color from the reference](5-palette-pick.jpg)

*The RGB Pick pipette works on the reference image, not only on what you painted. A tooltip shows the color under the pipette: its index (N/A on the reference), RGB and Hex values.*


*Tip: If you struggle to select the right color, just try again: pick as many times as you need. Small details are hard to aim at, so use the [Magnifier](../../../tools/src/toolbox.md#magnifier) with the `m` key to zoom in.*

6. Make the sky colors a [Range](../../../tools/src/palette.md#range). Make sure the range slot [1](../../../tools/src/palette.md#126-range-selector) next to the **Range** button is selected. Click the first blue of your gradient, then click the **Range** button: the mouse pointer changes to a red "TO" arrow. Click the last color you want in the range. Click **OK** to close the palette.

![Palette built from the reference](6-palette-built.jpg)

7. Right-click the Filled [Rectangle](../../../tools/src/toolbox.md#rectangle-tool) tool to open the [Fill Type](../../../tools/src/fill.md) requestor. Choose [Linear Fill](../../../tools/src/fill.md#linear-fill), click the rotation arrows twice to set the gradient angle to 0°, and select the **4x4** [Dither](../../../tools/src/fill.md#4x4) pattern. Then click **OK**.

![Fill Type with a linear gradient](7-fill-gradient.jpg)

*Remember to select one of the Range colors as foreground color, so that the gradient uses your range.*

8. Draw a filled rectangle over the sky. The gradient replaces the sky of the reference with your own pixel art version.

![Sky painted over the reference](8-sky-rectangle.jpg)

9. Press `CTRL-b` (or use `Effect / Background / On/Off`) to check your work. Each press switches to the next view, in a cycle:
   - your drawing becomes 50% transparent over the reference, to compare them;
   - the reference is hidden: only your painting is visible, everything else is color zero;
   - the reference comes back, with your drawing at 100%.

New in 2.3.0 : You can also show the [Layers panel](../../../menus/src/effect.md#panel) with `CTRL-l` to do the same from the interface.

![Reference hidden](9-background-off.jpg)

*With the current layer at 50%, your painting is half-transparent.*

Now go on painting your art on top of the reference: the trees, the building and the street, picking new colors from the reference when you need them. Enjoy!

*Note: To keep the reference with your picture, save it in the new multi-layer `.ora` format. In any other format, only your painting is saved: the reference is not merged into it, and color zero is saved where the reference was visible.*

To remove the reference, use `Effect / Background / Free`. Clicking [CLR](../../../tools/src/toolbox.md#clear-canvas) clears your drawing but keeps the reference. See the [Background](../../../menus/src/effect.md#background) section of the Effect menu.

Back to [Table of Content](../../../README.md)

###### Tutorial written by Stephane Anquetil
