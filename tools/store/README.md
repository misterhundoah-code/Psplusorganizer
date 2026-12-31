# The shop

The page at /store/ (store/index.html): the whole shop in 3D, drawn with three.js (WebGPU, falling back to
WebGL), with TVs that play a game's trailer from YouTube.

How it stays quick with 1,500 boxes: the cases are one instanced mesh, the covers are one mesh per thumbnail
sheet, and only boxes near you get their own sharper cover. A box becomes a real object while you hold it (see
stockShelves and lift). Soft shadows are baked: vertex colours under the shelves, one canvas for the floor.

- `build_aisle.py` picks the games and writes store/aisle.json, with IGDB cover ids and videos from data/igdb.json.
- `covers.py` downloads those IGDB covers into store/covers/ (run by .github/workflows/store.yml).
- `main.js` is the page's code. After changing it: `cd tools/store && npm install && npm run build`
  which writes store/store.js. Commit both.
