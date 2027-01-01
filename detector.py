"""Pure detection logic. Times in seconds, motion at 5 Hz, audio at 50 Hz."""
from statistics import median
from math import hypot

FPS = 5
# Seconds kept before the first movement. Players stand still before a serve, so
# movement alone can notice a rally late.
LEAD, COURT_LEAD = .65, 2.5


def percentile(values, fraction):
    return values[int((len(values) - 1) * fraction)]


def impacts(levels, court=False):
    """High-frequency energy bursts against a local noise floor."""
    events = []
    for i in range(5, len(levels) - 2):
        peak = levels[i]
        if peak < 60 or peak < max(levels[i-2:i+3]):
            continue
        if events and i / 50 - events[-1] < .20:
            continue
        floor = median(levels[max(0, i-20):i-1])
        if peak > 3.2 * max(10, floor):
            events.append(i / 50)
    if court and events:
        # Keep the louder half relative to this microphone and hall.
        cutoff = percentile(sorted(levels[round(t * 50)] for t in events), .5)
        return [t for t in events if levels[round(t * 50)] >= cutoff]
    return events


def local_thresholds(smooth):
    """Estimate resting and active motion every second using nearby footage."""
    for i in range(0, len(smooth), FPS):
        nearby = sorted(smooth[max(0, i-30*FPS):i+31*FPS])
        low, high = percentile(nearby, .15), percentile(nearby, .92)
        threshold = max(.32, min(low + .42 * (high - low), high * .85))
        yield from [threshold] * min(FPS, len(smooth)-i)


def detect(motion, hits, duration, lead=LEAD):
    """Score each lull by depth, duration and continuity of racket sounds."""
    if not motion:
        return []
    smooth = [median(motion[max(0, i-1):i+2]) for i in range(len(motion))]
    thresholds = list(local_thresholds(smooth))
    active = {i for i, value in enumerate(smooth) if value >= thresholds[i]}
    # Ignore audio peaks with no corroborating motion.
    strikes = set()
    for t in hits:
        i = round(t * FPS)
        if 0 <= i < len(smooth) and max(smooth[max(0, i-2):i+3]) >= thresholds[i] * .45:
            strikes.add(i)
    active.update(strikes)
    groups = []
    for i in sorted(active):
        separate = not groups
        if groups:
            last = groups[-1][-1]
            if i > last + 1:
                # Deep stillness earns break evidence faster than light footwork.
                evidence = sum(.25 + .75 * (1 - smooth[j] / thresholds[j])
                               for j in range(last+1, i)) / FPS
                # A continuing sequence of impacts favors keeping a quiet
                # exchange together, even across a brief drop in movement.
                before = any(j in strikes for j in range(last-2, last+1))
                after = any(j in strikes for j in range(i, i+3))
                separate = evidence >= (2.1 if before and after else 1.35)
        if separate:
            groups.append([])
        groups[-1].append(i)
    clips = []
    for group in groups:
        a, b = group[0] / FPS, group[-1] / FPS
        if len(group) < 4 or group[-1] - group[0] < 4:
            continue
        start, end = max(0, a - lead), min(duration, b + .65)
        if clips and clips[-1][1] > start:
            # A long lead gives way before the end of the previous rally does.
            start = max((clips[-1][1] + start) / 2, min(clips[-1][1], a - LEAD))
            clips[-1][1] = start
        clips.append([start, end])
    return refine(clips, sorted(i / FPS for i in strikes))


