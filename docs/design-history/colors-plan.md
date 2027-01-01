# Plan: colors that match the CAD in AdvantageScope

> **Historical record.** First written on 2027-01-01, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: implemented 2027-01-01 on the `glb-colors` branch, waiting for review. Not yet looked at in AdvantageScope itself.

## Why

A student saw that every robot made by cad2ascope looks faded in AdvantageScope next to a built-in robot. Dark parts look grey, and purple looks lavender.

A color can be stored in two ways. **sRGB** is the 0 to 255 scale people pick colors on. **Linear light** measures how much light there is. The same color has different numbers on each scale: dark grey `#373737` is 55/255 = 0.216 in sRGB, but 0.038 in linear light.

- glTF defines a material's `baseColorFactor` as linear light.
- Onshape writes the sRGB color there instead (55/255 for `#373737`, in a raw export from Onshape 1.225).
- cad2ascope passed that number on unchanged.
- AdvantageScope follows glTF. Its loader sets the color with `LinearSRGBColorSpace`, and its renderer converts to sRGB for the screen (`outputColorSpace = SRGBColorSpace`). So the color was brightened one time too many, and `#373737` became `#808080` before any lighting. Both the 2026 and the 2027 app that come with WPILib do this, read from the installed apps on 2027-01-01.

The built-in robots hold linear numbers, so they look right.

## What changed

- `meshes.glb_bytes` writes linear light. It works the numbers out from the 8-bit sRGB color and writes them at full precision. trimesh would round them to 8 bits, and then the 64 darkest shades would share 14 numbers.
- Alpha (how see-through a part is) is not a color, so it stays as it was.
- Everywhere else, colors are still sRGB: reading, merging by color, and material names such as `color_373737ff`.
- `render.load_glb` takes the color from the material's name. It is exact, and it works for older models too, so the preview pictures did not change.

## Checked

- Every shade from 0 to 255 is written so that the glTF conversion gives back the same shade (`tests/test_build.py`).
- A real robot with 12 mechanisms: all previews are the same, byte for byte, before and after. New code also draws the same previews from a model that the old code made.
- The picture below shows a made-up robot before (left) and after (right). It was drawn with three.js 0.170, using AdvantageScope's material, light and color settings. It is not a screenshot of AdvantageScope.

![A made-up robot, faded on the left and with deep colors on the right](images/colors-before-after.jpg)

## Limits

- **Exports from other tools.** cad2ascope is built for Onshape's exports, and it reads every glTF color the way Onshape writes it. A mesh from a tool that already writes linear light would come out too dark, in the previews as before and now in AdvantageScope too.
- **If Onshape starts to follow glTF,** every color would come out too dark. The fix would go in `meshes._material_color`.
- **AdvantageScope's lights** make every robot, built-in ones included, a little darker than its CAD color. That is the viewer's choice, so cad2ascope does not correct for it.
- **Very dark colors.** AdvantageScope stores the linear color in 8 bits and rounds down, so the darkest shades (up to about `#0c0c0c`) show as black.
- **Other programs that read the `.glb` files** must treat the number as linear light too. cad2yaps uses it as sRGB for its `--visual` option, so it needs a matching change when it moves to a cad2ascope release with this fix.
- **Models already built** keep their faded colors until they are built again.
