// Port of ../detector.py. Keep both in step: test_web.py compares them.
// Times in seconds, motion at 5 Hz, audio at 50 Hz.
export const FPS = 5;
export const LEAD = .65, COURT_LEAD = 2.5;

const sorted = values => Array.from(values).sort((a, b) => a - b);
const percentile = (values, fraction) => values[Math.trunc((values.length - 1) * fraction)];

function median(values) {
  const s = sorted(values), n = s.length, half = n >> 1;
  return n % 2 ? s[half] : (s[half - 1] + s[half]) / 2;
}

// Python rounds halves to the even neighbour.
function pyRound(x) {
  const low = Math.floor(x), rest = x - low;
  return rest < .5 ? low : rest > .5 ? low + 1 : low % 2 ? low + 1 : low;
}

export function impacts(levels, court = false) {
  const events = [];
  for (let i = 5; i < levels.length - 2; i++) {
    const peak = levels[i];
    if (peak < 60 || peak < Math.max(...levels.slice(i - 2, i + 3))) continue;
    if (events.length && i / 50 - events.at(-1) < .20) continue;
    const floor = median(levels.slice(Math.max(0, i - 20), i - 1));
    if (peak > 3.2 * Math.max(10, floor)) events.push(i / 50);
  }
  if (court && events.length) {
    const power = t => levels[pyRound(t * 50)];
    const cutoff = percentile(sorted(events.map(power)), .5);
    return events.filter(t => power(t) >= cutoff);
  }
  return events;
}

function localThresholds(smooth) {
  const result = [];
  for (let i = 0; i < smooth.length; i += FPS) {
    const nearby = sorted(smooth.slice(Math.max(0, i - 30 * FPS), i + 31 * FPS));
    const low = percentile(nearby, .15), high = percentile(nearby, .92);
    const threshold = Math.max(.32, Math.min(low + .42 * (high - low), high * .85));
    for (let k = 0; k < Math.min(FPS, smooth.length - i); k++) result.push(threshold);
  }
  return result;
}

export function detect(motion, hits, duration, lead = LEAD) {
  if (!motion.length) return [];
  const smooth = motion.map((_, i) => median(motion.slice(Math.max(0, i - 1), i + 2)));
  const thresholds = localThresholds(smooth);
  const active = new Set(), strikes = new Set();
  smooth.forEach((value, i) => { if (value >= thresholds[i]) active.add(i); });
  for (const t of hits) {
    const i = pyRound(t * FPS);
    if (i >= 0 && i < smooth.length &&
        Math.max(...smooth.slice(Math.max(0, i - 2), i + 3)) >= thresholds[i] * .45) strikes.add(i);
  }
  strikes.forEach(i => active.add(i));
  const struck = (from, to) => { for (let j = from; j < to; j++) if (strikes.has(j)) return true; return false; };
  const groups = [];
  for (const i of sorted(active)) {
    let separate = !groups.length;
    if (groups.length) {
      const last = groups.at(-1).at(-1);
      if (i > last + 1) {
        let evidence = 0;
        for (let j = last + 1; j < i; j++) evidence += .25 + .75 * (1 - smooth[j] / thresholds[j]);
        evidence /= FPS;
        separate = evidence >= (struck(last - 2, last + 1) && struck(i, i + 3) ? 2.1 : 1.35);
      }
    }
    if (separate) groups.push([]);
    groups.at(-1).push(i);
  }
  const clips = [];
  for (const group of groups) {
    const a = group[0] / FPS, b = group.at(-1) / FPS;
    if (group.length < 4 || group.at(-1) - group[0] < 4) continue;
    let start = Math.max(0, a - lead);
    const end = Math.min(duration, b + .65);
    if (clips.length && clips.at(-1)[1] > start) {
      start = Math.max((clips.at(-1)[1] + start) / 2, Math.min(clips.at(-1)[1], a - LEAD));
      clips.at(-1)[1] = start;
    }
    clips.push([start, end]);
  }
  return refine(clips, sorted(strikes).map(i => i / FPS));
}

export function refine(clips, hits) {
  const result = [];
  for (const [a, b] of clips) {
    const peaks = hits.filter(t => t >= a && t <= b), runs = [];
    for (const t of peaks) {
      if (!runs.length || t - runs.at(-1).at(-1) > 2.4) runs.push([]);
      runs.at(-1).push(t);
    }
    const strong = runs.filter(r => r.length >= 3);
    const long = strong.filter(r => r.length >= 7).reduce((n, r) => n + r.length, 0);
    if (!strong.length || long < .55 * peaks.length) { result.push([a, b]); continue; }
    strong.forEach((run, index) => {
      let start = Math.max(a, run[0] - .55), end = Math.min(b, run.at(-1) + .95);
      if (index === 0 && (start - a < .8 || (peaks[0] < start && runs[0].length > 1))) start = a;
      if (index === strong.length - 1 && (b - end < .8 || (runs.at(-1) !== run && runs.at(-1).length >= 2))) end = b;
      result.push([start, end]);
    });
  }
  return result;
}

