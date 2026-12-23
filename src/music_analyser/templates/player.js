/* Shared Player Page engine: transport, original-audio / synth modes, soundfont synth.
   Loaded from file://, so everything arrives via <script>/<audio> tags (no fetch). */
"use strict";

const FLAT_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"];

function midiToSoundfontKey(midi) {
  return FLAT_NAMES[midi % 12] + (Math.floor(midi / 12) - 1);
}

/* Decodes base64 data-URI samples from a gleitz midi-js soundfont object, lazily. */
class Soundfont {
  constructor(ctx, fontObject) {
    this.ctx = ctx;
    this.font = fontObject || null; // null -> oscillator fallback
    this.buffers = new Map();
    this.pending = new Map();
  }
  available() { return this.font !== null; }
  async buffer(midi) {
    const key = midiToSoundfontKey(midi);
    if (this.buffers.has(key)) return this.buffers.get(key);
    if (this.pending.has(key)) return this.pending.get(key);
    const dataUri = this.font && this.font[key];
    if (!dataUri) return null;
    const p = (async () => {
      const b64 = dataUri.split(",")[1];
      const bin = atob(b64);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      const buf = await this.ctx.decodeAudioData(bytes.buffer);
      this.buffers.set(key, buf);
      return buf;
    })();
    this.pending.set(key, p);
    return p;
  }
  async preload(midis) {
    await Promise.all([...new Set(midis)].map((m) => this.buffer(m).catch(() => null)));
  }
}

/* Transport with two modes.
   'original': an <audio> element provides sound and the clock.
   'synth': Web Audio renders events; our own clock (AudioContext based).
   Events: {start, end, pitches:[midi], velocity 0..1, roll?} rendered via the soundfont. */
class Player {
  constructor({ audioEl, fontObject, events, duration, gain = 0.5 }) {
    this.audioEl = audioEl;
    this.events = events;
    this.duration = duration;
    this.mode = "original";
    this.playing = false;
    this.songTime = 0;        // synth-mode clock
    this.ctx = new (window.AudioContext || window.webkitAudioContext)();
    this.master = this.ctx.createGain();
    this.master.gain.value = gain;
    this.master.connect(this.ctx.destination);
    this.font = new Soundfont(this.ctx, fontObject);
    this.sources = [];
    this.tickCbs = [];
    this._raf = null;
    this._ctxStart = 0;
    this._run = 0;            // bumped by every (re)schedule and stop
    audioEl.addEventListener("ended", () => this.pause());
  }

  onTick(cb) { this.tickCbs.push(cb); }

  time() {
    if (this.mode === "original") return this.audioEl.currentTime;
    return this.playing ? this.songTime + (this.ctx.currentTime - this._ctxStart) : this.songTime;
  }

  async setMode(mode) {
    const t = this.time(), wasPlaying = this.playing;
    this.pause();
    this.mode = mode;
    this.seek(t);
    if (wasPlaying) await this.play();
  }

  async play() {
    await this.ctx.resume();
    if (this.mode === "original") {
      await this.audioEl.play();
    } else {
      this._ctxStart = this.ctx.currentTime;
      this._scheduleFrom(this.songTime);
    }
    this.playing = true;
    this._loop();
  }

  pause() {
    if (this.mode === "original") this.audioEl.pause();
    else this.songTime = this.time();
    this._stopSources();
    this.playing = false;
    if (this._raf) cancelAnimationFrame(this._raf);
    this._raf = null;
    this._emit();
  }

  async toggle() { this.playing ? this.pause() : await this.play(); }

  seek(t) {
    t = Math.max(0, Math.min(t, this.duration));
    if (this.mode === "original") this.audioEl.currentTime = t;
    this.songTime = t;
    if (this.playing && this.mode === "synth") {
      this._stopSources();
      this._ctxStart = this.ctx.currentTime;
      this._scheduleFrom(t);
    }
    this._emit();
  }

