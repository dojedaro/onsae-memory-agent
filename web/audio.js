// A small generated beat (no samples) and the browser's Korean voice.
// Mood changes the harmony and tempo; when it is low, it rains.
// The song grows with the friendship: 1 chords, 2 adds bass and drums, 3 a half-finished melody,
// 4 the finished "첫 페이지" (First Page).

let ctx, master, rain, timer, meter, wave;
let step = 0, at = 0, mood = 0.2, part = 1, tone = 'calm', kicks = [];
const hz = (n) => 440 * 2 ** ((n - 69) / 12);
const CHORDS = {
  bright: [[53, 57, 60, 64], [55, 59, 62, 65], [52, 55, 59, 62], [57, 60, 64, 67]],
  calm: [[53, 57, 60, 64], [52, 55, 59, 62], [50, 53, 57, 60], [48, 52, 55, 59]],
  low: [[57, 60, 64, 67], [53, 57, 60, 64], [50, 53, 57, 60], [52, 55, 59, 62]],
};
// One bar per chord, eighth notes, 0 = rest. An original tune written for this demo.
const TUNE = {
  calm: [[76, 0, 74, 72, 0, 69, 72, 0], [71, 0, 0, 67, 0, 71, 74, 0], [72, 0, 69, 0, 65, 69, 72, 0], [67, 0, 0, 0, 0, 0, 67, 69]],
  bright: [[76, 0, 74, 72, 0, 76, 79, 0], [77, 0, 0, 74, 0, 71, 74, 0], [76, 0, 74, 71, 0, 67, 71, 0], [72, 0, 0, 0, 0, 0, 71, 72]],
};
const feeling = () => (mood > 0.4 ? 'bright' : mood < -0.1 ? 'low' : 'calm');
const LOUD = 0.9;
export const secondsPerBeat = () => 60 / (74 + 14 * mood);

function note(freq, t, length, type, level, cutoff) {
  const o = ctx.createOscillator(), g = ctx.createGain(), f = ctx.createBiquadFilter();
  o.type = type; o.frequency.setValueAtTime(freq, t);
  f.type = 'lowpass'; f.frequency.value = cutoff;
  g.gain.setValueAtTime(0, t);
  g.gain.linearRampToValueAtTime(level, t + 0.02);
  g.gain.exponentialRampToValueAtTime(0.0001, t + length);
  o.connect(f).connect(g).connect(master);
  o.start(t); o.stop(t + length + 0.05);
  return o;
}

function noise(seconds, colour) {
  const buffer = ctx.createBuffer(1, ctx.sampleRate * seconds, ctx.sampleRate);
  const data = buffer.getChannelData(0);
  let last = 0;
  for (let i = 0; i < data.length; i++) { last += colour * (Math.random() * 2 - 1 - last); data[i] = last; }
  const s = ctx.createBufferSource(); s.buffer = buffer; return s;
}

function hit(t, level, cutoff) {
  const s = noise(0.08, 1), g = ctx.createGain(), f = ctx.createBiquadFilter();
  f.type = 'highpass'; f.frequency.value = cutoff;
  g.gain.setValueAtTime(level, t); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.07);
  s.connect(f).connect(g).connect(master); s.start(t);
}

function lead(n, t, length) {
  const o = note(hz(n), t, length, 'triangle', 0.1, 2600);
  const l = ctx.createOscillator(), d = ctx.createGain();
  l.frequency.value = 5; d.gain.value = 3;
  l.connect(d).connect(o.detune); l.start(t + 0.15); l.stop(t + length);
  note(hz(n) * 2, t, length * 0.5, 'sine', 0.018, 4000);
}