def refine(clips, hits):
    """Use sustained sequences of impacts to trim walks and split merged play."""
    from bisect import bisect_left, bisect_right
    result = []
    for a, b in clips:
        peaks = hits[bisect_left(hits, a):bisect_right(hits, b)]
        runs = []
        for t in peaks:
            if not runs or t - runs[-1][-1] > 2.4:
                runs.append([])
            runs[-1].append(t)
        strong = [r for r in runs if len(r) >= 3]
        # With sparse or inconsistent sound, retain the motion boundaries.
        if not strong or sum(len(r) for r in strong if len(r) >= 7) < .55 * len(peaks):
            result.append([a, b])
            continue
        for index, run in enumerate(strong):
            start = max(a, run[0] - .55)
            end = min(b, run[-1] + .95)
            # Avoid dropping an opening or closing exchange with quiet hits.
            if index == 0 and (start-a < .8 or (peaks[0] < start and len(runs[0]) > 1)):
                start = a
            if index == len(strong)-1 and (b-end < .8 or runs[-1] != run and len(runs[-1]) >= 2):
                end = b
            result.append([start, end])
    return result


# ---- Marked court ----
# Players stand still before a serve and then all start at once. Walking between points looks different.
# A weighted sum of the movement around each moment tells rallies from pauses. The weights come from
# labelled courts and complete manual reports (evaluation/). Each row: from, to (samples), how, weight, and the
# weight for a second look in which short rallies count three times. It sees a failed serve that the first
# look joins with its neighbour, but on its own it reports too much.
BASE, SHORT_BASE = -1.757, -1.09
CLUES = [
    (0, 1, 'mean', 0.603, 0.543),
    (1, 6, 'mean', 1.401, 1.519),
    (6, 16, 'mean', 0.754, 0.615),
    (-5, 0, 'mean', 0.582, 0.591),
    (-15, -5, 'mean', 0.224, -0.216),
    (-10, 1, 'min', -1.514, -2.106),
    (1, 11, 'min', -0.569, -0.192),
    (-30, 0, 'mean', -1.344, -1.385),
    (0, 30, 'mean', 5.091, 4.4),
    (0, 27, 'std', -5.861, -5.184),
]
# A missed rally is worse than a clip too many; each clip needs some evidence.
FAVOUR, CHANGE = 1.2, 4.0
SHORT_FAVOUR, SHORT_CHANGE = .6, 2.0
SHORTEST = 4  # Samples.
LONGEST = 40  # Seconds. A longer clip of the whole picture is several rallies.
LULL, BREAK = 12, 20  # Samples. Nobody serves again after a shorter lull; after a longer break the rally is over.
OPENING = 10  # Seconds. A shorter clip at the very start shows players who walk onto the court.
MATCH = 5  # With fewer rallies the video is an excerpt, and its first clip counts like the others.


def division(scores, change):
    """The best division into play and pauses, as [start, end] in samples."""
    n, total = len(scores), [0]  # total[k] is the evidence for play in the first k samples.
    for score in scores:
        total.append(total[-1] + score)
    best, came, gain, begin = [0] * (n+1), [None] * (n+1), float("-inf"), 0
    for i in range(1, n+1):
        best[i] = best[i-1]
        j = i - SHORTEST
        if j >= 0 and best[j] - total[j] > gain:
            gain, begin = best[j] - total[j], j
        if gain + total[i] - change > best[i]:
            best[i], came[i] = gain + total[i] - change, begin
    clips, i = [], n
    while i > 0:
        if came[i] is None:
            i -= 1
        else:
            clips.append([came[i], i])
            i = came[i]
    return clips[::-1]


def divide(clip, parts, level, scores):
    """Separate rallies that were taken for one, as [start, end, sure] in samples.

    A new rally starts from a standstill. Other parts are the same rally, or walking after a long pause."""
    a, b = clip
    parts = [[max(a, x), min(b, y)] for x, y in parts if min(b, y) - max(a, x) >= SHORTEST] or [[a, b]]
    parts[0][0], parts[-1][1] = a, b
    strength = []
    for x, y in parts:
        peak = run = 0
        for score in scores[x:y]:
            run = max(0, run + score)
            peak = max(peak, run)
        strength.append(peak)
    strongest = strength.index(max(strength))
    result = []
    for k, (x, y) in enumerate(parts):
        serve = k == strongest or min(level[max(0, x-10):x+1]) <= 0
        pause = x - result[-1][1] if result else BREAK
        if pause < LULL or pause < BREAK and not (serve and result[-1][2]):
            result[-1][1:] = [y, serve or result[-1][2]]
        else:
            result.append([x, y, serve])
    return result


