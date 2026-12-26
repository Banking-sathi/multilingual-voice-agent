// The agent's voice -> speakers, as one unbroken stream, on the audio thread.
//
// The voice arrives as 8 kHz pieces of 40 ms. Playing each piece as its own sound made a click at
// every join, 25 a second, because the browser converts each one to the speaker's rate on its own.
// Here the pieces are put back into one stream first and converted once.
//
// The server sends in real time, so a piece that comes late leaves a hole. A short reserve is
// kept before a reply starts to play, and it grows if this caller's network needs more. When the
// audio does run out, the voice fades for 5 ms instead of being cut.

const IN_RATE = 8000;
const TAPS = 16; // input samples behind each output sample
const PHASES = 256;
const FADE = 40; // input samples: 5 ms
const RESERVE = 0.16; // seconds held before a reply starts
const RESERVE_STEP = 0.06;
const RESERVE_MAX = 0.34;
const LATE = 0.3; // more audio this soon after running out: the network was late, not a pause

// Windowed sinc: the band of a phone line, without the hiss of plain interpolation.
const KERNEL = (() => {
  const table = [];
  for (let p = 0; p <= PHASES; p++) {
    const row = new Float32Array(TAPS);
    let sum = 0;
    for (let k = 0; k < TAPS; k++) {
      const x = k - (TAPS / 2 - 1) - p / PHASES;
      const sinc = x === 0 ? 1 : Math.sin(Math.PI * x) / (Math.PI * x);
      const w = Math.abs(x) >= TAPS / 2 ? 0 : 0.5 + 0.5 * Math.cos((2 * Math.PI * x) / TAPS);
      row[k] = sinc * w;
      sum += row[k];
    }
    for (let k = 0; k < TAPS; k++) row[k] /= sum;
    table.push(row);
  }
  return table;
})();

class VoicePlayer extends AudioWorkletProcessor {
  constructor() {
    super();
    this.step = IN_RATE / sampleRate;
    this.reserve = RESERVE;
    this.reset();
    this.ranDryAt = -1;
    this.port.onmessage = (e) => (e.data.clear ? this.clear() : this.add(e.data.samples));
  }

  reset() {
    this.buf = new Float32Array(TAPS / 2); // silence before the first sample
    this.pos = 0;
    this.startAt = -1; // when to begin playing; -1 while nothing waits
    this.playing = false;
    this.gain = 0;
  }

  add(samples) {
    if (!this.playing && this.startAt < 0) {
      if (this.ranDryAt >= 0 && currentTime - this.ranDryAt < LATE) {
        this.reserve = Math.min(RESERVE_MAX, this.reserve + RESERVE_STEP);
      }
      this.startAt = currentTime + this.reserve;
    }
    const from = Math.min(this.buf.length, Math.max(0, Math.floor(this.pos) - TAPS));
    const joined = new Float32Array(this.buf.length - from + samples.length);
    joined.set(this.buf.subarray(from));
    joined.set(samples, this.buf.length - from);
    this.buf = joined;
    this.pos -= from;
  }

  /** The caller talked over the agent: fade what is playing and drop the rest. */
  clear() {
    if (!this.playing) return this.reset();
    this.buf = this.buf.slice(0, Math.floor(this.pos) + FADE);
    this.ranDryAt = -1;
    this.cleared = true;
  }

  process(_inputs, outputs) {
    const out = outputs[0][0];
    if (!this.playing) {
      if (this.startAt < 0 || currentTime < this.startAt) return true;
      this.playing = true;
      this.startAt = -1;
    }
    const last = this.buf.length;
    for (let i = 0; i < out.length; i++) {
      const left = last - this.pos;
      if (left <= 0) {
        this.reset();
        this.ranDryAt = this.cleared ? -1 : currentTime;
        this.cleared = false;
        return true;
      }
      const at = Math.floor(this.pos);
      const row = KERNEL[Math.round((this.pos - at) * PHASES)];
      let v = 0;
      for (let k = 0; k < TAPS; k++) {
        const j = at + k - (TAPS / 2 - 1);
        if (j >= 0 && j < last) v += this.buf[j] * row[k];
      }
      // Up over 5 ms at the start; down over the last 5 ms there is.
      this.gain = Math.min(1, this.gain + this.step / FADE, left / FADE);
      out[i] = v * this.gain;
      this.pos += this.step;
    }
    return true;
  }
}

registerProcessor("voice-player", VoicePlayer);