  setEvents(events) {
    this.events = events;
    if (this.playing && this.mode === "synth") {
      this.songTime = this.time();
      this._stopSources();
      this._ctxStart = this.ctx.currentTime;
      this._scheduleFrom(this.songTime);
    }
  }

  async _scheduleFrom(songTime) {
    const run = ++this._run;
    const upcoming = this.events.filter((e) => e.end > songTime + 0.02);
    await this.font.preload(upcoming.slice(0, 80).flatMap((e) => e.pitches));
    if (run !== this._run) return;               // stopped or rescheduled while decoding
    const base = this.ctx.currentTime;
    this._ctxStart = base;                       // decoding took time: restart the clock
    this.songTime = songTime;                    // with the sound, so the animation stays in sync
    for (const e of upcoming) {
      const offset = Math.max(0, songTime - e.start);
      const when = base + Math.max(0, e.start - songTime);
      const dur = e.end - e.start - offset;
      if (dur <= 0.02) continue;
      e.pitches.forEach((midi, i) => {           // e.roll: bottom-up stagger of a rolled chord
        const lag = offset > 0 ? 0 : i * (e.roll || 0);
        if (dur - lag > 0.02) this._playNote(midi, when + lag, offset, dur - lag, e.velocity || 0.8);
      });
    }
  }

  async _playNote(midi, when, offset, dur, velocity) {
    const g = this.ctx.createGain();
    g.gain.setValueAtTime(velocity, when);
    g.gain.setTargetAtTime(0, when + dur, 0.06);
    g.connect(this.master);
    const buf = await this.font.buffer(midi);
    let node;
    if (buf) {
      node = this.ctx.createBufferSource();
      node.buffer = buf;
      node.start(when, offset);
      node.stop(when + dur + 0.4);
    } else { // oscillator fallback (soundfont unavailable offline)
      node = this.ctx.createOscillator();
      node.type = "triangle";
      node.frequency.value = 440 * Math.pow(2, (midi - 69) / 12);
      node.start(when);
      node.stop(when + dur + 0.2);
    }
    node.connect(g);
    this.sources.push({ node, g });
  }

  _stopSources() {
    this._run++;
    for (const { node, g } of this.sources) {
      try { node.stop(); } catch (e) { /* already stopped */ }
      try { node.disconnect(); g.disconnect(); } catch (e) {}
    }
    this.sources = [];
  }

  _loop() {
    const step = () => {
      if (!this.playing) return;
      if (this.mode === "synth" && this.time() >= this.duration) { this.pause(); this.seek(0); return; }
      this._emit();
      this._raf = requestAnimationFrame(step);
    };
    this._raf = requestAnimationFrame(step);
  }

  _emit() { const t = this.time(); for (const cb of this.tickCbs) cb(t); }
}

/* ---- piano keyboard animation (visual only, no sound of its own) ----
   Lights up the active MIDI notes: the notes the Accompaniment Pattern is
   holding down on the chords page, the sounding bass note(s) on the bass page. */
