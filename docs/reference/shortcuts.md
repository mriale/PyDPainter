# Keyboard Shortcuts

This page lists every keyboard shortcut mentioned in the **PyDPainter** documentation, grouped by topic. Each entry links to the page that explains it.

As in **Deluxe Paint**, shortcuts are direct: just hit the key, even while drawing. An uppercase letter means `SHIFT` + that letter, and it is often a variant of the same tool (for example `r` for Rectangle, `R` for Filled Rectangle).

For printable versions, see the Quick Reference Cards: [Toolbox](../hotkeys-toolbox.png) ([PDF](../hotkeys-toolbox.pdf)) and [Animation Toolbar](../hotkeys-animtools.png).

- [Keyboard Shortcuts](#keyboard-shortcuts)
  - [Toolbox](#toolbox)
  - [Modifier keys while drawing](#modifier-keys-while-drawing)
  - [Brushes](#brushes)
  - [Colors and palette](#colors-and-palette)
  - [Drawing modes](#drawing-modes)
  - [Fill types](#fill-types)
  - [Picture](#picture)
  - [Effect](#effect)
  - [Animation](#animation)
  - [Display](#display)

## Toolbox

| Key | Action |
| :-- | :-- |
| `.` | Single pixel brush (back to the default 1-pixel brush) |
| `s` | [Dot tool](../tools/src/toolbox.md#dot-tool) (dotted freehand) |
| `d` / `D` | [Draw](../tools/src/toolbox.md#drawarea-tool) / Filled Area |
| `v` | [Line tool](../tools/src/toolbox.md#line-tool) |
| `V` | [Brush Trails](../tools/src/brushtrails.md) settings |
| `q` | [Curve tool](../tools/src/toolbox.md#curve-tool) |
| `f` | [Fill tool](../tools/src/toolbox.md#fill-tool) |
| `r` / `R` | [Rectangle](../tools/src/toolbox.md#rectangle-tool) / Filled Rectangle |
| `c` / `C` | [Circle](../tools/src/toolbox.md#circle-tool) / Filled Circle |
| `e` / `E` | [Ellipse](../tools/src/toolbox.md#ellipse-tool) / Filled Ellipse |
| `w` / `W` | [Polygon](../tools/src/toolbox.md#polygon-tool) / Filled Polygon |
| `b` | [Brush tool](../tools/src/toolbox.md#brush-tool) (hit again for Polygonal brush) |
| `B` | Restore last brush |
| `t` | [Text tool](../tools/src/toolbox.md#text-tool) |
| `CTRL-V` or `SHIFT-Insert` | Paste text from the clipboard (Text tool) |
| `g` | Toggle [Grid](../tools/src/toolbox.md#grid) |
| `G` | Grid options |
| `CTRL-g` | Toggle Grid visibility |
| `/` | Toggle [Symmetry](../tools/src/toolbox.md#symmetry) |
| `m` | Toggle [Magnifier](../tools/src/toolbox.md#magnifier) |
| `>` / `<` | [Zoom](../tools/src/toolbox.md#zoom-magnifier-inout) in / out |
| `u` / `U` | [Undo / Redo](../tools/src/toolbox.md#undoredo) |
| `K` | [Clear canvas](../tools/src/toolbox.md#clear-canvas) (uppercase) |

The Airbrush tool has no hotkey.

## Modifier keys while drawing

| Key | Action |
| :-- | :-- |
| `SHIFT` | Horizontal or vertical constraint (Dot, Draw, Line, Airbrush tools) |
| `SHIFT` | Square constraint (Rectangle tool, brush selection) |
| `SHIFT` | Start the next circle at the center of your last click (Circle tool) |
| `CTRL` | Leave trails (Line, Curve, Ellipse tools); draw shapes on the fly (Rectangle, Circle tools) |
| `CTRL` | Slow down the spray (Airbrush tool) |
| `ALT` + click on the tool | Use the current brush with Filled Area ([Draw/Area tool](../tools/src/toolbox.md#filled-area-freehand-filled-shapes)) |
| `ALT` + fill | Fill stops only at the background color ([Fill tool](../tools/src/toolbox.md#fill-tool)) |

_Warning: the `CTRL` shortcuts above are replaced by the color picker when [CTRL Pick Override](../menus/src/prefs.md#ctrl-pick-override) is on in the **Prefs** menu._

## Brushes

| Key | Action |
| :-- | :-- |
| `+` / `-` | Enlarge / reduce the brush by 1 pixel |
| `h` | [Halve](../menus/src/brush.md#halve) |
| `H` | [Double](../menus/src/brush.md#double) |
| `SHIFT-X` | [Double Horiz](../menus/src/brush.md#double-horiz) |
| `SHIFT-Y` | [Double Vert](../menus/src/brush.md#double-vert) |
| `SHIFT-Z` | [Stretch](../menus/src/brush.md#stretch) |
| `SHIFT-B` | [Restore](../menus/src/brush.md#restore) |
| `x` / `y` | [Flip](../menus/src/brush.md#flip) horizontally / vertically |
| `o` | [Outline](../menus/src/brush.md#outline) |
| `O` | [Trim](../menus/src/brush.md#trim) |
| `z` | [Rotate 90 degrees](../menus/src/brush.md#90-degrees) |
| `0` / `9` | [Rotate](../menus/src/brush.md#right-1) right / left by 1° |
| `SHIFT-0` | [Reset rotation to 0°](../menus/src/brush.md#set-to-0) |
| `ALT-s` | [Handle](../menus/src/brush.md#handle) to center |
| `ALT-x` | Handle to corner |
| `ALT-z` | Place handle |

## Colors and palette

| Key | Action |
| :-- | :-- |
| `,` | [Pick a color](../tools/src/toolbox.md#pick-color) from the canvas |
| `CTRL` | Pick a color (only with [CTRL Pick Override](../menus/src/prefs.md#ctrl-pick-override) on) |
| `[` / `]` | Previous / next color |
| `p` | Open the [Palette](../tools/src/palette.md) |
| `TAB` | Toggle [color cycling](../menus/src/picture.md#cycle) |

## Drawing modes

| Key | Mode |
| :-- | :-- |
| `F1` | [Matte](../menus/src/mode.md#matte) |
| `F2` | [Color](../menus/src/mode.md#color) (default) |
| `F3` | [Repl](../menus/src/mode.md#repl) |
| `F4` | [Smear](../menus/src/mode.md#smear) |
| `F5` | [Shade](../menus/src/mode.md#shade) |
| `F6` | [Blend](../menus/src/mode.md#blend) |
| `F7` | [Cycle](../menus/src/mode.md#cycle) |
| `F8` | [Smooth](../menus/src/mode.md#smooth) |
| `F9` | [Tint](../menus/src/mode.md#tint) |

## Fill types

| Key | Fill type |
| :-- | :-- |
| `SHIFT-F1` | [Pattern](../tools/src/fill.md#pattern) |
| `SHIFT-F2` | [Solid](../tools/src/fill.md#solid) (default) |
| `SHIFT-F3` | [Circular gradient](../tools/src/fill.md#circular-fill) |
| `SHIFT-F4` | [Vertical Line gradient](../tools/src/fill.md#vertical-line) |
| `SHIFT-F5` | [Linear gradient](../tools/src/fill.md#linear-fill) |
| `SHIFT-F6` | [Horizontal Line gradient](../tools/src/fill.md#horizontal-line) |
| `SHIFT-F7` | [Vertical and Horizontal gradient](../tools/src/fill.md#vertical-and-horizontal-fill) |
| `SHIFT-F8` | [Smooth](../tools/src/fill.md#antialias--smooth) |

## Picture

| Key | Action |
| :-- | :-- |
| `CTRL-n` | [New...](../menus/src/picture.md#new) |
| `CTRL-o` | [Open...](../menus/src/picture.md#open) |
| `CTRL-s` | [Save](../menus/src/picture.md#save) |
| `SHIFT-CTRL-s` | [Save as...](../menus/src/picture.md#save-as) |
| `CTRL-ALT-z` | [Revert](../menus/src/picture.md#revert) |
| `j` | [Swap](../menus/src/picture.md#swap) with the spare page |
| `SHIFT-j` | [Copy To Spare](../menus/src/picture.md#copy-to-spare) |
| `SHIFT-S` | [Show Page](../menus/src/picture.md#show-page) |
| `SHIFT-Q` | [Quit](../menus/src/picture.md#quit) |

## Effect

| Key | Action |
| :-- | :-- |
| `~` (AZERTY: `SHIFT-²`) | [Make Stencil...](../menus/src/effect.md#make) |
| `` ` `` (AZERTY: `²`) | [Stencil On/Off](../menus/src/effect.md#onoff) |
| `CTRL-b` | [Background On/Off](../menus/src/effect.md#onoff-1). With a reference image: drawing at 50% over the reference, reference hidden, back to normal |
| `CTRL-l` | [Layers Panel](../menus/src/effect.md#panel) |
| `CTRL-Enter` / keypad `Enter` | Toggle [Perspective](../menus/src/effect.md#perspective) mode |
| Keypad `7/8/4/5/1/2` | Perspective rotate X/Y/Z (when active; `Shift` = angle step) |
| Keypad `9/6/3` | Perspective reset X/Y/Z angle (`Shift` = fix axis) |
| Keypad `0` | Perspective reset rotations (`Shift` = full reset) |
| Keypad `.` / `-` | Perspective reset center / FillScreen (when active) |
| `;` `'` `<` `>` `\` | Perspective move/display (when active) |
| `KP+` / `Shift-KP+` | Perspective depth increase / decrease (when active) |

## Animation

| Key | Action |
| :-- | :-- |
| `1` or `PageUp` | [Previous frame](../menus/src/anim.md#previous) |
| `2` or `PageDown` | [Next frame](../menus/src/anim.md#next) |
| `CTRL-Home` or `SHIFT-1` | First frame |
| `CTRL-End` or `SHIFT-2` | Last frame |
| `3` | [Go to...](../menus/src/anim.md#go-to) |
| `4` | [Play](../menus/src/anim.md#play) (loop) |
| `5` | [Play once](../menus/src/anim.md#play-once) |
| `6` | [Ping-Pong](../menus/src/anim.md#ping-pong) |
| `7` / `8` | [Anim Brush Previous](../menus/src/anim.md#anim-brushprevious) / [Next](../menus/src/anim.md#anim-brushnext) frame |
| `ALT-b` | [Anim Brush / Grab Frames](../menus/src/anim.md#anim-brushgrab-frames) |
| `ALT-g` | [Anim Brush / Grab Grid...](../menus/src/anim.md#anim-brushgrab-grid) |

## Display

| Key | Action |
| :-- | :-- |
| `F10` | Hide / switch the toolbars and the animation navbar |
| `\` | Collapse / expand the [Mini Toolbar](../menus/src/minitoolbar.md) |
| `CTRL-+` / `CTRL--` | Enlarge / reduce the **PyDPainter** window |
| `F11` | [Full screen](../menus/src/minitoolbar.md#full-screen) |
| `F12` | Switch between [screen emulations](../menus/src/minitoolbar.md#screen-emulation): CRT, VGA blur, sharp |
| `Up` / `Down` | Scroll a picture larger than the screen |

###### Documentation written by Stephane Anquetil
