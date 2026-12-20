import * as audio from './audio.js';

const $ = (id) => document.getElementById(id);
const REPO = 'https://github.com/dojedaro/onsae-memory-agent';
const live = new URLSearchParams(location.search).has('live');
const T = {
  ko: {
    tagline: '당신을 기억하는 가상의 AI 싱어송라이터. 시간이 지날수록 가까워집니다.',
    beat: '비트', voice: '목소리', next: '다음', compare: '기억이 없다면?', send: '보내기',
    skip1: '하루 뒤', skip7: '일주일 뒤', mind: '온새가 기억하는 것',
    mindnote: '직접 한 말만 저장합니다. 방금 답장에 쓴 기억은 주황색으로 표시됩니다.',
    play: '재생', pause: '일시정지', again: '처음부터', say: '온새에게 말 걸기',
    stranger: '처음 만난 사이', 'getting to know': '알아가는 사이', close: '가까운 사이',
    formal: '존댓말', casual: '반말', day: (n) => `${n}일째`, used: (n) => `기억 ${n}개 사용`,
    learned: (n) => `${n}일째에 들음`, event: '날짜', replaced: '바뀐 정보', refused: '저장 안 함',
    forgot: '요청대로 삭제함', without: '기억이 없을 때의 답', empty: '아직 아는 것이 없어요.',
    'private number': '개인 번호는 저장하지 않습니다', 'the user never said this': '하지 않은 말입니다',
    foot: `사용자 대사는 대본이고, 온새의 답장은 실제 실행 결과를 수정 없이 기록한 것입니다. 온새는 가상의 인물이며 실제 아티스트나 회사와 관련이 없습니다. <a href="${REPO}">코드와 평가 결과</a>`,
    footlive: '이 컴퓨터에서 실시간으로 실행 중입니다. 온새는 가상의 AI이며 실제 아티스트와 관련이 없습니다.',
    error: '답장을 받지 못했어요. 다시 보내 주세요.',
  },
  en: {
    tagline: 'A fictional AI singer-songwriter who remembers you, and gets closer with time.',
    beat: 'Beat', voice: 'Voice', next: 'Next', compare: 'What if no memory?', send: 'Send',
    skip1: 'Next day', skip7: 'Next week', mind: 'What Onsae remembers',
    mindnote: 'Only things you actually said are stored. Orange marks what the last reply used.',
    play: 'Play', pause: 'Pause', again: 'Start over', say: 'Say something to Onsae',
    stranger: 'Just met', 'getting to know': 'Getting to know each other', close: 'Close',
    formal: 'Polite speech', casual: 'Casual speech', day: (n) => `Day ${n}`,
    used: (n) => `Used ${n} ${n === 1 ? 'memory' : 'memories'}`, learned: (n) => `Heard on day ${n}`,
    event: 'date', replaced: 'Out of date', refused: 'Not stored', forgot: 'Deleted on request',
    without: 'The reply without memory', empty: 'Nothing yet.',
    'private number': 'private numbers are never kept',
    'the user never said this': 'the person never said this',
    foot: `The person's lines are scripted. Onsae's replies are unedited model output from one real run. Onsae is fictional and not connected to any real artist or company. <a href="${REPO}">Code and evaluation</a>`,
    footlive: 'Running live on this computer. Onsae is a fictional AI, not connected to any real artist.',
    error: 'No reply came back. Please send it again.',
  },
};
let lang = /^ko/.test(navigator.language) ? 'ko' : 'en';
const t = (k) => T[lang][k] ?? k;

const FIRST = { relationship: { closeness: 0, stage: 'stranger', level: 'formal', mood: 0.2 }, memories: [] };
let start = null, shown = FIRST, usedNow = [], notes = [];
let steps = [], index = 0, playing = false, run = 0; // run changes whenever playback is interrupted
const dayNo = (iso) => Math.round((new Date(iso) - new Date(start)) / 864e5) + 1;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
};

// ---- state panels
function paintMood(m) {
  const low = m < -0.1, bright = m > 0.4, root = document.documentElement.style;
  const sky = low ? ['#262c3d', '#596079', '#9aa0ad'] : bright ? ['#3f6296', '#e0a184', '#ffdfa8'] : ['#1c2746', '#6d6a8f', '#e9a987'];
  ['a', 'b', 'c'].forEach((k, i) => root.setProperty(`--sky-${k}`, sky[i]));
  root.setProperty('--sun', bright ? '-40px' : low ? '190px' : '40px');
  root.setProperty('--stars', bright ? 0.15 : 0.8);
  root.setProperty('--blush', bright ? 0.5 : 0.22);
  document.body.classList.toggle('rainy', low);
  $('mouth').setAttribute('d', low ? 'M192 371q11 -3 22 0' : bright ? 'M186 365q17 17 34 0' : 'M190 368q13 8 26 0');
  $('brows').setAttribute('d', low ? 'M168 309q10-8 22-9M215 300q12 1 22 9' : 'M168 306q11-6 22-1M215 305q11-5 22 1');
  audio.setMood(m);
  root.setProperty('--beat', `${audio.secondsPerBeat() * 2}s`);
}

