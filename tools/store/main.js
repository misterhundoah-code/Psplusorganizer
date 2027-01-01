// Wall of PS Plus: the shop. Source for store/store.js (build: see tools/store/README.md).
// A whole rental store you can walk around: rows of double-sided shelves stocked by genre, TVs hanging from
// the ceiling, a counter by the door. Stocked with every game, or with what the wall was showing (the wall
// leaves their ids in sessionStorage). Pick up a box to read the back or watch its trailer on the nearest TV.
import * as THREE from "three/webgpu";
import { pass, uniform, texture, uv, positionWorld, cameraPosition, smoothstep, step, mix, float, vec2, lights, mx_noise_float } from "three/tsl";
import { bloom } from "three/examples/jsm/tsl/display/BloomNode.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import { makeMuzak } from "./muzak.js";

const $ = (id) => document.getElementById(id);
const CALM = matchMedia("(prefers-reduced-motion: reduce)").matches;
const TOUCH = matchMedia("(pointer: coarse)").matches;
const BLUE = "#1E3A9E", YELLOW = "#FFC925", INK = "#141a33";
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const hrs = (h) => (h ? (h < 10 ? h.toFixed(1).replace(/\.0$/, "") : Math.round(h)) + " h" : "");
const plat = (g) => g.sys || (g.p || []).join(", ");
const get = (u) => fetch(u).then((r) => (r.ok ? r.json() : Promise.reject(r.status)));
const sget = (k) => { try { return sessionStorage.getItem(k); } catch (e) { return null; } };
const rnd = (a, b) => a + Math.random() * (b - a);
// The note the wall and the shop pass each other in this tab: what the wall was showing, the game being carried
// across, and on the way back the game to open and what was marked in here.
const NOTE = "psplus-store";
const note = () => { try { const j = JSON.parse(sget(NOTE) || "null"); return j && typeof j === "object" ? j : {}; } catch (e) { return {}; } };
const pin = (o) => { try { sessionStorage.setItem(NOTE, JSON.stringify(Object.assign(note(), o))); } catch (e) {} };
const CARRIED = (new URLSearchParams(location.search).get("game") || "").slice(0, 140);   // /store/?game=… : arrive at that game's shelf, holding it
// the row of bulbs under "Opening the shop" comes on as things arrive
const bulbs = [...document.querySelectorAll("#entry .bulbs i")];
const lit = (f) => bulbs.forEach((b, i) => b.classList.toggle("on", i < Math.round(f * bulbs.length)));

// ---------- sound ----------
// Recorded effects are Kenney's CC0 packs (impact, RPG, foley, interface and retro sounds), packed into one
// file, store/sfx/sfx.mp3, with store/sfx/sfx.json giving each sound's start and length. The shop's hum
// and the passing cars are made here with the Web Audio API.
const SND = { ctx: null, buf: null, map: null, on: true, master: null, amb: null, loading: false };
try { SND.on = localStorage.getItem("psplus-shop-sound") !== "off"; } catch (e) {}
// background music (muzak.js): on by default, its own toggle, and quiet
SND.music = true;
try { SND.music = localStorage.getItem("psplus-shop-music") !== "off"; } catch (e) {}
function musicSync() {
  if (!SND.ctx) return;
  if (!SND.mz) SND.mz = makeMuzak(SND.ctx, SND.master, noiseBuf());
  if (SND.on && SND.music) SND.mz.start(); else SND.mz.stop();
}
function setMusic(on) {
  SND.music = on; try { localStorage.setItem("psplus-shop-music", on ? "on" : "off"); } catch (e) {}
  const b = $("mus"); if (b) { b.setAttribute("aria-pressed", String(on)); b.textContent = on ? "Music on" : "Music off"; }
  if (on) audioStart(); else musicSync();
}
function audioStart() {
  if (!SND.on) return;
  if (!SND.ctx) {
    const AC = window.AudioContext || window.webkitAudioContext; if (!AC) return;
    SND.ctx = new AC(); SND.master = SND.ctx.createGain(); SND.master.gain.value = 0.8; SND.master.connect(SND.ctx.destination);
  }
  if (SND.ctx.state === "suspended") SND.ctx.resume();
  if (!SND.buf && !SND.loading) {
    SND.loading = true;
    Promise.all([get("sfx/sfx.json"), fetch("sfx/sfx.mp3").then((r) => r.arrayBuffer())])
      .then(([map, ab]) => new Promise((ok, no) => SND.ctx.decodeAudioData(ab, ok, no)).then((b) => { SND.map = map; SND.buf = b; }))
      .catch(() => { SND.loading = false; });
  }
  ambience();
  musicSync();
}
function noiseBuf() {
  if (SND.noise) return SND.noise;
  const c = SND.ctx, b = c.createBuffer(1, c.sampleRate * 2, c.sampleRate), d = b.getChannelData(0);
  let last = 0; for (let i = 0; i < d.length; i++) { last = (last + 0.02 * (Math.random() * 2 - 1)) / 1.02; d[i] = last * 3.5; }   // brown noise
  return (SND.noise = b);
}
// where a sound sits relative to the listener: quieter with distance, panned left or right
let EAR = { x: 0, z: 0, yaw: 0 };
function place(x, z, near = 2, far = 16) {
  if (x === undefined) return { g: 1, pan: 0 };
  const dx = x - EAR.x, dz = z - EAR.z, d = Math.hypot(dx, dz);
  const g = d <= near ? 1 : Math.max(0, 1 - (d - near) / (far - near)) ** 1.6;
  // the camera looks down -z at yaw 0; right is +x
  const rx = Math.cos(EAR.yaw) * dx - Math.sin(EAR.yaw) * dz;
  return { g, pan: d > 0.01 ? Math.max(-1, Math.min(1, rx / Math.max(d, 1.5))) * 0.8 : 0 };
}
function out(gain, pan) {
  const c = SND.ctx, g = c.createGain(); g.gain.value = gain;
  if (c.createStereoPanner) { const p = c.createStereoPanner(); p.pan.value = pan; g.connect(p); p.connect(SND.master); }
  else g.connect(SND.master);
  return g;
}
function sfx(name, vol = 1, x, z, rate = 1) {
  if (!SND.on || !SND.buf || !SND.ctx || SND.ctx.state !== "running") return;
  const names = Array.isArray(name) ? name : [name], n = names[Math.floor(Math.random() * names.length)], at = SND.map[n]; if (!at) return;
  const { g, pan } = place(x, z); if (g < 0.02) return;
  const s = SND.ctx.createBufferSource(); s.buffer = SND.buf; s.playbackRate.value = rate * (0.94 + Math.random() * 0.12);
  s.connect(out(vol * g, pan)); s.start(0, at[0], at[1] + 0.02);
}
// a car going past outside, muffled by the glass
function carBy(x, z, dir) {
  if (!SND.on || !SND.ctx || SND.ctx.state !== "running") return;
  const c = SND.ctx, t = c.currentTime, { g, pan } = place(x, z, 4, 22); if (g < 0.03) return;
  const s = c.createBufferSource(); s.buffer = noiseBuf(); s.loop = true;
  const f = c.createBiquadFilter(); f.type = "lowpass"; f.frequency.setValueAtTime(300, t); f.frequency.linearRampToValueAtTime(700, t + 1.1); f.frequency.linearRampToValueAtTime(250, t + 2.6);
  const env = c.createGain(); env.gain.setValueAtTime(0.0001, t); env.gain.exponentialRampToValueAtTime(0.5 * g, t + 1.1); env.gain.exponentialRampToValueAtTime(0.0001, t + 2.6);
  let p = null;
  const k = 0.7 * Math.cos(EAR.yaw);   // the car crosses from one ear to the other, whichever way you face
  if (c.createStereoPanner) { p = c.createStereoPanner(); p.pan.setValueAtTime(-dir * k, t); p.pan.linearRampToValueAtTime(dir * k, t + 2.6); }
  s.connect(f); f.connect(env); if (p) { env.connect(p); p.connect(SND.master); } else env.connect(SND.master);
  s.start(t); s.stop(t + 2.7);
}
// the shop's background: a faint strip-light hum and street noise
function ambience() {
  if (!SND.ctx || SND.amb) return;
  const c = SND.ctx;
  const day = c.createGain(); day.gain.value = 0; day.connect(SND.master);
  const hum = c.createOscillator(); hum.frequency.value = 120; const hg = c.createGain(); hg.gain.value = 0.018; hum.connect(hg); hg.connect(day);
  const hum2 = c.createOscillator(); hum2.frequency.value = 240; const hg2 = c.createGain(); hg2.gain.value = 0.006; hum2.connect(hg2); hg2.connect(day);
  const st = c.createBufferSource(); st.buffer = noiseBuf(); st.loop = true; const sf = c.createBiquadFilter(); sf.type = "lowpass"; sf.frequency.value = 400;
  const sg = c.createGain(); sg.gain.value = 0.05; st.connect(sf); sf.connect(sg); sg.connect(day);
  hum.start(); hum2.start(); st.start();
  SND.amb = day; day.gain.setTargetAtTime(1, c.currentTime, 0.6);
}
// the service bell
function ding() {
  if (!SND.on || !SND.ctx || SND.ctx.state !== "running") return;
  const c = SND.ctx, t = c.currentTime;
  for (const [f, v] of [[2093, 0.3], [3140, 0.15], [4190, 0.07], [5270, 0.04]]) {
    const o = c.createOscillator(); o.frequency.value = f; const g = c.createGain();
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(v, t + 0.005); g.gain.exponentialRampToValueAtTime(0.0001, t + 1.8);
    o.connect(g); g.connect(SND.master); o.start(t); o.stop(t + 1.9);
  }
}
function setSound(on) {
  SND.on = on; try { localStorage.setItem("psplus-shop-sound", on ? "on" : "off"); } catch (e) {}
  const b = $("snd"); b.setAttribute("aria-pressed", String(on)); b.textContent = on ? "Sound on" : "Sound off";
  if (on) audioStart(); else if (SND.ctx) SND.ctx.suspend();
}

const SECTIONS = [
  ["JRPGs", ["JRPG"]], ["RPGs", ["RPG"]], ["Horror", ["Horror", "Survival"]], ["Roguelikes and Metroidvanias", ["Roguelike", "Metroidvania", "Soulslike"]],
  ["Shooters", ["Shooter"]], ["Action and stealth", ["Hack & Slash", "Stealth", "Action", "Other"]], ["Fighting", ["Fighting"]],
  ["Racing", ["Racing"]], ["Sports", ["Sports"]], ["Family and party", ["Family", "Party"]], ["Platformers", ["Platformer"]],
  ["Puzzle", ["Puzzle"]], ["Strategy and sims", ["Strategy", "Simulation"]], ["Adventure and story", ["Adventure", "Narrative"]],
  ["Open world", ["Open World"]], ["Arcade", ["Arcade"]],
];
// layout, in metres
const BW = 0.3, BH = 0.4, COLS = 12, ROWS = 4, SP = 0.5, PER_FACE = COLS * ROWS;
const SHELF_Y = [0.26, 0.76, 1.26, 1.76];
const CASE_H = BH + 0.034, CASE_D = 0.036;   // the case is a touch taller than its cover: the platform band shows above it
const GL = 6.4, GD = 0.72, PX = 2.7, ROWZ = GL / 2 + 1.4, CEIL = 3.0, EYE = 1.5, R = 0.3;
const TVW = 0.62, TVH = 0.465, TVY = 2.32;

// ---------- small helpers ----------
function canvasTex(w, h, draw) {
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  return t;
}
function wrap(ctx, text, x, y, maxW, lh, maxLines) {
  const words = String(text).split(/\s+/); let line = "", n = 0;
  for (const w of words) {
    const test = line ? line + " " + w : w;
    if (ctx.measureText(test).width > maxW && line) {
      if (++n === maxLines) { ctx.fillText(line.replace(/[,.;:]?$/, "…"), x, y); return y + lh; }
      ctx.fillText(line, x, y); y += lh; line = w;
    } else line = test;
  }
  if (line) { ctx.fillText(line, x, y); y += lh; }
  return y;
}
const sign = (text, sub, w = 1024, h = 256, bg = BLUE) => canvasTex(w, h, (x) => {
  x.fillStyle = bg; x.fillRect(0, 0, w, h);
  x.fillStyle = YELLOW; x.fillRect(0, 0, w, 14); x.fillRect(0, h - 14, w, 14);
  x.fillStyle = "#fff"; x.textAlign = "center"; x.textBaseline = "middle";
  let size = sub ? 96 : 116; x.font = `${size}px Bungee, "Arial Black", sans-serif`;
  while (x.measureText(text).width > w - 50 && size > 34) { size -= 6; x.font = `${size}px Bungee, "Arial Black", sans-serif`; }
  x.fillText(text, w / 2, sub ? h * 0.42 : h / 2 + 4);
  if (sub) { x.font = `600 36px Archivo, system-ui, sans-serif`; x.fillStyle = YELLOW; x.fillText(sub, w / 2, h * 0.8); }
});
function boxBack(g) {
  return canvasTex(480, 640, (x, w, h) => {
    x.fillStyle = "#f4f6fb"; x.fillRect(0, 0, w, h);
    x.fillStyle = BLUE; x.fillRect(0, 0, w, 150);
    x.fillStyle = "#fff"; x.font = "800 38px Archivo, system-ui, sans-serif"; x.textBaseline = "top";
    wrap(x, g.t, 24, 20, w - 140, 42, 3);
    if (g.m) {
      x.fillStyle = YELLOW; x.beginPath(); x.arc(w - 58, 62, 44, 0, 6.28); x.fill();
      x.fillStyle = INK; x.font = "44px 'Permanent Marker', cursive"; x.textAlign = "center"; x.textBaseline = "middle";
      x.fillText(g.m, w - 58, 66); x.textAlign = "left"; x.textBaseline = "top";
    }
    x.fillStyle = "#4a5170"; x.font = "600 23px Archivo, system-ui, sans-serif";
    x.fillText([g.y, plat(g), hrs(g.h)].filter(Boolean).join("  ·  "), 24, 170);
    x.fillStyle = INK; x.font = "23px Archivo, system-ui, sans-serif";
    wrap(x, g.d || "", 24, 214, w - 48, 31, 9);
    for (let i = 0; i < 44; i++) { x.fillStyle = i % 3 ? INK : "#f4f6fb"; x.fillRect(24 + i * 4.4, h - 74, (i * 7) % 3 + 1.5, 48); }
    x.fillStyle = BLUE; x.font = "24px Bungee, sans-serif"; x.textAlign = "right"; x.fillText("WALL OF PS PLUS", w - 24, h - 56);
  });
}
// Static scenery is merged into one mesh per material, so the whole shop is a handful of draw calls.
class Merger {
  constructor() { this.parts = new Map(); }
  // Texture coordinates are stretched to each face's size in metres, so a repeating texture (pegboard,
  // wallpaper, ceiling tiles) comes out the same size on every surface instead of squashed to fit.
  box(mat, w, h, d, x, y, z, ry = 0, shade) {
    const g = new THREE.BoxGeometry(w, h, d), uv = g.attributes.uv, dims = [[d, h], [d, h], [w, d], [w, d], [w, h], [w, h]];
    for (let f = 0; f < 6; f++) for (let v = f * 4; v < f * 4 + 4; v++) uv.setXY(v, uv.getX(v) * dims[f][0], uv.getY(v) * dims[f][1]);
    this.add(mat, g, x, y, z, ry, shade);
  }
  plane(mat, w, h, x, y, z, ry = 0, rx = 0, shade) {
    const g = new THREE.PlaneGeometry(w, h), uv = g.attributes.uv;
    for (let v = 0; v < uv.count; v++) uv.setXY(v, uv.getX(v) * w, uv.getY(v) * h);
    if (rx) g.rotateX(rx); this.add(mat, g, x, y, z, ry, shade);
  }
  // shade(x, y, z, normalY) gives each corner a brightness, before the part is moved into place. It stands in
  // for the soft shadow under a shelf, which would cost far too much to work out live.
  add(mat, g, x, y, z, ry, shade) {
    const pos = g.attributes.position, nor = g.attributes.normal, col = new Float32Array(pos.count * 3);
    for (let v = 0; v < pos.count; v++) col.fill(shade ? shade(pos.getX(v), pos.getY(v), pos.getZ(v), nor.getY(v)) : 1, v * 3, v * 3 + 3);
    g.setAttribute("color", new THREE.BufferAttribute(col, 3));
    if (ry) g.rotateY(ry);
    g.translate(x, y, z);
    const flat = g.index ? g.toNonIndexed() : g;
    if (!this.parts.has(mat)) this.parts.set(mat, []);
    this.parts.get(mat).push(flat);
    if (flat !== g) g.dispose();
  }
  build(group) {
    for (const [mat, gs] of this.parts) {
      let n = 0; gs.forEach((g) => (n += g.attributes.position.count));
      const out = new THREE.BufferGeometry();
      for (const name of ["position", "normal", "uv", "color"]) {
        const size = gs[0].attributes[name].itemSize, arr = new Float32Array(n * size); let o = 0;
        gs.forEach((g) => { arr.set(g.attributes[name].array, o); o += g.attributes[name].array.length; });
        out.setAttribute(name, new THREE.BufferAttribute(arr, size));
      }
      gs.forEach((g) => g.dispose());
      group.add(new THREE.Mesh(out, mat));
    }
  }
}

// Shelved the way a shop does it: "The Last of Us" under L, numbers under #.
const shelfKey = (t) => t.replace(/^(the|a|an)\s+/i, "").toLowerCase();
const letterOf = (t) => { const c = shelfKey(t).replace(/[^a-z0-9]/g, "")[0] || "#"; return /[a-z]/.test(c) ? c.toUpperCase() : "#"; };
function shelve(games, keepOrder) {
  const buckets = SECTIONS.map(([name, gs]) => ({ name, gs, games: [] }));
  for (const g of games) (buckets.find((b) => b.gs.some((x) => (g.g || []).includes(x))) || buckets[5]).games.push(g);
  const list = [], starts = [];
  for (const b of buckets) {
    if (!b.games.length) continue;
    if (!keepOrder) b.games.sort((a, c) => shelfKey(a.t).localeCompare(shelfKey(c.t)));   // A to Z, like a real shop
    starts.push({ name: b.name, at: list.length, n: b.games.length });
    b.games.forEach((g) => list.push({ g, sec: b.name }));
  }
  return { list, starts };
}

