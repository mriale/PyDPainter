# Stencil Tutorial "Asteroid Field"

Learn how to protect parts of your picture with a [Stencil](../../../menus/src/effect.md#stencil), so you can paint stars or a sky *behind* existing objects without ever touching them, or grab an asteroid as a brush *without* the gradient behind it. In this tutorial, you will use the **Make Stencil** requester.

- [What is a stencil?](#what-is-a-stencil)
- [Load the picture](#load-the-picture)
- [Paint without a stencil](#paint-without-a-stencil)
- [Make your first stencil](#make-your-first-stencil)
- [Paint behind the asteroids](#paint-behind-the-asteroids)
- [Erase the stars](#erase-the-stars)
- [Add a gradient sky](#add-a-gradient-sky)
- [Grab a clean brush and add asteroids](#grab-a-clean-brush-and-add-asteroids)
- [Stencil menu and shortcuts](#stencil-menu-and-shortcuts)

![stencil-intro](stencil-intro.jpg)

*Colorful stars painted with the Airbrush in [Cycle](../../../menus/src/mode.md#cycle) mode (`F7`), using the yellow-to-blue range, without affecting the pixels of the asteroids. The inverse `S` in the title bar means a stencil is active.*

> Watch the video version of this tutorial on [YouTube](https://www.youtube.com/watch?v=FLTCsA8taAI).

## What is a stencil?

A stencil locks some colors of the palette: every pixel painted with a locked color is protected and cannot be painted over. You get the illusion of painting *behind* these pixels, as if they were on a foreground layer. It looks like a layer, but it's not a layer: it's a color mask. This is a classic **Deluxe Paint** feature, perfect for pictures with only one layer.

When a stencil is active, an inverse `S` appears in the title bar.

## Load the picture

1. Open `asteroid_field.iff` from the `iff_pics/` folder with `CTRL-o`. If you don't have the sample pictures, download the example images and animations (`iff_pics.zip`) from the [PyDPainter download page](https://pydpainter.org/download.php). Don't forget them: there are a lot of useful files, and all the tutorials of this documentation use them.

![asteroid-field](1-asteroid-field.jpg)

2. Open the [Palette](../../../tools/src/palette.md) with the `p` key: the asteroids only use the gray and white colors, and the background is black (color 0). Adjust the last 6 colors, from yellow to orange, pink, violet and blue, and turn them into a [Range](../../../tools/src/palette.md#range). We'll use them for the stars and the sky.

![palette](2-palette.jpg)

## Paint without a stencil

3. Select the [Airbrush](../../../tools/src/toolbox.md#airbrush-tool) tool, the single pixel brush with the `.` key, and an orange color. Spray some stars: they go everywhere, on the asteroids too. That's what we want to avoid! Use `u` to **Undo**.

![no-stencil](3-no-stencil.jpg)

## Make your first stencil

4. Open the `Effect / Stencil / Make...` menu, or press `~` (AZERTY: `SHIFT-²`, the key below `ESC`).

![effect-menu](4-effect-menu.jpg)

5. The **Make Stencil** requester shows all the colors of the palette. A small black tab on the right side of a color means that this color is locked.
   - Keep the left mouse button down and drag the pointer over the asteroids in the picture: all the colors under the pointer are added to the stencil.
   - If you forgot some colors, click them directly in the requester. If you selected a color you don't want, click it again, or right-click it in the picture (keep the right mouse button down to unselect several colors).
   - Make sure black (color 0), the background, is **not** selected: you want to draw on the black.
   
   At the end, all the grays and whites must be locked, while black and the six colors from yellow to blue stay unlocked. Click **Make**.

![make-stencil](5-make-stencil.jpg)

*The asteroid colors are locked; black and the star and sky colors are unlocked.*

## Paint behind the asteroids

6. The `S` is now displayed in the title bar. Draw with a thick brush over an asteroid: you can draw on the black, but not on the asteroid, because its colors are protected. Your cursor seems to disappear behind it. Remember that the protection follows the colors, not the shapes: if you paint with a locked color, the new pixels are not protected until you use `Remake` (see below).

![behind](6-behind.jpg)

7. Undo, select an orange color, the **Airbrush** and a very small brush (the `.` key). Spray a starfield everywhere, even over the asteroids: the stars only appear in space. Right-click the **Airbrush** icon to adjust the nozzle size.

![stars](7-stars.jpg)

## Erase the stars

8. Let's remove the stars: click the [CLR](../../../tools/src/toolbox.md#clear-canvas) button. The stencil still protects the asteroids.

## Add a gradient sky

9. Right-click the filled **Rectangle** icon to open the [Fill Type](../../../tools/src/fill.md) requester, and choose the [Linear](../../../tools/src/fill.md#linear-fill) [gradient](../../../tools/src/fill.md#gradient), using the yellow-to-blue range. Click **OK**.

![gradient-fill](10-stars-erased.jpg)

10. Without a stencil (press `` ` `` – AZERTY `²` – to toggle it off), a filled rectangle covers the asteroids:

![no-stencil-rect](11-no-stencil-rect.jpg)

11. Undo, then press `` ` `` (AZERTY `²`) to turn the stencil on again. If you freed it, open the **Make Stencil** requester once more: lock the grays and whites of the asteroids again, leave black and the gradient colors unlocked, and click **Make**.

![lock-asteroids](12-lock-asteroids.jpg)

12. Draw a filled rectangle over the whole picture: the gradient sky slips behind the asteroids.

![gradient-sky](13-gradient-sky.jpg)

## Grab a clean brush and add asteroids

13. Now let's copy an asteroid and paste it somewhere else. Switch the stencil off and grab one asteroid with the [Brush](../../../tools/src/toolbox.md#brush-tool) tool (`b`). The sky comes with it: only the background color (black) is transparent in a brush. Cleaning it up manually would be boring.

![brush-box](14-brush-box.jpg)

14. Undo the brush, open the **Make Stencil** requester and this time lock the sky colors only. Click **Make**.

![lock-sky](15-lock-sky.jpg)

15. Grab the asteroid again with the **Brush** tool (`b`): a side effect of the stencil is that the brush doesn't pick up the protected colors, so you get the asteroid without the sky. Then use `Effect / Stencil / Free` (or switch the stencil off with `` ` ``, AZERTY `²`), otherwise the sky stays protected and you can't see your stamps. Now paste new asteroids, and use your new brush with all the powerful [Brush](../../../menus/src/brush.md) functions.

![clean-brush](16-clean-brush.jpg)

16. Use the `9` and `0` keys to [rotate](../../../menus/src/brush.md#rotate) the brush by 1° to the left or right: very powerful to make a variety of asteroids.

![final](17-final.jpg)

And off you go, into space and beyond!

## Stencil menu and shortcuts

`Effect / Stencil` menu:

- **Make...**: opens the **Make Stencil** requester.
- **Remake**: rebuilds the stencil from the current picture, adding the pixels you painted with locked colors since the stencil was made.
- **Lock FG**: locks everything that is not color zero (or everything drawn over a background).
- **Reverse**: locked pixels become unlocked, and unlocked pixels become locked.
- **On/Off**: temporarily disables the stencil.
- **Free**: deletes the stencil.

See the [Effect menu](../../../menus/src/effect.md#stencil) page for details.

Key: `~` or AZERTY `SHIFT-²` to make a stencil

Key: `` ` `` or AZERTY `²` to toggle the stencil on and off

*On an AZERTY keyboard, `²` ("little two") is the top left key, above `TAB` and below `ESC`.*

*Tip: Since version 2.3.0, the stencil also appears as the `S` line of the [Layers panel](../../../menus/src/effect.md#panel) (`CTRL-l`).*

Back to [Table of Content](../../../README.md)

###### Tutorial written by Stephane Anquetil
