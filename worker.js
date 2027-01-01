// Reads, measures and cuts the video on the phone. Nothing is uploaded.
import { Input, Output, ALL_FORMATS, BlobSource, EncodedPacketSink, VideoSampleSink, BufferTarget,
  StreamTarget, Mp4OutputFormat, EncodedVideoPacketSource, EncodedAudioPacketSource } from './mediabunny.min.mjs';
import { FPS, courtMask, blockFlow } from './detector.js';

const W = 256, H = 144;
let input, video, audio, duration, rotation, stopped = false;

class Stopped extends Error {}
const check = () => { if (stopped) throw new Stopped('Stopped'); };

const jobs = {
  async open({ file }) {
    input = new Input({ formats: ALL_FORMATS, source: new BlobSource(file) });
    video = await input.getPrimaryVideoTrack();
    if (!video) throw new Error('This file has no video.');
    audio = await input.getPrimaryAudioTrack();
    rotation = await video.getRotation();
    duration = await video.computeDuration();
    if (duration < 1) throw new Error('Select a longer recording.');
    if (!self.VideoDecoder) throw new Error('This browser cannot decode video here. Update to iOS 16.4 or later.');
    if (!await video.canDecode()) throw new Error('This phone cannot decode the format of this video.');
    const stats = await video.computePacketStats(200);
    return { duration, fps: stats.averagePacketRate, codec: await video.getCodec(),
      hasSound: !!audio && await audio.getCodec() === 'aac', rate: audio ? await audio.getSampleRate() : 0 };
  },

  // Mean brightness change of 256 x 144 samples, five times per second, as FFmpeg's signalstats.
  // from: number of values that are already known, if the work continues after an interruption.
  async motion({ court, from = 0 }) {
    const area = court && courtMask(court.map(toCoded), W, H);
    const [bx, by, bw, bh] = area ? area.box : [0, 0, 1, 1];
    const share = area ? area.share : 1, mask = area?.mask;
    let motion = [], told = performance.now();
    let held = null, slot = 0, previous = null;
    const again = Math.max(0, from - 1);  // The slot before is measured again, because changes need two pictures.
    let small = null, vectors = new Map();
    const measure = async () => {
      const luma = await sample(held, bx, by, bw, bh);
      let sum = 0;
      if (previous) for (let i = 0; i < luma.length; i++) if (!mask || mask[i]) sum += Math.abs(luma[i] - previous[i]);
      previous = luma;
      const diff = sum / luma.length / share;
      if (!area) return diff;
      const thumb = new Uint8Array(64*36);
      let k = 0;
      for (let y = 2; y < H; y += 4) for (let x = 2; x < W; x += 4) {
        const i = y*W+x;
        thumb[k++] = mask[i] ? luma[i] : 0;
      }
      const [next, row] = blockFlow(small ?? thumb, thumb, vectors);
      small = thumb;
      vectors = next;
      return [diff, row];
    };
    let sent = 0;
    const values = () => {  // New values since the last call, without the one that was measured again.
      const part = from && !sent ? motion.slice(1) : motion;
      sent += motion.length;
      motion = [];
      return part;
    };
    try {
      for await (const next of new VideoSampleSink(video).samples(from ? Math.max(0, (again - .5) / FPS) : undefined)) {
        if (stopped) { next.close(); check(); }
        // A trimmed video still holds the frames before its start. Players and FFmpeg skip them.
        if (next.timestamp < -.001) { next.close(); continue; }
        const target = Math.floor(next.timestamp * FPS + .5);
        if (from && target < again) { next.close(); continue; }
        if (held) {
          // The last frame before the middle of a slot represents that slot.
          for (let first = true; slot < target; slot++, first = false) motion.push(first ? await measure() : 0);
          held.close();
        } else slot = from ? again : target;
        held = next;
        const now = performance.now();
        if (now - told > 250) {  // The page keeps the values, so an interruption does not lose them.
          told = now;
          postMessage({ progress: next.timestamp / duration, part: values() });
        }
      }
      if (held) motion.push(await measure());
    } finally { held?.close(); }
    if (!motion.length && !from && !sent) throw new Error('No readable video frames.');
    return values();
  },

  // AAC packets as an ADTS stream, which every Safari version can decode on the page.
  async sound({ from, to }) {
    check();
    const sink = new EncodedPacketSink(audio), config = await audio.getDecoderConfig();
    const rates = [96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000, 12000, 11025, 8000, 7350];
    const rate = rates.indexOf(config.sampleRate), channels = config.numberOfChannels;
    if (rate < 0 || channels > 6) return null;
    const first = await sink.getPacket(Math.max(from - .1, 0)) ?? await sink.getFirstPacket();
    const parts = [];
    let end = from;
    for await (const packet of sink.packets(first)) {
      if (packet.timestamp >= to + .05) break;
      const size = packet.data.length + 7;
      parts.push(new Uint8Array([0xff, 0xf1, 1 << 6 | rate << 2 | channels >> 2,
        (channels & 3) << 6 | size >> 11, size >> 3 & 255, (size & 7) << 5 | 31, 0xfc]), packet.data);
      end = packet.timestamp + packet.duration;
    }
    return parts.length ? { data: await new Blob(parts).arrayBuffer(), end } : null;
  },

  // Copies the original stream, so quality, frame rate and HDR stay as recorded.
  async cut({ start, end, name }) {
    check();
    const sink = new EncodedPacketSink(video), codec = await video.getCodec();
    const key = await sink.getKeyPacket(start, { verifyKeyPackets: true }) ?? await sink.getFirstKeyPacket();
    // Packets are stored in decoding order. Take all pictures before the end, the later ones
    // they refer to, and any picture shown in between, so that the ending has no jump.
    let last = key, seen = key.timestamp, shown = key.timestamp;
    for await (const packet of sink.packets(key, undefined, { metadataOnly: true })) {
      seen = Math.max(seen, packet.timestamp);
      if (packet.timestamp < Math.max(end, shown)) { last = packet; shown = seen; }
      else if (packet.timestamp > end + 1) break;
    }
    const store = await openStore(name);
    const output = new Output({ format: new Mp4OutputFormat({ fastStart: false }), target: store.target });
    const picture = new EncodedVideoPacketSource(codec);
    output.addVideoTrack(picture, { rotation });
    const withSound = audio && await audio.getCodec();
    const sound = withSound && new EncodedAudioPacketSource(withSound);
    if (sound) output.addAudioTrack(sound);
    try {
      const tags = await input.getMetadataTags();
      const recorded = tags.creationTime ?? tags.date;
      if (recorded) output.setMetadataTags({ creationTime: new Date(+recorded + start * 1000) });
    } catch { /* The date is a convenience only. */ }
    try {
      await output.start();
      const audioPackets = sound ? soundPackets(start, end) : null;
      let waiting = audioPackets && (await audioPackets.next()).value;
      const audioMeta = sound && { decoderConfig: await audio.getDecoderConfig() };
      const videoMeta = { decoderConfig: await video.getDecoderConfig() };
      for await (const packet of sink.packets(key)) {
        check();
        // Frames that belong before the keyframe cannot be decoded without the previous group.
        if (packet.timestamp >= key.timestamp) {
          // Frames before the start get negative times: players skip them through an edit list.
          await picture.add(packet.clone({ timestamp: packet.timestamp - start }), videoMeta);
          while (waiting && waiting.timestamp <= packet.timestamp) {
            await sound.add(waiting.clone({ timestamp: waiting.timestamp - start }), audioMeta);
            waiting = (await audioPackets.next()).value;
          }
        }
        if (packet.sequenceNumber >= last.sequenceNumber) break;
      }
      while (waiting) {
        await sound.add(waiting.clone({ timestamp: waiting.timestamp - start }), audioMeta);
        waiting = (await audioPackets.next()).value;
      }
      await output.finalize();
    } catch (error) {
      await output.cancel().catch(() => {});
      store.close();
      throw error;
    }
    return store.finish();
  },

  async clear() {
    try {
      const root = await navigator.storage.getDirectory();
      for await (const name of root.keys()) await root.removeEntry(name).catch(() => {});
    } catch { /* No private storage, for example in private browsing. */ }
  },
};