def levels(motion):
    """How busy it is, compared with the minute around it: about 0 for standing still, 1 for play."""
    n = len(motion)
    smooth = [median((motion[max(0, i-1)], motion[i], motion[min(n-1, i+1)])) for i in range(n)]
    level = []
    for i in range(0, n, FPS):
        nearby = sorted(smooth[max(0, i-30*FPS):i+31*FPS])
        low, high = percentile(nearby, .15), percentile(nearby, .92)
        level += [min(1.6, max(-.5, (v - low) / max(high - low, .3))) for v in smooth[i:i+FPS]]
    return level


def point(level, start, end):
    """The end of a clip moved closer to the last shot, where the movement drops. Then follow fetching and walking."""
    mean = lambda part: sum(part) / (2*FPS)  # After the end of the video it counts as calm.
    best, found = float("-inf"), end
    for i in range(max(int(start * FPS) + 2*FPS, int((end - 7) * FPS)), min(len(level), int(end * FPS)) + 1):
        drop = mean(level[i-2*FPS:i]) - mean(level[i:i+2*FPS])
        if drop > best + 1e-9:
            best, found = drop, i / FPS + 1.5
    return min(end, found)


def clue_value(part, how):
    if how == "min":
        return min(part)
    mean = sum(part) / len(part)
    if how == "std":
        # Measure how much the pace varies over the next few seconds.
        return (sum((x - mean)**2 for x in part) / len(part)) ** .5
    return mean


def acoustic_support(level, hits):
    """Use strong impacts only when they tend to coincide with play on this court."""
    n = len(level)
    if len(hits) < 6 or not n:
        return None
    envelope = [0.] * n
    radius = 2 * FPS
    for hit in hits:
        i = round(hit * FPS)
        for j in range(max(0, i-radius+1), min(n, i+radius)):
            envelope[j] = max(envelope[j], 1 - abs(i-j) / radius)
    # Reject unrelated soundtracks, near-continuous noise and silent recordings.
    mean, baseline = sum(envelope) / n, sum(level) / n
    x = [v - mean for v in envelope]
    y = [v - baseline for v in level]
    scale = (sum(a*a for a in x) * sum(b*b for b in y)) ** .5
    if not .03 < mean < .85 or sum(a*b for a, b in zip(x, y)) <= .1 * scale:
        return None
    # A sound alone cannot add evidence on a still court.
    return [.8 * (min(0, a) if v < .15 else a) for a, v in zip(x, level)]


def recover_short(clips, level, visual_short, hits):
    """Look in empty gaps for a brief return of play after a ready stance."""
    from bisect import bisect_left, bisect_right
    extra, j = [], 0
    gap = LULL / FPS
    for x, y in division(visual_short, SHORT_CHANGE / 4):
        if y - x >= 3.5 * FPS or x < 2 * FPS:
            continue
        a, b = x / FPS, y / FPS
        while j < len(clips) and clips[j][1] + gap <= a:
            j += 1
        if (j < len(clips) and clips[j][0] < b + gap) or (extra and extra[-1][1] + gap > a):
            continue
        ready = level[x-2*FPS:x]
        strong = sum(visual_short[x:y]) >= CHANGE
        if min(ready) > 0 or (not strong and sum(v <= 0 for v in ready) < FPS):
            continue
        peak = max(level[x:y])
        if peak < .2:
            continue
        # A dead serve can be quiet. Look for an immediate return to rest,
        # or two distinct impacts in the padded clip if sound is reliable.
        after = level[y:y+FPS]
        settled = len(after) == FPS and sum(after) / FPS < .15
        first, last = bisect_left(hits, a - 1.5), bisect_right(hits, b + 1.5)
        pair = last - first >= 2
        if settled or pair:
            if pair:
                # Leave room for the serve and the shuttle's last flight.
                a = min(a, hits[first] + 1)
                b = max(b, hits[last-1] - .75)
            extra.append([a, b, True])
    return sorted(clips + extra) if extra else clips


