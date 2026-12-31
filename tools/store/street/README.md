# The street outside the shop

Modelled and lit in Blender, then saved as flat pictures (store/street/), so it looks good and costs the browser
almost nothing. Everything borrowed is CC0.

1. In an empty work folder: `python3 get.py`, then unzip each file in `a/` into a folder of the same name.
2. Put Bungee, Archivo (bold) and Permanent Marker as .ttf in `f/`, under the names used in scene.py.
3. `pip install bpy`, then `WORK=<folder> python3 scene.py` (about 40 minutes on two cores) and `python3 cars.py`.
4. `python3 post.py <folder> store/street` makes the .webp files. The -s copies are for phones.
5. cars.glb: `gltf-transform weld`, `simplify --ratio 0.28 --error 0.004`, then `quantize`.

## The fittings inside

`kit.py` models the shelving, counter, TVs and the rest: `WORK=<folder> python3 kit.py`, then `gltf-transform weld` and
`gltf-transform meshopt --quantize-position 14 --quantize-color 8 --quantize-normal 8` into store/street/kit.glb.
In main.js, `fit.put(name, x, y, z, turn, length)` places a piece. All of it is original, nothing borrowed.

## Notes

The street is 72 m long and repeats. In scene.py y runs from 0 (the shops opposite) to -13.5 (our window).