// ---- Marked court ---- See detector.py.
const BASE = -1.757, SHORT_BASE = -1.09, FAVOUR = 1.2, CHANGE = 4, SHORT_FAVOUR = .6, SHORT_CHANGE = 2;
const SHORTEST = 4, LONGEST = 40, LULL = 12, BREAK = 20, OPENING = 10, MATCH = 5;
const CLUES = [
  [0, 1, 'mean', 0.603, 0.543],
  [1, 6, 'mean', 1.401, 1.519],
  [6, 16, 'mean', 0.754, 0.615],
  [-5, 0, 'mean', 0.582, 0.591],
  [-15, -5, 'mean', 0.224, -0.216],
  [-10, 1, 'min', -1.514, -2.106],
  [1, 11, 'min', -0.569, -0.192],
  [-30, 0, 'mean', -1.344, -1.385],
  [0, 30, 'mean', 5.091, 4.4],
  [0, 27, 'std', -5.861, -5.184],
];

function division(scores, change) {
  const n = scores.length, total = [0], best = [0], came = [null], clips = [];
  for (const score of scores) total.push(total.at(-1) + score);
  let gain = -Infinity, begin = 0;
  for (let i = 1; i <= n; i++) {
    best[i] = best[i - 1];
    came[i] = null;
    const j = i - SHORTEST;
    if (j >= 0 && best[j] - total[j] > gain) { gain = best[j] - total[j]; begin = j; }
    if (gain + total[i] - change > best[i]) { best[i] = gain + total[i] - change; came[i] = begin; }
  }
  for (let i = n; i > 0;) {
    if (came[i] === null) i--;
    else { clips.unshift([came[i], i]); i = came[i]; }
  }
  return clips;
}

// Separate rallies that were taken for one: a new rally starts from a standstill.
function divide([a, b], found, level, scores) {
  let parts = found.map(([x, y]) => [Math.max(a, x), Math.min(b, y)]).filter(([x, y]) => y - x >= SHORTEST);
  if (!parts.length) parts = [[a, b]];
  parts[0][0] = a;
  parts.at(-1)[1] = b;
  const strength = parts.map(([x, y]) => {
    let peak = 0, run = 0;
    for (const score of scores.slice(x, y)) { run = Math.max(0, run + score); peak = Math.max(peak, run); }
    return peak;
  });
  const strongest = strength.indexOf(Math.max(...strength)), result = [];
  parts.forEach(([x, y], k) => {
    const serve = k === strongest || Math.min(...level.slice(Math.max(0, x - 10), x + 1)) <= 0;
    const last = result.at(-1), pause = last ? x - last[1] : BREAK;
    if (pause < LULL || pause < BREAK && !(serve && last[2])) { last[1] = y; last[2] = serve || last[2]; }
    else result.push([x, y, serve]);
  });
  return result;
}

// How busy it is, compared with the minute around it: about 0 for standing still, 1 for play.
function levels(motion) {
  const n = motion.length;
  const smooth = motion.map((v, i) => median([motion[Math.max(0, i - 1)], v, motion[Math.min(n - 1, i + 1)]]));
  const level = [];
  for (let i = 0; i < n; i += FPS) {
    const nearby = sorted(smooth.slice(Math.max(0, i - 30 * FPS), i + 31 * FPS));
    const low = percentile(nearby, .15), high = percentile(nearby, .92);
    for (const v of smooth.slice(i, i + FPS)) {
      level.push(Math.min(1.6, Math.max(-.5, (v - low) / Math.max(high - low, .3))));
    }
  }
  return level;
}

// The end of a clip moved closer to the last shot, where the movement drops. Then follow fetching and walking.
function point(level, start, end) {
  const mean = part => part.reduce((sum, v) => sum + v, 0) / (2 * FPS);  // After the end of the video it counts as calm.
  let best = -Infinity, found = end;
  for (let i = Math.max(Math.trunc(start * FPS) + 2 * FPS, Math.trunc((end - 7) * FPS)); i <= Math.min(level.length, Math.trunc(end * FPS)); i++) {
    const drop = mean(level.slice(i - 2 * FPS, i)) - mean(level.slice(i, i + 2 * FPS));
    if (drop > best + 1e-9) { best = drop; found = i / FPS + 1.5; }
  }
  return Math.min(end, found);
}

