// A small generated beat (no samples) and the browser's Korean voice.
// Mood changes the beat: brighter is faster; low is slower, darker, and it rains.

let ctx, master, rain, timer;
let step = 0, at = 0, mood = 0.2;
const hz = (n) => 440 * 2 ** ((n - 69) / 12);
const CHORDS = {
  bright: [[53, 57, 60, 64], [55, 59, 62, 65], [52, 55, 59, 62], [57, 60, 64, 67]],
  calm: [[53, 57, 60, 64], [52, 55, 59, 62], [50, 53, 57, 60], [48, 52, 55, 59]],
  low: [[57, 60, 64, 67], [53, 57, 60, 64], [50, 53, 57, 60], [52, 55, 59, 62]],
};
const tone = () => (mood > 0.4 ? 'bright' : mood < -0.1 ? 'low' : 'calm');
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

function schedule() {
  if (at < ctx.currentTime) at = ctx.currentTime + 0.05; // a sleeping tab must not play catch-up
  while (at < ctx.currentTime + 0.3) {
    const half = secondsPerBeat() / 2, s = step % 8;
    const chord = CHORDS[tone()][Math.floor(step / 8) % 4];
    const t = at + (s % 2 ? half * 0.14 : 0); // a little swing
    if (s === 0) {
      chord.forEach((n, i) => note(hz(n), t + i * 0.03, half * 7.5, 'triangle', 0.075, 1100));
      note(hz(chord[0] - 12), t, half * 3, 'sine', 0.22, 400);
    }
    if (s === 5) note(hz(chord[0] - 12), t, half * 2, 'sine', 0.16, 400);
    if ([2, 3, 6].includes(s)) note(hz(chord[(step * 3) % 4] + 12), t, 0.9, 'sine', 0.05, 2400);
    if (s === 0 || s === 5) note(110, t, 0.22, 'sine', 0.4, 300).frequency.exponentialRampToValueAtTime(42, t + 0.12);
    if (s === 2 || s === 6) hit(t, 0.12, 1600);
    hit(t, s % 2 ? 0.022 : 0.035, 7000);
    at += half; step++;
  }
}

export function startBeat() {
  ctx ??= new AudioContext();
  ctx.resume();
  if (!master) {
    master = ctx.createGain(); master.gain.value = 0; master.connect(ctx.destination);
    rain = ctx.createGain(); rain.gain.value = 0;
    const r = noise(3, 0.25); r.loop = true; r.connect(rain).connect(master); r.start();
  }
  master.gain.setTargetAtTime(0.5, ctx.currentTime, 0.4);
  at = ctx.currentTime + 0.1;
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
const duck = (on) => timer && master.gain.setTargetAtTime(on ? 0.16 : 0.5, ctx.currentTime, 0.25);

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