function paintState() {
  const r = shown.relationship, list = $('memories');
  $('stage-name').textContent = t(r.stage);
  $('level').textContent = t(r.level);
  $('meter').firstElementChild.style.width = `${r.closeness}%`;
  $('meter').setAttribute('aria-valuenow', Math.round(r.closeness));
  paintMood(r.mood);
  list.replaceChildren();
  for (const n of notes) {
    const li = el('li', 'refused');
    li.append(el('div', 'tag', t(n.op === 'forget' ? 'forgot' : 'refused')));
    if (n.op !== 'forget') li.append(el('div', 'meta', t(n.why)));
    list.append(li);
  }
  const rank = (m) => (usedNow.includes(m.id) ? 0 : m.status === 'replaced' ? 2 : 1);
  for (const m of [...shown.memories].sort((a, b) => rank(a) - rank(b) || b.id - a.id)) {
    const li = el('li', `${m.status}${usedNow.includes(m.id) ? ' used' : ''}`);
    li.append(el('div', 'txt', lang === 'en' && m.en ? m.en : m.text));
    const bits = [t('learned')(dayNo(m.learned)), `“${m.quote}”`];
    if (m.event_date) bits.push(`${t('event')} ${m.event_date}`);
    if (m.status === 'replaced') bits.unshift(t('replaced'));
    li.append(el('div', 'meta', bits.join(' · ')));
    list.append(li);
  }
  if (!list.children.length) list.append(el('li', 'refused', t('empty')));
}

function paintPlay() {
  const over = steps.length > 0 && index >= steps.length;
  $('play').textContent = t(playing ? 'pause' : over ? 'again' : 'play');
  $('next').disabled = playing || over;
}

const dayText = (n) => t('day')(+n.dataset.day) + (n.dataset.date ? ` · ${n.dataset.date}` : '');
function paintText() {
  document.documentElement.lang = lang;
  document.body.dataset.lang = lang;
  document.querySelectorAll('[data-t]').forEach((n) => { n.textContent = t(n.dataset.t); });
  document.querySelectorAll('[data-used]').forEach((n) => { n.textContent = t('used')(+n.dataset.used); });
  document.querySelectorAll('[data-day]').forEach((n) => { n.textContent = dayText(n); });
  $('lang').textContent = lang === 'ko' ? 'English' : '한국어';
  $('say').placeholder = t('say');
  $('say').setAttribute('aria-label', t('say'));
  $('foot').innerHTML = t(live ? 'footlive' : 'foot'); // our own constant strings, never user text
  paintPlay();
  paintState();
  scroll(); // labels change height
}

// ---- chat
const scroll = () => { $('log').scrollTop = $('log').scrollHeight; };
function bubble(who, text, en) {
  const m = el('div', `msg ${who}`), b = el('div', 'bubble', text);
  b.lang = 'ko';
  m.append(b);
  if (en) m.append(el('div', 'en', en));
  $('log').append(m);
  scroll();
  return m;
}
function dayMark(iso) {
  if ([...document.querySelectorAll('.day-mark')].at(-1)?.dataset.date === iso) return;
  const d = el('div', 'day-mark');
  d.dataset.day = dayNo(iso);
  d.dataset.date = iso;
  d.textContent = dayText(d);
  $('log').append(d);
  markTab(dayNo(iso));
}
function markTab(day) {
  document.querySelectorAll('.days button').forEach((b) => b.setAttribute('aria-current', +b.dataset.day === day));
}
function typing() {
  const m = el('div', 'msg onsae dots'), b = el('div', 'bubble typing');
  b.append(el('i'), el('i'), el('i'));
  m.append(b);
  $('log').append(m);
  scroll();
  return m;
}
function arrive(out) {
  shown = out.state;
  usedNow = out.used;
  notes = out.memory.ops.filter((o) => (o.op === 'forget' && o.accepted) || (!o.accepted && T.en[o.why]));
  const m = bubble('onsae', out.reply, out.en);
  if (out.used.length) {
    const w = el('div', 'why', t('used')(out.used.length));
    w.dataset.used = out.used.length;
    m.append(w);
  }
  if (out.without) {
    const w = el('div', 'without'), title = el('b', '', t('without'));
    title.dataset.t = 'without';
    w.append(title, el('span', '', out.without.reply), el('div', 'en', out.without.en));
    m.append(w);
  }
  paintState();
  scroll();
}
const voiceOn = () => $('voice').getAttribute('aria-pressed') === 'true' && !$('voice').hidden;
const talk = (text) => (voiceOn() ? audio.speak(text, (on) => document.body.classList.toggle('talking', on)) : Promise.resolve(false));