async function start() {
  const kitFile = fetch("street/kit.glb?v=2").then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error("the fittings didn't load")))); kitFile.catch(() => {});   // the biggest file, so it sets off first
  const [raw, boxList, artList, VIDS, THUMBS, ADDED, CATL, TRIALS] = await Promise.all([get("../data/games.json"), get("../data/box.json").catch(() => []),
    get("../data/art.json").catch(() => []), get("../data/videos.json").catch(() => ({})), get("thumbs.json").catch(() => null),
    get("../data/added.json").catch(() => ({})), get("../data/catalogue.json").catch(() => ({})), get("../data/trials.json").catch(() => null)]);
  lit(0.25);
  const GAMES = (Array.isArray(raw) ? raw : raw.games || []).filter((g) => !g.gone && g.t);
  const BYID = new Map(GAMES.map((g) => [g.id, g]));
  const BOX = new Set(Array.isArray(boxList) ? boxList : []), ART = new Set(Array.isArray(artList) ? artList : []);
  let fromWall = null;
  try { const j = JSON.parse(sget("psplus-store") || "null"); if (j && Array.isArray(j.ids) && j.ids.length) fromWall = { ids: j.ids.filter((id) => BYID.has(id)), label: String(j.label || "") }; } catch (e) {}
  if (fromWall && !fromWall.ids.length) fromWall = null;
  // "Leave out" filters in the shop's own menu, remembered between visits: PS3 streaming games, the other
  // classics (PS1, PS2, PSP), past monthly games that have since left (only playable if claimed back then),
  // and the Game trials wall.
  const LAST_MONTH = GAMES.reduce((m, g) => (g.e && g.e > m ? g.e : m), "");
  const HIDE = new Set();

  // ---------- your marks: the same ones as the wall ----------
  // Read from and written to the wall's own saved lists by the wall's own rules (setMark and stamp in index.html), so a
  // game marked in here is marked there too, and goes to your account the next time the wall is open.
  const readMap = (k) => { try { const v = JSON.parse(localStorage.getItem(k) || "null"); return v && typeof v === "object" && !Array.isArray(v) ? v : {}; } catch (e) { return {}; } };
  let MARKS = {}, RATE = {}, DATES = {};
  const readMarks = () => { MARKS = readMap("psplus-marks"); RATE = readMap("psplus-rate"); DATES = readMap("psplus-dates"); };
  readMarks();
  const MK = [["g", "▶", "Playing", "#D9690B"], ["u", "‖", "Paused", "#9A7300"], ["w", "★", "Want", "#1E3A9E"], ["p", "✓", "Played", "#1F8A4C"], ["b", "↩", "Bounced", "#E23D28"], ["x", "✕", "Not interested", "#5b6480"]];
  const today = () => { const d = new Date(); return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); };
  function stamp(id) {
    const mk = MARKS[id], t = Object.assign({}, DATES[id]);
    if (mk === "g") { if (!t.s) t.s = today(); delete t.f; } else if (mk === "p") { if (!t.f) t.f = today(); } else { delete t.f; if (mk !== "b" && mk !== "u") delete t.s; }
    if (mk !== "b") { delete t.why; delete t.retry; }
    if (mk !== "g" && mk !== "u") delete t.pg;
    if (mk !== "g" && mk !== "p" && mk !== "u") delete t.hr;
    if (t.s || t.f || t.hr || t.pg || (t.why && t.why.length)) DATES[id] = t; else delete DATES[id];
  }
  function saveMarks(id) {
    try { localStorage.setItem("psplus-marks", JSON.stringify(MARKS)); localStorage.setItem("psplus-rate", JSON.stringify(RATE)); localStorage.setItem("psplus-dates", JSON.stringify(DATES)); } catch (e) { return false; }
    pin({ marked: [...new Set([...(note().marked || []), id])].slice(-60) }); return true;
  }
  function setMark(id, k) {
    readMarks();   // the wall may be open in another tab
    if (MARKS[id] === k) delete MARKS[id]; else MARKS[id] = k;
    if (MARKS[id] !== "p") delete RATE[id];
    stamp(id); saveMarks(id);
  }
  function setRating(id, n) { readMarks(); if (MARKS[id] !== "p") return; if (RATE[id] === n) delete RATE[id]; else RATE[id] = n; saveMarks(id); }
  try { (localStorage.getItem("psplus-shop-hide") || "").split(",").filter(Boolean).forEach((k) => HIDE.add(k)); } catch (e) {}
  const LEAVE = {
    s3: (g) => !!g.s3,
    cl: (g) => !!g.cl && !g.s3,
    mo: (g) => !g.cat && !g.cl && !!g.e && g.e < LAST_MONTH,
    dn: (g) => "pbx".includes(MARKS[g.id] || "-"),   // played, bounced off or not interested
  };
  const leftOut = (g) => !g.trial && g.id !== CARRIED && Object.keys(LEAVE).some((k) => HIDE.has(k) && LEAVE[k](g));
  try { await Promise.all(["96px Bungee", "800 38px Archivo", "44px 'Permanent Marker'", "40px VT323"].map((f) => document.fonts.load(f))); } catch (e) {}

  // Graphics quality. "lite" for phones and slower machines, "full" for the rest; "auto" picks one and steps
  // down if the frame rate struggles. The visitor can choose in the shop's menu.
  const QUALITY = {
    lite: { lite: true, dpr: 1.25, cap: 110, near: 5, lights: 0 },
    full: { dpr: 2, cap: 300, near: 9, lights: 3, glow: true },
    // for powerful computers: shelf covers at the full size of the images the site already has (330x440 rather
    // than 132x176), more of them and sharper rendering. Never picked automatically.
    max: { dpr: 2.5, cap: 420, near: 12, lights: 3, glow: true, sharp: true },
  };
  let qPick = "auto"; try { qPick = localStorage.getItem("psplus-shop-quality") || "auto"; } catch (e) {}
  const slowDevice = TOUCH || (navigator.deviceMemory && navigator.deviceMemory <= 4) || (navigator.hardwareConcurrency && navigator.hardwareConcurrency <= 4);
  let qName = qPick === "auto" ? (slowDevice ? "lite" : "full") : qPick;
  let Q = QUALITY[qName];
  const renderer = new THREE.WebGPURenderer({ antialias: true, forceWebGL: location.hash.includes("webgl") });
  await renderer.init(); lit(0.45);
  $("engine").textContent = renderer.backend && renderer.backend.isWebGPUBackend ? "Drawn with WebGPU" : "Drawn with WebGL";
  renderer.setPixelRatio(Math.min(devicePixelRatio, Q.dpr));
  renderer.toneMapping = THREE.NeutralToneMapping;
  $("stage").appendChild(renderer.domElement);
  const el = renderer.domElement;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#0b1130"); scene.fog = new THREE.Fog("#a9b0cc", 22, 90);   // a little haze down the long aisles
  const camera = new THREE.PerspectiveCamera(66, 1, 0.1, 60);   // a tighter near/far range gives the depth test more precision
  // Strip-lit and even, like the real thing: soft light from everywhere, a little more from above, and
  // reflections from a plain lit room so plastic and vinyl catch the ceiling lights.
  const hemi = new THREE.HemisphereLight("#fffaf2", "#d8d2d0", 1.25); scene.add(hemi);
  const sun = new THREE.DirectionalLight("#fff4e2", 0.95); sun.position.set(2.5, 7, 4); scene.add(sun);
  let selfie = null;
  try {
    const pm = new THREE.PMREMGenerator(renderer), room = new RoomEnvironment();
    scene.environment = pm.fromScene(room, 0.03).texture; scene.environmentIntensity = 0.4;
    // once the shelves are up, swap the plain room for a picture of the shop itself, so every shiny edge
    // picks up the real ceiling lights, the blue shelving and the dark street
    selfie = () => {
      try { scene.environment = pm.fromScene(scene, 0.015, 0.1, 60, { position: new THREE.Vector3(0, 1.5, S.zFront - 3.2) }).texture; scene.environmentIntensity = 0.95; } catch (e) { console.warn(e); }
    };
  } catch (e) {}
  // neon, ceiling lights and TV screens bloom a little; everything else is left alone
  let glow = null;
  function setGlow(on) {
    if (on && !glow) {
      const sp = pass(scene, camera), col = sp.getTextureNode("output");
      glow = new THREE.RenderPipeline(renderer); glow.outputNode = col.add(bloom(col, 0.28, 0.45, 1.05));
    }
  }

  // how much of the reflection under a surface shows: next to none looking down, plenty at a low angle
  const graze = () => cameraPosition.sub(positionWorld).normalize().y.abs().oneMinus();
  const NEON = new THREE.Color(1.7, 1.7, 1.7);
  const std = (color, roughness, o = {}) => new THREE.MeshStandardMaterial({ color, roughness, vertexColors: true, ...o });
  const M = {
    wood: std("#ffffff", 0.75), shelf: std("#f3f4f8", 0.45), cap: std("#2446b8", 0.5), edge: std(YELLOW, 0.4),
    strip: new THREE.MeshBasicMaterial({ color: new THREE.Color(1.9, 1.86, 1.76) }),   // brighter than white, so it glows
    frame: std("#c5cbdb", 0.4, { metalness: 0.3 }),
    wall: std("#ffffff", 0.9), trim: std("#1d358f", 0.7), ceil: std("#ffffff", 1), tile: new THREE.MeshStandardNodeMaterial({ color: "#ffffff", roughness: 0.2, vertexColors: true, transparent: true }),
    blank: new THREE.MeshStandardMaterial({ color: "#3b4a86", roughness: 0.5, vertexColors: true }),
    tv: std("#26272d", 0.4), pole: std("#7c8394", 0.35, { metalness: 0.6 }),
    door: std("#2446b8", 0.55), counter: std("#ffffff", 0.35), top: std("#f4efe2", 0.25),
    back: new THREE.MeshStandardMaterial({ color: "#e9ecf5", roughness: 0.6 }),
  };
  // game cases, coloured by platform like the ones on the wall
  const CASE = { k5: "#f6f8fc", k4: "#1f55cf", k3: "#4a4e5c", kc: "#17181d", tr: "#0f7d8c" };
  const caseKind = (g) => g.trial ? "tr" : g.cl ? (g.s3 ? "k3" : "kc") : (g.p || []).includes("PS5") ? "k5" : "k4";
  const shadeUp = (g, h, lo) => { const pos = g.attributes.position, c = new Float32Array(pos.count * 3); for (let v = 0; v < pos.count; v++) c.fill(lo + (1 - lo) * (0.5 - pos.getY(v) / h), v * 3, v * 3 + 3); g.setAttribute("color", new THREE.BufferAttribute(c, 3)); return g; };
  const caseGeo = new THREE.BoxGeometry(BW, CASE_H, CASE_D); caseGeo.translate(0, (CASE_H - BH) / 2, 0);
  const caseShelf = shadeUp(new THREE.BoxGeometry(BW, CASE_H, CASE_D), CASE_H, 0.62); caseShelf.translate(0, (CASE_H - BH) / 2, 0);
  const FACE_W = BW - 0.012, FACE_H = BH - 0.012, FACE_Z = CASE_D / 2 + 0.0012;
  const faceGeo = new THREE.PlaneGeometry(FACE_W, FACE_H);                                  // the cover on a box in your hand
  const faceShelf = shadeUp(new THREE.PlaneGeometry(FACE_W, FACE_H), FACE_H, 0.84);          // and on the shelf, darker under the shelf above
  const caseMats = {}; for (const k in CASE) caseMats[k] = new THREE.MeshStandardMaterial({ color: CASE[k], roughness: 0.3 });
  const caseAll = new THREE.MeshStandardMaterial({ color: "#ffffff", roughness: 0.3, vertexColors: true });
  // the carpet and the terrazzo by the door are pictures made from CC0 material scans (store/street/CREDITS.txt)
  const surf = (n, srgb = true) => { const t = new THREE.TextureLoader().load(`tex/${n}.webp?v=1`); if (srgb) t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; return t; };
  const carpetTex = surf("carpet"), carpetN = Q.lite ? null : surf("carpet-n", false);
  carpetTex.wrapS = carpetTex.wrapT = THREE.RepeatWrapping;
  // Surface textures, drawn here rather than downloaded (about 1.5 MB of graphics memory in all). Each tile is a
  // set size in metres; the merged scenery's texture coordinates are in metres too (see Merger).
  const tile = (size, metres, draw) => { const t = canvasTex(size, size, draw); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(1 / metres, 1 / metres); return t; };
  let ts = 11; const tr = () => ((ts = (ts * 9301 + 49297) % 233280) / 233280);
  const grain = (x, w, h, n, a) => { for (let i = 0; i < n; i++) { x.fillStyle = `rgba(${tr() < 0.5 ? "0,0,0" : "255,255,255"},${tr() * a})`; x.fillRect(tr() * w, tr() * h, 1 + tr() * 2, 1 + tr() * 2); } };
  // the gondolas: pale pegboard, holes every 2.5 cm
  M.wood.map = tile(256, 0.4, (x, w, h) => {
    x.fillStyle = "#d9dfee"; x.fillRect(0, 0, w, h); grain(x, w, h, 900, 0.04);
    x.fillStyle = "#a9b3cc"; for (let i = 8; i < w; i += 16) for (let j = 8; j < h; j += 16) { x.beginPath(); x.arc(i, j, 2.4, 0, 6.3); x.fill(); }
  });
  // the walls, floor to ceiling: skirting, cream with a faint stripe, then a yellow line and the blue band the neon hangs on
  M.wall.map = canvasTex(256, 768, (x, w, h) => {
    const Y = (m) => h - (m / CEIL) * h;
    x.fillStyle = "#f1e9d8"; x.fillRect(0, 0, w, h);
    for (let i = 0; i < w; i += 64) { x.fillStyle = "rgba(190,165,120,.13)"; x.fillRect(i, 0, 30, h); }
    grain(x, w, h, 5000, 0.035);
    x.fillStyle = "#16277a"; x.fillRect(0, 0, w, Y(2.2)); x.fillStyle = YELLOW; x.fillRect(0, Y(2.2), w, 14);
    for (const [a, b, k] of [[Y(0.14), Y(1.1), 0.24], [0, Y(2.55), 0.3]]) { const g = x.createLinearGradient(0, a, 0, b); g.addColorStop(0, `rgba(30,22,40,${k})`); g.addColorStop(1, "rgba(30,22,40,0)"); x.fillStyle = g; x.fillRect(0, Math.min(a, b), w, Math.abs(b - a)); }
    x.fillStyle = "#1d358f"; x.fillRect(0, Y(0.14), w, h); x.fillStyle = "rgba(0,0,0,.22)"; x.fillRect(0, Y(0.14) - 3, w, 3);
  });
  M.wall.map.wrapS = M.wall.map.wrapT = THREE.RepeatWrapping; M.wall.map.repeat.set(1 / 1.0, 1 / CEIL);
  // the ceiling: acoustic tiles in a metal grid
  M.ceil.map = tile(256, 1.2, (x, w, h) => {
    x.fillStyle = "#eeece6"; x.fillRect(0, 0, w, h); grain(x, w, h, 2600, 0.08);
    x.fillStyle = "#c9c8c8"; x.fillRect(0, 0, w, 4); x.fillRect(0, h / 2 - 2, w, 4); x.fillRect(0, 0, 4, h); x.fillRect(w / 2 - 2, 0, 4, h);
  });
  // vinyl tiles by the door and counter
  M.tile.map = surf("floor"); M.tile.map.repeat.set(1 / 1.2, 1 / 1.2);
  // polished: the shop hangs upside down underneath, and the floor lets a little of it through at a low angle
  M.tile.opacityNode = float(0.96).sub(graze().pow(3).mul(0.26));
  // the counter: red laminate with a fleck
  M.counter.map = tile(128, 0.5, (x, w, h) => { x.fillStyle = "#d42a3f"; x.fillRect(0, 0, w, h); grain(x, w, h, 700, 0.09); });
  // the price cards on the shelf edges
  const ticketMat = new THREE.MeshStandardMaterial({ roughness: 0.6, map: canvasTex(128, 48, (x, w, h) => {
    x.fillStyle = "#fbfaf4"; x.fillRect(0, 0, w, h); x.fillStyle = "#1d358f"; x.fillRect(0, 0, 34, h); x.fillStyle = "#ffc925"; x.beginPath(); x.arc(17, 24, 9, 0, 6.3); x.fill();
    x.fillStyle = "#3a3f55"; x.fillRect(44, 9, 72, 7); x.fillStyle = "#9aa0b4"; x.fillRect(44, 22, 54, 4); for (let i = 0; i < 18; i++) if (i % 3) { x.fillStyle = "#3a3f55"; x.fillRect(44 + i * 4, 32, 2, 9); }
  }) });
  // letter tabs for the shelves: one sheet of #, A to Z
  const LETTERS = "#ABCDEFGHIJKLMNOPQRSTUVWXYZ";
  const tabTex = canvasTex(512, 256, (x, w, h) => {
    for (let i = 0; i < LETTERS.length; i++) {
      const cx = (i % 8) * 64, cy = Math.floor(i / 8) * 64;
      x.fillStyle = YELLOW; x.fillRect(cx + 2, cy + 2, 60, 60); x.strokeStyle = "#0E1636"; x.lineWidth = 4; x.strokeRect(cx + 4, cy + 4, 56, 56);
      x.fillStyle = "#0E1636"; x.font = "42px Bungee, 'Arial Black', sans-serif"; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText(LETTERS[i], cx + 32, cy + 35);
    }
  });
  const tabMat = new THREE.MeshStandardMaterial({ map: tabTex, side: THREE.DoubleSide, roughness: 0.5, emissive: "#ffffff", emissiveMap: tabTex, emissiveIntensity: 0.25 });
  const TVTEX = (() => { const c = document.createElement("canvas"); c.width = 160; c.height = 120; const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return { c, t, ctx: c.getContext("2d") }; })();
  const tvMat = new THREE.MeshBasicMaterial({ map: TVTEX.t });
  let tvLabel = ["CH 3", "PICK UP A BOX"];

  // ---------- the shop front and the street outside ----------
  // Outside is a night street that was modelled and lit in Blender (tools/store/street/) and saved as pictures:
  // the building fronts seen straight on, and the pavements and road seen from above. Here they are two flat
  // planes, 72 m long and repeating, with real cars, streetlamps and wet reflections on top. All of it ignores
  // the shop's lights and haze, so it costs next to nothing and looks the same from the back of the shop.
  const poolTex = canvasTex(128, 128, (x, w, h) => {
    const g = x.createRadialGradient(64, 64, 0, 64, 64, 64); for (let i = 0; i <= 10; i++) g.addColorStop(i / 10, `rgba(255,190,110,${(0.62 * (1 - i / 10) ** 3).toFixed(3)})`);
    x.fillStyle = g; x.fillRect(0, 0, w, h);
  });
  const beamTex = canvasTex(256, 128, (x, w, h) => {   // a headlight's throw: two soft lobes on the road, fading out
    for (const y of [0.4, 0.6]) for (let i = 0; i < 26; i++) {
      const t = i / 25, cx = (0.06 + t * 0.6) * w, r = (0.07 + t * 0.34) * h, a = 0.075 * (1 - t) ** 1.4, g = x.createRadialGradient(cx, h * (0.5 + (y - 0.5) * (1 + t)), 0, cx, h * (0.5 + (y - 0.5) * (1 + t)), r);
      g.addColorStop(0, `rgba(255,236,196,${a})`); g.addColorStop(1, "rgba(255,236,196,0)"); x.fillStyle = g; x.fillRect(0, 0, w, h);
    }
  });
  const OUT = {
    pool: new THREE.MeshBasicMaterial({ map: poolTex, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false }),
    beam: new THREE.MeshBasicMaterial({ map: beamTex, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false, side: THREE.DoubleSide }),
    glass: new THREE.MeshBasicMaterial({ color: "#a8c8ff", transparent: true, opacity: 0.045, depthWrite: false, side: THREE.DoubleSide }),
    shine: new THREE.MeshBasicMaterial({ color: "#232220", transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false, side: THREE.DoubleSide }),
  };
  const SKY = new THREE.Color("#0b1130"), ROAD = { near: 3.4, far: 10.9, wall: 13.5, len: 72 };
  const STREET = { asked: false, cars: null, mats: null, tex: {} };
  function streetMats() {
    if (STREET.mats) return STREET.mats;
    const blank = new THREE.DataTexture(new Uint8Array([9, 13, 34, 255]), 1, 1); blank.colorSpace = THREE.SRGBColorSpace; blank.needsUpdate = true;
    const T = (n, wrap) => {
      const t = loader.load(`street/${n}${Q.lite ? "-s" : ""}.webp?v=1`); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; if (wrap) t.wrapS = THREE.RepeatWrapping; return t;
    };
    const front = new THREE.MeshBasicMaterial({ map: T("front", true), fog: false });
    // the road is wet: below it hangs an upside-down, smeared copy of the street, and the road lets it through
    const wet = new THREE.MeshBasicMaterial({ map: T("front-wet", true), fog: false, side: THREE.DoubleSide });
    const ground = new THREE.MeshBasicNodeMaterial({ fog: false, transparent: true });
    ground.colorNode = texture(T("ground", true), uv());
    const v = uv().y, road = smoothstep(0.244, 0.258, v).mul(smoothstep(0.8, 0.814, v).oneMinus());
    const puddle = smoothstep(-0.15, 0.45, mx_noise_float(positionWorld.xz.mul(0.42)));
    ground.opacityNode = float(1).sub(graze().pow(3).mul(mix(float(0.22), mix(float(0.45), float(0.92), puddle), road)));
    const card = (n) => new THREE.MeshBasicMaterial({ map: T(n), transparent: true, alphaTest: 0.03, fog: false, side: THREE.DoubleSide });
    return (STREET.mats = { front, wet, ground, lamp: card("lamp"), hydrant: card("hydrant"), bin: card("bin") });
  }
  // Four cars, modelled for this street (street/cars.glb). They're lit only by a picture of the street around them.
  const PAINT = ["#6d1420", "#16305f", "#b9b6ac", "#1f3d2c", "#20242c", "#5d6a78", "#7a5a1c"];
  function loadCars() {
    if (STREET.asked) return; STREET.asked = true;
    const env = loader.load("street/env.webp?v=1", () => {
      env.mapping = THREE.EquirectangularReflectionMapping; env.colorSpace = THREE.SRGBColorSpace;
      new GLTFLoader().load("street/cars.glb?v=1", (gl) => {
        const make = {}, mk = (n, o, k) => { const m = new THREE.MeshStandardNodeMaterial({ ...o, fog: false }); m.envMap = env; m.envMapIntensity = k; m.lightsNode = lights([]); return (make[n] = m); };
        mk("glass", { color: "#05070b", roughness: 0.06, metalness: 0.2 }, 9); mk("dark", { color: "#0a0a0b", roughness: 0.6 }, 5); mk("rim", { color: "#a9adb3", roughness: 0.25, metalness: 0.9 }, 7);
        make.head = new THREE.MeshBasicMaterial({ color: new THREE.Color(2.4, 2.2, 1.8), fog: false }); make.tail = new THREE.MeshBasicMaterial({ color: new THREE.Color(1.9, 0.09, 0.05), fog: false });
        STREET.paint = (c) => { const m = new THREE.MeshStandardNodeMaterial({ color: c, roughness: 0.26, metalness: 0.35, fog: false }); m.envMap = env; m.envMapIntensity = 11; m.lightsNode = lights([]); return m; };
        STREET.paints = PAINT.map(STREET.paint); STREET.cab = STREET.paint("#c78a12"); STREET.white = STREET.paint("#c9ccd0");
        gl.scene.traverse((o) => { if (o.isMesh) { o.userData.part = o.material.name; if (make[o.userData.part]) o.material = make[o.userData.part]; } });
        STREET.cars = ["sedan", "sedan", "hatch", "hatch", "van", "taxi"].map((n) => [n, gl.scene.getObjectByName(n)]).filter(([, o]) => o);
        if (S && S.street) S.street.cars.forEach(carModel);
      });
    });
  }
  function carModel(car) {
    if (!STREET.cars) return;
    if (car.model) car.c.remove(car.model);
    const [name, src] = STREET.cars[Math.floor(Math.random() * STREET.cars.length)], paint = name === "taxi" ? STREET.cab : name === "van" ? STREET.white : STREET.paints[Math.floor(Math.random() * STREET.paints.length)];
    const g = (car.model = new THREE.Group()), up = src.clone(); up.traverse((o) => { if (o.isMesh && o.userData.part === "paint") o.material = paint; }); g.add(up);
    if (!Q.lite) { const dn = new THREE.Group(); dn.add(up.clone()); dn.scale.y = -1; g.add(dn); }   // its reflection in the wet road
    car.c.add(g);
  }
  // Builds the front wall (kick plate, glass, door, header), the window lettering and neon, and the street.
  function storefront(group, mg, own, halfW, zFront) {
    const dX = -halfW + 2, dW = 1.2, gTop = 2.5, gBot = 0.5, FL = Math.PI;
    const spans = [[-halfW, dX - dW / 2], [dX + dW / 2, halfW]];
    for (const [a, b] of spans) {
      const w = b - a, cx = (a + b) / 2;
      mg.plane(M.trim, w, gBot, cx, gBot / 2, zFront, FL);
      const glass = new THREE.Mesh(own(new THREE.PlaneGeometry(w - 0.6, gTop - gBot)), OUT.glass);
      glass.position.set(cx, (gTop + gBot) / 2, zFront); group.add(glass);
      for (const e of [a + 0.15, b - 0.15]) mg.box(M.trim, 0.3, gTop - gBot, 0.12, e, (gTop + gBot) / 2, zFront - 0.06);
      const n = Math.max(1, Math.round((w - 0.6) / 2.4));
      for (let i = 1; i < n; i++) mg.box(M.pole, 0.06, gTop - gBot, 0.08, a + 0.3 + (i * (w - 0.6)) / n, (gTop + gBot) / 2, zFront - 0.04);
      mg.box(M.pole, w - 0.6, 0.06, 0.1, cx, gBot + 0.03, zFront - 0.05); mg.box(M.pole, w - 0.6, 0.06, 0.1, cx, gTop - 0.03, zFront - 0.05);
    }
    mg.plane(M.trim, halfW * 2, CEIL - gTop, 0, (CEIL + gTop) / 2, zFront, FL);
    // the glass door under the EXIT sign
    mg.plane(M.trim, dW, gTop - 2.2, dX, 2.35, zFront - 0.001, FL);
    for (const e of [-1, 1]) mg.box(M.pole, 0.06, 2.2, 0.1, dX + e * (dW / 2 - 0.03), 1.1, zFront - 0.05);
    mg.box(M.pole, dW, 0.06, 0.1, dX, 2.2, zFront - 0.05);
    // lettering painted on the glass, the right way round from the street (so mirrored from inside)
    // inside one pane, clear of the bars (ourFront spaces them the same way)
    const spanR = spans[1], glW = spanR[1] - spanR[0] - 0.6, panes = Math.max(1, Math.round(glW / 2.4)), letW = Math.min(4, glW / panes - 0.3);
    const letTx = own(canvasTex(1024, 300, (x, w, h) => {
      x.translate(w, 0); x.scale(-1, 1); x.textAlign = "center"; x.fillStyle = YELLOW;
      x.font = `92px Bungee, "Arial Black", sans-serif`; x.fillText("WALL OF PS PLUS", w / 2, 120);
      x.font = `600 46px Archivo, system-ui, sans-serif`; x.fillStyle = "#fff"; x.fillText("Rentals · Recommendations · Open late", w / 2, 210);
    }));
    const letters = new THREE.Mesh(own(new THREE.PlaneGeometry(letW, letW * 0.29)), own(new THREE.MeshBasicMaterial({ map: letTx, transparent: true, depthWrite: false, side: THREE.DoubleSide })));
    letters.position.set(spanR[0] + 0.3 + ((panes >> 1) + 0.5) * (glW / panes), 2.0, zFront - 0.015); letters.rotation.y = FL; group.add(letters);
    const neonTx = own(canvasTex(512, 200, (x, w, h) => {
      x.translate(w, 0); x.scale(-1, 1); x.strokeStyle = "#ff3355"; x.lineWidth = 8; x.shadowColor = "#ff3355"; x.shadowBlur = 26;
      x.beginPath(); x.roundRect(20, 20, w - 40, h - 40, 40); x.stroke();
      x.fillStyle = "#ff6b80"; x.font = `110px Bungee, "Arial Black", sans-serif`; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText("OPEN", w / 2, h / 2 + 6);
    }));
    const neonMat = own(new THREE.MeshBasicMaterial({ map: neonTx, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide }));
    const neon = new THREE.Mesh(own(new THREE.PlaneGeometry(1.0, 0.39)), neonMat);
    neon.position.set(spanR[1] - 1.3, 1.0, zFront - 0.03); neon.rotation.y = FL; group.add(neon);

    // the street
    const mt = streetMats(), W = ROAD.len * 2, zW = zFront + ROAD.near, zR = zFront + ROAD.far, zF = zFront + ROAD.wall, G = -0.02;
    const street = new THREE.Group();
    const strip = (mat, h) => { const g = own(new THREE.PlaneGeometry(W, h)), t = g.attributes.uv; for (let i = 0; i < t.count; i++) t.setX(i, t.getX(i) * 2 + 0.5); const m = new THREE.Mesh(g, mat); street.add(m); return m; };
    const fac = strip(mt.front, 18); fac.position.set(0, 9 + G, zF); fac.rotation.y = Math.PI;
    const wet = strip(mt.wet, 18); wet.position.set(0, G - 9, zF); wet.rotation.y = Math.PI; wet.scale.y = -1;
    const gr = strip(mt.ground, ROAD.wall); gr.rotation.set(-Math.PI / 2, 0, Math.PI); gr.position.set(0, G, (zFront + zF) / 2); gr.renderOrder = -3;
    // streetlamps on our side, a hydrant and a bin: cut-outs that turn to face you, with their reflections
    const cards = [], lamps = [];
    const card = (mat, w, h, x, z) => { for (const up of Q.lite ? [1] : [1, -1]) { const m = new THREE.Mesh(own(new THREE.PlaneGeometry(w, h)), mat); m.position.set(x, G + (up * h) / 2, z); m.scale.y = up; street.add(m); cards.push(m); } };
    const halo = (x, z, r) => { const m = new THREE.Mesh(own(new THREE.PlaneGeometry(r, r)), OUT.pool); m.position.set(x, 3.95, z); street.add(m); cards.push(m); return m; };
    for (let lx = -36; lx <= 36; lx += 18) { card(mt.lamp, 1, 4.4, lx, zW - 0.4); lamps.push({ head: halo(lx, zW - 0.45, 2.6), x: lx, z: zW - 0.4 }); }
    for (let lx = -45; lx <= 45; lx += 18) halo(lx, zR + 0.3, 3.4);
    card(mt.hydrant, 0.5, 0.85, -0.5, zW - 0.5); card(mt.bin, 0.8, 0.95, 1.4, zW - 0.55);
    street.position.x = dX + 10.01; group.add(street);   // laid out for the full shop, whose door is at -10.01: keep the lamps clear of ours
    const cars = [0, 1].map((lane) => {
      const c = new THREE.Group(), beam = new THREE.Mesh(own(new THREE.PlaneGeometry(8, 3.4)), OUT.beam); beam.rotation.x = -Math.PI / 2; beam.position.set(6.1, 0.03, 0); c.add(beam);
      const z = lane ? zW + 5.6 : zW + 1.95, dir = lane ? -1 : 1;
      c.position.set(-dir * 44, G, z); c.rotation.y = dir > 0 ? 0 : Math.PI;
      c.visible = false; street.add(c);
      const car = { c, dir, wait: 2 + lane * 5 + Math.random() * 4, speed: 0, W: 76 }; carModel(car); return car;
    });
    return { cars, cards, lamps, neon, neonMat, W, zW, zR, zF, street };
  }
  // ---------- our own front, from the pavement ----------
  // What you see before you walk in. The wall, the sign and the paving are pictures made in Blender to match the street
  // (tools/store/street/front.py); the door, and everything through the glass, is the real shop. It is all laid out from
  // the middle of the door, so a small shop gets the same front with fewer windows and the next building closer.
  const FRONT = { l: -9.1, shop: -2, bay: 0.9, r: 9.9, h: 6.7, pics: null };
  function frontMats() {
    if (FRONT.pics) return FRONT.pics;
    const waits = [], T = (n) => { let t; waits.push(new Promise((ok) => { t = loader.load(`street/${n}${Q.lite ? "-s" : ""}.webp?v=1`, ok, undefined, ok); })); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; };
    const wetMap = loader.load("street/shop-wet.webp?v=1"); wetMap.colorSpace = THREE.SRGBColorSpace;
    const at = { z: uniform(0), x: uniform(0) };   // where the glass and the door are
    const wall = new THREE.MeshBasicMaterial({ map: T("shop"), alphaTest: 0.5, alphaToCoverage: true, fog: false });
    const sign = new THREE.MeshBasicMaterial({ map: T("shop-sign"), transparent: true, depthWrite: false, fog: false });
    // the paving is damp: each point looks up at the front it would mirror, and adds a smear of it
    const apron = new THREE.MeshBasicNodeMaterial({ fog: false, transparent: true, depthWrite: false }), pic = texture(T("shop-apron"), uv());
    const look = positionWorld.sub(cameraPosition), reach = at.z.sub(positionWorld.z).div(look.z.add(1e-5)).clamp(-90, 90), hx = positionWorld.x.add(look.x.mul(reach)).sub(at.x), hy = look.y.negate().mul(reach);
    const puddle = smoothstep(-0.35, 0.4, mx_noise_float(positionWorld.xz.mul(0.55))), low = graze().pow(2.2);
    const shine = texture(wetMap, vec2(hx.sub(FRONT.l).div(FRONT.r - FRONT.l), hy.div(FRONT.h))).rgb.mul(step(0, reach)).mul(smoothstep(FRONT.h - 1.2, FRONT.h, hy).oneMinus());
    apron.colorNode = pic.rgb.mul(mix(float(0.66), float(0.46), puddle)).add(shine.mul(low).mul(mix(float(0.3), float(1.05), puddle)));
    apron.opacityNode = pic.a.mul(float(1).sub(graze().pow(3).mul(0.3).mul(step(reach, 0))));
    // the glass from outside: the street opposite, mirrored exactly, more of it the more sideways you look
    const glassOut = new THREE.MeshBasicNodeMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false });
    const over = at.z.add(ROAD.wall).sub(positionWorld.z).div(look.z.negate().add(1e-5)).clamp(0, 90), sx = positionWorld.x.add(look.x.mul(over)), sy = positionWorld.y.add(look.y.mul(over));
    const side = look.normalize().z.abs().oneMinus();
    glassOut.colorNode = texture(streetMats().front.map, vec2(sx.sub(at.x).sub(10.01).div(-ROAD.len).add(1.5), sy.div(18))).rgb.mul(step(0, sy)).mul(mix(float(0.13), float(0.75), side.pow(2)));
    const flat = (c) => new THREE.MeshBasicMaterial({ color: c, vertexColors: true, fog: false });
    FRONT.pics = { at, wall, sign, apron, glassOut, mull: flat("#1a2f86"), rail: flat("#1c338f"), lip: flat("#101d58"), sill: flat("#4a463e"), pull: flat("#b9a06a"), ready: Promise.all(waits) };
    return FRONT.pics;
  }
  function ourFront(group, own, halfW, zFront) {
    const f = frontMats(), dX = -halfW + 2, W = FRONT.r - FRONT.l, out = new THREE.Group(); f.at.x.value = dX; f.at.z.value = zFront; group.add(out);
    // the wall: next door and the doorway once, then windows for as long as the shop is, then next door again, mirrored
    const pos = [], uvs = [], idx = [], quad = (x0, x1, u0, u1) => { const n = pos.length / 3; pos.push(x0, 0, 0, x1, 0, 0, x1, FRONT.h, 0, x0, FRONT.h, 0); uvs.push(u0, 0, u1, 0, u1, 1, u0, 1); idx.push(n, n + 1, n + 2, n, n + 2, n + 3); };
    const U = (x) => (x - FRONT.l) / W, end = halfW - dX;
    quad(FRONT.l, FRONT.bay, 0, U(FRONT.bay));
    // further along it runs back and forth over the piece with no sign on it. Both turning points are halfway between two lamps, so nothing looks doubled.
    for (let x = FRONT.bay, a = FRONT.bay, b = 8.36; x < end - 0.3; x += Math.abs(b - a), a = b, b = b === 8.36 ? 3.87 : 8.36) { const x1 = Math.min(end - 0.3, x + Math.abs(b - a)); quad(x, x1, U(a), U(a + (x1 - x) * Math.sign(b - a))); }
    quad(end - 0.3, end, U(FRONT.shop + 0.27), U(FRONT.shop)); quad(end, end + FRONT.shop - FRONT.l, U(FRONT.shop), 0);
    const g = own(new THREE.BufferGeometry()); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2)); g.setIndex(idx);
    const wall = new THREE.Mesh(g, f.wall); wall.position.set(dX, -0.02, zFront + 0.03); out.add(wall);
    const sign = new THREE.Mesh(own(new THREE.PlaneGeometry(4.4, 2)), f.sign); sign.position.set(dX + 0.1, 3.48, zFront + 0.42); sign.renderOrder = 3; out.add(sign);
    // the paving is one picture too. In front of a long shop it goes on in the same way, turning at the joints between slabs.
    const ap = [], au = [], ai = [], slab = (x0, x1, a, b) => { const n = ap.length / 3; ap.push(x0, -2.3, 0, x1, -2.3, 0, x1, 2.3, 0, x0, 2.3, 0); a = a / 18 + 0.5; b = b / 18 + 0.5; au.push(a, 0, b, 0, b, 1, a, 1); ai.push(n, n + 1, n + 2, n, n + 2, n + 3); };
    if (end < 8) slab(-9, 9, -9, 9);
    else {
      slab(-9, 5.63, -9, 5.63);
      for (let x = 5.63, a = 5.63, b = 1.68; x < end; x += Math.abs(b - a), [a, b] = [b, a]) { const x1 = Math.min(end, x + Math.abs(b - a)); slab(x, x1, a, a + (x1 - x) * Math.sign(b - a)); }
      slab(end, end + 7, -2, -9);
    }
    const ag = own(new THREE.BufferGeometry()); ag.setAttribute("position", new THREE.Float32BufferAttribute(ap, 3)); ag.setAttribute("uv", new THREE.Float32BufferAttribute(au, 2)); ag.setIndex(ai);
    const apron = new THREE.Mesh(ag, f.apron); apron.rotation.x = -Math.PI / 2; apron.position.set(dX, -0.016, zFront + 2.3); apron.renderOrder = -2; out.add(apron);
    // window bars and glass, as they look from the dark side
    const mg = new Merger(), gl = new THREE.Group(); out.add(gl);
    for (const [a, b] of [[-halfW, dX - 0.6], [dX + 0.6, halfW]]) {
      const w = b - a - 0.6, n = Math.max(1, Math.round(w / 2.4)), cx = (a + b) / 2;
      for (let i = 1; i < n; i++) mg.plane(f.mull, 0.07, 2, a + 0.3 + (i * w) / n, 1.5, zFront + 0.006);
      for (const y of [0.53, 2.47]) mg.plane(f.mull, w, 0.07, cx, y, zFront + 0.006);
      const m = new THREE.Mesh(own(new THREE.PlaneGeometry(w, 2)), f.glassOut); m.position.set(cx, 1.5, zFront + 0.012); m.renderOrder = 2; gl.add(m);
    }
    mg.box(f.sill, 1.2, 0.07, 0.2, dX, -0.018, zFront + 0.02);   // the step under the door
    // gold words along the fascia, as many as fit
    for (const [word, x, wd] of [["NEW ARRIVALS", 3.5, 2.3], ["CLASSICS", 5.95, 1.5], ["GAME TRIALS", 8.25, 2.1], ["TOP RATED", 11, 1.75], ["MONTHLY GAMES", 14, 2.5], ["TRAILERS", 17.1, 1.5]]) {
      if (x + wd / 2 > end - 0.5) break;
      const tx = own(canvasTex(1024, 128, (c, w, h) => {
        c.textAlign = "center"; c.textBaseline = "middle"; let fs = 104; do { c.font = `${fs}px Bungee, sans-serif`; fs -= 4; } while (c.measureText(word).width > w - 30);
        c.fillStyle = "rgba(4,8,30,.75)"; c.fillText(word, w / 2 + 3, h / 2 + 11); const g = c.createLinearGradient(0, 16, 0, h - 16); g.addColorStop(0, "#ffe08a"); g.addColorStop(0.45, "#f3b92c"); g.addColorStop(1, "#a8741a"); c.fillStyle = g; c.fillText(word, w / 2, h / 2 + 4);
      }));
      const m = new THREE.Mesh(own(new THREE.PlaneGeometry(wd, wd / 8)), own(new THREE.MeshBasicMaterial({ map: tx, transparent: true, depthWrite: false, fog: false }))); m.position.set(dX + x, 2.81, zFront + 0.05); m.renderOrder = 1; out.add(m);
    }
    mg.build(out); out.children.forEach((c) => c.isMesh && own(c.geometry));
    // the door: hung on its left side, and it swings both ways
    const leaf = new THREE.Group(), dw = 1.1, dh = 2.16, dm = new Merger(); leaf.position.set(dX - dw / 2, 0, zFront - 0.02); out.add(leaf);
    for (const [x0, x1, y0, y1] of [[0, 0.085, 0.02, dh], [dw - 0.085, dw, 0.02, dh], [0.085, dw - 0.085, dh - 0.1, dh], [0.085, dw - 0.085, 0.02, 0.26]]) {
      dm.box(M.cap, x1 - x0, y1 - y0, 0.045, (x0 + x1) / 2, (y0 + y1) / 2, 0); dm.plane(f.rail, x1 - x0, y1 - y0, (x0 + x1) / 2, (y0 + y1) / 2, 0.0235);
    }
    for (const x of [0.085, dw - 0.085]) dm.plane(f.lip, 0.012, dh - 0.36, x, (dh - 0.1 + 0.26) / 2, 0.024);
    dm.box(M.pole, dw - 0.24, 0.04, 0.035, dw / 2, 1.02, -0.055); dm.box(f.pull, 0.032, 0.46, 0.03, dw - 0.15, 1.12, 0.06);
    dm.build(leaf); leaf.children.forEach((c) => own(c.geometry));
    const gp = own(new THREE.PlaneGeometry(dw - 0.17, dh - 0.36)), gy = (dh - 0.1 + 0.26) / 2;
    for (const [mat, z, o] of [[OUT.glass, 0, 0], [f.glassOut, 0.004, 2]]) { const m = new THREE.Mesh(gp, mat); m.position.set(dw / 2, gy, z); m.renderOrder = o; leaf.add(m); }
    // a card hangs in the glass: OPEN to the street, and the way back to the wall from inside
    const card = (inside) => canvasTex(512, 300, (x, w, h) => {
      x.fillStyle = "#fbfaf4"; x.beginPath(); x.roundRect(6, 6, w - 12, h - 12, 26); x.fill(); x.lineWidth = 12; x.strokeStyle = inside ? BLUE : "#d7263d"; x.beginPath(); x.roundRect(20, 20, w - 40, h - 40, 18); x.stroke();
      x.textAlign = "center"; x.textBaseline = "middle"; x.fillStyle = inside ? BLUE : "#d7263d";
      if (inside) { x.font = "56px Bungee, sans-serif"; x.fillText("BACK TO", w / 2, 112); x.fillText("THE WALL", w / 2, 190); }
      else { x.font = "600 44px Archivo, sans-serif"; x.fillText("Come in, we're", w / 2, 84); x.font = "118px Bungee, sans-serif"; x.fillText("OPEN", w / 2, 184); }
    });
    for (const inside of [false, true]) {
      const m = new THREE.Mesh(own(new THREE.PlaneGeometry(0.42, 0.246)), own(new THREE.MeshBasicMaterial({ map: own(card(inside)), color: inside ? "#ffffff" : "#e9e2d2", transparent: true, alphaTest: 0.4, fog: false })));
      m.position.set(dw / 2, 1.5, inside ? -0.014 : 0.014); if (inside) m.rotation.y = Math.PI; m.renderOrder = 1; leaf.add(m);
    }
    const hit = new THREE.Mesh(own(new THREE.BoxGeometry(1.1, 2.3, 0.1))); hit.position.set(dX, 1.15, zFront); hit.visible = false; hit.updateMatrixWorld(); out.add(hit);
    return { group: out, leaf, hit, x: dX, a: 0, to: 0 };
  }

  // Cars pass now and then.
  function tickStreet(dt, now) {
    const st = S.street, me = P.x - st.street.position.x;
    for (const m of st.cards) m.rotation.y = Math.atan2(camera.position.x - st.street.position.x - m.position.x, camera.position.z - m.position.z);
    for (const car of st.cars) {
      if (!car.c.visible) { car.wait -= dt; if (car.wait <= 0) { car.c.visible = true; car.heard = false; carModel(car); car.speed = 7 + Math.random() * 4; car.c.position.x = -car.dir * (car.W / 2 + 6); } continue; }
      car.c.position.x += car.dir * car.speed * dt;
      const ahead = car.dir * (me - car.c.position.x);
      if (!car.heard && ahead > 0 && ahead < 11) { car.heard = true; carBy(P.x, car.c.position.z, car.dir); }
      if (Math.abs(car.c.position.x) > car.W / 2 + 6) { car.c.visible = false; car.wait = 4 + Math.random() * 10; }
    }
  }

  // ---------- decoration: posters, neon, a popcorn machine, the returns box and a stack of baskets ----------
  const POSTERS = [
    { bg: "#d7263d", fg: "#fff", big: "BE KIND", small: "Please rewind", icon: "tape" },
    { bg: YELLOW, fg: INK, big: "NEW RELEASES", small: "Every Tuesday", icon: "star" },
    { bg: BLUE, fg: "#fff", big: "LATE FEES?", small: "We don't talk about late fees", icon: "clock" },
    { bg: "#1d6b3a", fg: "#fff", big: "FREE POPCORN", small: "For members, while it lasts", icon: "pop" },
    { bg: "#141a33", fg: YELLOW, big: "NO SLEEPING", small: "In the aisles. We did ask.", icon: "moon" },
    { bg: "#7a3cff", fg: "#fff", big: "STAFF PICK", small: "Ask at the counter", icon: "cover" },
  ];
  function posterTex(pz, coverImg) {
    return canvasTex(256, 368, (x, w, h) => {
      x.fillStyle = pz.bg; x.fillRect(0, 0, w, h);
      x.strokeStyle = pz.fg; x.lineWidth = 6; x.strokeRect(10, 10, w - 20, h - 20);
      x.fillStyle = pz.fg; x.textAlign = "center";
      let fs = 40; x.font = `${fs}px Bungee, "Arial Black", sans-serif`;
      while (x.measureText(pz.big).width > w - 40 && fs > 18) { fs -= 2; x.font = `${fs}px Bungee, "Arial Black", sans-serif`; }
      x.fillText(pz.big, w / 2, 70);
      const cy = 190;
      if (pz.icon === "tape") { x.fillRect(48, cy - 46, 160, 92); x.fillStyle = pz.bg; x.beginPath(); x.arc(96, cy, 22, 0, 6.28); x.arc(160, cy, 22, 0, 6.28); x.fill(); x.fillRect(96, cy - 8, 64, 16); }
      else if (pz.icon === "star") { x.beginPath(); for (let i = 0; i < 10; i++) { const r = i % 2 ? 30 : 70, a = -Math.PI / 2 + (i * Math.PI) / 5; x.lineTo(w / 2 + Math.cos(a) * r, cy + Math.sin(a) * r); } x.fill(); }
      else if (pz.icon === "clock") { x.lineWidth = 10; x.beginPath(); x.arc(w / 2, cy, 60, 0, 6.28); x.stroke(); x.beginPath(); x.moveTo(w / 2, cy); x.lineTo(w / 2, cy - 42); x.moveTo(w / 2, cy); x.lineTo(w / 2 + 30, cy + 10); x.stroke(); }
      else if (pz.icon === "pop") { x.fillStyle = "#fff"; x.beginPath(); x.moveTo(84, cy - 30); x.lineTo(172, cy - 30); x.lineTo(160, cy + 64); x.lineTo(96, cy + 64); x.fill(); x.fillStyle = "#d7263d"; for (let i = 0; i < 4; i++) x.fillRect(92 + i * 20, cy - 30, 9, 94); x.fillStyle = "#fff3c4"; for (let i = 0; i < 9; i++) { x.beginPath(); x.arc(92 + (i % 5) * 18, cy - 38 - Math.floor(i / 5) * 14, 13, 0, 6.28); x.fill(); } }
      else if (pz.icon === "moon") { x.beginPath(); x.arc(w / 2, cy, 58, 0, 6.28); x.fill(); x.fillStyle = pz.bg; x.beginPath(); x.arc(w / 2 + 26, cy - 16, 52, 0, 6.28); x.fill(); x.fillStyle = pz.fg; x.font = "28px Bungee, sans-serif"; x.fillText("Z z z", w / 2 + 36, cy + 44); }
      else if (pz.icon === "cover" && coverImg) { x.drawImage(coverImg, w / 2 - 66, cy - 88, 132, 176); x.strokeRect(w / 2 - 66, cy - 88, 132, 176); }
      x.fillStyle = pz.fg; x.font = "600 21px Archivo, system-ui, sans-serif"; wrap(x, pz.small, w / 2, 316, w - 44, 24, 2);
    });
  }
  function neonTex(text, col, w = 512, h = 160) {
    return canvasTex(w, h, (x) => {
      x.shadowColor = col; x.shadowBlur = 24; x.strokeStyle = col; x.lineWidth = 5; x.font = `${Math.floor(h * 0.55)}px Bungee, "Arial Black", sans-serif`;
      x.textAlign = "center"; x.textBaseline = "middle"; x.strokeText(text, w / 2, h / 2 + 4); x.fillStyle = "#fff"; x.globalAlpha = 0.55; x.fillText(text, w / 2, h / 2 + 4);
    });
  }
  function wallNeon(own, title, col, side, halfW, z) {   // the lit name over a wall unit
    const tw = Math.max(512, title.length * 72 + 80), tx = own(neonTex(title, col, tw, 160));
    const m = new THREE.Mesh(own(new THREE.PlaneGeometry(0.42 * tw / 160, 0.42)), own(new THREE.MeshBasicMaterial({ color: NEON, map: tx, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending })));
    m.position.set(side * (halfW - 0.02), 2.6, z); m.rotation.y = side > 0 ? -Math.PI / 2 : Math.PI / 2; return m;
  }
  const DM = {
    chrome: new THREE.MeshStandardMaterial({ color: "#c9ccd6", roughness: 0.25, metalness: 0.8 }),
    bell: new THREE.MeshStandardMaterial({ color: "#e4c46a", roughness: 0.25, metalness: 0.35, emissive: "#3a2a00", emissiveIntensity: 0.4 }),
  };
  function decorate(group, fit, own, obstacles, halfW, zBack, zFront, wallEnd, wallStart) {
    const flatOn = (tex, w, h, x, y, z, ry, extra = {}) => {
      const m = new THREE.Mesh(own(new THREE.PlaneGeometry(w, h)), own(new THREE.MeshStandardMaterial({ map: tex, roughness: 0.7, ...extra })));
      m.position.set(x, y, z); m.rotation.y = ry; group.add(m); return m;
    };
    // posters along whatever's left of the side walls between the shelving and the front corner
    const best = GAMES.filter((g) => g.m >= 88 && BOX.has(g.id) && !leftOut(g));
    let pi = 0;
    for (const side of [-1, 1]) {
      const z1 = (side < 0 ? wallStart : zFront - 5.7) - 0.6, z0 = Math.max(zBack + 1, wallEnd[side] + 0.7), n = Math.max(z1 > z0 - 0.1 ? 1 : 0, Math.min(6, Math.floor((z1 - z0) / 1.5) + 1));
      for (let i = 0; i < n; i++) {
        const z = z1 - (n > 1 ? (i * (z1 - z0)) / (n - 1) : 0), pz = POSTERS[pi++ % POSTERS.length], tex = own(posterTex(pz, null));
        fit.put("posterframe", side * halfW, 1.32, z, side > 0 ? -Math.PI / 2 : Math.PI / 2);
        flatOn(tex, 0.88, 1.26, side * (halfW - 0.032), 1.32, z, side > 0 ? -Math.PI / 2 : Math.PI / 2);
        if (pz.icon === "cover" && best.length) { const img = new Image(); img.onload = () => { const t2 = posterTex(pz, img); tex.image = t2.image; tex.needsUpdate = true; t2.dispose(); }; img.src = coverURL(best[Math.floor(Math.random() * best.length)]); }
      }
    }
    // neon over the back wall's staff doors and down the left wall by the door
    const nAdd = (text, col, w, h, x, y, z, ry) => {
      const m = new THREE.Mesh(own(new THREE.PlaneGeometry(w, h)), own(new THREE.MeshBasicMaterial({ color: NEON, map: own(neonTex(text, col)), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending })));
      m.position.set(x, y, z); m.rotation.y = ry; group.add(m); return m;
    };
    // (a narrow shop has no room for them beside the shop's own sign)
    const neons = halfW < 7.6 ? [] : [nAdd("GAMES", "#ff4fd8", 1.7, 0.53, -halfW + 5.2, 2.58, zBack + 0.02, 0), nAdd("RENTALS", "#4fd8ff", 1.8, 0.56, halfW - 5.2, 2.58, zBack + 0.02, 0),
      ];
    // framed lightboxes along the back wall, each with a top-rated game's cover
    const bill = best.slice().sort(() => Math.random() - 0.5), room = halfW * 2 - 6.2, nB = Math.min(bill.length, Math.max(1, Math.floor(room / 1.75)));   // room: from one staff door to the other
    for (let i = 0; i < nB; i++) {
      const g = bill[i], x = -room / 2 + ((i + 0.5) * room) / nB, w = 0.9, h = 1.2;
      fit.put("lightbox", x, 1.32, zBack);
      const mat = own(new THREE.MeshBasicMaterial({ color: "#20264a" })), m = new THREE.Mesh(own(new THREE.PlaneGeometry(w, h)), mat);
      m.position.set(x, 1.32, zBack + 0.073); group.add(m);
      loader.load(coverURL(g), (t) => { if (S && S.group !== group) return t.dispose(); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; own(t); mat.map = t; mat.color.set("#f2f2f2"); mat.needsUpdate = true; });
    }
    // the returns box by the door
    const rx = -halfW + 4.7, rz = zFront - 0.42;   // clear of the spot by the door where you start
    fit.put("returns", rx, 0, rz);
    flatOn(own(sign("RETURNS", null, 512, 160)), 0.6, 0.19, rx, 0.68, rz - 0.2525, Math.PI);
    obstacles.push({ x0: rx - 0.4, x1: rx + 0.4, z0: rz - 0.3, z1: rz + 0.3 });
    // a stack of baskets just inside the door
    const bx = -halfW + 0.55, bz = zFront - 1.6;
    fit.put("baskets", bx, 0, bz, Math.PI / 2);
    // and a gumball machine beside the returns bin
    const gx = rx + 0.85, gz = zFront - 0.4;
    fit.put("gumball", gx, 0, gz); obstacles.push({ x0: gx - 0.18, x1: gx + 0.18, z0: gz - 0.18, z1: gz + 0.18 });
    obstacles.push({ x0: bx - 0.3, x1: bx + 0.3, z0: bz - 0.24, z1: bz + 0.24 });
    return { neons };
  }


  // ---------- the fittings: shelving, counter, TVs and so on, modelled in Blender (tools/store/street/kit.py) ----------
  // Each piece is drawn as many times as it's needed in one go. Its soft shadows are baked into its corners.
  const KM = {
    blue: M.cap, yellow: M.edge, white: M.shelf, cream: M.top, glassy: new THREE.MeshStandardMaterial({ color: "#dfeaff", roughness: 0.05, transparent: true, opacity: 0.1, depthWrite: false }),
    dark: std("#15161b", 0.55), black: std("#25262c", 0.38), steel: std("#9aa1b0", 0.34, { metalness: 0.55 }), chrome: std("#e2e6ec", 0.14, { metalness: 0.92 }),
    red: std("#cf2438", 0.32), beige: std("#d3c8ae", 0.5), screen: std("#27507a", 0.12, { emissive: "#123a5c", emissiveIntensity: 0.9 }), corn: std("#ffe7a0", 0.75),
    gum0: std("#ff4f70", 0.25), gum1: std("#ffc21a", 0.25), gum2: std("#3f98ff", 0.25), gum3: std("#5fd8a4", 0.25), gum4: std("#f4f6fb", 0.25),
  };
  const KIT = await (async () => {
    const gl = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(await kitFile, "street/"), kit = {}; lit(0.65);
    gl.scene.updateMatrixWorld(true);
    // plain unpacked copies, so no two pieces share a buffer that a restock might throw away
    const plain = (a, n) => { const o = new THREE.BufferAttribute(new Float32Array(a.count * n), n); for (let i = 0; i < a.count; i++) for (let k = 0; k < n; k++) o.setComponent(i, k, a.getComponent(i, k)); return o; };
    gl.scene.traverse((o) => {
      if (!o.isMesh) return;
      let top = o; while (top.parent !== gl.scene) top = top.parent;
      const g = new THREE.BufferGeometry(); g.setAttribute("position", plain(o.geometry.attributes.position, 3)); g.setAttribute("normal", plain(o.geometry.attributes.normal, 3)); g.setAttribute("color", plain(o.geometry.attributes.color, 3)); g.setIndex(new THREE.BufferAttribute(new Uint16Array(o.geometry.index.array), 1));
      g.applyMatrix4(o.matrixWorld); (kit[top.name] ||= []).push([g, KM[o.material.name] || M.shelf]);
    });
    return kit;
  })();
  // what shows in the polished floor: the big shapes near the door on a phone, a few more elsewhere
  const BIG = new Set(["counter", "table", "returns"]), MORE = new Set(["endcap", "run", "topper", "endframe", "tv", "gumball", "baskets"]);
  function fitter() {
    const at = new Map();
    return {
      put(name, x, y, z, ry = 0, len = 1) { if (!at.has(name)) at.set(name, []); at.get(name).push(new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), ry), new THREE.Vector3(1, 1, len))); },
      build(group, under, own) {
        for (const [name, ms] of at) for (const [g0, mat] of KIT[name]) {
          const g = own(g0.clone()), m = own(new THREE.InstancedMesh(g, mat, ms.length)); ms.forEach((q, i) => m.setMatrixAt(i, q)); group.add(m);
          if (mat !== KM.glassy && (BIG.has(name) || (!Q.lite && MORE.has(name)))) { const r = own(new THREE.InstancedMesh(own(g0.clone()), mat, ms.length)); ms.forEach((q, i) => r.setMatrixAt(i, q)); under.add(r); }
        }
      },
    };
  }

  // ---------- the shop (rebuilt when the stock changes) ----------
  let S = null;   // the current shop: group, boxes, obstacles, grid, tvs...
  const loader = new THREE.TextureLoader();
  const coverURL = (g) => g.img ? `../${g.img}` : BOX.has(g.id) ? `../box/${encodeURIComponent(g.id)}.webp` : ART.has(g.id) ? `../art/${encodeURIComponent(g.id)}.webp` : "";
  // The full-size cover, for the box in your hand.
  function coverTex(g, ready) {
    const t = new THREE.Texture(); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
    const url = coverURL(g);
    if (url) loader.load(url, (tx) => { t.image = tx.image; if (!BOX.has(g.id)) { t.repeat.set(0.75, 1); t.offset.set(0.125, 0); } t.needsUpdate = true; if (ready) ready(); });
    return t;
  }
  // Every cover also sits on a shared sheet (store/thumbs/), 64 to a sheet, so a whole shelf fills in from one
  // small download. The covers on one sheet are drawn together as one mesh; sharper single covers sit just in
  // front of it as you get close.
  const TH = new Map(), sheetMats = [], NOTH = { sheet: -1, ox: 0, oy: 0, sx: 1, sy: 1 };
  if (THUMBS && THUMBS.ids) THUMBS.ids.forEach((id, i) => {
    const per = THUMBS.cols * THUMBS.rows, k = i % per, c = k % THUMBS.cols, r = Math.floor(k / THUMBS.cols), e = 0.02;
    TH.set(id, { sheet: Math.floor(i / per), ox: (c + e) / THUMBS.cols, oy: 1 - (r + 1 - e) / THUMBS.rows, sx: (1 - 2 * e) / THUMBS.cols, sy: (1 - 2 * e) / THUMBS.rows });
  });
  const sheetState = [];   // undefined: not asked for, 1: loading, 2: ready
  const sheetsIn = (n) => new Promise((ok) => { const look = () => (sheetState.filter((x) => x === 2).length >= Math.min(n, sheetState.filter((x) => x).length) ? ok() : setTimeout(look, 60)); look(); });
  function loadSheets(order) {
    for (const n of order) {
      if (sheetState[n]) continue; sheetState[n] = 1;
      loader.load(`thumbs/${n}.webp?v=${THUMBS.ids.length}`, (t) => {
        t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
        sheetMats[n] = new THREE.MeshStandardMaterial({ map: t, roughness: 0.34, vertexColors: true }); sheetState[n] = 2;
        if (S) for (const lot of S.lots) if (lot.fronts.has(n)) lot.fronts.get(n).material = sheetMats[n];
      }, undefined, () => { sheetState[n] = 0; });
    }
  }
  // A small cover for the shelf: the image is drawn down to 132x176 as it arrives, so each one takes about
  // a sixth of the graphics memory of the full image. Square art is cropped to the box shape here.
  function smallTex(g) {
    const W = Q.sharp ? 330 : 132, H = Q.sharp ? 440 : 176;
    const c = document.createElement("canvas"); c.width = W; c.height = H;
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = Q.sharp ? 8 : 2;
    const url = coverURL(g); if (!url) return t;
    const img = new Image(); img.decoding = "async";
    img.onload = () => {
      if (t.userData.gone) return;
      const x = c.getContext("2d"), sq = !BOX.has(g.id), sw = sq ? img.width * 0.75 : img.width;
      x.imageSmoothingQuality = "high";
      x.drawImage(img, sq ? img.width * 0.125 : 0, 0, sw, img.height, 0, 0, W, H);
      t.needsUpdate = true; t.userData.ok = true; if (t.userData.ready) t.userData.ready();
    };
    img.src = url;
    return t;
  }
  // One game box. Boxes on the shelves are drawn in bulk (see stockShelves), so this is only a stand-in that
  // knows where the box is; it joins the scene as a real box while you're holding it.
  function standIn(g, bx, by, bz, s, yaw = s * Math.PI / 2, lean = -0.1) {
    const b = new THREE.Mesh(caseGeo, caseMats[caseKind(g)]);
    b.position.set(bx, by, bz); b.rotation.set(0, yaw, 0, "YXZ"); b.rotateX(lean);
    b.updateMatrix(); b.matrixWorld.copy(b.matrix);
    b.userData = { g, i: 0, th: TH.get(g.id) || NOTH, home: { p: b.position.clone(), q: b.quaternion.clone() }, loaded: false };
    return b;
  }
  const forget = (b) => { setCover(b, false); const u = b.userData; if (u.full) u.full.dispose(); if (u.backMat) { u.backMat.map && u.backMat.map.dispose(); u.backMat.dispose(); } };
  function build(kind) {
    if (S) { scene.remove(S.group); S.dispose.forEach((d) => d.dispose()); S.boxes.forEach(forget); if (S.mine) S.mine.dispose.forEach((d) => d.dispose()); loaded = 0; anim.length = 0; }
    const games = (kind === "wall" && fromWall ? fromWall.ids.map((id) => BYID.get(id)).filter(Boolean) : GAMES).filter((g) => !leftOut(g));
    const { list, starts } = shelve(games, kind === "wall");
    const G = Math.max(4, Math.ceil(list.length / (PER_FACE * 2))), C = Math.ceil(G / 2);
    // a small stock is spread out with room between the boxes, instead of filling one run and leaving the rest bare
    const few = list.length <= PER_FACE * 4, runs = Math.min(8, Math.max(4, Math.ceil(list.length / 48) * 2));
    const COL = few ? Math.min(COLS, Math.max(1, Math.ceil(list.length / runs / ROWS))) : COLS, GAP = Math.min(1.45, (COLS * SP) / COL), PF = COL * ROWS;
    const halfW = ((C - 1) / 2) * PX + GD / 2 + 2.2;
    const zBack = -ROWZ - GL / 2 - 2.4, zFront = ROWZ + GL / 2 + 5.5;
    const group = new THREE.Group(), dispose = [], mg = new Merger(), boxes = [], obstacles = [], tvs = [], faces = [], tabs = [], tickets = [], fit = fitter(), alpha = kind !== "wall";
    const own = (o) => { dispose.push(o); return o; };
    const makeBox = (...a) => { const b = standIn(...a); boxes.push(b); return b; };
    // floor, ceiling, walls
    const zTile = ROWZ + GL / 2 + 0.75;   // carpet between the shelves, terrazzo by the door
    carpetTex.repeat.set((halfW * 2) / 1.8, (zTile - zBack) / 1.8); if (carpetN) carpetN.repeat.set((halfW * 2) / 0.9, (zTile - zBack) / 0.9);
    const floor = new THREE.Mesh(own(new THREE.PlaneGeometry(halfW * 2, zTile - zBack)), own(new THREE.MeshStandardMaterial({ map: carpetTex, normalMap: carpetN, roughness: 1, envMapIntensity: 0.8 })));
    floor.rotation.x = -Math.PI / 2; floor.position.set(0, 0, (zBack + zTile) / 2); group.add(floor);
    mg.plane(M.tile, halfW * 2, zFront - zTile, 0, 0, (zTile + zFront) / 2, 0, -Math.PI / 2);
    mg.box(M.pole, halfW * 2, 0.012, 0.05, 0, 0.004, zTile);
    mg.plane(M.ceil, halfW * 2, zFront - zBack, 0, CEIL, (zBack + zFront) / 2, 0, Math.PI / 2);
    mg.plane(M.wall, halfW * 2, CEIL, 0, CEIL / 2, zBack, 0);
    const street = storefront(group, mg, own, halfW, zFront), door = ourFront(group, own, halfW, zFront);
    mg.plane(M.wall, zFront - zBack, CEIL, -halfW, CEIL / 2, (zBack + zFront) / 2, Math.PI / 2); mg.plane(M.wall, zFront - zBack, CEIL, halfW, CEIL / 2, (zBack + zFront) / 2, -Math.PI / 2);
    // light panels in the ceiling over every aisle and across the front
    const panels = [];
    const panel = (x, z, w, d) => { panels.push([x, z, w, d]); mg.box(M.frame, w + 0.08, 0.03, d + 0.08, x, CEIL - 0.005, z); mg.box(M.strip, w, 0.03, d, x, CEIL - 0.012, z); };
    for (let i = 0; i <= C; i++) { const x = (i - C / 2) * PX; for (let z = zBack + 1.4; z < zTile - 0.6; z += 2.4) panel(x, z, 0.5, 1.2); }
    for (let x = -halfW + 1.6; x < halfW - 1; x += 2.4) for (const z of [zTile + 1.2, zFront - 1.4]) panel(x, z, 1.2, 0.5);
    // a run of shelving: pegboard back (shaded under each shelf), blue ends, white shelves with a yellow lip
    const bays = [0.08, ...SHELF_Y, 2.2];
    function gondola(mg, x, z, depth, len, sides) {
      const two = sides.length > 1, wall = two ? "" : "wall";
      for (const s of sides) {
        for (let b = 0; b < bays.length - 1; b++) {
          const y0 = bays[b], h = bays[b + 1] - y0;
          mg.plane(M.wood, len, h, x + s * 0.03, y0 + h / 2, z, s * Math.PI / 2, 0, (_, y) => (b === bays.length - 2 ? 0.86 : 0.5) + (y < 0 ? 0.14 : 0) + (b === bays.length - 2 ? 0.05 : 0.12));
        }
        const ry = s > 0 ? 0 : Math.PI, n = Math.max(1, Math.round((len - 0.2) / 1.5));
        fit.put("run" + wall, x, 0, z, ry, len);
        if (!(Q.lite && two && z < 0)) for (let i = 0; i <= n; i++) fit.put("post" + wall, x, 0, z + (i / n - 0.5) * (len - 0.05), ry);   // slotted posts, in the gaps between boxes (phones skip them on the far row)
      }
      for (const end of [-1, 1]) fit.put(two ? "endcap" : "endwall", two ? x : x + sides[0] * depth / 2, 0, z + end * len / 2, end > 0 ? 0 : Math.PI);
    }
    // a price card on the shelf edge under each box
    const ticket = (edge, s, y, z) => tickets.push(new THREE.Matrix4().makeTranslation(edge + s * 0.0145, y - 0.0055, z).multiply(new THREE.Matrix4().makeRotationY(s * Math.PI / 2)).multiply(new THREE.Matrix4().makeRotationX(-0.25)));
    // gondolas: row 0 at the front, row 1 at the back
    const gx = (i) => (i - (C - 1) / 2) * PX;
    let k = 0; const shown = new Set();
    for (let row = 0; row < 2; row++) for (let i = 0; i < C; i++) {
      const x = gx(i), z = row === 0 ? ROWZ : -ROWZ;
      if (k * PF >= list.length) continue;   // nothing left to put on it
      gondola(mg, x, z, GD, GL, [-1, 1]);
      obstacles.push({ x0: x - GD / 2, x1: x + GD / 2, z0: z - GL / 2, z1: z + GL / 2 });
      for (const s of [-1, 1]) {
        const items = list.slice(k * PF, (k + 1) * PF), first = k * PF; k++;
        const names = [...new Set(items.map((it) => it.sec))];
        faces.push({ x: x + s * 1.3, z, names, first, s });
        if (names.length) {
          const tx = own(sign(names.join(" / ").toUpperCase(), null, 1024, 200));
          const m = new THREE.Mesh(own(new THREE.PlaneGeometry(2.6, 0.5)), own(new THREE.MeshBasicMaterial({ map: tx })));
          m.position.set(x + s * (GD / 2 + 0.005), 2.42, z); m.rotation.y = s * Math.PI / 2; group.add(m); fit.put("topper", x, 0, z, s > 0 ? 0 : Math.PI);
        }
        let prevL = null;
        items.forEach((it, j) => {
          const r = Math.floor(j / COL), c = j % COL;
          // a letter tab sticking out from the shelf where each letter (or section) starts
          const L = letterOf(it.g.t), newSec = j > 0 && items[j - 1].sec !== it.sec;
          if (alpha && (L !== prevL || newSec)) tabs.push({ L, x: x + s * (GD / 2 + 0.075), y: SHELF_Y[ROWS - 1 - r] + 0.09, z: z + (c - (COL - 1) / 2) * GAP * (s > 0 ? -1 : 1) - (s > 0 ? -1 : 1) * SP / 2 });
          prevL = L;
          // read left to right as you face the shelf
          const along = (c - (COL - 1) / 2) * GAP * (s > 0 ? -1 : 1);
          makeBox(it.g, x + s * 0.2, SHELF_Y[ROWS - 1 - r] + BH / 2 + 0.012, z + along, s); ticket(x + s * GD / 2, s, SHELF_Y[ROWS - 1 - r], z + along);
        });
      }
      // end caps say what's in the aisles on each side
      for (const end of [-1, 1]) {
        const lf = faces[faces.length - 2].names, rt = faces[faces.length - 1].names;
        const txt = [...new Set([...lf, ...rt])].slice(0, 3).join(" · ");
        const tx = own(sign(txt.toUpperCase(), null, 1024, 180));
        const m = new THREE.Mesh(own(new THREE.PlaneGeometry(GD + 0.3, 0.2)), own(new THREE.MeshBasicMaterial({ map: tx })));
        m.position.set(x, 2.345, z + end * (GL / 2 + 0.075)); m.rotation.y = end > 0 ? 0 : Math.PI; group.add(m);
        // and show off the best-reviewed game on that side's shelves, framed (only the ends you meet first on a phone)
        if (Q.lite && !(row === 0 && end > 0)) continue;
        const near = list.slice((k - 2) * PF, k * PF).map((it) => it.g).filter((g) => BOX.has(g.id) && !shown.has(g.id)).sort((a, b) => (b.m || 0) - (a.m || 0))[0];
        if (!near) continue; shown.add(near.id);
        const zc = z + end * (GL / 2 + 0.052);
        fit.put("endframe", x, 0, zc, end > 0 ? 0 : Math.PI);
        const fm = own(new THREE.MeshStandardMaterial({ color: "#20264a", roughness: 0.3 })), pic = new THREE.Mesh(own(new THREE.PlaneGeometry(0.54, 0.72)), fm);
        pic.position.set(x, 1.42, zc + end * 0.0195); pic.rotation.y = end > 0 ? 0 : Math.PI; group.add(pic);
        loader.load(coverURL(near), (t) => { if (S && S.group !== group) return t.dispose(); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; own(t); fm.map = t; fm.color.set("#ffffff"); fm.needsUpdate = true; });
        const cap = own(canvasTex(384, 96, (c, w, h) => { c.fillStyle = "#fff"; c.fillRect(0, 0, w, h); c.fillStyle = INK; c.textAlign = "center"; c.textBaseline = "middle"; let fs = 30; c.font = `800 ${fs}px Archivo, sans-serif`; while (c.measureText(near.t).width > w - 24 && fs > 17) { fs--; c.font = `800 ${fs}px Archivo, sans-serif`; } c.fillText(near.t.length > 44 ? near.t.slice(0, 42) + "…" : near.t, w / 2, near.m ? 34 : 48); if (near.m) { c.fillStyle = BLUE; c.font = "700 24px Archivo, sans-serif"; c.fillText(`Metascore ${near.m}`, w / 2, 68); } }));
        const cm = new THREE.Mesh(own(new THREE.PlaneGeometry(0.58, 0.145)), own(new THREE.MeshStandardMaterial({ map: cap, color: "#d5d5d5", roughness: 0.9 }))); cm.position.set(x, 0.92, zc + end * 0.0195); cm.rotation.y = pic.rotation.y; group.add(cm);
      }
    }
    // shelving along both side walls, behind the posters: feature walls like a real shop's new-release wall.
    // Left: new arrivals and last chance. Right: Premium game trials and this month's games. Each unit is as
    // long as its games need (up to 12 columns), and a unit with nothing to show is left out.
    const marked = mine().length > 0, rated = (kind === "wall" ? games : GAMES.filter((g) => !leftOut(g))).filter((g) => g.m && (g.cat || g.cl)).sort((a, b) => b.m - a.m || a.t.localeCompare(b.t)).slice(0, 24);   // the best-reviewed games
    const wallSecs = [], wallEnd = { [-1]: zBack, [1]: zBack }; let wallStart = zFront - 5.7;   // what's left of the left wall is for posters
    if (kind !== "wall") {
      const dated = Object.entries((ADDED && ADDED.d) || {}).filter(([id]) => BYID.has(id)).sort((a, b) => b[1].localeCompare(a[1]) || a[0].localeCompare(b[0]));
      const leaving = Object.keys((CATL && CATL.leaving) || {}).filter((id) => BYID.has(id));
      // trials of games on the wall use the wall's game; the rest (most of them: games to buy) get a stand-in with
      // Sony's key art from trials/ and a link to the store instead of the wall
      const trials = ((TRIALS && TRIALS.games) || []).map((t) => (t.id && BYID.get(t.id)) ||
        (t.img ? { id: "trial-" + t.c, t: t.t, y: t.y, g: t.g || [], p: t.p || [], img: t.img, store: t.u, trial: true } : null))
        .filter(Boolean).map((g, i) => [g, i]).sort((a, b) => (b[0].y || 0) - (a[0].y || 0) || a[1] - b[1]).map(([g]) => g);   // newest first
      const lastMonth = GAMES.reduce((m, g) => (g.e && g.e > m ? g.e : m), "");
      const monthly = lastMonth ? GAMES.filter((g) => g.e === lastMonth) : [];
      const walls = {
        [-1]: [["NEW ARRIVALS", dated.slice(0, 48).map(([id]) => BYID.get(id)), "#ff4fd8"], ["LAST CHANCE", leaving.map((id) => BYID.get(id)), "#e23d28"]],
        [1]: [["GAME TRIALS", HIDE.has("tr") ? [] : trials, "#4fd8ff"], ["THIS MONTH", monthly, "#ffcf3a"]],
      };
      for (const side of [-1, 1]) for (const w of walls[side]) w[1] = w[1].filter((g) => !leftOut(g));
      const wallZ0 = zBack + 0.9, wallZ1 = zFront - 7.3;
      for (const side of [-1, 1]) {
        let z = wallZ0;
        for (const [title, games, col] of walls[side]) {
          if (!games.length) continue;
          const cols = Math.min(title === "GAME TRIALS" ? 14 : 12, Math.max(4, Math.ceil(games.length / ROWS))), len = cols * SP + 0.2;
          if (z + len > wallZ1) break;
          wallUnit(side, z, len, cols, title, games, col);
          wallEnd[side] = z + len; z += len + 0.9;
        }
      }
      if (marked && rated.length && wallEnd[-1] + 0.6 < zFront - 9.3) { wallUnit(-1, zFront - 9.3, 6 * SP + 0.2, 6, "TOP RATED", rated, "#ffcf3a"); wallStart = zFront - 9.3; }
    }
    // the first shelf on the left as you come in is yours: what you're playing, what you've paused, and what you want. It's
    // stocked separately (stockMine), because that changes as you mark games. Until you mark one, it has the top rated.
    const myShelf = { z: zFront - 5.7, cols: 6, spare: marked ? [] : rated }; wallUnit(-1, myShelf.z, myShelf.cols * SP + 0.2, myShelf.cols, "", [], ""); myShelf.sec = wallSecs[wallSecs.length - 1];
      function wallUnit(side, z, len, cols, title, games, col) {
          const WD = 0.42, zc = z + len / 2, xw = side * (halfW - WD / 2), s = -side;   // boxes face into the shop
          gondola(mg, side * (halfW - 0.005), zc, WD, len, [s]);
          // a short list sits at eye level and centred, rather than along the top shelf
          const shown = games.slice(0, cols * ROWS), used = Math.ceil(shown.length / cols), r0 = used >= ROWS ? 0 : Math.min(1, ROWS - used);
          shown.forEach((g, j) => {
            const r = r0 + Math.floor(j / cols), inRow = Math.min(cols, shown.length - Math.floor(j / cols) * cols), c = j % cols + (cols - inRow) / 2;
            const along = (c - (cols - 1) / 2) * SP * (s > 0 ? -1 : 1);
            makeBox(g, side * (halfW - WD / 2) + s * 0.03, SHELF_Y[ROWS - 1 - r] + BH / 2 + 0.012, zc + along, s); ticket(side * (halfW - 0.005 - WD), s, SHELF_Y[ROWS - 1 - r], zc + along);
          });
          if (title) group.add(wallNeon(own, title, col, side, halfW, zc));
          obstacles.push({ x0: side > 0 ? halfW - WD : -halfW, x1: side > 0 ? halfW : -halfW + WD, z0: z, z1: z + len });
          wallSecs.push({ name: title.charAt(0) + title.slice(1).toLowerCase(), n: Math.min(games.length, cols * ROWS), x: side * (halfW - 1.4), z: zc, s });
      }
    // all the letter tabs as one mesh: a small double-sided flag per tab, its letter picked from the tab sheet
    if (tabs.length) {
      const pos = [], uvs = [], nor = [], T = 0.13, H2 = 0.13;
      for (const t of tabs) {
        const i = LETTERS.indexOf(t.L), u0 = (i % 8) / 8, v1 = 1 - Math.floor(i / 8) / 4, u1 = u0 + 1 / 8, v0 = v1 - 1 / 4;
        const sx = Math.sign(t.x), x0 = t.x - sx * T / 2, x1 = t.x + sx * T / 2, y0 = t.y, y1 = t.y + H2;
        for (const side of [1, -1]) {   // one face looking each way down the aisle, both reading the right way round
          const zz = t.z + side * 0.002, a = side * sx > 0 ? [x0, x1] : [x1, x0];
          const q = [[a[0], y0], [a[1], y0], [a[1], y1], [a[0], y0], [a[1], y1], [a[0], y1]], qu = [[u0, v0], [u1, v0], [u1, v1], [u0, v0], [u1, v1], [u0, v1]];
          const flip = (a[1] - a[0]) * side > 0;   // keep the triangles facing outward
          const ord = flip ? [0, 1, 2, 3, 4, 5] : [0, 2, 1, 3, 5, 4];
          for (const o of ord) { pos.push(q[o][0], q[o][1], zz); uvs.push(qu[o][0], qu[o][1]); nor.push(0, 0, side); }
        }
      }
      const g = own(new THREE.BufferGeometry());
      g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2)); g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3));
      group.add(new THREE.Mesh(g, tabMat));
    }
    // TVs hang from the ceiling over the cross aisle and the front of the shop, two screens back to back
    const tvSpots = [];
    for (let i = 0; i <= C; i++) tvSpots.push([(i - C / 2) * PX, 0]);
    for (let i = 0; i < C; i += 2) tvSpots.push([gx(i) + PX / 2, ROWZ + GL / 2 + 2.2]);
    for (const [x, z] of tvSpots) {
      fit.put("tv", x, TVY, z);
      for (const f of [-1, 1]) {
        const scr = new THREE.Mesh(own(new THREE.PlaneGeometry(TVW, TVH)), tvMat);
        scr.position.set(x, TVY, z + f * 0.305); scr.rotation.y = f > 0 ? 0 : Math.PI; group.add(scr);
        tvs.push({ scr, x, z, f });
      }
    }
    // the counter, with the till, a popcorn machine and a service bell. Its long front faces the door you come in by; the staff side,
    // with the screen, is behind it by the membership board. The pieces were laid out with the front to -z, so "on" turns a spot round.
    const cx = halfW - 2.0, cz = zFront - 2.75, turn = Math.PI / 2, on = (m, x, y, z, ry = 0) => { m.position.set(cx + z, y, cz - x); m.rotation.y = turn + ry; group.add(m); return m; };
    fit.put("counter", cx, 0, cz, turn);
    const nameTx = own(sign("WALL OF PS PLUS", null, 1024, 200)), nm = new THREE.Mesh(own(new THREE.PlaneGeometry(1.9, 0.37)), own(new THREE.MeshStandardMaterial({ map: nameTx, roughness: 0.4 })));
    on(nm, -0.05, 0.55, -0.352, Math.PI);
    obstacles.push({ x0: cx - 0.35, x1: cx + 0.35, z0: cz - 1.6, z1: cz + 1.7 }, { x0: cx + 0.35, x1: cx + 1.25, z0: cz - 1.6, z1: cz - 0.9 });
    const hitBox = (w, h, d, x, y, z) => { const m = new THREE.Mesh(own(new THREE.BoxGeometry(w, h, d))); m.visible = false; m.position.set(x, y, z); group.add(m); return m; };
    // popcorn machine
    const top = 1.043, pop = -1.1;
    fit.put("popcorn", cx, top, cz - pop, turn);
    const popSign = own(sign("POPCORN", null, 512, 128, "#c81e2e"));
    for (const f of [1, -1]) on(new THREE.Mesh(own(new THREE.PlaneGeometry(0.5, 0.12)), own(new THREE.MeshBasicMaterial({ map: popSign }))), pop, top + 0.645, f * 0.232, f > 0 ? 0 : Math.PI);
    // service bell, within reach of whoever is waiting, with its card turned to them
    const bell = new THREE.Group(), bellX = -0.4;
    const bellBase = new THREE.Mesh(own(new THREE.CylinderGeometry(0.075, 0.08, 0.025, 20)), M.tv); bellBase.position.y = 0.0125;
    const dome = new THREE.Mesh(own(new THREE.SphereGeometry(0.06, 20, 10, 0, Math.PI * 2, 0, Math.PI / 2)), DM.bell); dome.position.y = 0.025;
    const knob = new THREE.Mesh(own(new THREE.CylinderGeometry(0.008, 0.008, 0.025, 8)), DM.chrome); knob.position.y = 0.095;
    bell.add(bellBase, dome, knob); on(bell, bellX, top, -0.1);
    const bellCard = own(canvasTex(256, 96, (x, w, h) => { x.fillStyle = "#fff"; x.fillRect(0, 0, w, h); x.fillStyle = INK; x.textAlign = "center"; x.font = "26px Bungee, sans-serif"; x.fillText("RING FOR", w / 2, 40); x.fillText("SERVICE", w / 2, 78); }));
    const bc = new THREE.Mesh(own(new THREE.PlaneGeometry(0.16, 0.06)), own(new THREE.MeshStandardMaterial({ map: bellCard }))); bc.rotation.order = "YXZ"; bc.rotation.x = -Math.PI / 2 + 0.5; on(bc, bellX, top + 0.035, -0.27, Math.PI);
    const bellHit = hitBox(0.3, 0.25, 0.3, cx - 0.12, top + 0.1, cz - bellX);
    const doors = [-halfW + 2.4, halfW - 2.4].map((x) => { fit.put("door", x, 0, zBack); return { x, z: zBack + 0.6 }; });
    const doorTx = own(sign("STAFF ROOM", null, 512, 128, "#5a1d24"));
    for (const d of doors) { const m = new THREE.Mesh(own(new THREE.PlaneGeometry(0.9, 0.22)), own(new THREE.MeshBasicMaterial({ map: doorTx }))); m.position.set(d.x, 2.31, zBack + 0.02); group.add(m); }
    const deco = decorate(group, fit, own, obstacles, halfW, zBack, zFront, wallEnd, wallStart);
    const shopTx = own(sign("WALL OF PS PLUS", "Rentals and recommendations"));
    const shop = new THREE.Mesh(own(new THREE.PlaneGeometry(2.84, 0.71)), own(new THREE.MeshBasicMaterial({ map: shopTx }))); shop.position.set(0, 2.56, zBack + 0.03); shop.scale.setScalar(Math.min(1, (halfW - 2.92) / 1.42)); group.add(shop);   // smaller in a narrow shop, to stay clear of the signs over the staff doors
    const outTx = own(sign("EXIT", null, 256, 96, "#1d6b3a"));
    const out = new THREE.Mesh(own(new THREE.PlaneGeometry(0.5, 0.19)), own(new THREE.MeshBasicMaterial({ map: outTx }))); out.position.set(-halfW + 2, 2.4, zFront - 0.03); out.rotation.y = Math.PI; group.add(out);
    const before = group.children.length;
    mg.build(group);
    const under = new THREE.Group(); under.scale.y = -1; under.position.y = -0.004; group.add(under);
    // (signs and framed covers reflect too, except on phones, which make do with the lights and the big shapes)
    if (!Q.lite) group.children.slice(0, before).forEach((c) => { if (c.isMesh && c !== floor && !c.isInstancedMesh && !c.material.transparent) { const r = new THREE.Mesh(c.geometry, c.material); r.position.copy(c.position); r.rotation.copy(c.rotation); under.add(r); } });
    const shine = [];   // the ceiling lights, mirrored in the window: only there from the inside
    const reflect = (from) => group.children.slice(from).forEach((c) => { if (!c.isMesh) return; dispose.push(c.geometry); if (c.material === M.tile) c.renderOrder = -2; else under.add(new THREE.Mesh(c.geometry, c.material)); if (c.material === M.strip) { const r = new THREE.Mesh(c.geometry, OUT.shine); r.scale.z = -1; r.position.z = zFront * 2; group.add(r); shine.push(r); } });
    reflect(before);
    // three small coloured lights for the richer settings: warm over the counter, pink and blue off the neon
    const lights = [];
    for (const [x, y, z, c, i] of [[cx - 0.2, 2.3, cz, "#ffd9a0", 5], [-halfW + 1.2, 2.2, zBack + 5, "#ff6fe0", 3.5], [halfW - 1.2, 2.2, zBack + 5, "#5fdcff", 3.5]]) { const p = new THREE.PointLight(c, i, 6, 1.6); p.position.set(x, y, z); group.add(p); lights.push(p); }
    lights.forEach((p, i) => (p.visible = i < Q.lights));
    scene.add(group);

    // The feature table you meet at the door: the newest arrivals in the catalogue, propped up on a stepped stand.
    const fx = -halfW + 6.2, fz = zFront - 3.6;
    {
      const newest = Object.entries((ADDED && ADDED.d) || {}).filter(([id]) => { const g = BYID.get(id); return g && (g.cat || g.cl) && !leftOut(g); }).sort((a, b) => b[1].localeCompare(a[1]) || (BYID.get(b[0]).m || 0) - (BYID.get(a[0]).m || 0)).slice(0, 14).map(([id]) => BYID.get(id));
      if (kind !== "wall" && newest.length) {
        fit.put("table", fx, 0, fz);
        const newTx = own(sign("NEW IN THE CATALOGUE", null, 1024, 190));
        for (const f of [1, -1]) { const m = new THREE.Mesh(own(new THREE.PlaneGeometry(1.8, 0.334)), own(new THREE.MeshBasicMaterial({ map: newTx }))); m.position.set(fx, 1.86, fz + f * 0.025); m.rotation.y = f > 0 ? 0 : Math.PI; group.add(m); }
        // four along the front of each side at the bottom, three on the step above
        const spots = []; for (const f of [1, -1]) { for (let i = 0; i < 4; i++) spots.push([(i - 1.5) * 0.52, 0.652, f * 0.47, f]); for (let i = 0; i < 3; i++) spots.push([(i - 1) * 0.54, 1.037, f * 0.14, f]); }
        spots.forEach(([dx, y, dz, f], i) => { const g = newest[i]; if (g) makeBox(g, fx + dx * f, y + BH / 2 + 0.004, fz + dz, 0, f > 0 ? 0 : Math.PI, -0.2); });
        obstacles.push({ x0: fx - 1.17, x1: fx + 1.17, z0: fz - 0.67, z1: fz + 0.67 });
      }
    }
    // the membership board on the wall by the counter: what each tier gets you
    const boardTx = own(canvasTex(1024, 560, (x, w, h) => {
      x.fillStyle = "#101a4d"; x.fillRect(0, 0, w, h); x.strokeStyle = YELLOW; x.lineWidth = 12; x.strokeRect(14, 14, w - 28, h - 28);
      x.textAlign = "center"; x.fillStyle = YELLOW; x.font = `58px Bungee, "Arial Black", sans-serif`; x.fillText("MEMBERSHIP DESK", w / 2, 100);
      [["ESSENTIAL", "#4a4e5c", ["Monthly games", "to claim and keep", "while you're in"]], ["EXTRA", "#1f55cf", ["Everything in", "Essential, plus the", "Game Catalogue"]], ["PREMIUM", "#c79a12", ["Everything in Extra,", "plus Classics, PS3", "streaming and trials"]]].forEach(([n, c, l], i) => {
        const cx0 = 52 + i * 312, cw = 296; x.fillStyle = c; x.fillRect(cx0, 140, cw, 74); x.fillStyle = "#f4f6fb"; x.fillRect(cx0, 214, cw, 280);
        x.fillStyle = "#fff"; x.font = "36px Bungee, sans-serif"; x.fillText(n, cx0 + cw / 2, 190);
        x.fillStyle = INK; x.font = "600 30px Archivo, sans-serif"; l.forEach((t, k) => x.fillText(t, cx0 + cw / 2, 300 + k * 44));
      });
    }));
    fit.put("boardframe", halfW, 1.36, zFront - 3.0, -Math.PI / 2);
    const board = new THREE.Mesh(own(new THREE.PlaneGeometry(2.06, 1.126)), own(new THREE.MeshStandardMaterial({ map: boardTx, color: "#e4e4e4", roughness: 0.8 }))); board.position.set(halfW - 0.042, 1.36, zFront - 3.0); board.rotation.y = -Math.PI / 2; group.add(board);
    fit.build(group, under, own);
    if (tickets.length) { const t = own(new THREE.InstancedMesh(own(new THREE.PlaneGeometry(0.105, 0.04)), ticketMat, tickets.length)); tickets.forEach((q, i) => t.setMatrixAt(i, q)); group.add(t); }
    floorShade(group, own, obstacles, halfW, zBack, zFront, panels);
    const lot = stockShelves(group, own, boxes);
    S = { group, dispose, boxes, lots: [lot], myShelf, mine: null, kind, obstacles, tvs, faces, PF, COL, GAP, starts, wallSecs, list, halfW, zBack, zFront, lights, doors, counter: { x: cx, z: cz }, street, door, shine, deco, own, bellHit };
    const wallOpt = (w, i) => `<option value="w${i}"${w === myShelf.sec ? " data-mine" : ""}>${esc(w.name)} (${w.n})</option>`, me = wallSecs.indexOf(myShelf.sec);
    $("secsel").innerHTML = `<option value="">Go to a section…</option>` + wallOpt(myShelf.sec, me) + starts.map((s, i) => `<option value="${i}">${esc(s.name)} (${s.n})</option>`).join("") +
      (wallSecs.length > 1 ? `<optgroup label="On the walls">${wallSecs.map((w, i) => (i === me ? "" : wallOpt(w, i))).join("")}</optgroup>` : "");
    const leaving = HIDE.size ? `, leaving out ${[...HIDE].map((k) => ({ s3: "PS3 streaming", cl: "classics", mo: "past monthly games", tr: "trials", dn: "games you're done with" })[k]).filter(Boolean).join(", ")}` : "";
    $("stocknote").textContent = kind === "wall" ? (fromWall.label ? `Stocked from your wall: ${fromWall.label}${leaving}` : `Stocked from your wall's filters${leaving}`) : `${HIDE.size ? "Games" : "Every game"}, ${list.length} in all${leaving}, shelved by genre from A to Z`;
    document.querySelectorAll("[data-stock]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.stock === kind)));
    stockMine();
    P.x = -halfW + 3.4; P.z = zFront - 1.0; P.yaw = -0.42; P.pitch = -0.06;   // just inside the door, looking across the shop
    camera.position.set(P.x, EYE, P.z);
    if (THUMBS && THUMBS.ids) {   // fetch the sheets nearest the door first
      const best = new Map();
      for (const b of boxes) { const n = b.userData.th.sheet; if (n < 0) continue; const d = Math.hypot(b.position.x - P.x, b.position.z - P.z); if (!best.has(n) || d < best.get(n)) best.set(n, d); }
      loadSheets([...best].sort((a, c) => a[1] - c[1]).map(([n]) => n));
    }
    loadNear();
    if (!STREET.asked) { setTimeout(loadCars, 1200); setTimeout(() => selfie && selfie(), 2500); }
  }
  // All the boxes on the shelves in a couple of dozen draws: one instanced mesh for the cases, coloured by
  // platform, and one mesh per cover sheet for the fronts.
  const NOWHERE = new THREE.Matrix4().makeScale(0, 0, 0);
  function stockShelves(group, own, boxes) {
    const cases = new THREE.InstancedMesh(own(caseShelf.clone()), caseAll, Math.max(1, boxes.length)), col = new THREE.Color();
    cases.frustumCulled = false; own(cases);
    const bySheet = new Map();
    const lot = { cases, fronts: new Map() };
    boxes.forEach((b, i) => {
      b.userData.i = i; b.userData.lot = lot; cases.setMatrixAt(i, b.matrix); cases.setColorAt(i, col.set(CASE[caseKind(b.userData.g)]));
      const n = b.userData.th.sheet; if (!bySheet.has(n)) bySheet.set(n, []); bySheet.get(n).push(b);
    });
    group.add(cases);
    const fronts = lot.fronts, v = new THREE.Vector3(), nrm = new THREE.Vector3(), src = faceShelf.attributes;
    for (const [n, bs] of bySheet) {
      const pos = new Float32Array(bs.length * 12), nor = new Float32Array(bs.length * 12), uv = new Float32Array(bs.length * 8), c = new Float32Array(bs.length * 12), idx = [];
      bs.forEach((b, k) => {
        const th = b.userData.th; nrm.set(0, 0, 1).transformDirection(b.matrix);
        for (let q = 0; q < 4; q++) {
          v.set(src.position.getX(q), src.position.getY(q), FACE_Z).applyMatrix4(b.matrix); v.toArray(pos, k * 12 + q * 3); nrm.toArray(nor, k * 12 + q * 3);
          uv[k * 8 + q * 2] = th.ox + src.uv.getX(q) * th.sx; uv[k * 8 + q * 2 + 1] = th.oy + src.uv.getY(q) * th.sy;
          c.fill(src.color.getX(q), k * 12 + q * 3, k * 12 + q * 3 + 3);
        }
        idx.push(k * 4, k * 4 + 2, k * 4 + 1, k * 4 + 2, k * 4 + 3, k * 4 + 1);
        b.userData.quad = { n, k, keep: pos.slice(k * 12, k * 12 + 12) };
      });
      const g = own(new THREE.BufferGeometry());
      g.setAttribute("position", new THREE.BufferAttribute(pos, 3)); g.setAttribute("normal", new THREE.BufferAttribute(nor, 3));
      g.setAttribute("uv", new THREE.BufferAttribute(uv, 2)); g.setAttribute("color", new THREE.BufferAttribute(c, 3)); g.setIndex(idx);
      const m = new THREE.Mesh(g, sheetMats[n] || M.blank); m.frustumCulled = false; group.add(m); fronts.set(n, m);
    }
    return lot;
  }
  // ---------- your shelf ----------
  const mine = () => {
    const by = { g: [], u: [], w: [] };
    for (const id in MARKS) { const g = BYID.get(id); if (g && by[MARKS[id]]) by[MARKS[id]].push(g); }
    for (const k in by) by[k].sort((a, b) => (b.m || 0) - (a.m || 0) || a.t.localeCompare(b.t));
    return [...by.g, ...by.u, ...by.w];
  };
  function stockMine() {
    const at = S.myShelf, n = at.cols * ROWS, all = mine(), yours = all.length > 0 || !at.spare.length, games = (yours ? all : at.spare).slice(0, n);
    if (S.mine) { S.boxes = S.boxes.filter((b) => !b.userData.mine); S.mine.boxes.forEach(forget); S.group.remove(S.mine.group); S.mine.dispose.forEach((d) => d.dispose()); S.lots.length = 1; }
    const group = new THREE.Group(), dispose = [], own = (o) => { dispose.push(o); return o; }, boxes = [], zc = at.z + (at.cols * SP + 0.2) / 2;
    // a short list sits at eye level and centred; an empty one says what the shelf is for
    const used = Math.ceil(games.length / at.cols), r0 = used >= ROWS ? 0 : Math.min(1, ROWS - used);
    games.forEach((g, j) => {
      const r = r0 + Math.floor(j / at.cols), inRow = Math.min(at.cols, games.length - Math.floor(j / at.cols) * at.cols), c = (j % at.cols) + (at.cols - inRow) / 2;
      const b = standIn(g, -S.halfW + 0.21 + 0.03, SHELF_Y[ROWS - 1 - r] + BH / 2 + 0.012, zc - (c - (at.cols - 1) / 2) * SP, 1); b.userData.mine = true; boxes.push(b);
    });
    if (games.length) { const lot = stockShelves(group, own, boxes); S.lots.push(lot); }
    else {
      const tx = own(canvasTex(1024, 420, (x, w, h) => {
        x.fillStyle = "#fbfaf4"; x.beginPath(); x.roundRect(8, 8, w - 16, h - 16, 30); x.fill(); x.fillStyle = "#1F8A4C"; x.fillRect(8, 60, w - 16, 12);
        x.fillStyle = INK; x.textAlign = "center"; x.textBaseline = "alphabetic"; x.font = "62px Bungee, sans-serif"; x.fillText("NOTHING HERE YET", w / 2, 168);
        x.font = "600 41px Archivo, sans-serif"; x.fillStyle = "#3a4163"; x.fillText("Mark a game Want or Playing, in here or on", w / 2, 250); x.fillText("the wall, and it'll be waiting on this shelf.", w / 2, 306);
      }));
      const m = new THREE.Mesh(own(new THREE.PlaneGeometry(1.02, 0.418)), own(new THREE.MeshStandardMaterial({ map: tx, roughness: 0.8, transparent: true }))); m.position.set(-S.halfW + 0.26, SHELF_Y[2] + 0.225, zc); m.rotation.y = Math.PI / 2; group.add(m);
    }
    group.add(yours ? wallNeon(own, "YOUR SHELF", "#58e08f", -1, S.halfW, zc) : wallNeon(own, "TOP RATED", "#ffcf3a", -1, S.halfW, zc));
    S.group.add(group); S.mine = { group, dispose, boxes, stale: false, n: all.length }; S.boxes = S.boxes.concat(boxes); at.sec.n = games.length; at.sec.name = yours ? "Your shelf" : "Top rated";
    const o = document.querySelector("#secsel option[data-mine]"); if (o) o.textContent = `${at.sec.name} (${yours ? all.length : games.length})`;
    drawTags();
  }

  // ---------- mark tags: the same corner labels the wall puts on its covers ----------
  const TAGW = 0.088, TAGH = 0.074, tagTex = canvasTex(768, 128, (x, w, h) => {
    MK.forEach(([, icon, , col], i) => {
      x.fillStyle = col; x.fillRect(i * 128, 0, 128, h); x.strokeStyle = "#fff"; x.lineWidth = 9; x.strokeRect(i * 128 + 4.5, 4.5, 119, h - 9);
      x.fillStyle = "#fff"; x.textAlign = "center"; x.textBaseline = "middle"; x.font = "800 82px Archivo, 'Segoe UI Symbol', 'Apple Symbols', sans-serif"; x.fillText(icon, i * 128 + 64, h / 2 + 5);
    });
  });
  const tagMat = new THREE.MeshStandardMaterial({ map: tagTex, roughness: 0.5, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 });
  const tagGeo = MK.map((_, i) => { const g = new THREE.PlaneGeometry(TAGW, TAGH), t = g.attributes.uv; for (let v = 0; v < 4; v++) t.setX(v, (i + t.getX(v)) / MK.length); g.translate(-FACE_W / 2 + TAGW / 2 - 0.006, FACE_H / 2 - TAGH / 2 - 0.012, FACE_Z + 0.004); return g; });
  const kindOf = (g) => MK.findIndex(([k]) => k === MARKS[g.id]);
  function drawTags() {   // every marked box still on a shelf, in one go
    if (S.tags) { S.group.remove(S.tags); S.tags.geometry.dispose(); S.tags = null; }
    const on = S.boxes.filter((b) => !b.userData.up && kindOf(b.userData.g) >= 0); if (!on.length) return;
    const pos = new Float32Array(on.length * 12), nor = new Float32Array(on.length * 12), uvs = new Float32Array(on.length * 8), idx = [], v = new THREE.Vector3(), n = new THREE.Vector3();
    on.forEach((b, k) => {
      const g = tagGeo[kindOf(b.userData.g)]; n.set(0, 0, 1).transformDirection(b.userData.homeM || b.matrix);
      for (let q = 0; q < 4; q++) { v.fromBufferAttribute(g.attributes.position, q).applyMatrix4(b.userData.homeM || b.matrix).toArray(pos, k * 12 + q * 3); n.toArray(nor, k * 12 + q * 3); uvs[k * 8 + q * 2] = g.attributes.uv.getX(q); uvs[k * 8 + q * 2 + 1] = g.attributes.uv.getY(q); }
      idx.push(k * 4, k * 4 + 2, k * 4 + 1, k * 4 + 2, k * 4 + 3, k * 4 + 1);
    });
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(pos, 3)); g.setAttribute("normal", new THREE.BufferAttribute(nor, 3)); g.setAttribute("uv", new THREE.BufferAttribute(uvs, 2)); g.setIndex(idx);
    S.tags = new THREE.Mesh(g, tagMat); S.tags.frustumCulled = false; S.group.add(S.tags);
  }
  function tagHeld(b, slap) {   // and the one on the box in your hand
    const u = b.userData, k = kindOf(u.g); if (u.tag) { b.remove(u.tag); u.tag = null; }
    if (k < 0) return;
    u.tag = new THREE.Mesh(tagGeo[k], tagMat); b.add(u.tag); if (slap && !CALM) u.tag.userData.t = 0;
  }

  // Take a box off the shelf (it becomes a real object you can turn over) or put it back into the bulk drawing.
  function lift(b, up) {
    const u = b.userData; if (!!u.up === up) return; u.up = up;
    u.lot.cases.setMatrixAt(u.i, up ? NOWHERE : b.matrix); u.lot.cases.instanceMatrix.needsUpdate = true;
    const at = u.lot.fronts.get(u.quad.n).geometry.attributes.position;
    if (up) at.array.fill(0, u.quad.k * 12, u.quad.k * 12 + 12); else at.array.set(u.quad.keep, u.quad.k * 12);
    at.needsUpdate = true;
    if (up) {
      if (!u.face) { u.face = new THREE.Mesh(faceGeo, M.blank); u.face.position.z = FACE_Z; b.add(u.face); u.rear = new THREE.Mesh(faceGeo, M.back); u.rear.position.z = -FACE_Z; u.rear.rotation.y = Math.PI; b.add(u.rear); }
      if (!u.handMat) u.handMat = new THREE.MeshStandardMaterial({ color: "#ffffff", roughness: 0.32 });
      S.group.add(b); tagHeld(b);
    } else { S.group.remove(b); if (u.tag) { b.remove(u.tag); u.tag = null; } if (u.handMat) { u.handMat.dispose(); u.handMat = null; } }
    if (u.hi) u.hi.visible = !up;
    if (kindOf(u.g) >= 0) drawTags();
  }
  // A soft dark patch on the floor round everything that stands on it. Drawn once, on one canvas.
  function floorShade(group, own, obstacles, halfW, zBack, zFront, panels) {
    const W = halfW * 2, D = zFront - zBack, px = 40, t = own(canvasTex(Math.round(W * px), Math.round(D * px), (x, w, h) => {
      const at = (o, grow) => [(o.x0 + halfW - grow) * px, (o.z0 - zBack - grow) * px, (o.x1 - o.x0 + grow * 2) * px, (o.z1 - o.z0 + grow * 2) * px];
      // a touch darker everywhere except in the pool of light under each ceiling panel
      x.fillStyle = "rgba(10,14,44,.34)"; x.fillRect(0, 0, w, h); x.globalCompositeOperation = "destination-out";
      for (const [px0, pz0] of panels) { const cx = (px0 + halfW) * px, cy = (pz0 - zBack) * px, g = x.createRadialGradient(cx, cy, 0, cx, cy, 1.7 * px); g.addColorStop(0, "rgba(0,0,0,.62)"); g.addColorStop(1, "rgba(0,0,0,0)"); x.fillStyle = g; x.fillRect(cx - 2 * px, cy - 2 * px, 4 * px, 4 * px); }
      x.globalCompositeOperation = "source-over";
      for (const [blur, grow, a] of [[34, 0.02, 0.5], [12, 0, 0.6]]) {
        x.shadowColor = `rgba(8,12,40,${a})`; x.shadowBlur = blur; x.fillStyle = `rgba(8,12,40,${a})`;
        for (const o of obstacles) x.fillRect(...at(o, grow));
      }
      x.shadowBlur = 40; x.shadowColor = "rgba(8,12,40,.55)"; x.fillStyle = "#080c28"; x.fillRect(-20, -20, w + 40, 20); x.fillRect(-20, 0, 20, h); x.fillRect(w, 0, 20, h);
    }));
    const m = new THREE.Mesh(own(new THREE.PlaneGeometry(W, D)), own(new THREE.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 })));
    m.rotation.x = -Math.PI / 2; m.renderOrder = -1; m.position.set(0, 0.004, (zBack + zFront) / 2); group.add(m);
  }
  // Sharper covers load as you walk up to them and are let go again as you walk away, with a cap on how many
  // are held at once, so a long walk round the shop doesn't fill the phone's graphics memory.
  let loaded = 0;
  function setCover(b, on) {
    const u = b.userData;
    if (on === u.loaded) return;
    if (on) {
      u.loaded = true; loaded++; const small = (u.small = smallTex(u.g));
      // it covers the sheet's version only once it has arrived, so the shelf never blinks blank
      small.userData.ready = () => {
        if (u.small !== small) return;
        u.hiMat = new THREE.MeshStandardMaterial({ map: small, roughness: 0.34, vertexColors: true });
        u.hi = new THREE.Mesh(faceShelf, u.hiMat); u.hi.matrixAutoUpdate = false;
        u.hi.matrix.multiplyMatrices(b.userData.homeM || (b.userData.homeM = new THREE.Matrix4().compose(u.home.p, u.home.q, new THREE.Vector3(1, 1, 1))), new THREE.Matrix4().makeTranslation(0, 0, FACE_Z + 0.0016));
        u.hi.visible = !u.up; S.group.add(u.hi);
      };
    } else {
      u.loaded = false; loaded--; u.small.userData.gone = true; u.small.dispose(); u.small = null;
      if (u.hi) { S.group.remove(u.hi); u.hiMat.dispose(); u.hi = u.hiMat = null; }
    }
  }
  function loadNear() {
    const near = [], fx = -Math.sin(P.yaw), fz = -Math.cos(P.yaw);
    for (const b of S.boxes) {
      const h = b.userData.home.p, dx = h.x - P.x, dz = h.z - P.z, d = Math.hypot(dx, dz);
      if (b.userData.loaded && d > Q.near + 4) setCover(b, false);
      else if (!b.userData.loaded && d < Q.near) near.push([d + (dx * fx + dz * fz < 0 ? 4 : 0), b]);   // what you're facing first
    }
    near.sort((a, c) => a[0] - c[0]);
    for (const [, b] of near) { if (loaded >= Q.cap) break; setCover(b, true); }
    if (loaded >= Q.cap && near.length) {   // full: let go of the farthest to make room for what's closer
      const far = S.boxes.filter((b) => b.userData.loaded).map((b) => [Math.hypot(b.userData.home.p.x - P.x, b.userData.home.p.z - P.z), b]).sort((a, c) => c[0] - a[0]);
      for (const [d, b] of far.slice(0, 24)) if (d > near[0][0] + 1.5) setCover(b, false);
    }
  }
  function goSection(i) {
    if (typeof i === "string" && i[0] === "w") {   // a wall unit: stand back from its middle, facing it
      const w = S.wallSecs[+i.slice(1)]; if (!w) return;
      P.x = w.x; P.z = w.z; P.yaw = w.s > 0 ? Math.PI / 2 : -Math.PI / 2; P.pitch = -0.12;
      camera.position.set(P.x, EYE, P.z); hideHint(); loadNear(); return;
    }
    // stand in the aisle in front of the shelf where the section starts, facing it
    const s = S.starts[i]; if (!s) return;
    const face = S.faces[Math.floor(s.at / S.PF)];
    const c = (s.at % S.PF) % S.COL, along = (c - (S.COL - 1) / 2) * S.GAP * (face.s > 0 ? -1 : 1);
    P.x = face.x; P.z = face.z + along; P.yaw = face.s > 0 ? Math.PI / 2 : -Math.PI / 2; P.pitch = -0.12;
    camera.position.set(P.x, EYE, P.z); hideHint(); loadNear();
  }

  // ---------- the player ----------
  const P = { x: 0, z: 0, yaw: 0, pitch: -0.05, held: null, flipped: false, watch: null };
  const keys = new Set(), stick = { x: 0, y: 0, id: null, ox: 0, oy: 0 };
  function blockedAt(x, z) {
    if (z > S.zFront - R) return !(S.door.a < -0.45 && Math.abs(x - S.door.x) < 0.4 && z < S.zFront + 1.2);   // the only way out is the open door
    if (x < -S.halfW + R || x > S.halfW - R || z < S.zBack + R) return true;
    return S.obstacles.some((o) => x > o.x0 - R && x < o.x1 + R && z > o.z0 - R && z < o.z1 + R);
  }
  // Never leave anyone standing inside something: step to the nearest clear bit of floor.
  function unstick() {
    if (!blockedAt(P.x, P.z)) return;
    for (let d = 0.1; d < 6; d += 0.1) for (let a = 0; a < 24; a++) {
      const x = P.x + Math.sin((a / 12) * Math.PI) * d, z = P.z + Math.cos((a / 12) * Math.PI) * d;
      if (!blockedAt(x, z)) { P.x = x; P.z = z; return; }
    }
  }
  function move(dt, speed) {
    let f = 0, r = 0;
    if (keys.has("w") || keys.has("arrowup")) f += 1; if (keys.has("s") || keys.has("arrowdown")) f -= 1;
    if (keys.has("d")) r += 1; if (keys.has("a")) r -= 1;
    if (keys.has("arrowleft")) P.yaw += dt * 1.8; if (keys.has("arrowright")) P.yaw -= dt * 1.8;
    f += -stick.y; r += stick.x;
    const len = Math.hypot(f, r); if (len < 0.05) return;
    if (len > 1) { f /= len; r /= len; }
    const sx = -Math.sin(P.yaw), sz = -Math.cos(P.yaw), rx = Math.cos(P.yaw), rz = -Math.sin(P.yaw);
    const dx = (sx * f + rx * r) * speed * dt, dz = (sz * f + rz * r) * speed * dt;
    const ox = P.x, oz = P.z;
    unstick();
    if (!blockedAt(P.x + dx, P.z)) P.x += dx;
    if (!blockedAt(P.x, P.z + dz)) P.z += dz;
    P.stride = (P.stride || 0) + Math.hypot(P.x - ox, P.z - oz);
    if (P.stride > 0.75) { P.stride = 0; sfx(["step0", "step1", "step2", "step3", "step4"], 0.28); }
    hideHint();
  }
  function size() {
    const w = $("stage").clientWidth, h = $("stage").clientHeight;
    renderer.setSize(w, h, false); camera.aspect = w / h; camera.fov = w < h ? 78 : 66; camera.updateProjectionMatrix();
  }
  new ResizeObserver(size).observe($("stage"));

  // pointer: drag to look; a touch in the bottom-left is a walking stick; a tap picks up
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  let drag = null;
  el.addEventListener("pointerdown", (e) => {
    const r = el.getBoundingClientRect();
    if (e.pointerType === "touch" && e.clientX - r.left < r.width * 0.42 && e.clientY - r.top > r.height * 0.45 && stick.id === null && !P.held && !P.watch) {
      stick.id = e.pointerId; stick.ox = e.clientX; stick.oy = e.clientY; stick.x = stick.y = 0;
      const k = $("stick"); k.style.left = e.clientX - 50 + "px"; k.style.top = e.clientY - 50 + "px"; k.hidden = false; $("knob").style.transform = "";
      el.setPointerCapture(e.pointerId); return;
    }
    drag = { x: e.clientX, y: e.clientY, moved: 0, id: e.pointerId }; el.setPointerCapture(e.pointerId);
  });
  el.addEventListener("pointermove", (e) => {
    if (e.pointerId === stick.id) {
      let dx = e.clientX - stick.ox, dy = e.clientY - stick.oy; const l = Math.hypot(dx, dy); if (l > 44) { dx *= 44 / l; dy *= 44 / l; }
      stick.x = dx / 44; stick.y = dy / 44; $("knob").style.transform = `translate(${dx}px,${dy}px)`; return;
    }
    if (!drag || drag.id !== e.pointerId) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag.x = e.clientX; drag.y = e.clientY; drag.moved += Math.abs(dx) + Math.abs(dy);
    if (P.watch) return;
    P.yaw += dx * 0.005; P.pitch = Math.max(-1.1, Math.min(1.1, P.pitch + dy * 0.004)); hideHint();
  });
  const endPtr = (e) => {
    if (e.pointerId === stick.id) { stick.id = null; stick.x = stick.y = 0; $("stick").hidden = true; return; }
    if (!drag || drag.id !== e.pointerId) return;
    const tap = drag.moved < 10; drag = null;
    if (!tap || P.watch) return;
    const r = el.getBoundingClientRect();
    ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    if (!P.held) { const bell = ray.intersectObject(S.bellHit, false)[0]; if (bell && bell.distance < 5) { ding(); return; } }
    const hit = ray.intersectObjects(S.boxes, false)[0], way = !P.held && ray.intersectObject(S.door.hit, false)[0];
    if (way && way.distance < 7 && !(hit && hit.distance < way.distance)) { leave(); return; }   // the door, tapped
    if (P.held) { if (hit && hit.object === P.held) flip(); else putBack(); return; }
    if (hit && hit.distance < 4.5) pick(hit.object);
  };
  el.addEventListener("pointerup", endPtr); el.addEventListener("pointercancel", endPtr);
  el.addEventListener("wheel", (e) => {
    e.preventDefault(); if (P.held || P.watch) return;
    const s = -e.deltaY * 0.004, nx = P.x - Math.sin(P.yaw) * s, nz = P.z - Math.cos(P.yaw) * s;
    if (!blockedAt(nx, P.z)) P.x = nx; if (!blockedAt(P.x, nz)) P.z = nz; hideHint();
  }, { passive: false });
  addEventListener("keydown", (e) => {
    const k = e.key.toLowerCase();
    if (k === "escape") { if (P.watch) leaveTV(); else if (P.held) putBack(); return; }
    if (e.target.closest && e.target.closest("select,input,iframe")) return;
    if (e.target.closest && e.target.closest("button,a") && (k === " " || k === "enter")) return;
    if (["w", "a", "s", "d", "arrowup", "arrowdown", "arrowleft", "arrowright"].includes(k)) { keys.add(k); e.preventDefault(); }
  });
  addEventListener("keyup", (e) => keys.delete(e.key.toLowerCase()));
  addEventListener("blur", () => keys.clear());
  const hideHint = () => $("hint").classList.add("gone");

  // ---------- coming in and going out ----------
  // You start on the pavement, looking at a picture of exactly what the camera sees from there (street/entry.webp, made
  // by tools/store/entry.py), which covers the loading. Then the picture fades, the door opens and you walk in.
  const PAVEMENT = 5.5, walk = { on: false, t: 0, path: null };
  const ramp = (x) => { x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x); };
  function setWalk(now) {   // 0: on the pavement. 1: inside, where you start. Below 0: still waiting to set off
    const t = Math.max(0, Math.min(1, now)), d = S.door.x, f = S.zFront, e = ramp(t) * 0.55 + t * 0.45;
    if (!walk.path) walk.path = new THREE.CatmullRomCurve3([[d, f + PAVEMENT], [d, f + 2.8], [d + 0.03, f + 0.3], [d + 0.5, f - 0.72], [P.x, P.z]].map(([x, z]) => new THREE.Vector3(x, EYE, z)), false, "centripetal");
    walk.t = now; walk.path.getPointAt(Math.min(1, e), camera.position);
    const k = ramp((f + 0.5 - camera.position.z) / (f + 0.5 - P.z)); camera.rotation.set(P.pitch * k, P.yaw * k, 0, "YXZ");
    const open = camera.position.z < f + 3.6 && camera.position.z > f - 0.8 ? 1 : 0; if (open && !S.door.to) sfx("door", 0.5); S.door.to = open;
  }
  function endWalk() { if (!walk.on) return; walk.on = false; setWalk(1); walk.path = null; S.door.to = 0; document.body.classList.remove("arriving"); arrived(); }
  for (const ev of ["pointerdown", "keydown"]) addEventListener(ev, () => { if (walk.on && walk.t > 0.02) endWalk(); }, true);   // a tap or a key skips it
  const arrived = () => dispatchEvent(new Event("shop:in"));
  function tickDoor(dt) {
    const d = S.door;
    if (!walk.on && !leaving) {   // it opens for you when you walk up to it, and that's the way out
      const near = !P.watch && Math.hypot(P.x - d.x, P.z - S.zFront) < (d.to ? 1.5 : 1.15);
      if (near && !d.to) { d.to = -1; sfx("door", 0.5, d.x, S.zFront); say("Step outside to go back to the wall", 2600); } else if (!near && d.to) d.to = 0;
      if (P.z > S.zFront + 0.3) leave();
    }
    d.a += (d.to - d.a) * (CALM ? 1 : 1 - Math.exp(-dt * 4.2)); d.leaf.rotation.y = d.a * 1.72;
  }
  // Back to the wall: to the same place on it if that's where you came from, otherwise to the top.
  let leaving = false, hold = 0;
  const cameFromWall = () => { try { const u = new URL(document.referrer); return history.length > 1 && u.origin === location.origin && /^\/(index\.html)?$/.test(u.pathname); } catch (e) { return false; } };
  function leave(g) {   // g: a game to open when you get there, carried back in your hand
    if (leaving) return; leaving = true; if (P.watch) leaveTV();
    pin({ open: g ? g.id : undefined, img: g ? coverURL(g).replace("../", "") : undefined, left: Date.now() });
    const E = $("entry"); document.documentElement.classList.toggle("withgame", !!g); $("loading").textContent = ""; lit(0);
    if (g) { $("ecover").src = coverURL(g); $("ecover").hidden = false; } else $("ecover").hidden = true;
    E.hidden = false; void E.offsetWidth; E.classList.remove("gone"); if (SND.ctx && SND.master) SND.master.gain.setTargetAtTime(0, SND.ctx.currentTime, 0.12);
    const url = g ? "/?game=" + encodeURIComponent(g.id) : "/";
    setTimeout(() => { if (cameFromWall()) { history.back(); hold = setTimeout(() => location.replace(url), 1500); } else location.href = url; }, CALM ? 0 : 340);
  }
  addEventListener("pagehide", () => clearTimeout(hold));
  addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); });   // forward again after leaving: start afresh at the door
  document.querySelectorAll(".tab .back").forEach((a) => a.addEventListener("click", (e) => { if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return; e.preventDefault(); leave(); }));
  $("cwall").addEventListener("click", (e) => { const m = P.held; if (!m || m.userData.g.trial || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return; e.preventDefault(); leave(m.userData.g); });
  // Arriving with a game from the wall: stand at its shelf with it already in your hand.
  function carryIn(id) {
    const b = S.boxes.find((x) => x.userData.g.id === id && !x.userData.mine); if (!b) return false;
    const h = b.userData.home.p, n = new THREE.Vector3(0, 0, 1).applyQuaternion(b.userData.home.q); n.y = 0; n.normalize();
    P.x = h.x + n.x * 1.1; P.z = h.z + n.z * 1.1; unstick(); P.yaw = Math.atan2(n.x, n.z); P.pitch = -0.12;
    camera.position.set(P.x, EYE, P.z); camera.rotation.set(P.pitch, P.yaw, 0, "YXZ"); camera.updateMatrixWorld(); loadNear();
    pick(b); const a = anim.find((x) => x.m === b); if (a) { b.position.copy(a.toP); b.quaternion.copy(a.toQ); a.t = 1; } return true;
  }

  // ---------- picking a box up ----------
  const anim = [];
  function animate(m, toP, toQ, dur = 460, done) {
    for (let i = anim.length - 1; i >= 0; i--) if (anim[i].m === m) anim.splice(i, 1);
    anim.push({ m, fromP: m.position.clone(), fromQ: m.quaternion.clone(), toP, toQ, t: 0, dur: CALM ? 1 : dur, done });
  }
  function heldPose(flipped) {   // index.html and store/index.html place the cover by these numbers too (#waybox, #ecover)
    // on a screen that isn't very wide, it moves over to clear the card on the left
    const w = innerWidth, h = innerHeight, clear = (h <= 480 ? Math.min(380, w * 0.48) : 420) + 36 + h * 0.16, aside = (Math.max(0, clear - w / 2) * 0.935) / h;
    const p = (camera.aspect < 1 ? new THREE.Vector3(0, 0.19, -1.2) : new THREE.Vector3(aside, -0.04, -0.72)).applyMatrix4(camera.matrixWorld);
    const q = camera.quaternion.clone();
    if (flipped) q.multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.PI));
    return { p, q };
  }
  function pick(m) {
    const u = m.userData; lift(m, true); hideHint();
    // whatever cover we have straight away, then the full-size one when it lands
    const sheet = sheetMats[u.th.sheet];
    if (u.small && u.small.userData.ok) { u.handMat.map = u.small; u.face.material = u.handMat; }
    else if (sheet) { u.handMat.map = sheet.map.clone(); u.handMat.map.repeat.set(u.th.sx, u.th.sy); u.handMat.map.offset.set(u.th.ox, u.th.oy); u.face.material = u.handMat; }
    else u.face.material = M.blank;
    u.handMat.needsUpdate = true;
    const full = (u.full = coverTex(u.g, () => { if (u.full === full && u.handMat) { u.handMat.map = full; u.handMat.needsUpdate = true; u.face.material = u.handMat; } }));
    if (!u.backMat) u.backMat = new THREE.MeshStandardMaterial({ map: boxBack(u.g), roughness: 0.6 });
    u.rear.material = u.backMat;
    P.held = m; P.flipped = false; sfx("pick", 0.6);
    const { p, q } = heldPose(false); animate(m, p, q);
    showCard(m.userData.g); tvLabel = ["CH 3", "WATCH ON THE TV?"];
  }
  function flip() { if (!P.held) return; P.flipped = !P.flipped; sfx("flip", 0.6); const { p, q } = heldPose(P.flipped); animate(P.held, p, q, 520); $("flip").textContent = P.flipped ? "Turn to the front" : "Turn it over"; }
  function goHome(m, dur) { const u = m.userData; animate(m, u.home.p.clone(), u.home.q.clone(), dur, () => { m.updateMatrix(); m.matrixWorld.copy(m.matrix); lift(m, false); if (u.full) { u.full.dispose(); u.full = null; } if (S.mine.stale && !P.held) stockMine(); }); }
  function putBack() { const m = P.held; if (!m) return; P.held = null; sfx(["place1", "place2", "place3"], 0.6); goHome(m); $("card").hidden = true; tvLabel = ["CH 3", "PICK UP A BOX"]; }
  const vidsFor = (g) => (Array.isArray(VIDS[g.id]) ? VIDS[g.id].filter((v) => Array.isArray(v) && /^[\w-]{6,20}$/.test(v[1] || "")) : []);
  function showCard(g) {
    $("ctitle").textContent = g.t;
    $("cmeta").textContent = [g.y, plat(g), (g.g || []).slice(0, 3).join(", ")].filter(Boolean).join(" · ");
    $("cfacts").innerHTML = [g.m ? `<span>Metascore <b>${esc(g.m)}</b></span>` : "", g.h ? `<span>Main story <b>${esc(hrs(g.h))}</b></span>` : ""].join("");
    $("cdesc").textContent = g.d || "";
    if (g.trial) { $("cwall").href = g.store; $("cwall").textContent = "See it on the PlayStation Store"; $("cwall").target = "_blank"; }
    else { $("cwall").href = "/?game=" + encodeURIComponent(g.id); $("cwall").textContent = "See it on the wall"; $("cwall").removeAttribute("target"); }
    if (g.trial) $("cdesc").textContent = "A PS Plus Premium game trial: play the full game for a limited time before deciding whether to buy it.";
    $("watch").hidden = !vidsFor(g).length;
    markUI(g); $("flip").textContent = "Turn it over"; $("card").hidden = false; $("tvbar").hidden = true;
  }
  // Marking from in here. Each choice does just what the same button does on the wall, and says where the game went.
  const SAID = { g: "You're playing this. It's on your shelf by the door.", u: "Paused. It's on your shelf by the door for when you come back to it.", w: "It's waiting on your shelf by the door, and on your want list on the wall.", p: "Played. How was it?", b: "Bounced off. The wall will stop suggesting it.", x: "Not interested. The wall will leave it out." };
  function markUI(g) {
    const box = $("cmarks"); box.hidden = !!g.trial; if (g.trial) return;
    const mk = MARKS[g.id] || "", n = RATE[g.id] || 0;
    box.querySelectorAll("[data-m]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.m === mk)));
    $("cstars").hidden = mk !== "p"; $("cstars").querySelectorAll("button").forEach((b) => { b.classList.toggle("on", +b.dataset.n <= n); b.setAttribute("aria-pressed", String(+b.dataset.n === n)); });
    $("csaid").textContent = mk === "p" && n ? `Played, and you gave it ${n} ${n === 1 ? "star" : "stars"}.` : SAID[mk] || "";
  }
  $("cmarks").addEventListener("click", (e) => {
    const b = e.target.closest("button"), m = P.held; if (!b || !m) return; const g = m.userData.g;
    if (b.dataset.m) { const had = MARKS[g.id]; setMark(g.id, b.dataset.m); if (MARKS[g.id] !== had) sfx(MARKS[g.id] ? "place2" : "flip", 0.5, undefined, undefined, MARKS[g.id] ? 1.5 : 1); tagHeld(m, true); S.mine.stale = true; }
    else if (b.dataset.n) setRating(g.id, +b.dataset.n);
    markUI(g); $("leavedone").hidden = !Object.values(MARKS).some((k) => "pbx".includes(k));
  });
  $("flip").addEventListener("click", flip);
  $("putback").addEventListener("click", putBack);

  // ---------- TVs ----------
  function drawStatic() {
    const { ctx, t } = TVTEX, img = ctx.createImageData(160, 120), d = img.data;
    for (let i = 0; i < d.length; i += 4) { const v = 40 + Math.random() * 120; d[i] = v * 0.85; d[i + 1] = v * 0.9; d[i + 2] = v; d[i + 3] = 255; }
    ctx.putImageData(img, 0, 0);
    ctx.fillStyle = "rgba(0,0,0,.35)"; for (let y = 0; y < 120; y += 3) ctx.fillRect(0, y, 160, 1);
    ctx.fillStyle = "#b8ffb0"; ctx.font = "20px VT323, monospace"; ctx.textBaseline = "top";
    ctx.fillText(tvLabel[0], 8, 6); ctx.textAlign = "center"; ctx.fillText(tvLabel[1], 80, 92); ctx.textAlign = "left";
    t.needsUpdate = true;
  }
  let watchScreen = null;
  const watchMat = new THREE.MeshBasicMaterial({ color: "#000000" });
  function watchTV() {
    const m = P.held; if (!m) return;
    const g = m.userData.g, list = vidsFor(g); if (!list.length) return;
    // the nearest TV whose screen faces you
    let best = null, bd = 1e9;
    for (const tv of S.tvs) { const dz = P.z - tv.z; if (Math.sign(dz) !== tv.f) continue; const d = Math.hypot(P.x - tv.x, dz); if (d < bd) { bd = d; best = tv; } }
    if (!best) best = S.tvs[0];
    P.held = null; goHome(m, 500);
    P.watch = { g, list, i: 0, back: { x: P.x, z: P.z, yaw: P.yaw, pitch: P.pitch }, tv: best };
    watchScreen = best.scr; best.scr.material = watchMat;
    // the view rises to the screen and squares up to it, far enough back that it fills most of the view
    // (looking up at it from the floor squashed the picture into a strip)
    const v = THREE.MathUtils.degToRad(camera.fov) / 2, h = Math.atan(Math.tan(v) * camera.aspect);
    const dist = Math.max((TVW / 0.9) / (2 * Math.tan(h)), (TVH / 0.62) / (2 * Math.tan(v)));
    P.x = best.x; P.z = best.z + best.f * (dist + 0.3); P.yaw = best.f > 0 ? 0 : Math.PI; P.pitch = 0;
    $("card").hidden = true; $("tvbar").hidden = false; hideHint();
    setTimeout(() => { if (P.watch && P.watch.g === g) play(); }, CALM ? 0 : 700);
  }
  function play() {
    const w = P.watch, v = w.list[w.i];
    $("tvtitle").textContent = w.g.t;
    $("tvwhat").textContent = `${v[0]}${w.list.length > 1 ? ` (${w.i + 1} of ${w.list.length})` : ""}`;
    $("tvnext").hidden = w.list.length < 2;
    // YouTube asks some connections to sign in first. Its private player can't see a sign-in, so there's a switch to the regular one.
    $("tvframe").src = `https://www.youtube${ytLogin() ? "" : "-nocookie"}.com/embed/${encodeURIComponent(v[1])}?autoplay=1&playsinline=1&rel=0&modestbranding=1`;
    $("tvyt").href = `https://www.youtube.com/watch?v=${encodeURIComponent(v[1])}`; $("tvlogin").textContent = ytLogin() ? "Go back to the private player" : "Use my YouTube login";
    $("tvframe").title = `${w.g.t}: ${v[0]}`; $("tv").hidden = false;
  }
  function leaveTV() {
    const w = P.watch; if (!w) return; P.watch = null;
    $("tvframe").src = "about:blank"; $("tv").hidden = true; $("tvbar").hidden = true;
    if (watchScreen) { watchScreen.material = tvMat; watchScreen = null; }
    Object.assign(P, w.back); tvLabel = ["CH 3", "PICK UP A BOX"];
  }
  let ytOn = false; try { ytOn = localStorage.getItem("psplus-yt-login") === "1"; } catch (e) {}
  function ytLogin() { return ytOn; }
  $("tvlogin").addEventListener("click", () => { ytOn = !ytOn; try { if (ytOn) localStorage.setItem("psplus-yt-login", "1"); else localStorage.removeItem("psplus-yt-login"); } catch (e) {} if (P.watch) play(); });
  $("tvyt").addEventListener("click", leaveTV);
  $("watch").addEventListener("click", watchTV);
  $("tvnext").addEventListener("click", () => { const w = P.watch; if (!w) return; w.i = (w.i + 1) % w.list.length; play(); });
  $("tvleave").addEventListener("click", leaveTV);
  const corners = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => new THREE.Vector3(a * TVW / 2, b * TVH / 2, 0));
  const tmp = new THREE.Vector3();
  function placeVideo() {
    const r = el.getBoundingClientRect(); let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (const c of corners) {
      tmp.copy(c).applyMatrix4(watchScreen.matrixWorld).project(camera);
      const x = (tmp.x + 1) / 2 * r.width, y = (1 - tmp.y) / 2 * r.height;
      x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
    }
    const s = $("tv").style; s.left = r.left + x0 + "px"; s.top = r.top + y0 + "px"; s.width = x1 - x0 + "px"; s.height = y1 - y0 + "px";
  }

  function say(text, ms) { const s = $("say"); s.textContent = text; s.hidden = false; clearTimeout(say.t); say.t = setTimeout(() => (s.hidden = true), ms); }

  // ---------- stock switching and sections ----------
  $("wallstock").hidden = !fromWall;
  document.querySelectorAll("[data-stock]").forEach((b) => b.addEventListener("click", () => {
    if (b.getAttribute("aria-pressed") === "true") return;
    if (P.watch) leaveTV();
    if (P.held) { P.held = null; $("card").hidden = true; }
    build(b.dataset.stock);
  }));
  function setQuality(name, auto) {
    const resharpen = !!Q.sharp !== !!QUALITY[name].sharp;
    qName = name; Q = QUALITY[name];
    if (resharpen) S.boxes.forEach((b) => setCover(b, false));   // reload covers at the new size
    renderer.setPixelRatio(Math.min(devicePixelRatio, Q.dpr)); size();
    setGlow(!!Q.glow);
    S.lights.forEach((p, i) => (p.visible = i < Q.lights));
    loadNear();
    if (auto) say("Switched to lighter graphics so it moves smoothly", 2200);
  }
  $("qualsel").value = qPick;
  // "Leave out" checkboxes: rebuild the shop with or without those games
  $("leavedone").hidden = !HIDE.has("dn") && !Object.values(MARKS).some((k) => "pbx".includes(k));
  document.querySelectorAll("[data-hide]").forEach((c) => {
    c.checked = HIDE.has(c.dataset.hide);
    c.addEventListener("change", () => {
      if (c.checked) HIDE.add(c.dataset.hide); else HIDE.delete(c.dataset.hide);
      try { localStorage.setItem("psplus-shop-hide", [...HIDE].join(",")); } catch (e) {}
      if (P.watch) leaveTV();
      if (P.held) { P.held = null; $("card").hidden = true; }
        const kind = document.querySelector('[data-stock][aria-pressed="true"]');
      build(kind ? kind.dataset.stock : "all");
    });
  });
  // browsers only allow sound after a tap or key press, so the first one starts it
  for (const ev of ["pointerdown", "keydown"]) addEventListener(ev, audioStart, true);
  $("snd").addEventListener("click", () => setSound(!SND.on));
  $("mus").addEventListener("click", () => setMusic(!SND.music)); setMusic(SND.music);
  // the menu box folds down to its title bar, and stays that way next visit
  const foldUI = (on) => { document.body.classList.toggle("tabmin", on); const b = $("tabmin"); b.setAttribute("aria-expanded", String(!on)); b.textContent = on ? "Menu" : "Close menu"; };
  const setMin = (on) => { foldUI(on); try { localStorage.setItem("psplus-shop-tabmin", on ? "1" : ""); } catch (e) {} };
  $("tabmin").addEventListener("click", () => setMin(!document.body.classList.contains("tabmin")));
  let folded = null; try { folded = localStorage.getItem("psplus-shop-tabmin"); } catch (e) {}
  foldUI(folded === null || !!folded);
  setSound(SND.on);
  $("qualsel").addEventListener("change", (e) => {
    qPick = e.target.value; try { localStorage.setItem("psplus-shop-quality", qPick); } catch (x) {}
    setQuality(qPick === "auto" ? (slowDevice ? "lite" : "full") : qPick);
  });
  $("secsel").addEventListener("change", (e) => { if (e.target.value !== "") { if (P.held) putBack(); goSection(e.target.value[0] === "w" ? e.target.value : +e.target.value); } e.target.value = ""; });
  if (location.hash.includes("debug")) window.__store = { P, SND, cam: camera, scene, pick, flip, putBack, watchTV, leaveTV, leave, setWalk, walk, setMark, stockMine, tickDoor, draw, shop: () => S, goSection, hemi, sun, setQuality, renderer, mem: () => ({ loaded, q: qName, tex: renderer.info.memory.textures, draws: renderer.info.render.drawCalls, tris: renderer.info.render.triangles, sheets: sheetState.filter((x) => x === 2).length, boxes: S.boxes.length }) };

  // ---------- frame loop ----------
  build(fromWall && new URLSearchParams(location.search).get("from") === "wall" ? "wall" : "all");
  size(); setGlow(!!Q.glow);
  camera.rotation.set(P.pitch, P.yaw, 0, "YXZ");
  let last = performance.now(), frame = 0;
  const perf = { t: 0, n: 0 };
  const ease = (t) => 1 - Math.pow(1 - t, 3);
  function draw() { if (glow && Q.glow) glow.render(); else renderer.render(scene, camera); }
  // First some frames behind the picture, seen from along the way in, so the phone has unpacked everything the walk passes before it
  // starts. Those frames stutter on any phone, so they don't count: it goes on until three in a row are smooth, or for 3 seconds.
  // Only a device whose best frames are still very slow gets a plain fade to the inside instead.
  const withGame = !!CARRIED && carryIn(CARRIED), timed = (ms) => new Promise((ok) => setTimeout(ok, ms));
  if (CARRIED && !withGame) { document.documentElement.classList.remove("withgame"); addEventListener("shop:in", () => say("That one isn't on the shelves just now", 3200), { once: true }); }
  if (!withGame && !CALM) { setWalk(0); walk.on = true; } lit(0.8);
  await Promise.race([Promise.all([frontMats().ready, ...(withGame ? [] : [sheetsIn(6)])]), timed(4000)]); lit(0.93);
  const settled = () => { const q = renderer.backend && renderer.backend.device && renderer.backend.device.queue; return q && q.onSubmittedWorkDone ? Promise.race([q.onSubmittedWorkDone(), timed(1500)]) : null; };
  const look = async () => { const t0 = performance.now(); drawStatic(); draw(); await settled(); await new Promise((ok) => requestAnimationFrame(ok)); return performance.now() - t0; };
  if (walk.on) for (const k of [1, 0.75, 0.5, 0.25]) { walk.path.getPointAt(k, camera.position); camera.rotation.set(P.pitch * k, P.yaw * k, 0, "YXZ"); camera.updateMatrixWorld(); await look(); }
  if (walk.on) setWalk(0); camera.updateMatrixWorld();
  let pace = 1e9; for (let n = 0, good = 0, t0 = performance.now(); n < 3 || (walk.on && good < 3 && performance.now() - t0 < 3000); n++) { const ms = await look(); if (n) pace = Math.min(pace, ms); good = ms < 70 ? good + 1 : 0; }
  lit(1); if (walk.on && pace > 250 && !location.hash.includes("walk")) { walk.on = false; setWalk(1); walk.path = null; S.door.to = 0; }
  if (window.__store) window.__store.pace = pace;
  last = walk.last = performance.now(); if (walk.on) { document.body.classList.add("arriving"); walk.t = -0.11; }   // set off once the picture has gone, or you see both at once
  $("entry").classList.add("gone"); setTimeout(() => { if (!leaving) $("entry").hidden = true; }, 400);
  if (!walk.on) arrived();
  renderer.setAnimationLoop(tick);
  if (window.__store) window.__store.film = (now) => { renderer.setAnimationLoop(null); last = walk.last = now; return tick; };   // for making videos, a frame at a time
  function tick(now) {
    const dt = Math.min(0.05, (now - last) / 1000); last = now; frame++;
    if (walk.on && !walk.hold) { setWalk(Math.min(1, walk.t + Math.max(0, Math.min(100, now - walk.last)) / 2900)); walk.last = now;   // a pause holds you where you are, it never skips ahead
      if (walk.t >= 1) endWalk(); }
    tickDoor(dt); for (const m of S.shine) m.visible = camera.position.z < S.zFront;
    if (!P.watch && !P.held && !walk.on && !leaving) move(dt, 2.6);
    const k = CALM ? 1 : Math.min(1, dt * (P.watch ? 4 : 14));
    const walking = keys.size || stick.x || stick.y;
    const bob = CALM || !walking ? 0 : Math.sin(now / 130) * 0.018;
    if (!walk.on) {
      camera.position.x += (P.x - camera.position.x) * k; camera.position.z += (P.z - camera.position.z) * k;
      const ty = P.watch ? TVY : EYE + bob;
      camera.position.y = P.watch || Math.abs(camera.position.y - EYE) > 0.06 ? camera.position.y + (ty - camera.position.y) * k : ty;
      let dy = P.yaw - camera.rotation.y; dy = Math.atan2(Math.sin(dy), Math.cos(dy));
      camera.rotation.set(camera.rotation.x + (P.pitch - camera.rotation.x) * k, camera.rotation.y + dy * k, 0, "YXZ");
    }
    camera.updateMatrixWorld();
    const tag = P.held && P.held.userData.tag; if (tag && tag.userData.t < 1) { tag.userData.t = Math.min(1, tag.userData.t + dt * 5.5); tag.scale.setScalar(1 + 0.9 * (1 - tag.userData.t) ** 2); }
    EAR.x = camera.position.x; EAR.z = camera.position.z; EAR.yaw = camera.rotation.y;
    for (let i = anim.length - 1; i >= 0; i--) {
      const a = anim[i]; a.t = Math.min(1, a.t + (dt * 1000) / a.dur); const e = ease(a.t);
      a.m.position.lerpVectors(a.fromP, a.toP, e);
      if (a.m === P.held && a.t > 0.2) a.m.position.y += Math.sin(e * Math.PI) * 0.06;
      a.m.quaternion.slerpQuaternions(a.fromQ, a.toQ, e);
      if (a.t >= 1) { anim.splice(i, 1); if (a.done) a.done(); }
    }
    if (frame % 12 === 0) loadNear();
    // auto quality: if the frame rate struggles for a few seconds on "full", step down to "lite"
    if (qPick === "auto" && qName === "full") {
      perf.t += dt; perf.n++;
      if (perf.t > 4) { if (perf.t / perf.n > 1 / 30) setQuality("lite", true); perf.t = perf.n = 0; }
    }
    tickStreet(dt, now);
    if (document.body.classList.contains("held") !== !!P.held) document.body.classList.toggle("held", !!P.held);
    if (!$("tv").hidden && watchScreen) placeVideo();
    if (frame % 3 === 0 && !CALM) drawStatic();
    draw();
  }
}

start().catch((e) => { document.documentElement.classList.add("broken"); $("loading").innerHTML = `The shop couldn't open its 3D view on this device: ${esc(e && e.message ? e.message : e)}. <a href="/">Back to the wall</a>`; });
