/* Accompaniment Pattern palette for the chords page (synth mode).
   Each pattern turns the chord progression + beat grid into piano events
   {start, end, pitches, velocity, roll}. Rhythm patterns are written bar by
   bar in beat units, so they follow the song's real (drifting) tempo.

   Percussion-born rhythms (maqsum, baladi, kabyle...) are transposed to the
   keyboard the usual way: dum -> left-hand bass, tak -> right-hand chord. */
"use strict";

/* ---- what a hit plays, given the chord voicing (ascending, notes[0] = bass) ---- */
const upperOf = (n) => (n.length > 1 ? n.slice(1) : n);
const FULL = (n) => n;
const TAK = (n) => upperOf(n);
const DUM = (n) => [n[0], n[0] + 12];
const BASS = (n) => [n[0]];
const FIFTH = (n) => [n[0] + 7];
function tenthOf(n) {
  const third = upperOf(n).find((p) => [3, 4].includes((p - n[0]) % 12));
  return [(third !== undefined ? third : n[0] + 16) + 12];
}

/* Step-sequencer notation, one char per slot, repeated across the bar:
   D dum (bass octave) · F dum on the fifth · T tak (chord stab) ·
   C full chord held to the next hit · anything else = rest. */
function steps(str, slotsPerBeat) {
  return (len) => {
    const hits = [];
    const n = Math.round(len * slotsPerBeat);
    for (let s = 0; s < n; s++) {
      const ch = str[s % str.length], pos = s / slotsPerBeat;
      if (ch === "D") hits.push({ pos, pick: DUM, vel: 0.92, dur: 0.6 });
      else if (ch === "F") hits.push({ pos, pick: FIFTH, vel: 0.8, dur: 0.6 });
      else if (ch === "T") hits.push({ pos, pick: TAK, vel: 0.68, dur: 0.3, stab: true });
      else if (ch === "C") hits.push({ pos, pick: FULL, vel: 0.78 });
    }
    return hits;
  };
}

function stride(len) {
  const hits = [{ pos: 0, pick: DUM, vel: 0.88, dur: 0.9 }];
  for (let b = 1; b < len; b++) {
    if (len === 4 && b === 2) hits.push({ pos: b, pick: FIFTH, vel: 0.8, dur: 0.9 });
    else hits.push({ pos: b, pick: TAK, vel: 0.66, dur: 0.45, stab: true });
  }
  return hits;
}

function alberti(len) {
  const hits = [{ pos: 0, pick: BASS, vel: 0.8, ring: true }];
  const order = [0, 2, 1, 2];                 // low, high, middle, high
  for (let s = 0; s < len * 2; s++) {
    const k = order[s % 4];
    hits.push({
      pos: s / 2, dur: 0.5, vel: s % 4 === 0 ? 0.66 : 0.54,
      pick: (n) => { const u = upperOf(n); return [[u[0], u[Math.min(1, u.length - 1)], u[u.length - 1]][k]]; },
    });
  }
  return hits;
}

function arpeggio(len) {
  const hits = [];
  for (let s = 0; s < len * 2; s++) {
    hits.push({
      pos: s / 2, vel: s === 0 ? 0.8 : 0.6, ring: s === 0, dur: 1.0,
      pick: (n) => { const seq = [...n, n[1 % n.length] + 12]; return [seq[s % seq.length]]; },
    });
  }
  return hits;
}

function ballad(len) {
  const hits = [
    { pos: 0, pick: BASS, vel: 0.8, ring: true },
    { pos: 0.5, pick: FIFTH, vel: 0.6, ring: true },
    { pos: 1, pick: tenthOf, vel: 0.68, ring: true },
  ];
  if (len >= 3) hits.push({ pos: 2, pick: TAK, vel: 0.56, ring: true });
  if (len >= 4) hits.push({ pos: 3, pick: FIFTH, vel: 0.5, ring: true });
  return hits;
}