def rallies(motion, duration, level, hits=None):
    """[start, end, sure] where movement looks like play rather than like walking or waiting."""
    n, scores, short = len(motion), [], []
    if not n:
        return []
    for i in range(n):
        score, other = BASE + FAVOUR, SHORT_BASE + SHORT_FAVOUR
        for first, last, how, weight, short_weight in CLUES:
            part = level[max(0, min(n-1, i+first)):max(1, min(n, i+last))]
            value = clue_value(part, how)
            score += weight * value
            other += short_weight * value
        scores.append(score)
        short.append(other)
    visual_short = short
    support = acoustic_support(level, hits) if hits else None
    if support:
        visual = segments(scores, short, level)
        scores = [a+b for a, b in zip(scores, support)]
        short = [a+b for a, b in zip(short, support)]
    clips = segments(scores, short, level)
    if support:
        # Do not let a neighbouring hit create a very short extra rally.
        j = 0
        for clip in clips:
            a, b, _ = clip
            while j < len(visual) and visual[j][1] <= a:
                j += 1
            if b-a <= 2 and not (j < len(visual) and visual[j][2] and
                                visual[j][0] < b and visual[j][1]-visual[j][0] < 3.5):
                clip[2] = False
    if hits is not None:
        clips = recover_short(clips, level, visual_short, hits if support else ())
    for k, clip in enumerate(clips):  # Some room before the serve and after the point.
        a, b, _ = clip
        clip[0] = max(0, a - 1.5)
        if k and clips[k-1][1] > clip[0]:
            clips[k-1][1] = clip[0] = clips[k-1][1] - 1.5 + .5 * (a - clips[k-1][1] + 1.5)
        clip[1] = min(duration, b + 1.5)
    # A quiet period ahead can pull the predicted end into active play.
    # Follow sustained high movement for up to two seconds, never into the next clip.
    for k, clip in enumerate(clips):
        end = clip[1]
        limit = min(end + 2, clips[k+1][0] if k+1 < len(clips) else duration)
        i = int(end * FPS)
        while 2 <= i < len(level) and i / FPS < limit and min(level[i-2:i+1]) > .6:
            i += 1
            clip[1] = min(limit, i / FPS)
    return clips


def segments(scores, short, level):
    parts = division(short, SHORT_CHANGE)
    main = division(scores, CHANGE)
    # Rescue isolated short rallies only with enough evidence for a full clip.
    extra, j = [], 0
    for x, y in parts:
        while j < len(main) and main[j][1] + LULL <= x:
            j += 1
        if (j == len(main) or y + LULL <= main[j][0]) and y-x < 3.5*FPS and sum(short[x:y]) >= CHANGE:
            extra.append([x, y])
    clips = [[x / FPS, y / FPS, sure] for clip in sorted(main + extra)
             for x, y, sure in divide(clip, parts, level, scores)]
    return clips