// ---- replay of the recorded conversation
async function show(i, quick, token) {
  const s = steps[i];
  dayMark(s.date);
  if (s.user) {
    bubble('person', s.user, s.user_en);
    if (!quick) await wait(900);
  }
  if (!quick) {
    if (token !== run) return;
    const dots = typing();
    await wait(900);
    dots.remove();
    if (token !== run) return;
  }
  arrive(s);
}
async function play() {
  if (index >= steps.length) jump(0);
  playing = true;
  const token = ++run;
  paintPlay();
  while (token === run && index < steps.length) {
    const i = index;
    await show(i, false, token);
    if (token !== run) return;
    index = i + 1;
    const spoke = await talk(steps[i].reply);
    if (token !== run) return;
    await wait(spoke ? 900 : 1500 + steps[i].reply.length * 55);
  }
  if (token === run) { playing = false; paintPlay(); }
}
function halt() {
  run++;
  playing = false;
  audio.hush();
  document.body.classList.remove('talking');
}
function jump(i) {
  halt();
  $('log').replaceChildren();
  shown = FIRST; usedNow = []; notes = [];
  for (let k = 0; k < i; k++) show(k, true);
  index = i;
  if (!i) markTab(1);
  paintState();
  paintPlay();
}
async function startReplay() {
  steps = (await (await fetch('replay.json')).json()).steps;
  start = steps[0].date;
  for (const d of new Set(steps.map((s) => s.date))) {
    const b = el('button');
    b.dataset.day = dayNo(d);
    b.onclick = () => { jump(steps.findIndex((s) => s.date === d)); play(); };
    $('days').append(b);
  }
  // Pausing mid-reply rewinds to the last finished step, so nothing is shown twice.
  $('play').onclick = () => { if (playing) jump(index); else play(); };
  $('next').onclick = () => { halt(); show(index, true); talk(steps[index++].reply); paintPlay(); };
  $('compare').onchange = (e) => { document.body.classList.toggle('comparing', e.target.checked); scroll(); };
  jump(Math.min(+new URLSearchParams(location.search).get('step') || 0, steps.length));
}

// ---- live conversation, when the local server is running
async function post(path, body) {
  const r = await fetch(`/api/${path}`, {
    method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body ?? {}),
  });
  if (!r.ok) throw new Error(r.status);
  return r.json();
}
async function startLive() {
  $('replay-controls').hidden = true;
  $('live-controls').hidden = false;
  const busy = (on) => $('live-controls').querySelectorAll('button').forEach((b) => { b.disabled = on; });
  const ask = async (path, body) => {
    busy(true);
    const dots = typing();
    try {
      const out = await post(path, body);
      dots.remove();
      arrive(out);
      talk(out.reply);
    } catch {
      dots.remove();
      bubble('onsae', T.ko.error, T.en.error);
    }
    busy(false);
    $('say').focus();
  };
  const skip = async (days) => {
    busy(true);
    shown = await post('skip', { days });
    dayMark(shown.today);
    await ask('open');
  };
  start = (await post('reset')).today;
  dayMark(start);
  $('live-controls').onsubmit = (e) => {
    e.preventDefault();
    const text = $('say').value.trim();
    if (!text || $('skip1').disabled) return;
    $('say').value = '';
    bubble('person', text);
    ask('message', { text });
  };
  $('skip1').onclick = () => skip(1);
  $('skip7').onclick = () => skip(7);
  await ask('open');
}

// ---- sound, language, rain
function toggle(b) {
  const on = b.getAttribute('aria-pressed') !== 'true';
  b.setAttribute('aria-pressed', on);
  return on;
}
$('beat').onclick = (e) => {
  const on = toggle(e.currentTarget);
  document.body.classList.toggle('beating', on);
  if (on) audio.startBeat(); else audio.stopBeat();
};
$('voice').onclick = (e) => {
  if (!toggle(e.currentTarget)) { audio.hush(); document.body.classList.remove('talking'); }
};
const offerVoice = () => { $('voice').hidden = !audio.koreanVoice(); };
offerVoice();
window.speechSynthesis?.addEventListener?.('voiceschanged', offerVoice);
$('lang').onclick = () => { lang = lang === 'ko' ? 'en' : 'ko'; paintText(); };
for (let i = 0; i < 46; i++) {
  const l = document.createElementNS('http://www.w3.org/2000/svg', 'line');
  const x = (i * 89) % 400, y = (i * 137) % 560;
  for (const [k, v] of Object.entries({ x1: x, y1: y, x2: x - 3, y2: y + 16 })) l.setAttribute(k, v);
  l.style.animationDelay = `${-(i % 9) / 10}s`;
  $('rain').append(l);
}
paintText();
(live ? startLive() : startReplay()).then(paintText);
