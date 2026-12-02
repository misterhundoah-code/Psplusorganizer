// In-store music: soft chiptune written on the fly in the browser, so it never loops and has nothing to license
// or download. Very much background: a triangle bass, a quiet pulse arpeggio, a gentle lead that comes and goes,
// and brushed hats, all through a low-pass filter and a short echo. It picks a key and a chord progression, plays
// a few eight-bar sections with motifs that repeat and vary, then drifts to a new key and progression.

const PROGS = [
  [[0, "M7"], [5, "m7"], [3, "M7"], [4, "7"]],    // I  vi  IV  V
  [[0, "M7"], [5, "m7"], [1, "m7"], [4, "7"]],    // I  vi  ii  V
  [[3, "M7"], [4, "7"], [2, "m7"], [5, "m7"]],    // IV V  iii vi
  [[0, "M7"], [2, "m7"], [3, "M7"], [3, "m6"]],   // I  iii IV  iv
  [[1, "m7"], [4, "7"], [0, "M7"], [0, "M7"]],    // ii V  I   I
  [[0, "M7"], [3, "M7"], [5, "m7"], [4, "sus"]],  // I  IV vi  Vsus
];
const MAJOR = [0, 2, 4, 5, 7, 9, 11];
const SHAPES = { M7: [0, 4, 7, 11], m7: [0, 3, 7, 10], "7": [0, 4, 7, 10], m6: [0, 3, 7, 9], sus: [0, 5, 7, 10] };
const mtof = (m) => 440 * Math.pow(2, (m - 69) / 12);

