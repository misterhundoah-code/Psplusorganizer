# The shop

The page at /store/ (store/index.html): the whole shop in 3D, drawn with three.js (WebGPU, falling back to
WebGL), with TVs that play a game's trailer from YouTube.

How it stays quick with 1,500 boxes: the cases are one instanced mesh, the covers are one mesh per thumbnail
sheet, and only boxes near you get their own sharper cover. A box becomes a real object while you hold it (see
stockShelves and lift). Soft shadows are baked: vertex colours under the shelves, one canvas for the floor.

## The way in and out

The wall (index.html) and the shop share one picture: the shopfront exactly as the shop's camera first sees it. On the
wall a long strip of it is the header (`store/street/head*.webp`, and `head-far.webp` fills the corners while it grows). Tapping it grows the
full picture (`entry.webp`, or `entry-tall.webp` on a phone) until it fills the screen; store/index.html shows the same
picture while it loads; then the 3D takes over from the same spot, the door opens and the camera walks in. Coming back
does the reverse. For that to line up, four things have to agree:

- the spot you start from (`PAVEMENT`, `EYE` and the camera's two angles, 66 and 78 degrees, in main.js)
- the picture's size rules in store/index.html (`#poster`) and index.html (`#waypic`)
- the pieces cut from it: `CROPS` in index.html and the same numbers in `entry.py`
- the pictures themselves: after changing the front or the camera, serve the repo on port 8765 and run `entry.py`

The two pages pass each other one note, in the tab's own storage (`psplus-store`): what the wall was showing, the game
being carried across, and on the way back the game to open and what was marked. `/store/?game=astro-bot` arrives at that
game's shelf with the box in your hand, and `/?game=astro-bot` opens its window on the wall.

Marks made in the shop go straight into the wall's own saved lists. The rules (`stamp`, `setMark`) are copied from
index.html, so change them in both places.

## The pieces

- `build_aisle.py` picks the games and writes store/aisle.json, with IGDB cover ids and videos from data/igdb.json.
- `covers.py` downloads those IGDB covers into store/covers/ (run by .github/workflows/store.yml).
- `main.js` is the page's code. After changing it: `cd tools/store && npm install && npm run build`
  which writes store/store.js. Commit both.