function skank(len) {
  const hits = [{ pos: 0, pick: BASS, vel: 0.75, dur: 0.8 }];
  for (let b = 0; b < len; b++) {
    if (len === 4 ? b % 2 === 1 : b > 0)
      hits.push({ pos: b, pick: TAK, vel: 0.78, dur: 0.3, stab: true });
  }
  return hits;
}

const PATTERN_GROUPS = [
  { name: "Général", patterns: [
    { id: "groove", label: "Groove du morceau", hint: "Rythme appris de la batterie/basse du morceau", needsComp: true },
    { id: "block", label: "Plaqué", hint: "Accord tenu, un par changement" },
    { id: "pulse", label: "Pompe", hint: "Accord répété sur chaque temps (pop / gospel)", bar: steps("C", 1) },
    { id: "ballad", label: "Ballade 1·5·10", hint: "Fondamentale, quinte, dixième égrenées puis tenues", bar: ballad },
    { id: "arp", label: "Arpège", hint: "Arpège montant en croches", bar: arpeggio },
    { id: "alberti", label: "Alberti", hint: "Basse d'Alberti : grave, aigu, médium, aigu", bar: alberti },
    { id: "stride", label: "Stride / Valse", hint: "Basse puis accords (oum-pah ; oum-pah-pah en 3 temps)", bar: stride },
    { id: "charleston", label: "Charleston", hint: "Comping jazz : 1 et le « et » de 2", bar: steps("C--C----", 2) },
    { id: "bossa", label: "Bossa nova", hint: "Syncope brésilienne avec basse sur 1 et 3", bar: steps("D-TTFT-T", 2) },
    { id: "skank", label: "Reggae", hint: "Skank : accords secs sur les contretemps", bar: skank },
  ]},
  { name: "Oriental · Maghreb", patterns: [
    { id: "maqsum", label: "Maqsoum", hint: "Oriental 4/4 : dum tak · tak dum · tak ·", bar: steps("DT-TD-T-", 2) },
    { id: "baladi", label: "Baladi", hint: "Oriental lourd : dum dum · tak dum · tak ·", bar: steps("DD-TD-T-", 2) },
    { id: "saidi", label: "Saïdi", hint: "Haute-Égypte : dum tak · dum dum · tak ·", bar: steps("DT-DD-T-", 2) },
    { id: "malfuf", label: "Malfouf", hint: "2/4 rapide en 3+3+2", bar: steps("D--T--T-", 4) },
    { id: "ayoub", label: "Ayoub", hint: "2/4 de transe : dum · dum tak", bar: steps("D-DT", 2) },
    { id: "rai", label: "Raï", hint: "Basse syncopée 3+2+3, accords en réponse", bar: steps("D-TD-DTT", 2) },
    { id: "kabyle44", label: "Kabyle 4/4", hint: "Jeu de mandole : basse alternée fondamentale/quinte, accords", bar: steps("D-TTF-T-", 2) },
    { id: "kabyle68", label: "Kabyle 6/8", hint: "Balancement ternaire 3+3 (chaâbi / berouali)", bar: steps("D-TT-T", 3) },
  ]},
];