async function* soundPackets(start, end) {
  const sink = new EncodedPacketSink(audio);
  const first = await sink.getPacket(start) ?? await sink.getFirstPacket();
  if (!first) return;
  for await (const packet of sink.packets(first)) {
    if (packet.timestamp >= end) return;
    yield packet;
  }
}

// Clips go to the phone's storage instead of memory, where the browser allows it.
async function openStore(name) {
  try {
    const root = await navigator.storage.getDirectory();
    const handle = await root.getFileHandle(name, { create: true });
    const access = await handle.createSyncAccessHandle();
    access.truncate(0);
    let open = true;
    const close = () => { if (open) { open = false; access.close(); } };
    const target = new StreamTarget(new WritableStream({
      write({ data, position }) { if (access.write(data, { at: position }) !== data.length) throw new Error('The phone storage is full.'); },
    }), { chunked: true, chunkSize: 4 << 20 });
    return { target, close, async finish() { access.flush(); close(); return await handle.getFile(); } };
  } catch {
    const target = new BufferTarget();
    return { target, close() {}, async finish() { return new Blob([target.buffer], { type: 'video/mp4' }); } };
  }
}

// Points are marked on the upright picture; the stored picture may be rotated.
const toCoded = ([x, y]) => rotation === 90 ? [y, 1 - x] : rotation === 180 ? [1 - x, 1 - y]
  : rotation === 270 ? [1 - y, x] : [x, y];

