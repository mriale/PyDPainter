# Galaxy Tutorial

Easily create a spiral galaxy with arms and branches. In this tutorial, you will use a custom [color range](../../../tools/src/palette.md#range), filled circles, the [Symmetry](../../../tools/src/toolbox.md#symmetry) tool and the [Smear](../../../menus/src/mode.md#smear) drawing mode.

1. Open the [Palette](../../../tools/src/palette.md) with the `p` key and customize a range of colors, for example from violet to pink to white, using [Spread](../../../tools/src/palette.md#spread) to create the gradients. Click your first color, then [Range](../../../tools/src/palette.md#range), then the last one, to define it as [Range 1](../../../tools/src/palette.md#126-range-selector).

![palette](palette.jpg)

2. Select the [Filled Circle](../../../tools/src/toolbox.md#circle-tool) tool with the `C` key and stack circles from the largest to the smallest in the center, and from the darkest to the lightest color of your range. Use the `[` and `]` keys to step to the previous or next color without opening the palette. Switch the [Grid](../../../tools/src/toolbox.md#grid) on and off on the fly with the `g` key, to [snap](../../../tools/src/toolbox.md#snap) the mouse pointer.

![circles](circles.jpg)

3. Right-click the [Symmetry](../../../tools/src/toolbox.md#symmetry) tool and choose **Cyclic**, [Order](../../../tools/src/toolbox.md#order) **3**. Click [Place](../../../tools/src/toolbox.md#place) and put the symmetry center in the center of your galaxy. An odd order such as 3 gives natural-looking spiral arms; try 2 or 5 later for different shapes. Turn symmetry on or off at any time with `/`.

![symm_req](symm_req.jpg)

4. Select the [Curve](../../../tools/src/toolbox.md#curve-tool) tool with the `q` key, pick a medium brush and press `F4` to switch to [Smear](../../../menus/src/mode.md#smear) mode. Draw the arms from the center to outside the last circle. Repeat at different places: thanks to symmetry, each stroke creates three arms at once.

![symm_example](symm_example.jpg)

*This example is drawn in red with [Color](../../../menus/src/mode.md#color) mode to show the strokes. Do the same in Smear mode.*

5. Press `F2` to switch back to [Color](../../../menus/src/mode.md#color) mode, and press `/` to turn symmetry off. Draw some stars in light pink and white, using the single pixel brush, selected with the `.` key, and the small **+** shaped built-in brush. See [Default brushes](../../../tools/src/toolbox.md#default-brushes).

![stars](4.jpg)

And there you go!

![galaxy_zoom](galaxy_zoom.jpg)

*Tip: You can use the same technique to create awesome explosions, using a different color range and the [Line](../../../tools/src/toolbox.md#line-tool) tool to smear.*

Back to [Table of Content](../../../README.md)

###### Tutorial written by Stephane Anquetil