def find(motion, hits, duration, court, cues=None):
    """[start, end, sure] of every rally. The review lists the others too, but does not select them."""
    level = levels(motion)
    if not court:
        clips, play = [], rallies(motion, duration, level)
        for a, b in detect(motion, hits, duration):
            parts = [[max(a, x), min(b, y), sure] for x, y, sure in play if min(b, y) - max(a, x) > 1]
            if b - a > LONGEST and parts:
                clips += parts
                continue
            # Other courts blur the movement, so only a clear break between two clear rallies counts here.
            clips.append([a, b, True])
            last = None
            for x, y, sure in parts:
                if sure and y - x >= 5:
                    if last is not None and x - last >= 1.5:
                        clips[-1][1] = last
                        clips.append([x, b, True])
                    last = y
        return opening(clips)
    clips = rallies(motion, duration, level, hits)
    result = [[a, point(level, a, b), sure] for a, b, sure in clips]
    for a, b in detect(motion, [], duration, COURT_LEAD):
        for x, y, _ in [*clips, (b, b, False)]:  # Its parts that no other clip covers.
            if y > a:
                if min(x, b) - a >= 2.5:
                    result.append([a, min(x, b), not clips])
                a = max(a, y)
    result = opening(sorted(result))
    if cues and len(cues.get("flow", [])) == len(level):
        align_serves(result, level, hits, cues)
    return result


def opening(clips):
    """Players who walk onto the court after starting the camera are not a rally."""
    if sum(clip[2] for clip in clips) >= MATCH and clips[0][0] < .5 and clips[0][1] < OPENING:
        clips[0][2] = False
    return clips

# Sparse block matching on a 64 by 36 court. Vectors are image displacements,
# not physical measurements of the players. Only the eight busiest blocks vote.
GRID = [x + 64*y for y in range(5, 31, 5) for x in range(5, 59, 5)]
PATCH = [x + 64*y for y in (-2, 0, 2) for x in (-2, 0, 2)]
SHIFTS = sorted([(x, y, x + 64*y) for y in range(-2, 3) for x in range(-3, 4) if x or y],
                key=lambda t: t[0]**2 + t[1]**2)


def block_flow(prev, frame, last):
    active = []
    for p in GRID:
        cost = sum(abs(prev[p+i] - frame[p+i]) for i in PATCH)
        if cost > 100:
            active.append((cost, p))
    speed = accel = turns = 0
    vectors = {}
    for cost, p in sorted(active, reverse=True)[:8]:
        patch = [(p+i, prev[p+i]) for i in PATCH]
        best, dx, dy = cost, 0, 0
        for x, y, off in SHIFTS:
            loss = 0
            for i, value in patch:
                loss += abs(frame[i+off] - value)
                if loss >= best:
                    break
            if loss < best:
                best, dx, dy = loss, x, y
        if best > .7 * cost:
            continue
        vectors[p] = (dx, dy)
        a, b = last.get(p, (0, 0))
        speed += hypot(dx, dy)
        accel += hypot(dx-a, dy-b)
        turns += int(dx*a + dy*b < 0)
    return vectors, (speed, accel, turns)


def align_serves(clips, level, hits, cues):
    """Nudge a start towards a clear rise in play. Leave the point decision alone."""
    from bisect import bisect_left
    flow = cues["flow"]
    if len(flow) < 10 * FPS or not clips:
        return
    scale = [max(1, percentile(sorted(col), .9)) for col in zip(*flow)]
    activity = [.3*v + .1*s/scale[0] + .6*a/scale[1] + .1*t/scale[2]
                for v, (s, a, t) in zip(level, flow)]
    reliable = acoustic_support(level, hits) is not None
    if reliable:
        for i, strength in cues.get("sharp", {}).items():
            if 0 <= i < len(activity):
                activity[i] += .12 * strength
    span = 7
    for k, clip in enumerate(clips):
        a, b, sure = clip
        if not sure or b-a < 4 or a <= 0:
            continue
        best, onset = .35, None
        for i in range(max(span, int(a*FPS)), min(len(level)-span, int(min(a+4, b-1)*FPS))):
            rise = (sum(activity[i:i+span]) - sum(activity[i-span:i])) / span
            if rise > best + 1e-9:
                best, onset = rise, i / FPS
        if onset is None:
            continue
        target = onset - 2
        if target > a and reliable:
            j = bisect_left(hits, a-1.5)
            if j < len(hits) and hits[j] <= a+1.5:
                continue
        clip[0] = max(clips[k-1][1] if k else 0, a-.5, min(a+.4, target))