let planes = null, canvas = null, useCanvas = false;

async function sample(item, bx, by, bw, bh) {
  const frame = item.toVideoFrame();
  try {
    if (!useCanvas) {
      try { return await readPlane(frame, bx, by, bw, bh); } catch { useCanvas = true; }
    }
    canvas ??= new OffscreenCanvas(W, H).getContext('2d', { willReadFrequently: true });
    canvas.imageSmoothingQuality = 'low';
    canvas.drawImage(frame, bx * frame.displayWidth, by * frame.displayHeight,
      bw * frame.displayWidth, bh * frame.displayHeight, 0, 0, W, H);
    const rgba = canvas.getImageData(0, 0, W, H).data, luma = new Float32Array(W * H);
    for (let i = 0, k = 0; i < luma.length; i++, k += 4)
      luma[i] = Math.round(16 + (.2126 * rgba[k] + .7152 * rgba[k + 1] + .0722 * rgba[k + 2]) * 219 / 255);
    return luma;
  } finally { frame.close(); }
}

// Two-tap bilinear samples of the brightness plane, like FFmpeg's fast_bilinear scaler.
async function readPlane(frame, bx, by, bw, bh) {
  const deep = /P1[02]$/.exec(frame.format ?? '');
  if (!deep && !['I420', 'NV12', 'I422', 'I444'].includes(frame.format)) throw new Error('format');
  const size = frame.allocationSize();
  if (planes?.byteLength !== size) planes = new ArrayBuffer(size);
  const [{ offset, stride }] = await frame.copyTo(planes);
  const pixels = deep ? new Uint16Array(planes, offset) : new Uint8Array(planes, offset);
  const step = deep ? stride / 2 : stride, scale = deep ? (deep[0] === 'P10' ? .25 : .0625) : 1;
  const width = frame.visibleRect.width, height = frame.visibleRect.height;
  const cw = bw * width, ch = bh * height, luma = new Float32Array(W * H);
  const full = frame.colorSpace?.fullRange;
  for (let row = 0; row < H; row++) {
    const y = Math.min(height - 1, Math.max(0, by * height + (row + .5) * ch / H - .5));
    const y0 = Math.floor(y), fy = y - y0, a = y0 * step, b = Math.min(height - 1, y0 + 1) * step;
    for (let column = 0; column < W; column++) {
      const x = Math.min(width - 1, Math.max(0, bx * width + (column + .5) * cw / W - .5));
      const x0 = Math.floor(x), fx = x - x0, x1 = Math.min(width - 1, x0 + 1);
      let value = ((pixels[a + x0] * (1 - fx) + pixels[a + x1] * fx) * (1 - fy)
        + (pixels[b + x0] * (1 - fx) + pixels[b + x1] * fx) * fy) * scale;
      if (full) value = 16 + value * 219 / 255;
      luma[row * W + column] = Math.round(value);
    }
  }
  return luma;
}

onmessage = async ({ data: { id, job, args } }) => {
  if (job === 'stop') { stopped = true; return; }
  if (job === 'resume') { stopped = false; return; }
  try {
    postMessage({ id, result: await jobs[job](args ?? {}) });
  } catch (error) {
    postMessage({ id, error: error?.message || String(error), stopped: error instanceof Stopped });
  }
};
