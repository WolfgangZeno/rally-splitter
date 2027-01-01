import { find, firstRally, impacts } from './detector.js';
import { language, switchLanguage, tr, translatePage } from './language.js';

const $ = id => document.getElementById(id);
translatePage();
const video = $('video'), seek = $('seek');
const START = [[.25, .3], [.75, .3], [.92, .95], [.08, .95]];
let corners = START.map(p => [...p]), info = null, source = '', name = '';
let rallies = [], chosen = 0, history = [], made = null, ready = [], playUntil = null, lock = null, busy = false;

// ---- Background worker ----
const worker = new Worker('worker.js', { type: 'module' });
const waiting = new Map();
let serial = 0, onProgress = () => {};
worker.onmessage = ({ data }) => {
  if (data.progress !== undefined) return onProgress(data);
  const job = waiting.get(data.id);
  waiting.delete(data.id);
  if (data.error) job.reject(Object.assign(new Error(data.error), { stopped: data.stopped }));
  else job.resolve(data.result);
};
worker.onerror = event => {
  const text = event.message || tr('The app could not start. Update to iOS 16.4 or later.');
  waiting.forEach(job => job.reject(new Error(text)));
  waiting.clear();
  say(text);
};
const ask = (job, args) => new Promise((resolve, reject) => {
  waiting.set(++serial, { resolve, reject });
  worker.postMessage({ id: serial, job, args });
});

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
document.addEventListener('visibilitychange', () => { if (busy && !document.hidden) awake(true); });
addEventListener('beforeunload', event => { if (busy) event.preventDefault(); });

// ---- Choose a video ----
$('file').onchange = async event => {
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
    info = await ask('open', { file });
    if (source) URL.revokeObjectURL(source);
    source = URL.createObjectURL(file);
    name = file.name.replace(/\.\w+$/, '');
    video.src = source;
    video.load();
    seek.max = info.duration;
    jump(info.duration * .3);
    toCourt();
  } catch (error) {
    show('language', 'pick', 'support');
    say(error.message);
  }
};

function toCourt() {
  show('pick', 'work', 'court');
  drawCourt();
}