function segments(scores, short, level) {
  const parts = division(short, SHORT_CHANGE);
  const main = division(scores, CHANGE), extra = [];
  let j = 0;
  for (const [x, y] of parts) {
    while (j < main.length && main[j][1] + LULL <= x) j++;
    if ((j === main.length || y + LULL <= main[j][0]) && y - x < 3.5 * FPS &&
        short.slice(x, y).reduce((a, b) => a + b, 0) >= CHANGE) extra.push([x, y]);
  }
  return main.concat(extra).sort((a, b) => a[0] - b[0]).flatMap(clip => divide(clip, parts, level, scores))
    .map(([x, y, sure]) => [x / FPS, y / FPS, sure]);
}

function acousticSupport(level, hits) {
  const n = level.length, radius = 2 * FPS;
  if (hits.length < 6 || !n) return null;
  const envelope = new Float64Array(n);
  for (const hit of hits) {
    const i = pyRound(hit * FPS);
    for (let j = Math.max(0, i - radius + 1); j < Math.min(n, i + radius); j++)
      envelope[j] = Math.max(envelope[j], 1 - Math.abs(i - j) / radius);
  }
  const mean = envelope.reduce((a, b) => a + b, 0) / n;
  if (mean <= .03 || mean >= .85) return null;
  const baseline = level.reduce((a, b) => a + b, 0) / n;
  let xx = 0, yy = 0, xy = 0;
  for (let i = 0; i < n; i++) {
    const a = envelope[i] - mean, b = level[i] - baseline;
    xx += a * a;
    yy += b * b;
    xy += a * b;
    envelope[i] = .8 * (level[i] < .15 ? Math.min(0, a) : a);
  }
  return xy > .1 * Math.sqrt(xx * yy) ? envelope : null;
}

// [start, end, sure] where movement looks like play rather than like walking or waiting.
function findPlay(motion, duration, level, hits) {
  const n = motion.length, scores = [], short = [];
  if (!n) return [];
  for (let i = 0; i < n; i++) {
    let score = BASE + FAVOUR, other = SHORT_BASE + SHORT_FAVOUR;
    for (const [first, last, how, weight, shortWeight] of CLUES) {
      const part = level.slice(Math.max(0, Math.min(n - 1, i + first)), Math.max(1, Math.min(n, i + last)));
      let value = how === 'min' ? Math.min(...part) : part.reduce((sum, v) => sum + v, 0) / part.length;
      if (how === 'std') {
        const mean = value;
        value = Math.sqrt(part.reduce((sum, v) => sum + (v - mean) ** 2, 0) / part.length);
      }
      score += weight * value;
      other += shortWeight * value;
    }
    scores.push(score);
    short.push(other);
  }
  const support = acousticSupport(level, hits);
  const visual = segments(scores, short, level);
  const clips = support ? segments(scores.map((v, i) => v + support[i]),
    short.map((v, i) => v + support[i]), level) : visual;
  if (support) {
    let j = 0;
    for (const clip of clips) {
      const [a, b] = clip;
      while (j < visual.length && visual[j][1] <= a) j++;
      if (b - a <= 2 && !(j < visual.length && visual[j][2] &&
          visual[j][0] < b && visual[j][1] - visual[j][0] < 3.5)) clip[2] = false;
    }
  }
  clips.forEach((clip, k) => {
    const [a, b] = clip, before = clips[k - 1];
    clip[0] = Math.max(0, a - 1.5);
    if (k && before[1] > clip[0]) before[1] = clip[0] = before[1] - 1.5 + .5 * (a - before[1] + 1.5);
    clip[1] = Math.min(duration, b + 1.5);
  });
  clips.forEach((clip, k) => {
    const limit = Math.min(clip[1] + 2, clips[k + 1]?.[0] ?? duration);
    let i = Math.trunc(clip[1] * FPS);
    while (i >= 2 && i < level.length && i / FPS < limit && Math.min(...level.slice(i - 2, i + 1)) > .6) {
      clip[1] = Math.min(limit, ++i / FPS);
    }
  });
  return clips;
}