function schedule() {
  if (at < ctx.currentTime) at = ctx.currentTime + 0.05; // a sleeping tab must not play catch-up
  while (at < ctx.currentTime + 0.3) {
    const half = secondsPerBeat() / 2, s = step % 8, bar = Math.floor(step / 8) % 4;
    if (s === 0 && bar === 0) tone = feeling(); // harmony changes only between phrases
    const chord = CHORDS[tone][bar];
    const t = at + (s % 2 ? half * 0.14 : 0); // a little swing
    if (s === 0) {
      chord.forEach((n, i) => note(hz(n), t + i * 0.03, half * 7.5, 'triangle', 0.13, 1300));
      if (part > 1) note(hz(chord[0] - 12), t, half * 3, 'sine', 0.22, 400);
    }
    if (part > 1 && s === 5) note(hz(chord[0] - 12), t, half * 2, 'sine', 0.16, 400);
    const n = TUNE[tone]?.[bar][s];
    if (n && (part > 3 || (part === 3 && bar < 2))) lead(n, t, half * (TUNE[tone][bar][s + 1] ? 1.1 : 2.4));
    else if (part < 3 && [2, 3, 6].includes(s)) note(hz(chord[(step * 3) % 4] + 12), t, 0.9, 'sine', 0.05, 2400);
    if (s === 0 || s === 5) kicks.push(t);
    if (part > 1 && (s === 0 || s === 5)) note(110, t, 0.22, 'sine', 0.4, 300).frequency.exponentialRampToValueAtTime(42, t + 0.12);
    if (part > 1 && (s === 2 || s === 6)) hit(t, 0.12, 1600);
    hit(t, s % 2 ? 0.022 : 0.035, 7000);
    at += half; step++;
  }
}

export function startBeat() {
  ctx ??= new AudioContext();
  ctx.resume();
  if (!master) {
    master = ctx.createGain(); master.gain.value = 0;
    const glue = ctx.createDynamicsCompressor(), out = ctx.createGain();
    glue.threshold.value = -20; glue.ratio.value = 4; glue.attack.value = 0.005; glue.release.value = 0.2;
    out.gain.value = 1.1; meter = ctx.createAnalyser(); meter.fftSize = 256;
    wave = new Uint8Array(meter.frequencyBinCount);
    master.connect(glue).connect(out).connect(meter).connect(ctx.destination);
    rain = ctx.createGain(); rain.gain.value = 0;
    const r = noise(3, 0.25); r.loop = true; r.connect(rain).connect(master); r.start();
  }
  master.gain.setTargetAtTime(LOUD, ctx.currentTime, 0.4);
  at = ctx.currentTime + 0.1; kicks = []; step = 0;
  clearInterval(timer); timer = setInterval(schedule, 80);
  setMood(mood);
}
export function stopBeat() {
  clearInterval(timer); timer = null;
  master?.gain.setTargetAtTime(0, ctx.currentTime, 0.15);
}
export function setMood(m) {
  mood = m;
  rain?.gain.setTargetAtTime(m < -0.1 ? 0.22 : 0.02, ctx.currentTime, 1.2);
}
export function setPart(p) { part = p; }

/** What is sounding now, for the ring behind Onsae: the spectrum and how fresh the last kick is. */
export function listen() {
  if (!timer) return null;
  meter.getByteFrequencyData(wave);
  while (kicks.length > 1 && kicks[1] <= ctx.currentTime) kicks.shift();
  const since = ctx.currentTime - (kicks[0] ?? -9);
  return { wave, kick: since >= 0 && since < 0.4 ? 1 - since / 0.4 : 0 };
}
const duck = (on) => timer && master.gain.setTargetAtTime(on ? LOUD / 3 : LOUD, ctx.currentTime, 0.25);

// ---- voice
export function koreanVoice() {
  const all = (window.speechSynthesis?.getVoices() ?? []).filter((v) => v.lang.startsWith('ko'));
  return all.find((v) => /natural|neural|premium|google/i.test(v.name)) ?? all[0] ?? null;
}
export function hush() { window.speechSynthesis?.cancel(); duck(false); }
export function speak(text, onChange) {
  return new Promise((resolve) => {
    const voice = koreanVoice();
    if (!voice) { resolve(false); return; }
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.voice = voice; u.lang = 'ko-KR'; u.rate = 1 + 0.05 * mood; u.pitch = 1.08;
    let done = false, guard;
    const end = () => {
      if (done) return;
      done = true; clearTimeout(guard); onChange(false); duck(false); resolve(true);
    };
    guard = setTimeout(end, 2500 + text.length * 260); // some browsers never fire "end"
    u.onend = end; u.onerror = end;
    duck(true); onChange(true); speechSynthesis.speak(u);
  });
}