// ---- Mark the court on the picture ----
const byCourt = () => $('area-court').checked;
function drawCourt() {
  const on = byCourt() && !$('court').hidden;
  $('overlay').style.display = $('corners').style.display = on ? '' : 'none';
  const spots = corners.map(([x, y]) => [x * 100, y * 100]);
  $('outline').setAttribute('points', spots.join(' '));
  $('shade').setAttribute('d', `M0 0H100V100H0Z M${spots.join('L')}Z`);
  [...$('corners').children].forEach((dot, i) => { dot.style.left = spots[i][0] + '%'; dot.style.top = spots[i][1] + '%'; });
  $('area-help').textContent = tr(byCourt()
    ? 'Drag the four corners around your court. Include the far players up to their heads. Only movement inside counts, and sound is ignored because it may come from another court.'
    : 'Use this when only one court is played on. Movement and racket hits are both used.');
}
corners.forEach((_, i) => {
  const dot = document.createElement('button');
  dot.className = 'corner';
  dot.setAttribute('aria-label', tr('Court corner {0}. Move with the arrow keys.', i + 1));
  const move = (x, y) => { corners[i] = [x, y].map(v => Math.min(1, Math.max(0, v))); drawCourt(); };
  dot.onpointerdown = event => { dot.setPointerCapture(event.pointerId); event.preventDefault(); };
  dot.onpointermove = event => {
    if (!dot.hasPointerCapture(event.pointerId)) return;
    const box = $('overlay').getBoundingClientRect();
    move((event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height);
  };
  dot.onkeydown = event => {
    const step = { ArrowLeft: [-.01, 0], ArrowRight: [.01, 0], ArrowUp: [0, -.01], ArrowDown: [0, .01] }[event.key];
    if (step) { event.preventDefault(); move(corners[i][0] + step[0], corners[i][1] + step[1]); }
  };
  $('corners').append(dot);
});
document.querySelectorAll('[data-language]').forEach(flag => {
  flag.setAttribute('aria-pressed', flag.dataset.language === language);
  flag.onclick = () => switchLanguage(flag.dataset.language);
});
try { $('first').checked = localStorage.getItem('first') !== 'no'; } catch { /* Private windows may refuse. */ }
$('first').onchange = () => { try { localStorage.setItem('first', $('first').checked ? 'yes' : 'no'); } catch { /* Not remembered. */ } };
$('area-court').onchange = $('area-all').onchange = drawCourt;

// ---- Player ----
function jump(t) {
  video.currentTime = Math.min(Math.max(0, t), Math.max(0, info.duration - .05));
  seek.value = t;
  $('clock').textContent = time(t);
  drawHead();
}
seek.oninput = () => { playUntil = null; video.pause(); jump(+seek.value); drawHead(); };
$('play').onclick = () => { playUntil = null; video.paused ? video.play().catch(() => {}) : video.pause(); };
video.onplay = () => { $('play').textContent = tr('Pause'); };
video.onpause = () => {
  $('play').textContent = tr('Play');
  if (!info || video.seeking) return;
  // Edits use the slider, so it must match the picture that is shown.
  seek.value = video.currentTime;
  $('clock').textContent = time(video.currentTime);
  drawHead();
};
video.ontimeupdate = () => {
  if (video.seeking || video.paused) return;
  seek.value = video.currentTime;
  $('clock').textContent = time(video.currentTime);
  if (playUntil !== null && video.currentTime >= playUntil) { video.pause(); playUntil = null; }
  drawHead();
};
video.onerror = () => { if (info) say('The preview cannot play this video here, but finding rallies may still work.'); };

// ---- Find rallies ----
async function run(text, task) {
  say();
  busy = true;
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
$('cancel').onclick = () => { $('cancel').disabled = true; worker.postMessage({ job: 'stop' }); };

$('find').onclick = async () => {
  const court = byCourt() ? corners.map(p => [...p]) : null;
  try {
    await run('Watching the court', async () => {
      const share = court || !info.hasSound ? 1 : .9;
      onProgress = ({ progress, speed }) => {
        $('bar').value = progress * share;
        if (progress > .02) $('busy-note').textContent =
          tr('About {0} left. Keep this page open and the phone unlocked.', wait(info.duration * (1 - progress) / speed));
      };
      const motion = await ask('motion', { court });
      const hits = share < 1 ? await listen() : [];
      globalThis.signals = { motion, hits, rallies: find(motion, hits, info.duration, !!court) };  // For test_web.py.
      const first = $('first').checked ? firstRally(globalThis.signals.rallies) : -1;
      rallies = globalThis.signals.rallies.map(([a, b, sure], i) => ({ a, b, keep: sure && i !== first, first: i === first }));
    });
    history = [];
    chosen = 0;
    made = null;
    toResult();
    chosen = Math.max(0, rallies.findIndex(r => r.keep));
    const unsure = rallies.filter(r => !r.keep && !r.first).length, notes = [];
    if (rallies.some(r => r.first)) notes.push(tr('The first rally is not selected, because it decides the serve.'));
    if (unsure) notes.push(tr(unsure === 1 ? '{0} unsure part is not selected. Tick what is a rally.'
      : '{0} unsure parts are not selected. Tick what is a rally.', unsure));
    say(notes.join(' '));
    if (rallies.length) jump(rallies[chosen].a);
    else say('No rallies found. Check the outline of your court, or add rallies by hand.');
  } catch (error) {
    toCourt();
    if (!error.stopped) say(error.message);
  }
};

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
async function listen() {
  $('busy-text').textContent = tr('Listening for racket hits');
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
  }
  return impacts(levels);
}

// ---- Review ----
function toResult() {
  show('work', 'result');
  drawCourt();
  draw();
}
// The rallies were edited, so clips made before no longer fit.
function changed() {
  made = null;
  draw();
}
function draw() {
  $('count').textContent = tr(rallies.length === 1 ? '{0} rally' : '{0} rallies', rallies.length);
  $('list').replaceChildren(...rallies.map((r, i) => {
    const row = document.createElement('li'), box = document.createElement('input'), button = document.createElement('button');
    row.className = i === chosen ? 'on' : '';
    Object.assign(box, { type: 'checkbox', checked: r.keep, id: `keep-${i}`, onchange: () => { r.keep = box.checked; changed(); } });
    box.setAttribute('aria-label', tr('Save rally {0}', i + 1));
    for (const text of [tr(r.first ? 'Rally {0}, decides serve' : 'Rally {0}', i + 1), tr('{0} to {1}', time(r.a), time(r.b))]) {
      const span = document.createElement('span');
      span.textContent = text;
      button.append(span);
    }
    button.onclick = () => { chosen = i; draw(); jump(r.a); playUntil = r.b; video.play().catch(() => {}); };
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
function drawHead() {
  const head = $('timeline').querySelector('b');
  if (head) head.style.left = +seek.value / info.duration * 100 + '%';
}
$('timeline').onpointerdown = event => {
  const box = $('timeline').getBoundingClientRect(), t = (event.clientX - box.left) / box.width * info.duration;
  const hit = rallies.findIndex(r => t >= r.a && t <= r.b);
  playUntil = null;
  video.pause();
  if (hit >= 0 && hit !== chosen) { chosen = hit; draw(); }
  jump(t);
  drawHead();
};
document.querySelectorAll('[data-edit]').forEach(button => { button.onclick = () => edit(button.dataset.edit); });

function edit(action) {
  say();
  const t = +seek.value, r = rallies[chosen], before = JSON.stringify([rallies, chosen]);
  const low = rallies[chosen - 1]?.b ?? 0, next = rallies[chosen + 1], high = next?.a ?? info.duration;
  if (action === 'undo') {
    if (history.length) [rallies, chosen] = JSON.parse(history.pop());
    return changed();
  }
  if (action === 'start' && r && t >= low && t <= r.b - .1) r.a = t;
  else if (action === 'end' && r && t >= r.a + .1 && t <= high) r.b = t;
  else if (action === 'split' && r && t >= r.a + .1 && t <= r.b - .1) {
    rallies.splice(chosen, 1, { ...r, b: t }, { ...r, a: t });
    chosen++;
  } else if (action === 'merge' && r && next) rallies.splice(chosen, 2, { a: r.a, b: next.b, keep: true });
  else if (action === 'add' && t + .1 <= info.duration && rallies.every(o => t >= o.b || t + .1 <= o.a)) {
    chosen = rallies.filter(o => o.b <= t).length;
    rallies.splice(chosen, 0, { a: t, b: Math.min(t + 5, rallies[chosen]?.a ?? info.duration), keep: true });
  } else return say('Not possible at this position. Rallies stay in order and cannot overlap.');
  history.push(before);
  changed();
}

// ---- Create and save clips ----
$('save').onclick = async () => {
  if (ready.length) return shareNext();
  const jobs = rallies.map((r, i) => ({ ...r, i })).filter(r => r.keep), done = [];
  const finish = () => {
    made = done.length ? done : null;
    ready = groups(done);
    listFiles(done);
    toResult();
  };
  try {
    await run('Creating clips', async () => {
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

$('again').onclick = () => { say(); video.pause(); toCourt(); };
ask('clear').catch(() => {});  // Clips of an earlier visit would only take up space.
if ('serviceWorker' in navigator && !location.search.includes('nocache')) navigator.serviceWorker.register('sw.js').catch(() => {});
drawCourt();
