import { courtVolume, find, impacts } from './detector.js';
import { language, switchLanguage, tr, translatePage } from './language.js';

const $ = id => document.getElementById(id);
translatePage();
const video = $('video'), seek = $('seek');
// The court on the floor: far left, far right, near right, near left. The height of a player with the arm up
// is 1.9 m, in widths of a court of 6.1 m.
const START = [[.3, .55], [.7, .55], [.92, .95], [.08, .95]], TALL = .31;
const VERSION = 'rally-13';  // As in sw.js.
let report = null, untouched = '';  // What the detector found (null: marked by hand), and the list before any correction.
let corners = START.map(p => [...p]), heights = [TALL, TALL], info = null, source = '', name = '';
let rallies = [], chosen = 0, history = [], made = null, ready = [], playUntil = null, lock = null, busy = false;

// ---- Background worker ----
const waiting = new Map();
let worker, serial = 0, onProgress = () => {}, silent = 0, opened = null, movie = null, partial = null, cancelled = null;
function startWorker() {
  worker = new Worker('worker.js', { type: 'module' });
  worker.onmessage = ({ data }) => {
    silent = 0;
    if (data.progress !== undefined) return onProgress(data);
    const job = waiting.get(data.id);
    waiting.delete(data.id);
    if (data.error) job?.reject(Object.assign(new Error(data.error), { stopped: data.stopped }));
    else job?.resolve(data.result);
  };
  worker.onerror = event => {
    const text = event.message || tr('The app could not start. Update to iOS 16.4 or later.');
    giveUp(new Error(text));
    say(text);
  };
}
function giveUp(error) {
  waiting.forEach(job => job.reject(error));
  waiting.clear();
}
// A new worker for the same video, when the old one no longer answers.
function restart(error) {
  worker.terminate();
  giveUp(error);
  startWorker();
  silent = 0;
  opened = movie && ask('open', { file: movie });
  opened?.catch(() => {});  // Reported where it is needed.
}
const ask = (job, args) => new Promise((resolve, reject) => {
  waiting.set(++serial, { resolve, reject });
  worker.postMessage({ id: serial, job, args });
});
startWorker();

// ---- Small helpers ----
const say = text => { $('message').textContent = tr(text ?? ''); $('message').hidden = !text; };
const show = (...ids) => ['language', 'pick', 'support', 'work', 'court', 'busy', 'result'].forEach(id => { $(id).hidden = !ids.includes(id); });
const time = t => `${Math.floor(t / 60)}:${(Math.floor(t % 60 * 10) / 10).toFixed(1).padStart(4, '0')}`;
const wait = s => s < 90 ? tr('{0} s', Math.max(1, Math.round(s))) : tr('{0} min', Math.round(s / 60));

// Home Screen apps ignore the wake lock before iOS 18.4.
const version = /iPhone OS (\d+)_(\d+)/.exec(navigator.userAgent);
const lockIgnored = !!navigator.standalone && !!version && +version[1] * 100 + +version[2] < 1804;

async function awake(on) {
  try {
    if (on) lock = await navigator.wakeLock?.request('screen');
    else { await lock?.release(); lock = null; }
  } catch { /* Low power mode may refuse. */ }
}
document.addEventListener('visibilitychange', () => { silent = 0; if (busy && !document.hidden) awake(true); });
addEventListener('beforeunload', event => { if (busy) event.preventDefault(); });

// ---- Choose a video ----
// iOS copies the video before the page gets it, which takes long for a large one and shows nothing.
$('file').onclick = () => { $('copying').hidden = false; };
$('file').oncancel = () => { $('copying').hidden = true; };
$('file').onchange = async event => {
  $('copying').hidden = true;
  const file = event.target.files[0];
  event.target.value = '';
  if (!file) return;
  say();
  show('pick', 'busy');
  $('busy-text').textContent = tr('Opening the video');
  $('cancel').hidden = true;
  $('bar').removeAttribute('value');
  try {
    await ask('clear');
    info = null;
    movie = file;
    partial = report = null;
    rallies = [];
    info = await (opened = ask('open', { file }));
    if (source) URL.revokeObjectURL(source);
    source = URL.createObjectURL(file);
    name = file.name.replace(/\.\w+$/, '');
    video.src = source;
    video.load();
    seek.max = info.duration;
    if (recall(file)) return;
    jump(info.duration * .3);
    toCourt();
  } catch (error) {
    show('language', 'pick', 'support');
    say(error.message);
  }
};