function rng(seed) {   // mulberry32
  let a = seed >>> 0;
  return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

export function makeMuzak(ctx, dest, noise) {
  const R = rng(Date.now());
  const pick = (a) => a[Math.floor(R() * a.length)];
  const out = ctx.createGain(); out.gain.value = 0;
  const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 2300; lp.Q.value = 0.4;
  const dly = ctx.createDelay(1); const fb = ctx.createGain(); fb.gain.value = 0.28; const wet = ctx.createGain(); wet.gain.value = 0.22;
  lp.connect(out); lp.connect(dly); dly.connect(fb); fb.connect(dly); dly.connect(wet); wet.connect(out); out.connect(dest);
  // a 25% pulse sounds softer and more "NES" than a square
  const n = 16, re = new Float32Array(n), im = new Float32Array(n);
  for (let k = 1; k < n; k++) im[k] = (2 / (k * Math.PI)) * Math.sin(k * Math.PI * 0.25);
  const pulse = ctx.createPeriodicWave(re, im);

  const S = { bpm: 84, key: 60 + pick([-3, -1, 0, 2, 3, 5]), prog: pick(PROGS), bar: 0, step: 0, next: 0, sec: 0, secsInKey: 2 + Math.floor(R() * 3),
    motif: null, leadOn: true, arpPat: 0, timer: null, playing: false };

  function note(type, midi, t, dur, vol, attack = 0.01) {
    const o = ctx.createOscillator(), g = ctx.createGain();
    if (type === "pulse") o.setPeriodicWave(pulse); else o.type = type;
    o.frequency.value = mtof(midi);
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(vol, t + attack);
    g.gain.setTargetAtTime(vol * 0.55, t + attack, dur * 0.35); g.gain.setTargetAtTime(0, t + dur, 0.06);
    o.connect(g); g.connect(lp); o.start(t); o.stop(t + dur + 0.4);
  }
  function hat(t, vol) {
    if (!noise) return;
    const s = ctx.createBufferSource(); s.buffer = noise; const f = ctx.createBiquadFilter(); f.type = "highpass"; f.frequency.value = 6000;
    const g = ctx.createGain(); g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.05);
    s.connect(f); f.connect(g); g.connect(out); s.start(t, R() * 1.5); s.stop(t + 0.08);
  }
  const chordAt = (bar) => { const [deg, shape] = S.prog[bar % 4]; return { root: S.key + MAJOR[deg], tones: SHAPES[shape] }; };
  function newMotif() {   // 8 eighth-note slots: a scale-degree walk with rests
    const m = []; let d = Math.floor(R() * 5);
    for (let i = 0; i < 8; i++) {
      if (i > 0 && R() < (i % 2 ? 0.55 : 0.3)) { m.push(null); continue; }
      d += pick([-2, -1, -1, 0, 1, 1, 2]); d = Math.max(-2, Math.min(8, d)); m.push({ d, len: R() < 0.25 ? 2 : 1 });
    }
    return m;
  }
  function newSection() {
    S.sec++;
    if (S.sec > S.secsInKey) {   // drift: up a fourth or down a fifth-ish, new progression
      S.key += pick([5, -7, 2, -2, 3, -3]); while (S.key > 66) S.key -= 12; while (S.key < 55) S.key += 12;
      S.prog = pick(PROGS); S.sec = 1; S.secsInKey = 2 + Math.floor(R() * 3); S.bpm = 78 + Math.floor(R() * 14);
    }
    if (!S.motif || R() < 0.6) S.motif = newMotif();
    S.leadOn = R() < 0.72; S.arpPat = Math.floor(R() * 3);
  }
  function scaleNote(deg, octave) {   // scale degree (can run past 7) to MIDI in the current key
    const o = Math.floor(deg / 7), i = ((deg % 7) + 7) % 7;
    return S.key + octave * 12 + o * 12 + MAJOR[i];
  }
  function playStep(t) {
    const e = 60 / S.bpm / 2;   // an eighth note
    const bar = S.bar, step = S.step, ch = chordAt(bar);
    // bass: root on 1, fifth on 3, sometimes a walk-up on the last eighth
    if (step === 0) note("triangle", ch.root - 24, t, e * 3.6, 0.34);
    if (step === 4) note("triangle", ch.root - 24 + 7, t, e * 3.2, 0.28);
    if (step === 7 && R() < 0.3) note("triangle", chordAt(bar + 1).root - 25, t, e * 0.9, 0.22);
    // arpeggio, very quiet
    const pats = [[0, 1, 2, 3, 2, 1, 2, 1], [0, 2, 1, 3, 0, 2, 1, 3], [0, 1, 2, 1, 3, 2, 1, 2]];
    const ti = pats[S.arpPat][step];
    if (!(S.arpPat === 2 && step % 4 === 3)) note("pulse", ch.root - 12 + ch.tones[ti], t, e * 0.9, 0.05, 0.004);
    // lead: the motif, nudged towards chord tones on the beat
    if (S.leadOn) {
      const half = bar % 2, m = S.motif[step];
      if (m) {
        let deg = m.d + (half ? (bar % 8 >= 6 ? -1 : 1) : 0);
        if (step % 2 === 0) {   // on a beat: move to the nearest chord tone, if one is a step away
          const pcs = ch.tones.map((x) => (ch.root + x) % 12), pc = (d) => ((scaleNote(d, 0) % 12) + 12) % 12;
          deg = [deg, deg + 1, deg - 1].find((d) => pcs.includes(pc(d))) ?? deg;
        }
        note("triangle", scaleNote(deg, 1), t, e * m.len * 0.95, 0.11, 0.02);
      }
    }
    // brushed hats on the off-beats
    if (step % 2 === 1) hat(t, step === 7 ? 0.018 : 0.012);
    S.step = (step + 1) % 8;
    if (S.step === 0) { S.bar++; if (S.bar % 8 === 0) newSection(); }
    return e * (step % 2 === 0 ? 1.06 : 0.94);   // a little swing
  }
  function tick() {
    while (S.next < ctx.currentTime + 0.25) S.next += playStep(S.next);
  }
  return {
    start() {
      if (S.playing) return; S.playing = true;
      if (!S.motif) newSection();
      S.next = Math.max(S.next, ctx.currentTime + 0.1);
      out.gain.cancelScheduledValues(ctx.currentTime); out.gain.setTargetAtTime(0.32, ctx.currentTime, 1.2);
      S.timer = setInterval(tick, 60); tick();
    },
    stop() {
      if (!S.playing) return; S.playing = false;
      out.gain.cancelScheduledValues(ctx.currentTime); out.gain.setTargetAtTime(0, ctx.currentTime, 0.4);
      clearInterval(S.timer); S.timer = null;
    },
    get playing() { return S.playing; },
    // for rendering a sample offline: schedule everything up to a time, without the timer
    fill(until) { if (!S.motif) newSection(); out.gain.value = 0.32; while (S.next < until) S.next += playStep(S.next); },
  };
}