// [start, end, sure] of every rally.
export function find(motion, hits, duration, court) {
  const level = levels(motion), play = findPlay(motion, duration, level, court ? hits : []);
  if (!court) {
    const clips = [];
    for (const [a, b] of detect(motion, hits, duration)) {
      const parts = play.map(([x, y, sure]) => [Math.max(a, x), Math.min(b, y), sure]).filter(([x, y]) => y - x > 1);
      if (b - a > LONGEST && parts.length) { clips.push(...parts); continue; }
      clips.push([a, b, true]);
      let last = null;
      for (const [x, y, sure] of parts) {
        if (!sure || y - x < 5) continue;
        if (last !== null && x - last >= 1.5) { clips.at(-1)[1] = last; clips.push([x, b, true]); }
        last = y;
      }
    }
    return opening(clips);
  }
  const result = play.map(([a, b, sure]) => [a, point(level, a, b), sure]);
  for (let [a, b] of detect(motion, [], duration, COURT_LEAD)) {
    for (const [x, y] of [...play, [b, b]]) {
      if (y > a) {
        if (Math.min(x, b) - a >= 2.5) result.push([a, Math.min(x, b), !play.length]);
        a = Math.max(a, y);
      }
    }
  }
  return opening(result.sort((p, q) => p[0] - q[0] || p[1] - q[1]));
}

// Players who walk onto the court after starting the camera are not a rally.
function opening(clips) {
  if (clips.filter(clip => clip[2]).length >= MATCH && clips[0][0] < .5 && clips[0][1] < OPENING) clips[0][2] = false;
  return clips;
}

// Outline of the space above a court, where the players are, as a polygon inside the picture.
// corners: far left, far right, near right, near left on the floor. heights: at the far and at the near end, in
// lengths of that end. aspect: width / height. The same as court_volume() in pipeline.py.
export function courtVolume(corners, heights, aspect) {
  const points = corners.map(p => [...p]);
  heights.forEach((height, end) => {
    const pair = corners.slice(2 * end, 2 * end + 2), [[x1, y1], [x2, y2]] = pair;
    const up = height * Math.hypot((x2 - x1) * aspect, y2 - y1);
    for (const [x, y] of pair) points.push([x, y - up]);
  });
  points.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  for (let i = points.length - 1; i; i--) if (String(points[i]) === String(points[i - 1])) points.splice(i, 1);
  let outline = [];
  for (const way of [points, [...points].reverse()]) {  // Convex hull: the lower and the upper chain.
    const chain = [];
    for (const p of way) {
      while (chain.length > 1) {
        const a = chain.at(-2), b = chain.at(-1);
        if ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) > 0) break;
        chain.pop();
      }
      chain.push(p);
    }
    outline.push(...chain.slice(0, -1));
  }
  for (const [axis, edge, sign] of [[0, 0, 1], [0, 1, -1], [1, 0, 1], [1, 1, -1]]) {  // Cut off what is outside the picture.
    const inside = p => sign * (p[axis] - edge) >= 0, cut = [];
    outline.forEach((a, i) => {
      const b = outline[(i + 1) % outline.length];
      if (inside(a)) cut.push(a);
      if (inside(a) !== inside(b)) {
        const part = (edge - a[axis]) / (b[axis] - a[axis]);
        cut.push([0, 1].map(k => k === axis ? edge : a[k] + part * (b[k] - a[k])));
      }
    });
    outline = cut;
  }
  return outline.length ? outline : corners;  // All in one place: courtMask() says that it is too small.
}

// Mask of the marked court: bounding box as fractions, one byte per cell, covered share.
export function courtMask(court, width, height) {
  const clamp = v => Math.min(1, Math.max(0, v));
  const points = court.map(([x, y]) => [clamp(x), clamp(y)]);
  const xs = points.map(p => p[0]), ys = points.map(p => p[1]);
  const left = Math.min(...xs), top = Math.min(...ys);
  const w = Math.max(...xs) - left, h = Math.max(...ys) - top;
  if (w < .03 || h < .03) throw new Error('The marked court is too small.');
  const mask = new Uint8Array(width * height);
  let count = 0;
  for (let row = 0; row < height; row++) {
    const y = top + (row + .5) / height * h, cuts = [];
    points.forEach(([x1, y1], i) => {
      const [x2, y2] = points[(i + 1) % points.length];
      if ((y1 <= y) !== (y2 <= y)) cuts.push(x1 + (y - y1) / (y2 - y1) * (x2 - x1));
    });
    for (let column = 0; column < width; column++) {
      const x = left + (column + .5) / width * w;
      if (cuts.filter(cut => cut <= x).length % 2) { mask[row * width + column] = 1; count++; }
    }
  }
  if (count < .05 * mask.length) throw new Error('The marked court is too small.');
  return { box: [left, top, w, h], mask, share: count / mask.length };
}
