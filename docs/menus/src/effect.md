# Effect Menu

- [Stencil](#stencil)
- [Background](#background)
- [Layers](#layers)
- [Perspective](#perspective)

## Stencil

![Effect menu, Stencil submenu](effect-stencil.png)

The Stencil effect allows you to lock certain colors so that they cannot
be painted over.
This is a simple way of specifying a foreground layer where
any drawing on the screen goes behind this foreground layer.
When a stencil is active, an inverse `S` appears on the title bar.

### Make...

The `Make` menu item brings up `Make Stencil` requestor that allows you select which colors to lock.

![StencilReq](StencilReq.png)

- Click on any of the colors in the requestor to toggle an indicator whether the color is locked or not.
- You can also click or drag the mouse on colors in the picture:
  - If you drag with the left mouse button, the colors are added to the stencil.
  - If you drag with the right mouse button, the colors are removed from the stencil.
- The `Clear` button removes all colors from the stencil.
- The `Invert` button toggles all the selected colors to be deselected and the deslected colors to be selected.
- The `Make` button creates the stencil.
- `Cancel` leaves with no changes.

Key: `~` or AZERTY `SHIFT-²` (top left, below ESC)

### Remake

The `Remake` menu item recreates the stencil from the current image. If you painted with some of the locked colors after you created a stencil, `Remake` will add these pixels to the stencil.

### Lock FG

`Lock FG` (lock foreground) creates a stencil out of everything that is not color zero. If you have a background enabled, this will be everything drawn on top of the background.

### Reverse

This reverses the current stencil so that every pixel that was locked will be unlocked and every pixel that was unlocked will be locked.

### On/Off

This temporarily disables the stencil so you can draw anywhere. It can be toggled back on by selecting the menu option again.

Key: `` ` `` or AZERTY `²` (top left, below ESC)

### Free

This deletes the stencil. You can now draw on the image normally.


## Background

![Effect menu, Background submenu](effect-background.png)

A background is a layer behind an image. Anything you paint or draw
over the background layer will hide parts of the background, but when you erase
the drawing with the right mouse button, the background will reappear under
the drawing.

There are two background modes that are indicated in the title bar:
- `B` - Background (`Fix` menu item)
- `R` - Reference (`Open...` menu item)

### Fix

- Creates the background from the current image.
- Shows a `B` indicator in the title bar.
- If you save the image with the background showing, the image and the background will be flattened into a single picture.

### Open...

- Opens a file requestor to allow you to load a reference image, which can be any resolution or color depth and does not effect the image you are editing.
- Shows an `R` indicator in the title bar.
- If you save the Picture with the reference image showing, only the image will be saved. Color zero will be saved where the reference image was.
- The Palette **Pick** button works on the reference image, allowing you to sample colors from this image for your project's indexed palette.

![tuto](tuto-background.gif)
Quick animated GIF tutorial

### On/Off

- Toggles the background image so you only see what you've drawn over top the background.
- With a reference image (`R`), `CTRL-b` cycles through three views, one per key press:
  1. Your drawing is shown at 50% transparency over the reference, to compare them.
  2. The reference is hidden: you only see your drawing.
  3. The reference comes back, with your drawing at 100%.

Key: `CTRL-b`

See the [Background Reference Tutorial](../../tutorials/src/background/reference-background.md).

### Free

- If the `B` indicator is on, the `Free` menu option merges the foreground and background back into one image again.
- If the `R` indicator is on, the `Free` menu option clears the background picture so you only have what you've drawn over top the background.


## Layers

![Effect menu, Layers submenu](effect-layers.png)

_New in version 2.3.0._

Layers work as in other drawing programs, with one important difference: they are not true color (16M colors). All layers share the color palette defined in the [Screen Format](screenformat.md#number-of-colors).

- Transparency is always color index 0 (black by default).
- The opacity slider in the Layers panel is only a visual aid for comfort while you work. It is not visible in, or saved to, the final picture.
- All layers, including the layer views of the background (`B`) and the stencil (`S`), are saved in the new `.ora` format (OpenRaster). This open format is supported by other drawing programs such as Krita, GIMP and MyPaint.

### Panel

Shows or hides the Layers panel. Key: `CTRL-l`

![Layers panel](layer-toolbar.png)

From top to bottom, the Layers panel shows:

- **Opacity slider** (vertical, top left): sets the opacity of the current layer. This is purely visual and is not saved.
- **Icons** (top right):
  - Merge Down
  - Duplicate
  - Add Layer (`+`)
  - Delete Layer (`-`)
  - Move Up / Move Down (up and down arrows)
- **S**: the Stencil (see [Stencil](#stencil)).
- **9 to 1**: the drawing layers, from top to bottom.
- **B**: the Background (see [Background](#background)).

Click the eye icon next to a layer to show or hide it.
Click the number of an inactive layer to add it or paint inside it.

*Note: The Stencil (`S`) and the Background (`B`) are shown in the panel, but you cannot draw on them, move them up or down, or merge them. Layer 1 cannot be deleted or moved.*

### Add

Adds a new drawing layer, up to a maximum of 9 layers.

### Clone

Duplicates the current layer with its content.

### Merge Down

Merges the current layer with the layer immediately below it. The pixels of both layers are combined into a single layer.

### Delete

Deletes the current layer. Beware, no confirmation message. Use UNDO if you missclick.

### Move Up

Moves the current layer one level up, above the previous layer.

*Note: The [Smooth and AntiAlias fill types](../../tools/src/fill.md#antialias--smooth), the [Smooth mode](mode.md#smooth) and the other drawing modes that change the pixels underneath them only work on the current layer. For example, a Smooth effect only blends the pixels of the current layer toward its background color: the colors and pixels of the layers below are not taken into account. This can produce an unwanted edge effect.*

## Perspective

The Perspective submenu provides Deluxe Paint III-style 3D brush perspective.

- **Do**: Toggle perspective mode on/off. In perspective mode the brush is projected onto a rotatable plane and a 3D wireframe cursor is shown.
- **FillScreen**: Tile the current brush across the entire perspective plane to the horizon.
- **Reset**: Reset rotations (angles return to 0°, Z axis is fixed). Distance and center are kept.
- **Center**: Set the perspective center (vanishing point). Click on the canvas to place it.
- **Settings...**: Open the Perspective Settings requestor (grid X/Y/Z, angle step, screen/brush rotation type, anti-alias, and angle/pos display).

### Keyboard controls (while Perspective is active)

| Key | Action |
|---|---|
| `Ctrl+Enter` / keypad `Enter` | Toggle perspective mode |
| Keypad `7` / `8` | Rotate around X (-1° / +1°) |
| Keypad `4` / `5` | Rotate around Y (-1° / +1°) |
| Keypad `1` / `2` | Rotate around Z (-1° / +1°) |
| `Shift` + keypad rotation key | Rotate by the configured Angle Step |
| Keypad `9` / `6` / `3` | Reset X / Y / Z angle |
| `Shift` + keypad `9` / `6` / `3` | Fix movement axis to X / Y / Z |
| Keypad `0` | Reset rotations (keeps distance/center) |
| `Shift` + keypad `0` | Full reset to defaults |
| Keypad `.` | Reset center to screen middle |
| Keypad `-` | FillScreen |
| `;` / `'` | Move along fixed axis (small step) |
| `:` / `"` | Move along fixed axis (large step) |
| `<` / `>` | Decrease / increase viewer distance (foreshortening) |
| `\` | Toggle Angle/Pos display |
| `Ctrl` (hold while moving mouse) | Temporarily constrain movement to the X-Z plane |
| Click a drawing tool | Exit perspective mode |

###### Documentation written by Stephane Anquetil