function toCourt() {
  show('pick', 'work', 'court');
  $('player').hidden = true;  // The court is the same in the whole video.
  drawCourt();
}

// ---- Mark the court on the picture ----
const byCourt = () => $('area-court').checked;
const aspect = () => video.videoWidth / video.videoHeight || 16 / 9;
const volume = () => courtVolume(corners, heights, aspect());
// Length of the far (0) or near (1) end, in heights of the picture.
const endLength = end => Math.max(.01, Math.hypot((corners[2 * end][0] - corners[2 * end + 1][0]) * aspect(), corners[2 * end][1] - corners[2 * end + 1][1]));
video.onloadedmetadata = () => drawCourt();
function drawCourt() {
  const on = byCourt() && !$('court').hidden;
  $('overlay').style.display = $('corners').style.display = on ? '' : 'none';
  const percent = points => points.map(([x, y]) => [x * 100, y * 100]);
  const low = percent(corners), top = percent(corners.map(([x, y], i) => [x, y - heights[i >> 1] * endLength(i >> 1)]));
  $('outline').setAttribute('points', low.join(' '));
  $('space').setAttribute('d', `M${top.join('L')}Z` + low.map((p, i) => `M${p}L${top[i]}`).join(''));
  $('shade').setAttribute('d', `M0 0H100V100H0Z M${percent(volume()).join('L')}Z`);
  // First the upper points, so that the corners lie above them. They stay within reach.
  [...$('corners').children].forEach((dot, i) => {
    const [x, y] = [...top, ...low][i];
    dot.style.left = x + '%';
    dot.style.top = Math.max(3, y) + '%';
  });
  $('area-help').textContent = tr(byCourt()
    ? 'Drag the yellow points to the corners of your court on the floor. Then pull the white points up until the box holds the players up to their heads. Racket sounds help only when they match movement inside the box.'
    : 'Use this when only one court is played on. Movement and racket hits are both used.');
}
[...corners, ...corners].forEach((_, n) => {
  const dot = document.createElement('button');
  const up = n < 4, i = n % 4, place = () => [corners[i][0], up ? corners[i][1] - heights[i >> 1] * endLength(i >> 1) : corners[i][1]];
  dot.className = up ? 'corner up' : 'corner';
  dot.setAttribute('aria-label', tr(up ? 'Height at corner {0}. Move with the arrow keys.' : 'Court corner {0}. Move with the arrow keys.', i + 1));
  const move = (x, y) => {
    [x, y] = [x, y].map(v => Math.min(1, Math.max(0, v)));
    if (up) heights[i >> 1] = Math.max(.06, corners[i][1] - y) / endLength(i >> 1);  // Both points of this end.
    else corners[i] = [x, y];
    drawCourt();
  };
  dot.onpointerdown = event => {  // The nearest point, because their touch areas may overlap.
    const gap = other => {
      const box = other.getBoundingClientRect();
      return Math.hypot(event.clientX - box.left - box.width / 2, event.clientY - box.top - box.height / 2);
    };
    [...$('corners').children].reduce((a, b) => gap(b) < gap(a) ? b : a).setPointerCapture(event.pointerId);
    event.preventDefault();
  };
  dot.onpointermove = event => {
    if (!dot.hasPointerCapture(event.pointerId)) return;
    const box = $('overlay').getBoundingClientRect();
    move((event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height);
  };
  dot.onkeydown = event => {
    const step = { ArrowLeft: [-.01, 0], ArrowRight: [.01, 0], ArrowUp: [0, -.01], ArrowDown: [0, .01] }[event.key];
    if (step) { event.preventDefault(); move(place()[0] + step[0], place()[1] + step[1]); }
  };
  $('corners').append(dot);
});
document.querySelectorAll('[data-language]').forEach(flag => {
  flag.setAttribute('aria-pressed', flag.dataset.language === language);
  flag.onclick = () => switchLanguage(flag.dataset.language);
});
$('area-court').onchange = $('area-all').onchange = drawCourt;

// ---- Player ----
function jump(t) {
  video.currentTime = Math.min(Math.max(0, t), Math.max(0, info.duration - .05));
  seek.value = t;
  $('clock').textContent = time(t);
  follow(t);
  drawHead();
}
seek.oninput = () => { playUntil = null; video.pause(); jump(+seek.value); };
$('play').onclick = () => { playUntil = null; video.paused ? video.play().catch(() => {}) : video.pause(); };
video.onplay = () => { $('play').textContent = tr('Pause'); };
video.onpause = () => {
  $('play').textContent = tr('Play');
  if (!info || video.seeking) return;
  // Edits use the slider, so it must match the picture that is shown.
  seek.value = video.currentTime;
  $('clock').textContent = time(video.currentTime);
  follow(video.currentTime);
  drawHead();
};
video.ontimeupdate = () => {
  if (video.seeking || video.paused) return;
  if (playUntil !== null && video.currentTime >= playUntil) {  // Back to the exact end, not into the next rally.
    const end = playUntil;
    playUntil = null;
    video.pause();
    return jump(end);
  }
  seek.value = video.currentTime;
  $('clock').textContent = time(video.currentTime);
  follow(video.currentTime);
  drawHead();
};
video.onerror = () => { if (info) say('The preview cannot play this video here, but finding rallies may still work.'); };

// ---- Find rallies ----
async function run(text, task) {
  say();
  busy = true;
  cancelled = null;
  video.pause();
  worker.postMessage({ job: 'resume' });
  show('busy');
  $('cancel').hidden = false;
  $('cancel').disabled = false;
  $('busy-text').textContent = tr(text);
  $('busy-note').textContent = tr('Keep this page open and the phone unlocked.');
  $('bar').value = 0;
  await awake(true);
  if (!lock || lockIgnored) $('busy-hint').hidden = false;
  try { return await task(); } finally { busy = false; onProgress = () => {}; awake(false); }
}
$('cancel').onclick = () => {
  $('cancel').disabled = true;
  worker.postMessage({ job: 'stop' });
  const own = cancelled = {};
  setTimeout(() => {  // A stuck video decoder does not see the wish to stop.
    if (busy && cancelled === own) restart(stop());
  }, 3000);
};

const stop = () => Object.assign(new Error('Stopped'), { stopped: true });
const KEEP = 'Keep this page open and the phone unlocked.';
// What is done and how long it still takes.
function note(share, began, known = 0) {
  const spent = (performance.now() - began) / 1000, parts = [];
  if (info.duration >= 120) parts.push(tr('{0} of {1} min checked.', Math.floor(share * info.duration / 60), Math.ceil(info.duration / 60)));
  parts.push(spent > 8 && share > known ? tr('About {0} left. ' + KEEP, wait(spent * (1 - share) / (share - known))) : tr(KEEP));
  $('busy-note').textContent = parts.join(' ');
}

// Movement in the whole video. If iOS interrupts the decoder, the work continues where it was.
async function watch(court, share) {
  // Kept outside, so that a new attempt with the same court goes on as well.
  const area = JSON.stringify(court), began = performance.now();
  if (partial?.area !== area) partial = { area, motion: [] };
  const motion = partial.motion, known = motion.length / 5 / info.duration;
  onProgress = ({ progress, part }) => {
    motion.push(...part);
    $('bar').value = progress * share;
    note(progress, began, known);
  };
  const guard = setInterval(() => {
    if (!document.hidden && ++silent > 25) restart(Object.assign(new Error('The video decoder stopped. Try again, or restart the phone.'), { renewed: true }));
  }, 1000);
  try {
    for (let tries = 0; ;) {
      const before = motion.length;
      try {
        await opened;
        motion.push(...await ask('motion', { court, from: before }));
        partial = null;
        return motion;
      } catch (error) {
        if (cancelled || error.stopped) throw stop();
        // In the background iOS refuses the decoder. Wait until the app is used again.
        while (document.hidden) await new Promise(done => { document.addEventListener('visibilitychange', done, { once: true }); });
        if (cancelled) throw stop();
        tries = motion.length > before ? 1 : tries + 1;
        if (tries > 2) throw error;
        if (!error.renewed) restart(error);
      }
    }
  } finally { clearInterval(guard); }
}

$('find').onclick = async () => {
  if (!report && rallies.length && !confirm(tr('This replaces the rallies you marked by hand: {0}. Continue?', rallies.length))) return;
  const court = byCourt() ? volume() : null;
  try {
    await run('Watching the court', async () => {
      const share = !info.hasSound ? 1 : .9;
      const samples = await watch(court, share);
      const motion = court ? samples.map(r => r[0] ?? 0) : samples;
      const cues = court ? {flow: samples.map(r => r[1] ?? [0,0,0]), sharp: new Map()} : null;
      let hits = [];
      if (share < 1) {
        try { hits = await listen(cues); }
        catch (error) { if (!court || cancelled || error.stopped) throw error; }
      }
      globalThis.signals = { motion, hits, rallies: find(motion, hits, info.duration, !!court, cues) };  // For test_web.py.
      rallies = globalThis.signals.rallies.map(([a, b, sure]) => ({ a, b, keep: sure }));
      report = { court: !!court, ...globalThis.signals };
      untouched = plain();
    });
    fresh();
    remember();
    const unsure = rallies.filter(r => !r.keep).length;
    if (unsure) say(tr(unsure === 1 ? '{0} unsure part is not selected. Tick what is a rally.'
      : '{0} unsure parts are not selected. Tick what is a rally.', unsure));
    if (rallies.length) jump(rallies[chosen].a);
    else say('No rallies found. Check the box around your court, or add rallies by hand.');
  } catch (error) {
    toCourt();
    if (!error.stopped) say(error.message);
  }
};

// Without a search: the user marks the rallies while the video plays. A second tap goes back to the same list.
$('manual').onclick = () => {
  if (report && rallies.length && !confirm(tr('You start with an empty list. The rallies that were found are removed. Continue?'))) return;
  if (report) rallies = [];
  report = null;
  fresh();
  jump(rallies.at(-1)?.b ?? 0);
  say('Play the video. Tap "Set serve here" when a rally starts and "Set end here" when it is over.');
};

function fresh() {
  history = [];
  made = null;
  chosen = Math.max(0, rallies.findIndex(r => r.keep));
  $('share-whole').checked = refused = false;  // Asked again for each video.
  toResult();
}

// The result of the last video stays on the phone, in case iOS closes the page or the app is left.
const same = file => [file.name, file.size, info.duration.toFixed(1)].join('|');
function remember() {
  try { localStorage.setItem('last', JSON.stringify({ video: same(movie), rallies, report, untouched })); }
  catch { /* Not remembered. */ }
}
function recall(file) {
  try {
    const last = JSON.parse(localStorage.getItem('last'));
    if (last?.video !== same(file) || !last.rallies.length) return false;
    ({ rallies, report, untouched } = last);
  } catch { return false; }
  fresh();
  jump(rallies[chosen].a);
  say('These are the rallies from last time. Tap "Change court or video" to search again.');
  return true;
}

// Windowed-sinc resampling to mono with FFmpeg's settings (32 taps, cutoff .97, Kaiser 9),
// because browsers use different filters and the detector would then find different hits.
function resample(sound, from, to, offset, length) {
  const channels = Array.from({ length: sound.numberOfChannels }, (_, c) => sound.getChannelData(c));
  const input = channels[0].slice();
  for (const other of channels.slice(1)) for (let i = 0; i < input.length; i++) input[i] += other[i];
  const ratio = from / to, scale = Math.min(1, 1 / ratio) * .97, half = Math.ceil(16 * Math.max(1, ratio));
  const bessel = x => { let sum = 1, term = 1; for (let k = 1; k < 30; k++) sum += term *= (x / 2 / k) ** 2; return sum; };
  const PHASES = 320, norm = bessel(9), tables = new Map(), output = new Float32Array(length);
  const table = phase => {
    if (!tables.has(phase)) {
      const taps = new Float32Array(2 * half);
      let sum = 0;
      for (let k = 0; k < taps.length; k++) {
        const x = k - half + 1 - phase / PHASES, y = Math.PI * x * scale, r = x / half;
        taps[k] = Math.abs(r) >= 1 ? 0 : (y ? Math.sin(y) / y : 1) * bessel(9 * Math.sqrt(1 - r * r)) / norm;
        sum += taps[k];
      }
      tables.set(phase, taps.map(v => v / sum / channels.length));
    }
    return tables.get(phase);
  };
  for (let n = 0; n < length; n++) {
    const ticks = Math.round((offset + n * ratio) * PHASES), base = Math.floor(ticks / PHASES);
    const taps = table(ticks - base * PHASES), first = base - half + 1;
    let sum = 0;
    for (let k = Math.max(0, -first), stop = Math.min(taps.length, input.length - first); k < stop; k++) sum += input[first + k] * taps[k];
    output[n] = sum;
  }
  return output;
}

// Racket hits: level of the sound above 1700 Hz in 20 ms blocks at 8 kHz.
async function listen(cues) {
  $('busy-text').textContent = tr('Listening for racket hits');
  const began = performance.now();
  const RATE = 8000, PART = 30, levels = [];
  // Second-order Butterworth high-pass, the same filter as in FFmpeg.
  const w = 2 * Math.PI * 1700 / RATE, alpha = Math.sin(w) / (2 * .707), cos = Math.cos(w), a0 = 1 + alpha;
  const b0 = (1 + cos) / 2 / a0, b1 = -(1 + cos) / a0, a1 = -2 * cos / a0, a2 = (1 - alpha) / a0;
  let x1 = 0, x2 = 0, y1 = 0, y2 = 0;
  for (let from = 0; from < info.duration; from += PART) {
    const to = Math.min(info.duration, from + PART), length = Math.round((to - from) * RATE);
    let mono = new Float32Array(length);
    const part = await ask('sound', { from, to });
    if (part) {
      let sound;
      try { sound = await new OfflineAudioContext(1, 1, info.rate).decodeAudioData(part.data); }
      catch { return []; }
      // Decoders may drop warm-up samples, so align at the end.
      mono = resample(sound, info.rate, RATE, sound.length - (part.end - from) * info.rate, length);
    }
    for (let i = 0; i < length; i += 160) {
      let sum = 0;
      const stop = Math.min(length, i + 160);
      for (let k = i; k < stop; k++) {
        const x = mono[k], y = b0 * x + b1 * x1 + b0 * x2 - a1 * y1 - a2 * y2;
        x2 = x1; x1 = x; y2 = y1; y1 = y;
        sum += y * y;
      }
      levels.push(Math.sqrt(sum / (stop - i)) * 32768);
    }
    $('bar').value = .9 + .1 * to / info.duration;
    note(to / info.duration, began);
  }
  const hits = impacts(levels, !!cues);
  if (cues) for (const t of hits) {
    const i = Math.round(t*50), tail = levels.slice(i+1,i+5);
    const decay = tail.reduce((a,b) => a+b, 0) / tail.length;
    cues.sharp.set(Math.round(t*5), Math.min(3, levels[i]/Math.max(1,decay)));
  }
  return hits;
}

// ---- Review ----
const plain = () => JSON.stringify(rallies.map(r => [r.a, r.b, !!r.keep]));
function toResult() {
  show('work', 'result');
  $('player').hidden = false;
  drawCourt();
  draw();
}
// The rallies were edited, so clips made before no longer fit.
function changed() {
  made = null;
  draw();
  remember();
}
function draw() {
  $('count').textContent = tr(rallies.length === 1 ? '{0} rally' : '{0} rallies', rallies.length);
  $('list').replaceChildren(...rallies.map((r, i) => {
    const row = document.createElement('li'), box = document.createElement('input'), button = document.createElement('button');
    row.className = i === chosen ? 'on' : '';
    Object.assign(box, { type: 'checkbox', checked: r.keep, id: `keep-${i}`, onchange: () => { r.keep = box.checked; changed(); } });
    box.setAttribute('aria-label', tr('Save rally {0}', i + 1));
    for (const text of [tr('Rally {0}', i + 1), report || r.bSet ? tr('{0} to {1}', time(r.a), time(r.b)) : tr('{0}, end not set', time(r.a))]) {
      const span = document.createElement('span');
      span.textContent = text;
      button.append(span);
    }
    button.onclick = () => { chosen = i; jump(r.a); draw(); playUntil = r.b; video.play().catch(() => {}); };
    row.append(box, button);
    return row;
  }));
  $('timeline').replaceChildren(...rallies.map((r, i) => {
    const bar = document.createElement('i');
    bar.className = [i === chosen && 'on', !r.keep && 'off'].filter(Boolean).join(' ');
    bar.style.left = r.a / info.duration * 100 + '%';
    bar.style.width = (r.b - r.a) / info.duration * 100 + '%';
    return bar;
  }), document.createElement('b'));
  drawHead();
  drawSave();
}
function drawSave() {
  if (!made) {
    const count = rallies.filter(r => r.keep).length;
    ready = [];
    listFiles([]);
    $('save').disabled = !count;
    $('save').textContent = tr(count === 1 ? 'Create {0} clip' : 'Create {0} clips', count);
    $('save-note').textContent = tr('Clips keep the original quality and frame rate.');
  } else if (ready.length) offer();
  else {
    $('save').disabled = true;
    $('save').textContent = tr('Clips handed over');
    $('save-note').textContent = tr('Check Photos before you delete the original. Any change above lets you create the clips again.');
  }
}
// The rally that is seen becomes the chosen one, so the buttons work on it. Between two rallies the last one stays.
function follow(t) {
  const r = rallies[chosen];
  if ($('result').hidden || (r && t >= r.a - .02 && t <= r.b + .02)) return;
  const hit = rallies.findIndex(o => t >= o.a && t < o.b);
  if (hit >= 0 && hit !== chosen) { chosen = hit; draw(); }
}
function drawHead() {
  const head = $('timeline').querySelector('b');
  if (head) head.style.left = +seek.value / info.duration * 100 + '%';
}
$('timeline').onpointerdown = event => {
  const box = $('timeline').getBoundingClientRect(), t = (event.clientX - box.left) / box.width * info.duration;
  playUntil = null;
  video.pause();
  const hit = rallies.findIndex(r => t >= r.a && t < r.b);
  if (hit >= 0) chosen = hit;
  jump(hit >= 0 ? rallies[hit].a : t);  // A tap on a rally goes to its serve.
  draw();
};
document.querySelectorAll('[data-edit]').forEach(button => { button.onclick = () => edit(button.dataset.edit); });

function edit(action) {
  say();
  const t = video.paused || video.seeking ? +seek.value : video.currentTime, before = JSON.stringify([rallies, chosen]);
  const free = t + .1 <= info.duration && rallies.every(o => t >= o.b || t + .1 <= o.a);
  if (!report) playUntil = null;  // The video goes on to the next rally.
  if (action === 'start' && rallies.every(o => t >= o.b || t <= o.a)) {
    // Between two rallies it is the start of the next one. By hand a new rally, unless one begins within 5 s.
    const after = rallies.findIndex(o => t <= o.a);
    if (!report && (after < 0 || rallies[after].a >= t + 5)) action = 'add';
    else if (after >= 0) chosen = after;
  }
  const r = rallies[chosen];
  const low = rallies[chosen - 1]?.b ?? 0, next = rallies[chosen + 1], high = next?.a ?? info.duration;
  if (action === 'undo') {
    if (history.length) [rallies, chosen] = JSON.parse(history.pop());
    return changed();
  }
  if (action === 'start' && r && t >= low && t <= r.b - .1) Object.assign(r, { a: t, aSet: true }, !report && !r.bSet && { b: Math.min(t + 5, high) });
  else if (action === 'end' && r && t >= r.a + .1 && t <= high) Object.assign(r, { b: t, bSet: true });
  else if (action === 'split' && r && t >= r.a + .1 && t <= r.b - .1) {
    rallies.splice(chosen, 1, { ...r, b: t, bSet: true }, { ...r, a: t, aSet: true });
    chosen++;
  } else if (action === 'merge' && r && next) rallies.splice(chosen, 2, { a: r.a, b: next.b, aSet: r.aSet, bSet: next.bSet, keep: true });
  else if (action === 'add' && free) {
    chosen = rallies.filter(o => o.b <= t).length;
    rallies.splice(chosen, 0, { a: t, b: Math.min(t + 5, rallies[chosen]?.a ?? info.duration), aSet: true, keep: true });
  } else return say('Not possible at this position. Rallies stay in order and cannot overlap.');
  history.push(before);
  changed();
}

// ---- Create and save clips ----
$('save').onclick = async () => {
  if (ready.length) return shareNext();
  const open = report ? 0 : rallies.filter(r => r.keep && !r.bSet).length;
  if (open && !confirm(tr('Rallies without an end: {0}. Their clips are at most 5 seconds long. Create them anyway?', open))) return;
  const jobs = rallies.map((r, i) => ({ ...r, i })).filter(r => r.keep), done = [];
  const finish = () => {
    made = done.length ? done : null;
    ready = groups(done);
    listFiles(done);
    toResult();
  };
  try {
    await run('Creating clips', async () => {
      await opened;
      await ask('clear');
      for (const [n, r] of jobs.entries()) {
        $('busy-text').textContent = tr('Creating clip {0} of {1}', n + 1, jobs.length);
        const title = `${name}_Rally_${String(r.i + 1).padStart(3, '0')}.mp4`;
        const data = await ask('cut', { start: r.a, end: r.b, name: title });
        done.push(new File([data], title, { type: 'video/mp4' }));
        $('bar').value = (n + 1) / jobs.length;
      }
    });
  } catch (error) {
    finish();
    const kept = tr('{0} of {1} clips are finished and can be saved.', done.length, jobs.length);
    say([tr(error.stopped ? 'Stopped.' : error.message), done.length ? kept : ''].join(' '));
    return;
  }
  finish();
};

// Safari loads all shared files into memory, so many clips are saved in several steps.
function groups(files) {
  const result = [];
  let size = 0;
  for (const file of files) {
    if (!result.length || result.at(-1).length >= 20 || size + file.size > 2.5e8) { result.push([]); size = 0; }
    result.at(-1).push(file);
    size += file.size;
  }
  return result;
}
const canShare = files => { try { return !!navigator.canShare?.({ files }); } catch { return false; } };

function offer() {
  const files = ready[0];
  if (!files) return;
  $('save').disabled = false;
  if (canShare(files)) {
    $('save').textContent = tr(files.length === 1 ? 'Save {0} clip to Photos' : 'Save {0} clips to Photos', files.length);
    $('save-note').textContent = tr(files.length === 1 ? 'In the next window tap Save Video.' : 'In the next window tap Save {0} Videos.', files.length)
      + (ready.length > 1 ? ' ' + tr(ready.length === 2 ? '{0} more group follows.' : '{0} more groups follow.', ready.length - 1) : '');
  } else {
    $('save').disabled = true;
    $('save').textContent = tr('Clips are ready');
    $('save-note').textContent = tr('This browser cannot open the share window. Download the clips below.');
    $('single').open = true;
  }
}
function listFiles(files) {
  $('single').hidden = !files.length;
  $('share').hidden = !files.length || refused || !report || plain() === untouched;
  if (!$('share').hidden) {
    number16 = [...crypto.getRandomValues(new Uint8Array(16))].map(v => v.toString(16).padStart(2, '0')).join('');
    showShared();  // The same contents that are shared.
  }
  $('files').querySelectorAll('a').forEach(link => URL.revokeObjectURL(link.href));
  $('files').replaceChildren(...files.map(file => {
    const link = document.createElement('a');
    Object.assign(link, { href: URL.createObjectURL(file), download: file.name, textContent: file.name });
    return link;
  }));
}
async function shareNext() {
  try {
    await navigator.share({ files: ready[0] });
    ready.shift();
    drawSave();
  } catch (error) {
    // Safari also reports files that are too large as "aborted".
    if (/reading/i.test(error.message)) say('This clip is too large to share. Use the single downloads below.');
    else if (error.name !== 'AbortError') say(tr('Sharing failed: {0}', error.message));
  }
}

// ---- Corrections for the developer, only if the user passes them on ----
let refused = false, number16 = '';
// This list decides what is shared. No names, no pictures, no sound.
function shared() {
  const number = v => Math.round(v * 100) / 100;
  return JSON.stringify({ format: 1, id: number16,
    consent: 1, app: VERSION, platform: 'web', duration: number(info.duration), court: report.court,
    motion: report.motion.map(number), hits: report.court ? [] : report.hits.map(number),
    detected: report.rallies.map(([a, b, sure]) => [number(a), number(b), !!sure]),
    final: rallies.map(r => ({ start: number(r.a), end: number(r.b), selected: !!r.keep, start_set: !!r.aSet, end_set: !!r.bSet })),
    complete: $('share-whole').checked });
}
const showShared = $('share-details').ontoggle = $('share-whole').onchange = () => {
  $('share-text').textContent = $('share-details').open ? shared().replace(/,"/g, ',\n"') : '';
};
$('share-no').onclick = () => { refused = true; $('share').hidden = true; };
$('share-go').onclick = async () => {
  const file = new File([shared()], `rally-report-${Date.now() % 1e8}.txt`, { type: 'text/plain' });
  if (canShare([file])) {
    try { await navigator.share({ files: [file] }); } catch (error) {
      if (error.name !== 'AbortError') say(tr('Sharing failed: {0}', error.message));
      return;
    }
  } else {
    const link = Object.assign(document.createElement('a'), { href: URL.createObjectURL(file), download: file.name });
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
  }
  refused = true;
  $('share').hidden = true;
};

$('again').onclick = () => { say(); video.pause(); toCourt(); };
ask('clear').catch(() => {});  // Clips of an earlier visit would only take up space.
if ('serviceWorker' in navigator && !location.search.includes('nocache')) navigator.serviceWorker.register('sw.js').catch(() => {});
drawCourt();