function pianoRenderer(canvas, loMidi, hiMidi, accent) {
  const BLACK = new Set([1, 3, 6, 8, 10]);
  const ctx = canvas.getContext("2d");
  const cssH = +canvas.getAttribute("height");   // read once: sizing the backing store rewrites it
  canvas.style.height = cssH + "px";
  let dims = null, shown = new Set();
  let whites, keys;                              // midi -> geometry

  function setRange(loMidi, hiMidi) {
    const lo = loMidi - (loMidi % 12);           // round out to full octaves
    const hi = hiMidi + (11 - (hiMidi % 12));
    whites = []; keys = [];
    for (let m = lo; m <= hi; m++) {
      const black = BLACK.has(m % 12);
      if (!black) whites.push(m);
      keys.push({ midi: m, black });
    }
  }
  setRange(loMidi, hiMidi);

  function resize() {
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.clientWidth || canvas.parentElement.clientWidth;
    canvas.width = w * dpr; canvas.height = cssH * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    dims = { w, h: cssH };
  }

  function draw(activeSet) {
    shown = activeSet;
    if (!dims) resize();
    const { w, h } = dims;
    const pad = 10, top = 6;
    const ww = (w - 2 * pad) / whites.length;    // white key width
    const wh = h - top - 8, bh = wh * 0.62, bw = ww * 0.6;
    ctx.clearRect(0, 0, w, h);

    let wi = 0;
    const whiteX = new Map();
    for (const k of keys) if (!k.black) whiteX.set(k.midi, pad + (wi++) * ww);

    for (const k of keys) {                      // white keys first
      if (k.black) continue;
      const x = whiteX.get(k.midi);
      ctx.fillStyle = activeSet.has(k.midi) ? accent : "#e8eaf0";
      ctx.fillRect(x + 0.5, top, ww - 1, wh);
      ctx.strokeStyle = "#12141a";
      ctx.strokeRect(x + 0.5, top, ww - 1, wh);
      if (k.midi % 12 === 0) {                   // label the Cs
        ctx.fillStyle = activeSet.has(k.midi) ? "#0b1220" : "#8a90a3";
        ctx.font = "9px sans-serif"; ctx.textAlign = "center";
        ctx.fillText("C" + (Math.floor(k.midi / 12) - 1), x + ww / 2, top + wh - 5);
      }
    }
    for (const k of keys) {                      // black keys on top
      if (!k.black) continue;
      const x = whiteX.get(k.midi - 1) + ww - bw / 2;
      ctx.fillStyle = activeSet.has(k.midi) ? accent : "#20232d";
      ctx.fillRect(x, top, bw, bh);
      ctx.strokeStyle = "#12141a";
      ctx.strokeRect(x, top, bw, bh);
    }
  }

  window.addEventListener("resize", () => { resize(); draw(shown); });   // resizing wipes the canvas
  return { draw, resize, setRange };
}

/* Which keys a list of Player events holds down over time. Rolled chords come
   in bottom-up like the synth plays them, and a key is let go just before it is
   struck again, so repeated notes visibly re-strike instead of staying lit. */
function keyTimeline(events) {
  const RESTRIKE_GAP = 0.05;
  const notes = [];
  for (const e of events)
    e.pitches.forEach((midi, i) => notes.push({ midi, on: e.start + i * (e.roll || 0), off: e.end }));
  notes.sort((a, b) => a.midi - b.midi || a.on - b.on);
  notes.forEach((n, i) => {
    const again = notes[i + 1];
    if (again && again.midi === n.midi) n.off = Math.min(n.off, again.on - RESTRIKE_GAP);
  });
  return {
    lo: notes.length ? notes[0].midi : null,
    hi: notes.length ? notes[notes.length - 1].midi : null,
    at(t) {
      const down = new Set();
      for (const n of notes) if (t >= n.on && t < n.off) down.add(n.midi);
      return down;
    },
  };
}

/* ---- shared UI helpers ---- */

function fmtTime(t) {
  const m = Math.floor(t / 60), s = Math.floor(t % 60);
  return m + ":" + String(s).padStart(2, "0");
}

function beatIndexAt(beats, t) {
  let lo = 0, hi = beats.length - 1;
  while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (beats[mid] <= t) lo = mid; else hi = mid - 1; }
  return lo;
}

function setupTransport(player, { playBtn, modeBtns, timeLabel }) {
  playBtn.addEventListener("click", () => player.toggle());
  document.addEventListener("keydown", (e) => {
    if (e.code === "Space") { e.preventDefault(); player.toggle(); }
  });
  for (const btn of modeBtns) {
    btn.addEventListener("click", async () => {
      modeBtns.forEach((b) => b.classList.toggle("active", b === btn));
      await player.setMode(btn.dataset.mode);
    });
  }
  player.onTick((t) => {
    playBtn.textContent = player.playing ? "⏸" : "▶";
    if (timeLabel) timeLabel.textContent = fmtTime(t) + " / " + fmtTime(player.duration);
  });
}
