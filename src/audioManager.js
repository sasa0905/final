/**
 * audioManager.js — 管理 25 首 Edge-TTS MP3 朗讀（含暫停續播）與 6 種程式合成傳統音效
 * 1:1 對應 python_karuta/karuta_app.py 的 SoundBank，並支援手機瀏覽器音效解鎖。
 */

export class SoundBank {
  constructor() {
    this.muted = false;
    this.ctx = null;
    this.sfxBuffers = new Map();
    this.poemBuffers = new Map();
    this.rawAudioData = new Map();

    // 朗讀播放與暫停續播狀態
    this._currentSource = null;
    this._currentPoem = null;
    this._currentBuffer = null;
    this._playStartCtxTime = 0;
    this._playOffset = 0;
    this._isPlaying = false;
    this._isPaused = false;
    this._playbackSeq = 0;

    // 備援 HTMLAudioElement（若使用者在解碼完成前就開始播放）
    this._fallbackAudio = null;
    this._fallbackBusy = false;
  }

  ensureContext() {
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return null;
      this.ctx = new AudioCtx();
      this._buildProceduralSfx();
    }
    if (this.ctx.state === 'suspended') {
      this.ctx.resume().catch(() => {});
    }
    return this.ctx;
  }

  /** 在首次點擊封面時呼叫，徹底解鎖 iOS Safari / Android Chrome 音訊上下文。 */
  unlock() {
    const ctx = this.ensureContext();
    if (!ctx) return;
    try {
      const buf = ctx.createBuffer(1, 1, 22050);
      const src = ctx.createBufferSource();
      src.buffer = buf;
      src.connect(ctx.destination);
      src.start(0);
    } catch (_) {
      // ignore
    }
    // 把先前已抓回來的 MP3 raw bytes 解碼進 AudioBuffer
    this._decodePendingRawBuffers();
  }

  async preloadPoems(poems, onProgress) {
    let loaded = 0;
    const total = poems.length;

    const loadOne = async (poem) => {
      try {
        const audioUrl = poem.audio.startsWith('./') || poem.audio.startsWith('/')
          ? poem.audio
          : `./${poem.audio}`;
        const res = await fetch(audioUrl);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const arrayBuf = await res.arrayBuffer();
        this.rawAudioData.set(poem.id, arrayBuf);
        if (this.ctx) {
          await this._decodePoemBuffer(poem.id, arrayBuf);
        }
      } catch (err) {
        console.warn(`[Audio] 無法預載 ${poem.id}:`, err);
      } finally {
        loaded += 1;
        if (onProgress) onProgress(loaded, total);
      }
    };

    for (let i = 0; i < poems.length; i += 6) {
      await Promise.all(poems.slice(i, i + 6).map(loadOne));
    }
  }

  async _decodePoemBuffer(id, arrayBuf) {
    if (!this.ctx || this.poemBuffers.has(id)) return;
    try {
      const decoded = await this.ctx.decodeAudioData(arrayBuf.slice(0));
      this.poemBuffers.set(id, decoded);
    } catch (err) {
      console.warn(`[Audio] 解碼失敗 ${id}:`, err);
    }
  }

  _decodePendingRawBuffers() {
    if (!this.ctx) return;
    for (const [id, raw] of this.rawAudioData.entries()) {
      if (!this.poemBuffers.has(id)) {
        this._decodePoemBuffer(id, raw);
      }
    }
  }

  _makeBuffer(samples, sampleRate = 22050) {
    const buf = this.ctx.createBuffer(1, samples.length, sampleRate);
    const ch = buf.getChannelData(0);
    for (let i = 0; i < samples.length; i++) {
      ch[i] = samples[i];
    }
    return buf;
  }

  _buildProceduralSfx() {
    const sr = 22050;
    const TWO_PI = Math.PI * 2;

    // 1. 拍子木
    const clapLen = Math.floor(sr * 0.34);
    const clap = new Float32Array(clapLen);
    for (let i = 0; i < clapLen; i++) {
      const t = i / sr;
      let v = 0;
      for (const offset of [0.0, 0.18]) {
        const dt = t - offset;
        if (dt >= 0 && dt < 0.08) {
          const env = Math.exp(-dt * 42.0);
          v += Math.sin(TWO_PI * (1250 - dt * 5000) * dt) * env * 0.65;
        }
      }
      clap[i] = Math.max(-1, Math.min(1, v)) * 0.85;
    }
    this.sfxBuffers.set('clapper', this._makeBuffer(clap, sr));

    // 2. 拍牌撞擊榻榻米聲
    const slapLen = Math.floor(sr * 0.09);
    const slap = new Float32Array(slapLen);
    for (let i = 0; i < slapLen; i++) {
      const t = i / sr;
      const env = Math.exp(-t * 45.0);
      const noise = Math.random() * 1.4 - 0.7;
      const v = (noise + 0.55 * Math.sin(TWO_PI * 135 * t)) * env;
      slap[i] = Math.max(-1, Math.min(1, v)) * 0.85;
    }
    this.sfxBuffers.set('slap', this._makeBuffer(slap, sr));

    // 3. 搶牌成功古箏雙音
    const succLen = Math.floor(sr * 0.38);
    const succ = new Float32Array(succLen);
    for (let i = 0; i < succLen; i++) {
      const t = i / sr;
      let v = Math.sin(TWO_PI * 587.33 * t) * Math.exp(-t * 9.0) * 0.45;
      if (t >= 0.09) {
        const dt = t - 0.09;
        v += Math.sin(TWO_PI * 880.0 * dt) * Math.exp(-dt * 7.5) * 0.45;
      }
      succ[i] = Math.max(-1, Math.min(1, v)) * 0.8;
    }
    this.sfxBuffers.set('success', this._makeBuffer(succ, sr));

    // 4. 犯規低鳴
    const foulLen = Math.floor(sr * 0.28);
    const foul = new Float32Array(foulLen);
    for (let i = 0; i < foulLen; i++) {
      const t = i / sr;
      const env = Math.exp(-t * 6.5);
      const v =
        (Math.sin(TWO_PI * 220 * t) + Math.sin(TWO_PI * 207 * t)) * 0.3 * env;
      foul[i] = Math.max(-1, Math.min(1, v)) * 0.8;
    }
    this.sfxBuffers.set('foul', this._makeBuffer(foul, sr));

    // 5. 1 vs 1 命運戰太鼓
    const taikoLen = Math.floor(sr * 0.52);
    const taiko = new Float32Array(taikoLen);
    for (let i = 0; i < taikoLen; i++) {
      const t = i / sr;
      const freq = 120.0 * Math.exp(-t * 2.2) + 46.0;
      const v = Math.sin(TWO_PI * freq * t) * Math.exp(-t * 4.5) * 0.85;
      taiko[i] = Math.max(-1, Math.min(1, v)) * 0.9;
    }
    this.sfxBuffers.set('taiko', this._makeBuffer(taiko, sr));

    // 6. 擺牌輕響
    const placeLen = Math.floor(sr * 0.06);
    const place = new Float32Array(placeLen);
    for (let i = 0; i < placeLen; i++) {
      const t = i / sr;
      const v = Math.sin(TWO_PI * 460 * t) * Math.exp(-t * 50.0) * 0.45;
      place[i] = Math.max(-1, Math.min(1, v)) * 0.75;
    }
    this.sfxBuffers.set('place', this._makeBuffer(place, sr));
  }

  playSfx(name) {
    if (this.muted) return;
    const ctx = this.ensureContext();
    if (!ctx) return;
    const buf = this.sfxBuffers.get(name);
    if (!buf) return;
    try {
      const src = ctx.createBufferSource();
      src.buffer = buf;
      src.connect(ctx.destination);
      src.start(0);
    } catch (_) {
      // ignore
    }
  }

  _startBufferFromOffset(buffer, offsetSec, seq) {
    const ctx = this.ensureContext();
    if (!ctx) return;
    if (offsetSec >= buffer.duration) {
      this._isPlaying = false;
      this._isPaused = false;
      return;
    }

    const src = ctx.createBufferSource();
    src.buffer = buffer;
    src.connect(ctx.destination);

    this._currentSource = src;
    this._currentBuffer = buffer;
    this._playOffset = offsetSec;
    this._playStartCtxTime = ctx.currentTime;
    this._isPlaying = true;
    this._isPaused = false;

    src.onended = () => {
      if (this._playbackSeq === seq && this._currentSource === src) {
        this._currentSource = null;
        this._isPlaying = false;
        this._isPaused = false;
      }
    };
    src.start(0, offsetSec);
  }

  playPoemAudio(poem) {
    this.stopPoemAudio();
    if (this.muted || !poem) return;

    const seq = ++this._playbackSeq;
    this._currentPoem = poem;
    const ctx = this.ensureContext();

    const buffer = this.poemBuffers.get(poem.id);
    if (ctx && buffer) {
      this._startBufferFromOffset(buffer, 0, seq);
      return;
    }

    // 若尚未解碼但已有原始資料，立即解碼並播放
    const raw = this.rawAudioData.get(poem.id);
    if (ctx && raw) {
      this._isPlaying = true;
      this._decodePoemBuffer(poem.id, raw).then(() => {
        if (this._playbackSeq !== seq || this.muted) return;
        const decoded = this.poemBuffers.get(poem.id);
        if (decoded) {
          this._startBufferFromOffset(decoded, 0, seq);
        } else {
          this._playFallbackHtmlAudio(poem, seq);
        }
      });
      return;
    }

    this._playFallbackHtmlAudio(poem, seq);
  }

  _playFallbackHtmlAudio(poem, seq) {
    try {
      const audioUrl = poem.audio.startsWith('./') || poem.audio.startsWith('/')
        ? poem.audio
        : `./${poem.audio}`;
      const audio = new Audio(audioUrl);
      this._fallbackAudio = audio;
      this._fallbackBusy = true;
      audio.onended = () => {
        if (this._playbackSeq === seq) {
          this._fallbackBusy = false;
        }
      };
      audio.onerror = () => {
        if (this._playbackSeq === seq) {
          this._fallbackBusy = false;
        }
      };
      audio.play().catch(() => {
        if (this._playbackSeq === seq) {
          this._fallbackBusy = false;
        }
      });
    } catch (_) {
      this._fallbackBusy = false;
    }
  }

  stopPoemAudio() {
    this._playbackSeq += 1;
    if (this._currentSource) {
      try {
        this._currentSource.onended = null;
        this._currentSource.stop();
      } catch (_) {
        // ignore
      }
      this._currentSource = null;
    }
    this._currentBuffer = null;
    this._currentPoem = null;
    this._playOffset = 0;
    this._isPlaying = false;
    this._isPaused = false;

    if (this._fallbackAudio) {
      try {
        this._fallbackAudio.pause();
        this._fallbackAudio.currentTime = 0;
      } catch (_) {
        // ignore
      }
      this._fallbackAudio = null;
      this._fallbackBusy = false;
    }
  }

  pausePoemAudio() {
    if (this._isPlaying && this._currentSource && this.ctx) {
      this._playOffset += Math.max(
        0,
        this.ctx.currentTime - this._playStartCtxTime
      );
      try {
        this._currentSource.onended = null;
        this._currentSource.stop();
      } catch (_) {
        // ignore
      }
      this._currentSource = null;
      this._isPlaying = false;
      this._isPaused = true;
    }
    if (this._fallbackAudio && !this._fallbackAudio.paused) {
      try {
        this._fallbackAudio.pause();
      } catch (_) {
        // ignore
      }
    }
  }

  unpausePoemAudio() {
    if (this.muted) return;
    if (this._isPaused && this._currentBuffer) {
      const seq = this._playbackSeq;
      this._startBufferFromOffset(this._currentBuffer, this._playOffset, seq);
      return;
    }
    if (this._fallbackAudio && this._fallbackAudio.paused && this._fallbackBusy) {
      this._fallbackAudio.play().catch(() => {});
    }
  }

  isMusicBusy() {
    if (this.muted) return false;
    return this._isPlaying || this._fallbackBusy;
  }
}