function accompaniment(A) {
  const beats = A.beats;
  const segs = A.chords.filter((c) => c.notes.length && c.end > c.start);
  const gaps = beats.slice(1).map((b, i) => b - beats[i]).sort((x, y) => x - y);
  const beatDur = gaps.length ? gaps[gaps.length >> 1] : 60 / (A.bpm || 120);

  function timeAt(b) {                          // fractional beat index -> seconds
    const last = beats.length - 1;
    if (last < 1) return b * beatDur;
    if (b <= 0) return beats[0] + b * beatDur;
    if (b >= last) return beats[last] + (b - last) * beatDur;
    const i = Math.floor(b);
    return beats[i] + (b - i) * (beats[i + 1] - beats[i]);
  }
  function posAt(t) {                           // seconds -> fractional beat index
    const last = beats.length - 1;
    if (last < 1) return t / beatDur;
    if (t <= beats[0]) return (t - beats[0]) / beatDur;
    if (t >= beats[last]) return last + (t - beats[last]) / beatDur;
    const i = beatIndexAt(beats, t);
    return i + (t - beats[i]) / (beats[i + 1] - beats[i]);
  }
  function chordAt(t) {
    let lo = 0, hi = segs.length - 1, hit = -1;
    while (lo <= hi) { const m = (lo + hi) >> 1; if (segs[m].start <= t) { hit = m; lo = m + 1; } else hi = m - 1; }
    return hit >= 0 && t < segs[hit].end ? segs[hit] : null;
  }

  /* bars as [start, length] in beat units, pickup and tail included */
  const downs = [...new Set(A.downbeats.map((t) => Math.round(posAt(t))))].sort((a, b) => a - b);
  const lens = downs.slice(1).map((d, i) => d - downs[i]).sort((a, b) => a - b);
  const meter = lens.length ? lens[lens.length >> 1] : 4;
  const endPos = posAt(A.duration);
  const bars = [];
  if (!downs.length) downs.push(0);
  for (let p = downs[0] - meter; p > -meter; p -= meter) downs.unshift(p);
  downs.forEach((d, i) => {
    let stop = i + 1 < downs.length ? downs[i + 1] : endPos;
    for (let s = d; s < stop - 0.01; s += meter) bars.push([s, Math.min(meter, stop - s)]);
  });

  const chordStarts = segs.map((c) => posAt(c.start));

  function fromBars(barFn) {
    const events = [];
    for (const [start, len] of bars) {
      const hits = barFn(Math.round(len) || 1).filter((h) => h.pos < len - 0.01);
      for (const cs of chordStarts) {             // restrike a chord that changes between hits
        const rel = cs - start;
        if (rel < 0 || rel >= len) continue;
        if (!hits.some((h) => Math.abs(h.pos - rel) < 0.3)) hits.push({ pos: rel, pick: FULL, vel: 0.8 });
      }
      hits.sort((a, b) => a.pos - b.pos);
      hits.forEach((h, k) => {
        const t = timeAt(start + h.pos);
        const chord = chordAt(t + 0.02);
        if (!chord) return;
        const later = hits.slice(k + 1).find((x) => x.pos > h.pos);
        const durBeats = h.ring ? len - h.pos : (h.dur || (later ? later.pos : len) - h.pos);
        const end = Math.min(timeAt(start + h.pos + durBeats) - (h.stab ? 0 : 0.03), chord.end);
        if (end - t < 0.03) return;
        events.push({
          start: t, end, pitches: h.pick(chord.notes),
          velocity: Math.min(1, h.vel * (h.pos === 0 ? 1.08 : 1)),
          roll: h.stab ? 0.004 : 0.012,
        });
      });
    }
    return events;
  }

  const builders = {
    block: () => segs.map((c) => ({ start: c.start, end: c.end, pitches: c.notes, velocity: 0.75, roll: 0.014 })),
    groove: () => (A.comp || []).map((s) => ({
      start: s.s, end: s.e, pitches: s.p, velocity: s.v / 127, roll: s.st ? 0.005 : 0.014 })),
  };

  const groups = PATTERN_GROUPS
    .map((g) => ({ name: g.name, patterns: g.patterns.filter((p) => !p.needsComp || (A.comp && A.comp.length)) }))
    .filter((g) => g.patterns.length);
  const byId = new Map(groups.flatMap((g) => g.patterns).map((p) => [p.id, p]));

  return {
    groups,
    defaultId: byId.has("groove") ? "groove" : "block",
    events(id) {
      const p = byId.get(id);
      if (!p) return builders.block();
      return p.bar ? fromBars(p.bar) : builders[id]();
    },
  };
}
