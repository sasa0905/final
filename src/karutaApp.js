/**
 * karutaApp.js — 競技唐詩花牌 HTML5 Canvas 2D 主應用程式
 * 1:1 還原 python_karuta/karuta_app.py 的京都和室古風書案介面、動畫與操作手感，
 * 並加入高 DPI 銳利渲染、自適應縮放與行動端觸控／橫屏最佳化。
 */
import {
  CARD_H,
  CARD_W,
  CENTER_Y,
  TATAMI_H,
  TATAMI_LEFT,
  TATAMI_TOP,
  TATAMI_W,
  WINDOW_H,
  WINDOW_W,
  loadPoemsDataset,
} from './karutaData.js';
import {
  DIFFICULTY_PRESETS,
  GameState,
  KarutaGame,
} from './karutaRules.js';
import { SoundBank } from './audioManager.js';

// --- 京都和室和紙與朱印色彩系統（與桌面版一致） ---
const COL_WOOD_BG = 'rgb(205, 173, 130)';
const COL_WOOD_LINE = 'rgb(165, 128, 84)';
const COL_TATAMI = 'rgb(216, 206, 152)';
const COL_TATAMI_WEAVE = 'rgb(201, 191, 138)';
const COL_PINE = 'rgb(24, 75, 48)';
const COL_PINE_LIGHT = 'rgb(40, 108, 70)';
const COL_WASHI = 'rgb(252, 248, 238)';
const COL_WASHI_PANEL = 'rgb(248, 242, 226)';
const COL_INK = 'rgb(22, 20, 18)';
const COL_INK_SOFT = 'rgb(86, 78, 66)';
const COL_VERMILION = 'rgb(184, 51, 42)';
const COL_VERMILION_DARK = 'rgb(140, 34, 28)';
const COL_GOLD = 'rgb(186, 144, 54)';
const COL_GOLD_BRIGHT = 'rgb(232, 192, 86)';

const FONT_FAMILY =
  '"Microsoft JhengHei", "PingFang TC", "Noto Sans TC", "Heiti TC", sans-serif';

function nowSec() {
  return performance.now() / 1000.0;
}

function pointInRect(px, py, r) {
  return px >= r.x && px <= r.x + r.w && py >= r.y && py <= r.y + r.h;
}

function inflateRect(r, dw, dh) {
  return {
    x: r.x - dw / 2,
    y: r.y - dh / 2,
    w: r.w + dw,
    h: r.h + dh,
  };
}

function drawRoundedRectPath(ctx, x, y, w, h, radius) {
  const r = Math.max(0, Math.min(radius, w / 2, h / 2));
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function loadImage(src, retries = 2) {
  return new Promise((resolve) => {
    const attempt = (left) => {
      const img = new Image();
      img.decoding = 'async';
      img.onload = () => resolve(img);
      img.onerror = () => {
        if (left > 0) {
          setTimeout(() => attempt(left - 1), 150);
        } else {
          resolve(null);
        }
      };
      img.src = left < retries ? `${src}?r=${retries - left}` : src;
    };
    attempt(retries);
  });
}

export class KarutaWebApp {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d', { alpha: false });
    this.dpr = 1;

    this.sound = new SoundBank();
    this.game = null;

    // 圖片素材
    this.assetsReady = false;
    this.loadProgress = 0;
    this.loadLabel = '正在開啟古風書案...';
    this.customBoardUi = false;
    this.bgImage = null;
    this.coverImage = null;
    this.cardBackImage = null;
    this.cardImages = new Map();
    this.setupModalImg = null;
    this.pauseModalImg = null;
    this.rulesModalImg = null;
    this.winModalImg = null;
    this.loseModalImg = null;
    this.panelFrameImg = null;

    // 快取（九宮格雕花框、程式備援背景與牌面）
    this.frameCache = new Map();
    this.fallbackCardCache = new Map();
    this.fallbackBgCanvas = null;

    // 互動狀態
    this.pointer = { x: -999, y: -999, isTouch: false };
    this.touchPreviewCard = null;
    this.clickRipples = [];
    this.uiButtons = new Map();

    // 畫面與暫停狀態（與桌面版一致）
    this.showCoverScreen = true;
    this.showPauseModal = false;
    this.showRulesModal = false;
    this.showSettingsModal = false;
    this.pauseStartedT = null;

    // 迴圈控制
    this._lastFrameT = 0;
    this._rafId = null;

    this._setupCanvasResolution();
    this._bindEvents();
  }

  _setupCanvasResolution() {
    this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.canvas.width = Math.round(WINDOW_W * this.dpr);
    this.canvas.height = Math.round(WINDOW_H * this.dpr);
  }

  async init() {
    // 1. 立即啟動 60fps 渲染並偵測資源路徑（相容 GitHub Actions 與直接部署 main 分支）
    this._lastFrameT = nowSec();
    this._loop();

    this.loadLabel = '正在載入唐詩題庫...';
    const { assetBase, introPoem, poems } = await loadPoemsDataset();
    const imgBase = `${assetBase}/web_assets`;

    // 2. 優先載入封面
    this.coverImage = await loadImage(`${imgBase}/cover.jpg`);

    this.game = new KarutaGame({
      introPoem,
      allPoems: poems,
      onPlayAudio: (poem) => this.sound.playPoemAudio(poem),
      onStopAudio: () => this.sound.stopPoemAudio(),
      onSfx: (name) => this.sound.playSfx(name),
      onStrike: (actor, x, y, kind) => this._spawnStrikeEffect(actor, x, y, kind),
    });

    // 3. 並行預載網頁最佳化圖檔與 25 首 MP3 語音
    const staticJobs = [
      ['board_ui', `${imgBase}/board_ui.jpg`],
      ['back', `${imgBase}/back.jpg`],
      ['modal_setup', `${imgBase}/modal_setup.png`],
      ['modal_pause', `${imgBase}/modal_pause.png`],
      ['modal_rules_bg', `${imgBase}/modal_rules_bg.png`],
      ['modal_win', `${imgBase}/modal_win.png`],
      ['modal_lose', `${imgBase}/modal_lose.png`],
      ['panel_frame', `${imgBase}/panel_frame.png`],
    ];
    const cardJobs = poems.map((p) => [p.id, `${imgBase}/${p.id}.jpg`]);
    const allImgJobs = [...staticJobs, ...cardJobs];
    const allAudioPoems = [introPoem, ...poems];

    const totalTasks = allImgJobs.length + allAudioPoems.length;
    let doneTasks = 0;
    const bump = (label) => {
      doneTasks += 1;
      this.loadProgress = Math.min(1, doneTasks / totalTasks);
      if (label) this.loadLabel = label;
    };

    const imgPromise = (async () => {
      for (let i = 0; i < allImgJobs.length; i += 8) {
        const batch = allImgJobs.slice(i, i + 8);
        await Promise.all(
          batch.map(async ([key, url]) => {
            const img = await loadImage(url);
            if (img) {
              if (key === 'board_ui') {
                this.bgImage = img;
                this.customBoardUi = true;
              } else if (key === 'back') {
                this.cardBackImage = img;
              } else if (key === 'modal_setup') {
                this.setupModalImg = img;
              } else if (key === 'modal_pause') {
                this.pauseModalImg = img;
              } else if (key === 'modal_rules_bg') {
                this.rulesModalImg = img;
              } else if (key === 'modal_win') {
                this.winModalImg = img;
              } else if (key === 'modal_lose') {
                this.loseModalImg = img;
              } else if (key === 'panel_frame') {
                this.panelFrameImg = img;
              } else {
                this.cardImages.set(key, img);
              }
            }
            bump('正在載入水墨歌牌與朗讀語音...');
          })
        );
      }
    })();

    const audioPromise = this.sound.preloadPoems(allAudioPoems, () => {
      bump('正在載入水墨歌牌與朗讀語音...');
    });

    await Promise.all([imgPromise, audioPromise]);

    this.showCoverScreen = this.coverImage !== null;
    this.showSettingsModal = !this.showCoverScreen;
    this.assetsReady = true;
    this.loadProgress = 1;
  }

  // --- 事件綁定（滑鼠＋行動裝置 Pointer Events＋鍵盤＋切頁自動暫停） ---

  _clientToGame(clientX, clientY) {
    const rect = this.canvas.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return { x: -999, y: -999 };
    return {
      x: ((clientX - rect.left) / rect.width) * WINDOW_W,
      y: ((clientY - rect.top) / rect.height) * WINDOW_H,
    };
  }

  _bindEvents() {
    window.addEventListener('resize', () => this._setupCanvasResolution());

    this.canvas.addEventListener('pointermove', (ev) => {
      if (ev.pointerType === 'touch') return;
      const pt = this._clientToGame(ev.clientX, ev.clientY);
      this.pointer.x = pt.x;
      this.pointer.y = pt.y;
      this.pointer.isTouch = false;

      // 滑鼠懸停按鈕或牌面時切換游標
      let overClickable = this.showCoverScreen && this.assetsReady;
      if (!overClickable) {
        for (const r of this.uiButtons.values()) {
          if (pointInRect(pt.x, pt.y, r)) {
            overClickable = true;
            break;
          }
        }
      }
      if (!overClickable && this.game && !this._isPaused()) {
        if (this.game.hoveredCard(pt.x, pt.y)) overClickable = true;
      }
      this.canvas.style.cursor = overClickable ? 'pointer' : 'default';
    });

    this.canvas.addEventListener('pointerleave', () => {
      this.pointer.x = -999;
      this.pointer.y = -999;
    });

    // pointerdown 立即觸發，行動端零 300ms 點擊延遲
    this.canvas.addEventListener('pointerdown', (ev) => {
      if (ev.pointerType === 'mouse' && ev.button !== 0) return;
      ev.preventDefault();

      const pt = this._clientToGame(ev.clientX, ev.clientY);
      this.pointer.isTouch = ev.pointerType !== 'mouse';
      if (this.pointer.isTouch) {
        // 觸控點擊不保留假的滑鼠懸停狀態
        this.pointer.x = -999;
        this.pointer.y = -999;
      } else {
        this.pointer.x = pt.x;
        this.pointer.y = pt.y;
      }

      // 每次使用者點擊皆確保音訊已解鎖
      this.sound.unlock();

      if (!this.assetsReady || !this.game) return;

      if (this.showCoverScreen) {
        this.sound.playSfx('place');
        // 瀏覽器安全機制禁止未互動直接全螢幕，因此於首次點擊封面時自動進入全螢幕
        this._requestFullscreenOnce();
        this.showCoverScreen = false;
        this.showSettingsModal = true;
        return;
      }

      if (this._isPaused()) {
        this._handleUiClick(pt.x, pt.y);
        return;
      }

      if (this._handleUiClick(pt.x, pt.y)) {
        return;
      }

      if (
        this.game.state !== GameState.SETUP &&
        this.game.state !== GameState.GAME_OVER
      ) {
        // 觸控背牌時，點敵陣牌也能在右側放大鏡預覽
        if (this.pointer.isTouch && this.game.state === GameState.MEMORIZE) {
          const hit = this.game.hoveredCard(pt.x, pt.y);
          if (hit && hit.owner === 'ai') {
            this.touchPreviewCard = hit;
            this.sound.playSfx('place');
            return;
          }
          this.touchPreviewCard = hit && hit.owner === 'player' ? hit : null;
        }
        this.game.handleClick(pt.x, pt.y);
      }
    });

    window.addEventListener('keydown', (ev) => {
      if (!this.assetsReady || !this.game) return;
      if (ev.key === 'Escape') {
        if (this.showRulesModal) {
          this.showRulesModal = false;
          this._leavePauseIfClear();
        } else if (this.showPauseModal) {
          this.showPauseModal = false;
          this._leavePauseIfClear();
        } else if (
          this.showSettingsModal &&
          this.game.state !== GameState.SETUP &&
          this.game.state !== GameState.GAME_OVER
        ) {
          this.showSettingsModal = false;
          this._leavePauseIfClear();
        } else if (
          !this.showCoverScreen &&
          this.game.state !== GameState.SETUP &&
          this.game.state !== GameState.GAME_OVER
        ) {
          this._enterPause();
          this.showPauseModal = true;
        }
      } else if (ev.key === 'm' || ev.key === 'M') {
        this._toggleMute();
      }
    });

    // 切換分頁或手機鎖屏時自動暫停，避免 AI 趁機搶牌
    document.addEventListener('visibilitychange', () => {
      if (!this.game || !this.assetsReady) return;
      if (
        document.hidden &&
        !this._isPaused() &&
        this.game.state !== GameState.SETUP &&
        this.game.state !== GameState.GAME_OVER
      ) {
        this._enterPause();
        this.showPauseModal = true;
      }
    });
  }

  _toggleMute() {
    this.sound.muted = !this.sound.muted;
    if (this.sound.muted) {
      this.sound.stopPoemAudio();
    }
  }

  _requestFullscreenOnce() {
    if (document.fullscreenElement || !document.fullscreenEnabled) return;
    const el = document.documentElement;
    if (el.requestFullscreen) {
      el.requestFullscreen().catch(() => {});
    }
  }

  _toggleFullscreen() {
    const el = document.documentElement;
    if (!document.fullscreenElement) {
      if (el.requestFullscreen) {
        el.requestFullscreen().catch(() => {});
      }
    } else if (document.exitFullscreen) {
      document.exitFullscreen().catch(() => {});
    }
  }

  // --- 主迴圈 ---

  _loop() {
    const now = nowSec();
    const dt = Math.min(Math.max(0, now - this._lastFrameT), 0.05);
    this._lastFrameT = now;

    if (this.assetsReady && this.game && !this._isPaused()) {
      for (const rp of this.clickRipples) {
        rp.life -= dt;
      }
      this.clickRipples = this.clickRipples.filter((rp) => rp.life > 0);
      this.game.update(dt, this.sound.isMusicBusy());
      if (this.game.state !== GameState.MEMORIZE) {
        this.touchPreviewCard = null;
      }
    }

    this.render();
    this._rafId = requestAnimationFrame(() => this._loop());
  }

  // --- 暫停控制與按鈕事件 ---

  _isPaused() {
    return (
      this.showCoverScreen ||
      this.showPauseModal ||
      this.showRulesModal ||
      this.showSettingsModal
    );
  }

  _enterPause() {
    if (
      this.pauseStartedT === null &&
      this.game &&
      this.game.state !== GameState.SETUP &&
      this.game.state !== GameState.GAME_OVER
    ) {
      this.pauseStartedT = nowSec();
      this.sound.pausePoemAudio();
    }
  }

  _leavePauseIfClear() {
    if (!this._isPaused() && this.pauseStartedT !== null) {
      const pausedSec = nowSec() - this.pauseStartedT;
      this.pauseStartedT = null;
      this.game.shiftTimersAfterPause(pausedSec);
      this.sound.unpausePoemAudio();
    }
  }

  _handleUiClick(px, py) {
    for (const [btnId, rect] of this.uiButtons.entries()) {
      if (!pointInRect(px, py, rect)) continue;

      if (btnId === 'close_rules') {
        this.showRulesModal = false;
        this._leavePauseIfClear();
      } else if (btnId === 'open_rules') {
        this._enterPause();
        this.showRulesModal = true;
      } else if (btnId === 'toggle_mute') {
        this._toggleMute();
      } else if (btnId === 'toggle_fullscreen') {
        this._toggleFullscreen();
      } else if (btnId === 'toggle_orient') {
        this.game.setEnemyUpsideDown(!this.game.enemyUpsideDown);
      } else if (btnId === 'open_pause') {
        this._enterPause();
        this.showPauseModal = true;
      } else if (btnId === 'resume_game') {
        this.showPauseModal = false;
        this.showSettingsModal = false;
        this._leavePauseIfClear();
      } else if (btnId === 'end_match' || btnId === 'back_setup') {
        this.sound.stopPoemAudio();
        this.showPauseModal = false;
        this.showRulesModal = false;
        this.pauseStartedT = null;
        this.clickRipples = [];
        this.touchPreviewCard = null;
        this.game.state = GameState.SETUP;
        this.showSettingsModal = true;
      } else if (btnId === 'start_game' || btnId === 'replay_game') {
        this.showPauseModal = false;
        this.showSettingsModal = false;
        this.showRulesModal = false;
        this.pauseStartedT = null;
        this.clickRipples = [];
        this.touchPreviewCard = null;
        this.game.startMatch();
      } else if (btnId === 'skip_memo') {
        this.game.skipMemorize();
      } else if (btnId === 'skip_intro') {
        this.game.skipIntro();
      } else if (btnId === 'next_round') {
        this.game.startNextRound();
      } else if (btnId.startsWith('set_diff_')) {
        this.game.difficulty = btnId.slice('set_diff_'.length);
        this.sound.playSfx('place');
      } else if (btnId.startsWith('set_cards_')) {
        this.game.cardsPerSide = parseInt(btnId.slice('set_cards_'.length), 10);
        this.sound.playSfx('place');
      } else if (btnId.startsWith('set_memo_')) {
        this.game.memorizeSec = parseInt(btnId.slice('set_memo_'.length), 10);
        this.sound.playSfx('place');
      }
      return true;
    }
    return false;
  }

  // --- 渲染管線 ---

  render() {
    const ctx = this.ctx;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';

    if (!this.assetsReady || this.showCoverScreen) {
      this._drawCoverScreen(ctx);
      return;
    }

    if (this.game.state === GameState.SETUP && this.coverImage) {
      ctx.drawImage(this.coverImage, 0, 0, WINDOW_W, WINDOW_H);
      this.uiButtons.clear();
      if (this.showSettingsModal) this._drawSetupModal(ctx);
      if (this.showRulesModal) this._drawRulesModal(ctx);
      return;
    }

    this._drawBackground(ctx);
    this.uiButtons.clear();

    this._drawSlots(ctx);
    this._drawCards(ctx);
    this._drawClickRipples(ctx);
    this._drawTopHud(ctx);
    this._drawRightPanel(ctx);

    if (this.game.unmeisenBannerTimer > 0) {
      this._drawUnmeisenBanner(ctx);
    }

    if (this.game.state === GameState.GAME_OVER && !this.showSettingsModal) {
      this._drawGameoverModal(ctx);
    }

    if (this.showPauseModal) {
      this._drawPauseModal(ctx);
    }

    if (this.showSettingsModal) {
      this._drawSetupModal(ctx);
    }

    if (this.showRulesModal) {
      this._drawRulesModal(ctx);
    }
  }

  _drawCoverScreen(ctx) {
    this.uiButtons.clear();
    if (this.coverImage) {
      ctx.drawImage(this.coverImage, 0, 0, WINDOW_W, WINDOW_H);
    } else {
      ctx.fillStyle = COL_WASHI;
      ctx.fillRect(0, 0, WINDOW_W, WINDOW_H);
    }

    if (!this.assetsReady) {
      // 優雅的水墨載入進度條
      const barW = 300;
      const barH = 8;
      const bx = (WINDOW_W - barW) / 2;
      const by = 626;
      ctx.save();
      this._setFont(ctx, 18, true);
      ctx.fillStyle = COL_INK;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      const pct = Math.round(this.loadProgress * 100);
      ctx.fillText(`${this.loadLabel} ${pct}%`, WINDOW_W / 2, 602);

      drawRoundedRectPath(ctx, bx, by, barW, barH, 4);
      ctx.fillStyle = 'rgba(24, 75, 48, 0.22)';
      ctx.fill();

      drawRoundedRectPath(
        ctx,
        bx,
        by,
        Math.max(8, barW * this.loadProgress),
        barH,
        4
      );
      ctx.fillStyle = COL_PINE;
      ctx.fill();
      ctx.restore();
      return;
    }

    // 與桌面版相同的半透明呼吸墨字
    const pulse = 0.5 + 0.5 * Math.sin(nowSec() * 2.6);
    const alpha = (125 + 90 * pulse) / 255;

    ctx.save();
    ctx.globalAlpha = alpha;
    this._setFont(ctx, 26, true);
    ctx.fillStyle = COL_INK;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('— 點擊開始遊戲 —', WINDOW_W / 2, 612);
    ctx.restore();
  }

  _drawBackground(ctx) {
    if (this.bgImage) {
      ctx.drawImage(this.bgImage, 0, 0, WINDOW_W, WINDOW_H);
      return;
    }
    if (!this.fallbackBgCanvas) {
      const c = document.createElement('canvas');
      c.width = WINDOW_W;
      c.height = WINDOW_H;
      const fctx = c.getContext('2d');

      fctx.fillStyle = COL_WOOD_BG;
      fctx.fillRect(0, 0, WINDOW_W, WINDOW_H);
      fctx.strokeStyle = COL_WOOD_LINE;
      fctx.lineWidth = 2;
      for (let y = 0; y < WINDOW_H; y += 48) {
        fctx.beginPath();
        fctx.moveTo(0, y);
        fctx.lineTo(WINDOW_W, y);
        fctx.stroke();
      }
      fctx.fillStyle = 'rgb(246, 239, 222)';
      fctx.fillRect(0, 0, WINDOW_W, 54);
      fctx.strokeStyle = COL_PINE;
      fctx.beginPath();
      fctx.moveTo(0, 54);
      fctx.lineTo(WINDOW_W, 54);
      fctx.stroke();

      drawRoundedRectPath(
        fctx,
        TATAMI_LEFT - 10,
        TATAMI_TOP - 8,
        TATAMI_W + 20,
        TATAMI_H + 16,
        6
      );
      fctx.fillStyle = 'rgb(142, 102, 58)';
      fctx.fill();

      fctx.fillStyle = COL_TATAMI;
      fctx.fillRect(TATAMI_LEFT, TATAMI_TOP, TATAMI_W, TATAMI_H);
      fctx.strokeStyle = COL_TATAMI_WEAVE;
      fctx.lineWidth = 1;
      for (let y = TATAMI_TOP; y < TATAMI_TOP + TATAMI_H; y += 4) {
        fctx.beginPath();
        fctx.moveTo(TATAMI_LEFT, y);
        fctx.lineTo(TATAMI_LEFT + TATAMI_W, y);
        fctx.stroke();
      }

      const hem = 14;
      fctx.fillStyle = COL_PINE;
      fctx.fillRect(TATAMI_LEFT, TATAMI_TOP, TATAMI_W, hem);
      fctx.fillRect(TATAMI_LEFT, TATAMI_TOP + TATAMI_H - hem, TATAMI_W, hem);
      fctx.fillRect(TATAMI_LEFT, TATAMI_TOP, hem, TATAMI_H);
      fctx.fillRect(TATAMI_LEFT + TATAMI_W - hem, TATAMI_TOP, hem, TATAMI_H);

      fctx.strokeStyle = COL_GOLD;
      fctx.strokeRect(
        TATAMI_LEFT + hem + 2,
        TATAMI_TOP + hem + 2,
        TATAMI_W - hem * 2 - 4,
        TATAMI_H - hem * 2 - 4
      );
      fctx.strokeStyle = COL_PINE;
      fctx.lineWidth = 4;
      fctx.beginPath();
      fctx.moveTo(TATAMI_LEFT + hem, CENTER_Y);
      fctx.lineTo(TATAMI_LEFT + TATAMI_W - hem, CENTER_Y);
      fctx.stroke();

      this.fallbackBgCanvas = c;
    }
    ctx.drawImage(this.fallbackBgCanvas, 0, 0);
  }

  _drawSlots(ctx) {
    const highlightEmpty =
      this.game.state === GameState.PLACE_RECEIVED ||
      (this.game.state === GameState.MEMORIZE &&
        this.game.selectedMemoCard !== null);
    const emptyIds = highlightEmpty
      ? new Set(this.game.emptySlots('player').map((s) => s.id))
      : new Set();
    const pulse = 0.5 + 0.5 * Math.sin(nowSec() * 6.0);

    for (const s of this.game.slots) {
      const rx = Math.round(s.cx - CARD_W / 2);
      const ry = Math.round(s.cy - CARD_H / 2);
      if (emptyIds.has(s.id)) {
        const glowAlpha = (68 + 64 * pulse) / 255;
        drawRoundedRectPath(ctx, rx, ry, CARD_W, CARD_H, 4);
        ctx.fillStyle = `rgba(236, 194, 92, ${glowAlpha.toFixed(3)})`;
        ctx.fill();
        ctx.lineWidth = 3;
        ctx.strokeStyle = COL_GOLD_BRIGHT;
        ctx.stroke();

        this._setFont(ctx, 15, true);
        ctx.fillStyle = COL_WASHI;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText('點此擺放', s.cx, s.cy);
      } else if (!this.customBoardUi) {
        drawRoundedRectPath(ctx, rx, ry, CARD_W, CARD_H, 4);
        ctx.lineWidth = 1;
        ctx.strokeStyle = 'rgb(186, 176, 126)';
        ctx.stroke();
      }
    }
  }

  _getCardFrontSource(poem) {
    const img = this.cardImages.get(poem.id);
    if (img) return img;

    // 程式備援直書歌牌
    if (this.fallbackCardCache.has(poem.id)) {
      return this.fallbackCardCache.get(poem.id);
    }
    const w = 208;
    const h = 284;
    const c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    const fctx = c.getContext('2d');
    const border = 10;

    drawRoundedRectPath(fctx, 0, 0, w, h, 8);
    fctx.fillStyle = COL_PINE;
    fctx.fill();

    drawRoundedRectPath(fctx, border, border, w - border * 2, h - border * 2, 4);
    fctx.fillStyle = COL_WASHI;
    fctx.fill();

    fctx.strokeStyle = COL_PINE_LIGHT;
    fctx.lineWidth = 2;
    fctx.strokeRect(
      border + 4,
      border + 4,
      w - border * 2 - 8,
      h - border * 2 - 8
    );

    const lines = poem.lowerLines;
    const nChars = Math.max(lines[0].length, lines[1].length);
    const isSeven = nChars >= 7;
    const fontSize = Math.floor(h * (isSeven ? 0.112 : 0.148));
    const topPad = Math.floor(h * (isSeven ? 0.125 : 0.15));
    const botPad = topPad;
    const usableH = h - topPad - botPad;
    const stepY = usableH / Math.max(1, nChars - 1);
    const colXs = [Math.floor(w * 0.69), Math.floor(w * 0.31)];

    fctx.font = `700 ${fontSize}px ${FONT_FAMILY}`;
    fctx.fillStyle = COL_INK;
    fctx.textAlign = 'center';
    fctx.textBaseline = 'middle';
    lines.forEach((line, colIdx) => {
      const cx = colXs[colIdx];
      [...line].forEach((ch, rowIdx) => {
        const cy = Math.floor(topPad + rowIdx * stepY);
        fctx.fillText(ch, cx, cy);
      });
    });

    this.fallbackCardCache.set(poem.id, c);
    return c;
  }

  _drawCardImage(ctx, poem, x, y, w, h) {
    const src = this._getCardFrontSource(poem);
    ctx.drawImage(src, x, y, w, h);
  }

  _drawCardBackAtOrigin(ctx, w, h) {
    if (this.cardBackImage) {
      ctx.drawImage(this.cardBackImage, -w / 2, -h / 2, w, h);
      ctx.strokeStyle = 'rgb(24, 52, 38)';
      ctx.lineWidth = 1;
      ctx.strokeRect(-w / 2, -h / 2, w, h);
      return;
    }
    drawRoundedRectPath(ctx, -w / 2, -h / 2, w, h, 4);
    ctx.fillStyle = COL_PINE;
    ctx.fill();
    drawRoundedRectPath(ctx, -w / 2 + 6, -h / 2 + 6, w - 12, h - 12, 2);
    ctx.strokeStyle = COL_GOLD;
    ctx.lineWidth = 2;
    ctx.stroke();
  }

  _drawCards(ctx) {
    const order = [...this.game.activeCards()].sort((a, b) => {
      const pa = a.mode === 'physics' || a.mode === 'tween' ? 2 : a.highlight ? 1 : 0;
      const pb = b.mode === 'physics' || b.mode === 'tween' ? 2 : b.highlight ? 1 : 0;
      return pa - pb;
    });

    const hlColors = {
      selected: COL_GOLD_BRIGHT,
      sendable: COL_GOLD_BRIGHT,
      target: 'rgb(42, 168, 92)',
    };

    for (const card of order) {
      const flipCos = Math.cos(card.flipPhase);
      const showFront = flipCos >= 0;
      const scaleX = Math.max(0.08, Math.abs(flipCos));
      const drawW = Math.max(4, CARD_W * scaleX);
      const rad = (card.angle * Math.PI) / 180;
      const shadowOff = card.mode === 'physics' || card.mode === 'tween' ? 7 : 3;

      // 1. 隨卡牌旋轉的陰影
      ctx.save();
      ctx.translate(card.x + shadowOff, card.y + shadowOff);
      ctx.rotate(rad);
      ctx.fillStyle = 'rgba(45, 36, 20, 0.2)';
      ctx.fillRect(-drawW / 2, -CARD_H / 2, drawW, CARD_H);
      ctx.restore();

      // 2. 高亮框（非飛出狀態）
      if (
        (card.highlight === 'selected' ||
          card.highlight === 'sendable' ||
          card.highlight === 'target') &&
        card.mode !== 'physics'
      ) {
        ctx.save();
        ctx.translate(card.x, card.y);
        ctx.rotate(rad);
        drawRoundedRectPath(
          ctx,
          -drawW / 2 - 5,
          -CARD_H / 2 - 5,
          drawW + 10,
          CARD_H + 10,
          6
        );
        ctx.strokeStyle = hlColors[card.highlight];
        ctx.lineWidth = 4;
        ctx.stroke();
        ctx.restore();
      }

      // 3. 卡牌本體
      ctx.save();
      ctx.translate(card.x, card.y);
      ctx.rotate(rad);
      if (showFront) {
        const src = this._getCardFrontSource(card.poem);
        ctx.drawImage(src, -drawW / 2, -CARD_H / 2, drawW, CARD_H);
      } else {
        this._drawCardBackAtOrigin(ctx, drawW, CARD_H);
      }
      ctx.restore();
    }
  }

  _spawnStrikeEffect(actor, x, y, kind) {
    this.clickRipples.push({
      x: Math.round(x),
      y: Math.round(y),
      actor,
      kind,
      life: 0.95,
      maxLife: 0.95,
    });
  }

  _drawClickRipples(ctx) {
    const palette = {
      'player:hit': [
        [42, 162, 104],
        [244, 206, 98],
        [24, 75, 48],
        [232, 192, 86],
        '我方搶牌',
      ],
      'player:miss': [
        [214, 174, 84],
        [168, 150, 118],
        [96, 84, 62],
        [186, 144, 54],
        '我方・同陣免罰',
      ],
      'player:foul': [
        [216, 52, 42],
        [246, 178, 92],
        [184, 51, 42],
        [232, 192, 86],
        '我方・犯規',
      ],
      'ai:hit': [
        [208, 46, 38],
        [246, 198, 102],
        [146, 34, 28],
        [246, 204, 116],
        '對手搶牌',
      ],
      'ai:foul': [
        [224, 110, 42],
        [244, 206, 98],
        [164, 72, 26],
        [232, 192, 86],
        '對手・犯規',
      ],
    };

    for (const rp of this.clickRipples) {
      const u = 1.0 - rp.life / rp.maxLife;
      const ease = 1.0 - Math.pow(1.0 - u, 2);
      const cx = rp.x;
      const cy = rp.y;
      const key = `${rp.actor || 'player'}:${rp.kind || 'hit'}`;
      const [r1, r2, pillBg, pillBorder, label] =
        palette[key] || palette['player:hit'];

      const ringAlpha = Math.max(0, 1.0 - u * 1.15) * (235 / 255);
      if (ringAlpha > 0.015) {
        ctx.save();
        if (u < 0.28) {
          const flashA = (130 / 255) * (1.0 - u / 0.28);
          ctx.beginPath();
          ctx.arc(cx, cy, 20 + u * 50, 0, Math.PI * 2);
          ctx.fillStyle = `rgba(${r2[0]}, ${r2[1]}, ${r2[2]}, ${flashA.toFixed(3)})`;
          ctx.fill();
        }

        const rOuter = 16 + ease * 62;
        ctx.beginPath();
        ctx.arc(cx, cy, rOuter, 0, Math.PI * 2);
        ctx.lineWidth = Math.max(1, 5 * (1.0 - u));
        ctx.strokeStyle = `rgba(${r1[0]}, ${r1[1]}, ${r1[2]}, ${ringAlpha.toFixed(3)})`;
        ctx.stroke();

        const rInner = 8 + ease * 42;
        ctx.beginPath();
        ctx.arc(cx, cy, rInner, 0, Math.PI * 2);
        ctx.lineWidth = Math.max(1, 3 * (1.0 - u));
        ctx.strokeStyle = `rgba(${r2[0]}, ${r2[1]}, ${r2[2]}, ${(ringAlpha * 0.9).toFixed(3)})`;
        ctx.stroke();

        if (u < 0.48) {
          const sparkA = (210 / 255) * (1.0 - u / 0.48);
          const r0 = 18 + u * 44;
          const rEnd = 32 + u * 72;
          ctx.lineWidth = 2;
          ctx.strokeStyle = `rgba(${r2[0]}, ${r2[1]}, ${r2[2]}, ${sparkA.toFixed(3)})`;
          for (let k = 0; k < 8; k++) {
            const ang = k * (Math.PI / 4) + (rp.actor === 'ai' ? 0.2 : 0.0);
            ctx.beginPath();
            ctx.moveTo(cx + Math.cos(ang) * r0, cy + Math.sin(ang) * r0);
            ctx.lineTo(cx + Math.cos(ang) * rEnd, cy + Math.sin(ang) * rEnd);
            ctx.stroke();
          }
        }
        ctx.restore();
      }

      const badgeAlpha = Math.max(0, Math.min(1, (1.0 - u) / 0.42));
      if (badgeAlpha > 0.02) {
        ctx.save();
        ctx.globalAlpha = badgeAlpha;
        this._setFont(ctx, 14, true);
        const tw = ctx.measureText(label).width;
        const pw = tw + 22;
        const ph = 26;
        const floatY = Math.max(62, Math.round(cy - 22 - ease * 30));
        const px = Math.round(cx - pw / 2);
        const py = Math.round(floatY - ph / 2);

        drawRoundedRectPath(ctx, px, py, pw, ph, ph / 2);
        ctx.fillStyle = `rgba(${pillBg[0]}, ${pillBg[1]}, ${pillBg[2]}, 0.91)`;
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = `rgb(${pillBorder[0]}, ${pillBorder[1]}, ${pillBorder[2]})`;
        ctx.stroke();

        ctx.fillStyle = COL_WASHI;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(label, cx, floatY + 0.5);
        ctx.restore();
      }
    }
  }

  _drawTopHud(ctx) {
    const [pCnt, aCnt] = this.game.counts();

    let phaseStr = '';
    switch (this.game.state) {
      case GameState.SETUP:
        phaseStr = '開局準備';
        break;
      case GameState.MEMORIZE: {
        const sec = Math.max(0, Math.floor(this.game.memoRemaining));
        phaseStr = `背牌階段  倒數 ${String(sec).padStart(2, '0')} 秒`;
        break;
      }
      case GameState.INTRO_POEM:
        phaseStr = '序詩詠唱《望廬山瀑布》';
        break;
      case GameState.COMPETING:
        phaseStr = `第 ${this.game.roundNum} 首`;
        break;
      case GameState.SEND_CARD:
        phaseStr =
          this.game.pendingSendCount > 1
            ? `雙重罰牌：請連續點擊「自陣」牌送給對手（剩 ${this.game.pendingSendCount} 張）`
            : '手動送牌：請點擊一張「自陣」牌送給對手';
        break;
      case GameState.PLACE_RECEIVED:
        phaseStr = '受牌擺放：請點擊「自陣」發光空位放置';
        break;
      case GameState.ROUND_SUMMARY:
        phaseStr = '本回合結算';
        break;
      case GameState.GAME_OVER:
        phaseStr = '對局結束';
        break;
    }

    if (this.customBoardUi) {
      // 1. 左上敵我張數
      this._setFont(ctx, 21, true);
      ctx.fillStyle = 'rgb(252, 238, 198)';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(String(aCnt), 89, 25);
      ctx.fillText(String(pCnt), 217, 25);

      // 2. 中央捲軸狀態條
      this._setFont(ctx, 16, true);
      ctx.fillStyle = COL_PINE;
      ctx.fillText(phaseStr, 640, 26);

      // 3. 右上角靜音與全螢幕輔助鈕（融入古風深綠金框風格，方便手機操作）
      const muteRect = { x: 1036, y: 8, w: 42, h: 34 };
      this._drawAntiqueIconButton(
        ctx,
        'toggle_mute',
        muteRect,
        this.sound.muted ? 'mute' : 'sound'
      );

      if (document.fullscreenEnabled) {
        const fsRect = { x: 986, y: 8, w: 42, h: 34 };
        this._drawAntiqueIconButton(ctx, 'toggle_fullscreen', fsRect, 'fullscreen');
      }

      // 4. 綁定原圖「暫停 ||」與「規則 ?」按鈕
      const pauseRect = { x: 1088, y: 8, w: 80, h: 34 };
      const rulesRect = { x: 1178, y: 8, w: 80, h: 34 };
      this.uiButtons.set('open_pause', pauseRect);
      this.uiButtons.set('open_rules', rulesRect);

      for (const r of [pauseRect, rulesRect]) {
        if (pointInRect(this.pointer.x, this.pointer.y, r)) {
          drawRoundedRectPath(ctx, r.x, r.y, r.w, r.h, 6);
          ctx.lineWidth = 2;
          ctx.strokeStyle = COL_GOLD_BRIGHT;
          ctx.stroke();
        }
      }
      return;
    }

    // 備援 HUD
    this._setFont(ctx, 16, true);
    ctx.fillStyle = COL_PINE;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(`敵陣 ${aCnt} 張 ｜ 自陣 ${pCnt} 張 ｜ ${phaseStr}`, 520, 27);
    this._drawButton(
      ctx,
      'open_pause',
      { x: 1090, y: 10, w: 78, h: 34 },
      '暫停',
      COL_WASHI,
      COL_PINE,
      COL_PINE
    );
    this._drawButton(
      ctx,
      'open_rules',
      { x: 1178, y: 10, w: 78, h: 34 },
      '規則',
      COL_PINE,
      COL_WASHI,
      COL_PINE
    );
  }

  _drawAntiqueIconButton(ctx, btnId, r, iconType) {
    this.uiButtons.set(btnId, r);
    const hovered = pointInRect(this.pointer.x, this.pointer.y, r);

    ctx.save();
    drawRoundedRectPath(ctx, r.x, r.y, r.w, r.h, 6);
    ctx.fillStyle = hovered ? 'rgba(54, 84, 68, 0.94)' : 'rgba(42, 66, 54, 0.88)';
    ctx.fill();
    ctx.lineWidth = hovered ? 2 : 1.5;
    ctx.strokeStyle = hovered ? COL_GOLD_BRIGHT : 'rgba(176, 146, 94, 0.85)';
    ctx.stroke();

    const cx = r.x + r.w / 2;
    const cy = r.y + r.h / 2;
    const fg = 'rgb(248, 238, 212)';
    ctx.strokeStyle = fg;
    ctx.fillStyle = fg;
    ctx.lineWidth = 1.8;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';

    if (iconType === 'sound' || iconType === 'mute') {
      // 喇叭主體
      ctx.beginPath();
      ctx.moveTo(cx - 8, cy - 3);
      ctx.lineTo(cx - 4, cy - 3);
      ctx.lineTo(cx + 1, cy - 7);
      ctx.lineTo(cx + 1, cy + 7);
      ctx.lineTo(cx - 4, cy + 3);
      ctx.lineTo(cx - 8, cy + 3);
      ctx.closePath();
      ctx.fill();

      if (iconType === 'sound') {
        ctx.beginPath();
        ctx.arc(cx + 2, cy, 4.5, -0.7, 0.7);
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(cx + 2, cy, 8, -0.7, 0.7);
        ctx.stroke();
      } else {
        ctx.strokeStyle = 'rgb(236, 118, 102)';
        ctx.beginPath();
        ctx.moveTo(cx + 4, cy - 4);
        ctx.lineTo(cx + 10, cy + 4);
        ctx.moveTo(cx + 10, cy - 4);
        ctx.lineTo(cx + 4, cy + 4);
        ctx.stroke();
      }
    } else if (iconType === 'fullscreen') {
      const s = 6;
      const a = 4;
      const corners = [
        [-s, -s, 1, 1],
        [s, -s, -1, 1],
        [-s, s, 1, -1],
        [s, s, -1, -1],
      ];
      for (const [ox, oy, dx, dy] of corners) {
        ctx.beginPath();
        ctx.moveTo(cx + ox, cy + oy + dy * a);
        ctx.lineTo(cx + ox, cy + oy);
        ctx.lineTo(cx + ox + dx * a, cy + oy);
        ctx.stroke();
      }
    }
    ctx.restore();
  }

  _drawScrollBottomButton(ctx, btnId, label) {
    const rect = { x: 974, y: 626, w: 246, h: 42 };
    if (!this.customBoardUi) {
      drawRoundedRectPath(ctx, rect.x, rect.y, rect.w, rect.h, 8);
      ctx.fillStyle = COL_VERMILION;
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = COL_VERMILION_DARK;
      ctx.stroke();
    }

    if (btnId !== null) {
      this.uiButtons.set(btnId, rect);
      if (pointInRect(this.pointer.x, this.pointer.y, rect)) {
        drawRoundedRectPath(ctx, rect.x, rect.y, rect.w, rect.h, 5);
        ctx.fillStyle = 'rgba(255, 232, 168, 0.16)';
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = COL_GOLD_BRIGHT;
        ctx.stroke();
      }
    }

    let fsize = 16;
    while (fsize > 12 && this._measureTextWidth(ctx, label, fsize, true) > rect.w - 34) {
      fsize -= 1;
    }
    this._setFont(ctx, fsize, true);
    ctx.fillStyle = 'rgb(252, 246, 232)';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(label, rect.x + rect.w / 2, rect.y + rect.h / 2 + 1);
  }

  _drawRightPanel(ctx) {
    const scrollCx = 1097;
    const contentLeft = 972;
    const contentW = 250;

    if (!this.customBoardUi) {
      drawRoundedRectPath(ctx, 926, 66, 334, 634, 10);
      ctx.fillStyle = COL_WASHI_PANEL;
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = COL_PINE;
      ctx.stroke();
    }

    const drawHeader = (title, color = COL_PINE) => {
      let fsize = 19;
      while (fsize > 14 && this._measureTextWidth(ctx, title, fsize, true) > contentW) {
        fsize -= 1;
      }
      this._setFont(ctx, fsize, true);
      ctx.fillStyle = color;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(title, scrollCx, 118);

      ctx.strokeStyle = COL_GOLD;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(contentLeft, 138);
      ctx.lineTo(contentLeft + contentW, 138);
      ctx.stroke();
    };

    if (this.game.state === GameState.MEMORIZE) {
      drawHeader('背牌即時放大鏡', COL_PINE);
      const hovered =
        this.game.hoveredCard(this.pointer.x, this.pointer.y) ||
        this.game.selectedMemoCard ||
        this.touchPreviewCard;
      if (hovered) {
        this._drawCardImage(ctx, hovered.poem, scrollCx - 103, 152, 206, 282);
        const ownerTag =
          hovered.owner === 'player'
            ? '自陣牌（可點選換位）'
            : '敵陣牌（放大預覽）';
        this._setFont(ctx, 15, true);
        ctx.fillStyle = hovered.owner === 'ai' ? COL_VERMILION : COL_PINE;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'top';
        ctx.fillText(ownerTag, scrollCx, 446);
      } else {
        this._drawWrappedText(
          ctx,
          '將滑鼠移到或點擊場上任一張牌，此處將以 2 倍特大字預覽，方便快速記憶！\n\n點擊自陣兩張牌可互換位置，或點擊空位調整陣形。',
          { x: contentLeft, y: 168, w: contentW, h: 260 },
          15,
          COL_INK_SOFT,
          false
        );
      }
      this._drawScrollBottomButton(ctx, 'skip_memo', '立即開始');
    } else if (this.game.state === GameState.INTRO_POEM) {
      drawHeader('序詩詠唱', COL_PINE);
      const intro = this.game.introPoem;
      this._setFont(ctx, 15, true);
      ctx.fillStyle = COL_VERMILION;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';
      ctx.fillText(`《${intro.title}》唐・${intro.author}`, scrollCx, 152);

      const introLines = this._formatPoemLines(intro.upper, intro.lower);
      const endY = this._drawWrappedText(
        ctx,
        introLines,
        { x: contentLeft + 8, y: 192, w: contentW - 12, h: 160 },
        18,
        COL_INK,
        true
      );
      this._drawWrappedText(
        ctx,
        '本首為正式開賽前之序詩，不計分、不可搶牌，請適應讀手語速與節奏。',
        { x: contentLeft, y: Math.max(352, endY + 18), w: contentW, h: 120 },
        14,
        COL_INK_SOFT,
        false
      );
      this._drawScrollBottomButton(ctx, 'skip_intro', '立即開始');
    } else if (this.game.state === GameState.COMPETING) {
      drawHeader(`第 ${this.game.roundNum} 首`, COL_PINE);
      const preset = DIFFICULTY_PRESETS[this.game.difficulty];
      const poem = this.game.currentPoem;

      if (poem && preset.showLowerHint) {
        const lowerFirstChar = poem.lowerLines[0][0];
        const seal = { x: scrollCx - 88, y: 150, w: 176, h: 142 };
        this._drawAntiqueFrame(ctx, seal, 'vermilion', 224);

        this._setFont(ctx, 14, true);
        ctx.fillStyle = COL_VERMILION;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'top';
        ctx.fillText('下句首字提示', seal.x + seal.w / 2, 164);

        ctx.strokeStyle = 'rgb(206, 152, 112)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(seal.x + 32, 188);
        ctx.lineTo(seal.x + seal.w - 32, 188);
        ctx.stroke();

        this._setFont(ctx, 62, true);
        ctx.fillStyle = COL_VERMILION_DARK;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(lowerFirstChar, seal.x + seal.w / 2, 242);

        if (preset.showUpper) {
          const upperLines = this._formatPoemLines(poem.upper);
          this._drawWrappedText(
            ctx,
            `上句詠唱：\n${upperLines}`,
            { x: contentLeft + 4, y: 310, w: contentW - 4, h: 110 },
            16,
            COL_INK,
            true
          );
        }
      } else if (poem && preset.showUpper) {
        const cardBox = { x: contentLeft - 4, y: 214, w: contentW + 8, h: 160 };
        this._drawAntiqueFrame(ctx, cardBox, 'pine', 220);

        this._setFont(ctx, 15, true);
        ctx.fillStyle = COL_PINE;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'top';
        ctx.fillText('上句詠唱提示', cardBox.x + cardBox.w / 2, 232);

        ctx.strokeStyle = COL_GOLD;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(cardBox.x + 26, 260);
        ctx.lineTo(cardBox.x + cardBox.w - 26, 260);
        ctx.stroke();

        const upperLines = this._formatPoemLines(poem.upper);
        this._drawWrappedText(
          ctx,
          upperLines,
          { x: cardBox.x + 24, y: 276, w: cardBox.w - 48, h: 84 },
          18,
          COL_INK,
          true
        );
      }

      const btnLbl = this.game.playerStruckThisRound
        ? '本首已出手・等待對手'
        : '點擊歌牌搶牌';
      this._drawScrollBottomButton(ctx, null, btnLbl);
    } else if (this.game.state === GameState.SEND_CARD) {
      const remSend = Math.max(1, this.game.pendingSendCount);
      const sendTitle =
        remSend > 1 ? `雙重罰牌・送牌（剩 ${remSend} 張）` : '手動送牌';
      drawHeader(sendTitle, COL_VERMILION);

      const sendDesc =
        remSend > 1
          ? `觸發雙重罰牌！請連續點擊亮起黃框的「自陣」卡牌送給對手（尚須送出 ${remSend} 張）。`
          : '你成功攻破敵陣或對手犯規！\n\n請點擊亮起黃框的「自陣」任一張卡牌，將它送往敵陣（自陣張數 -1）。';
      const textEndY = this._drawWrappedText(
        ctx,
        sendDesc,
        { x: contentLeft, y: 152, w: contentW, h: 160 },
        15,
        COL_INK,
        false
      );

      const hovered = this.game.hoveredCard(this.pointer.x, this.pointer.y);
      if (hovered && hovered.owner === 'player') {
        const cardTop = Math.max(276, textEndY + 14);
        const availH = Math.max(160, 610 - cardTop);
        const zh = Math.min(246, availH);
        const zw = Math.round((zh * 180) / 246);
        this._drawCardImage(
          ctx,
          hovered.poem,
          scrollCx - Math.floor(zw / 2),
          cardTop,
          zw,
          zh
        );
      }
      this._drawScrollBottomButton(
        ctx,
        null,
        remSend > 1
          ? `請點「自陣」黃框牌（剩 ${remSend} 張）`
          : '請點「自陣」黃框牌送出'
      );
    } else if (this.game.state === GameState.PLACE_RECEIVED) {
      const remRecv = 1 + Math.max(0, this.game.pendingReceiveCount);
      const recvTitle =
        remRecv > 1
          ? `雙重罰牌・受牌（剩 ${remRecv} 張）`
          : '受牌擺放（選空位）';
      drawHeader(recvTitle, COL_VERMILION);

      if (this.game.holdingCard) {
        const p = this.game.holdingCard.poem;
        const extraNote =
          this.game.pendingReceiveCount > 0
            ? `\n（尚有 ${this.game.pendingReceiveCount} 張待收）`
            : '';
        const textEndY = this._drawWrappedText(
          ctx,
          `對手送來《${p.title}》${extraNote}\n請點「自陣」發光空位擺放：`,
          { x: contentLeft, y: 148, w: contentW, h: 120 },
          15,
          COL_INK,
          true
        );
        const cardTop = Math.max(214, textEndY + 12);
        const availH = Math.max(180, 610 - cardTop);
        const zh = Math.min(266, availH);
        const zw = Math.round((zh * 194) / 266);
        this._drawCardImage(
          ctx,
          p,
          scrollCx - Math.floor(zw / 2),
          cardTop,
          zw,
          zh
        );
      }
      this._drawScrollBottomButton(ctx, null, '請點「自陣」發光空位');
    } else if (
      this.game.state === GameState.ROUND_SUMMARY &&
      this.game.summaryInfo
    ) {
      const info = this.game.summaryInfo;
      const poem = info.poem;
      const badgeCol =
        info.kind === 'win'
          ? COL_PINE
          : info.kind === 'foul'
          ? COL_VERMILION
          : COL_INK_SOFT;
      drawHeader(info.badge, badgeCol);

      let titleSz = 15;
      while (
        titleSz > 13 &&
        this._measureTextWidth(ctx, info.title, titleSz, true) > contentW
      ) {
        titleSz -= 1;
      }
      const titleEndY = this._drawWrappedText(
        ctx,
        info.title,
        { x: contentLeft, y: 146, w: contentW, h: 60 },
        titleSz,
        badgeCol,
        true,
        3
      );
      const detailEndY = this._drawWrappedText(
        ctx,
        info.detail,
        { x: contentLeft, y: titleEndY + 4, w: contentW, h: 72 },
        13,
        COL_INK_SOFT,
        false,
        3
      );

      const studyTop = Math.max(254, detailEndY + 8);
      const studyBottom = 612;
      const study = {
        x: contentLeft - 8,
        y: studyTop,
        w: contentW + 16,
        h: Math.max(260, studyBottom - studyTop),
      };
      this._drawAntiqueFrame(ctx, study, 'pine', 210);

      const innerX = study.x + 26;
      const innerW = study.w - 52;
      const titleStr = `《${poem.title}》`;
      let tSz = 17;
      while (tSz > 13 && this._measureTextWidth(ctx, titleStr, tSz, true) > innerW) {
        tSz -= 1;
      }

      const tY = study.y + 20;
      this._setFont(ctx, tSz, true);
      ctx.fillStyle = COL_PINE;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'top';
      ctx.fillText(titleStr, innerX, tY);

      const aY = tY + tSz + 8;
      this._setFont(ctx, 13, false);
      ctx.fillStyle = COL_VERMILION;
      ctx.fillText(`唐・${poem.author}`, innerX, aY);

      const divY = aY + 20;
      ctx.strokeStyle = 'rgb(206, 178, 122)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(innerX, divY);
      ctx.lineTo(study.x + study.w - 26, divY);
      ctx.stroke();

      const fullFourLines = this._formatPoemLines(poem.upper, poem.lower);
      const poemEndY = this._drawWrappedText(
        ctx,
        fullFourLines,
        { x: innerX, y: divY + 8, w: innerW, h: 140 },
        15,
        COL_INK,
        true,
        4
      );

      const meaningTop = poemEndY + 8;
      const meaningAvail = Math.max(40, study.y + study.h - 20 - meaningTop);
      const mSz = meaningAvail >= 80 ? 13 : 12;
      this._drawWrappedText(
        ctx,
        `詩意：${poem.meaning}`,
        { x: innerX, y: meaningTop, w: innerW, h: meaningAvail },
        mSz,
        COL_INK_SOFT,
        false,
        3
      );

      const remSec = Math.max(
        1,
        Math.ceil(this.game.summaryDurationS - this.game.stateTimer)
      );
      this._drawScrollBottomButton(ctx, 'next_round', `下一首詠唱 (${remSec}s)`);
    }
  }

  // --- 四大古風彈窗 ---

  _drawSetupModal(ctx) {
    this.uiButtons.clear();
    ctx.fillStyle = 'rgba(36, 28, 18, 0.55)';
    ctx.fillRect(0, 0, WINDOW_W, WINDOW_H);

    if (this.setupModalImg) {
      const mw = 920;
      const mh = 518;
      const mx0 = Math.floor((WINDOW_W - mw) / 2);
      const my0 = Math.floor((WINDOW_H - mh) / 2);
      ctx.drawImage(this.setupModalImg, mx0, my0, mw, mh);

      const nrect = (nx, ny, nw, nh) => ({
        x: mx0 + Math.round(nx * mw),
        y: my0 + Math.round(ny * mh),
        w: Math.round(nw * mw),
        h: Math.round(nh * mh),
      });

      const options = [
        ['set_diff_beginner', nrect(0.1316, 0.402, 0.2368, 0.0837), '簡易 (提示上句+首字)', this.game.difficulty === 'beginner', 17, false],
        ['set_diff_intermediate', nrect(0.3816, 0.402, 0.2368, 0.0837), '中等 (提示上句)', this.game.difficulty === 'intermediate', 18, false],
        ['set_diff_master', nrect(0.6309, 0.402, 0.2368, 0.0837), '困難 (無提示)', this.game.difficulty === 'master', 18, false],
        ['set_cards_2', nrect(0.1316, 0.5908, 0.1096, 0.0837), '2 vs 2', this.game.cardsPerSide === 2, 18, true],
        ['set_cards_4', nrect(0.2515, 0.5908, 0.1096, 0.0837), '4 vs 4', this.game.cardsPerSide === 4, 18, true],
        ['set_cards_6', nrect(0.3713, 0.5908, 0.1096, 0.0837), '6 vs 6', this.game.cardsPerSide === 6, 18, true],
        ['set_memo_20', nrect(0.5184, 0.5908, 0.1096, 0.0837), '20 秒', this.game.memorizeSec === 20, 18, false],
        ['set_memo_30', nrect(0.639, 0.5908, 0.1088, 0.0837), '30 秒', this.game.memorizeSec === 30, 18, false],
        ['set_memo_60', nrect(0.7588, 0.5908, 0.1088, 0.0837), '60 秒', this.game.memorizeSec === 60, 18, false],
      ];

      for (const [btnId, r, label, active, fsize, coverBg] of options) {
        this.uiButtons.set(btnId, r);
        const hovered = pointInRect(this.pointer.x, this.pointer.y, r);
        if (active) {
          const inner = inflateRect(r, -6, -6);
          drawRoundedRectPath(ctx, inner.x, inner.y, inner.w, inner.h, 6);
          ctx.fillStyle = COL_PINE;
          ctx.fill();
          const goldInner = inflateRect(inner, -4, -4);
          drawRoundedRectPath(ctx, goldInner.x, goldInner.y, goldInner.w, goldInner.h, 4);
          ctx.lineWidth = 1;
          ctx.strokeStyle = COL_GOLD;
          ctx.stroke();

          this._setFont(ctx, fsize, true);
          ctx.fillStyle = COL_WASHI;
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(label, r.x + r.w / 2, r.y + r.h / 2 + 1);
        } else {
          if (coverBg) {
            const patch = inflateRect(r, -14, -14);
            drawRoundedRectPath(ctx, patch.x, patch.y, patch.w, patch.h, 4);
            ctx.fillStyle = 'rgb(244, 236, 217)';
            ctx.fill();
            this._setFont(ctx, fsize, true);
            ctx.fillStyle = COL_INK;
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(label, r.x + r.w / 2, r.y + r.h / 2 + 1);
          }
          if (hovered) {
            drawRoundedRectPath(ctx, r.x + 3, r.y + 3, r.w - 6, r.h - 6, 7);
            ctx.fillStyle = 'rgba(214, 176, 86, 0.19)';
            ctx.fill();
            const outline = inflateRect(r, -2, -2);
            drawRoundedRectPath(ctx, outline.x, outline.y, outline.w, outline.h, 7);
            ctx.lineWidth = 2;
            ctx.strokeStyle = COL_GOLD_BRIGHT;
            ctx.stroke();
          }
        }
      }

      const rStart = nrect(0.3713, 0.732, 0.2596, 0.0928);
      this.uiButtons.set('start_game', rStart);
      if (pointInRect(this.pointer.x, this.pointer.y, rStart)) {
        drawRoundedRectPath(ctx, rStart.x, rStart.y, rStart.w, rStart.h, 7);
        ctx.fillStyle = 'rgba(255, 234, 172, 0.15)';
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = COL_GOLD_BRIGHT;
        ctx.stroke();
      }
      return;
    }

    // 備援設定視窗
    const box = { x: 250, y: 146, w: 780, h: 428 };
    drawRoundedRectPath(ctx, box.x, box.y, box.w, box.h, 14);
    ctx.fillStyle = COL_WASHI;
    ctx.fill();
    ctx.lineWidth = 3;
    ctx.strokeStyle = COL_PINE;
    ctx.stroke();

    this._setFont(ctx, 30, true);
    ctx.fillStyle = COL_INK;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText('遊戲設定', 292, 206);

    const diffs = [
      ['beginner', '簡易 (提示上句+首字)'],
      ['intermediate', '中等 (提示上句)'],
      ['master', '困難 (無提示)'],
    ];
    diffs.forEach(([key, label], i) => {
      const active = this.game.difficulty === key;
      this._drawButton(
        ctx,
        `set_diff_${key}`,
        { x: 292 + i * 234, y: 302, w: 224, h: 44 },
        label,
        active ? COL_PINE : COL_WASHI_PANEL,
        active ? COL_WASHI : COL_INK,
        COL_PINE,
        15
      );
    });
    [2, 4, 6].forEach((n, i) => {
      const active = this.game.cardsPerSide === n;
      this._drawButton(
        ctx,
        `set_cards_${n}`,
        { x: 292 + i * 108, y: 404, w: 98, h: 40 },
        `${n} vs ${n}`,
        active ? COL_PINE : COL_WASHI_PANEL,
        active ? COL_WASHI : COL_INK,
        COL_PINE,
        15
      );
    });
    [20, 30, 60].forEach((sec, i) => {
      const active = this.game.memorizeSec === sec;
      this._drawButton(
        ctx,
        `set_memo_${sec}`,
        { x: 656 + i * 106, y: 404, w: 96, h: 40 },
        `${sec} 秒`,
        active ? COL_PINE : COL_WASHI_PANEL,
        active ? COL_WASHI : COL_INK,
        COL_PINE,
        15
      );
    });
    this._drawButton(
      ctx,
      'start_game',
      { x: 480, y: 484, w: 320, h: 56 },
      '開 啟 新 對 局',
      COL_VERMILION,
      COL_WASHI,
      COL_VERMILION_DARK,
      21
    );
  }

  _drawPauseModal(ctx) {
    this.uiButtons.clear();
    ctx.fillStyle = 'rgba(36, 28, 18, 0.59)';
    ctx.fillRect(0, 0, WINDOW_W, WINDOW_H);

    if (this.pauseModalImg) {
      const pw = 560;
      const ph = 315;
      const px0 = Math.floor((WINDOW_W - pw) / 2);
      const py0 = Math.floor((WINDOW_H - ph) / 2);
      ctx.drawImage(this.pauseModalImg, px0, py0, pw, ph);

      const rResume = {
        x: px0 + Math.round(0.103 * pw),
        y: py0 + Math.round(0.48 * ph),
        w: Math.round(0.37 * pw),
        h: Math.round(0.236 * ph),
      };
      const rEnd = {
        x: px0 + Math.round(0.527 * pw),
        y: py0 + Math.round(0.48 * ph),
        w: Math.round(0.37 * pw),
        h: Math.round(0.236 * ph),
      };
      this.uiButtons.set('resume_game', rResume);
      this.uiButtons.set('end_match', rEnd);

      for (const r of [rResume, rEnd]) {
        if (pointInRect(this.pointer.x, this.pointer.y, r)) {
          drawRoundedRectPath(ctx, r.x + 3, r.y + 3, r.w - 6, r.h - 6, 10);
          ctx.fillStyle = 'rgba(255, 236, 178, 0.14)';
          ctx.fill();
          const out = inflateRect(r, -2, -2);
          drawRoundedRectPath(ctx, out.x, out.y, out.w, out.h, 10);
          ctx.lineWidth = 2;
          ctx.strokeStyle = COL_GOLD_BRIGHT;
          ctx.stroke();
        }
      }
      return;
    }

    const box = { x: 420, y: 250, w: 440, h: 220 };
    drawRoundedRectPath(ctx, box.x, box.y, box.w, box.h, 14);
    ctx.fillStyle = COL_WASHI;
    ctx.fill();
    ctx.lineWidth = 3;
    ctx.strokeStyle = COL_PINE;
    ctx.stroke();

    this._setFont(ctx, 28, true);
    ctx.fillStyle = COL_INK;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    ctx.fillText('遊戲暫停', 640, 282);

    this._drawButton(
      ctx,
      'resume_game',
      { x: 462, y: 368, w: 166, h: 58 },
      '繼 續',
      COL_PINE,
      COL_WASHI,
      COL_PINE,
      22
    );
    this._drawButton(
      ctx,
      'end_match',
      { x: 652, y: 368, w: 166, h: 58 },
      '結 束',
      COL_VERMILION,
      COL_WASHI,
      COL_VERMILION_DARK,
      22
    );
  }

  _drawGameoverModal(ctx) {
    this.uiButtons.clear();
    ctx.fillStyle = 'rgba(36, 28, 18, 0.61)';
    ctx.fillRect(0, 0, WINDOW_W, WINDOW_H);

    const [pCnt] = this.game.counts();
    const won = pCnt === 0;
    const title = won ? '恭喜獲勝！自陣清零！' : '惜敗！敵陣率先清空';
    const st = this.game.stats;
    const avgMs =
      st.reactionMs.length > 0
        ? Math.floor(
            st.reactionMs.reduce((a, b) => a + b, 0) / st.reactionMs.length
          )
        : null;
    const avgStr = avgMs !== null ? `${(avgMs / 1000).toFixed(2)} 秒` : '--';
    const lines = [
      `我方成功搶牌：${st.playerGrabs} 次　｜　對手搶牌：${st.aiGrabs} 次`,
      `我方犯規次數：${st.playerFouls} 次　｜　對手犯規：${st.aiFouls} 次`,
      `平均反應時間：${avgStr}`,
    ];

    const modalImg = won ? this.winModalImg : this.loseModalImg;
    if (modalImg) {
      const mw = 720;
      const mh = 540;
      const mx0 = Math.floor((WINDOW_W - mw) / 2);
      const my0 = Math.floor((WINDOW_H - mh) / 2);
      const cx = WINDOW_W / 2;
      ctx.drawImage(modalImg, mx0, my0, mw, mh);

      this._setFont(ctx, 25, true);
      ctx.fillStyle = COL_INK;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';
      ctx.fillText(title, cx, my0 + 206);

      ctx.strokeStyle = COL_GOLD;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(mx0 + 145, my0 + 252);
      ctx.lineTo(mx0 + mw - 145, my0 + 252);
      ctx.stroke();

      this._setFont(ctx, 16, true);
      ctx.fillStyle = COL_PINE;
      lines.forEach((text, idx) => {
        ctx.fillText(text, cx, my0 + 272 + idx * 34);
      });

      const rReplay = {
        x: mx0 + Math.round(0.2029 * mw),
        y: my0 + Math.round(0.7215 * mh),
        w: Math.round(0.2783 * mw),
        h: Math.round(0.105 * mh),
      };
      const rSetup = {
        x: mx0 + Math.round(0.518 * mw),
        y: my0 + Math.round(0.722 * mh),
        w: Math.round(0.2783 * mw),
        h: Math.round(0.1045 * mh),
      };
      this.uiButtons.set('replay_game', rReplay);
      this.uiButtons.set('back_setup', rSetup);

      for (const r of [rReplay, rSetup]) {
        if (pointInRect(this.pointer.x, this.pointer.y, r)) {
          drawRoundedRectPath(ctx, r.x + 3, r.y + 3, r.w - 6, r.h - 6, 8);
          ctx.fillStyle = 'rgba(255, 236, 178, 0.14)';
          ctx.fill();
          const out = inflateRect(r, -2, -2);
          drawRoundedRectPath(ctx, out.x, out.y, out.w, out.h, 8);
          ctx.lineWidth = 2;
          ctx.strokeStyle = COL_GOLD_BRIGHT;
          ctx.stroke();
        }
      }
      return;
    }

    // 備援勝敗框
    const box = { x: 380, y: 140, w: 520, h: 440 };
    drawRoundedRectPath(ctx, box.x, box.y, box.w, box.h, 14);
    ctx.fillStyle = COL_WASHI;
    ctx.fill();
    ctx.lineWidth = 3;
    ctx.strokeStyle = COL_PINE;
    ctx.stroke();

    this._setFont(ctx, 26, true);
    ctx.fillStyle = COL_INK;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    ctx.fillText(title, 640, 262);
    this._setFont(ctx, 16, true);
    ctx.fillStyle = COL_PINE;
    lines.forEach((text, idx) => ctx.fillText(text, 640, 326 + idx * 38));

    this._drawButton(
      ctx,
      'replay_game',
      { x: 434, y: 490, w: 196, h: 50 },
      '再來一局',
      COL_VERMILION,
      COL_WASHI,
      COL_VERMILION_DARK,
      18
    );
    this._drawButton(
      ctx,
      'back_setup',
      { x: 650, y: 490, w: 196, h: 50 },
      '調整設定',
      COL_WASHI_PANEL,
      COL_PINE,
      COL_PINE,
      18
    );
  }

  _drawRulesModal(ctx) {
    this.uiButtons.clear();
    ctx.fillStyle = 'rgba(36, 28, 18, 0.59)';
    ctx.fillRect(0, 0, WINDOW_W, WINDOW_H);

    const rulesText =
      '1. 勝負條件：先將「自陣」所有卡牌清空至 0 張者獲勝！\n\n' +
      '2. 背牌與排陣：背牌倒數期間點擊自陣兩張牌可互換位置、點空位可移動；' +
      '滑鼠停在或點擊任一張牌，右側會自動出現 2 倍放大鏡。\n\n' +
      '3. 每首限出手 1 次。\n\n' +
      '4. 同陣不罰：若點錯與目標牌「同一陣地」的其他牌，不扣分也不罰牌，但本首無法再次出手。\n\n' +
      '5. 犯規與雙重犯規：點錯另一側牌陣、或空牌誤點皆判犯規（罰受 1 張）；' +
      '一方犯規不中斷本首，若犯規又被攻破將受 2 張雙重罰牌，雙方皆犯規則互相抵銷。\n\n' +
      '6. 手動送牌與收牌擺位：攻破敵陣或對手犯規時，由你選 1 張自陣牌送給對手；' +
      '收到對手送來的牌時，請點擊自陣任一發光空位擺放。';

    if (this.rulesModalImg) {
      const rw = 900;
      const rh = 506;
      const rx0 = Math.floor((WINDOW_W - rw) / 2);
      const ry0 = Math.floor((WINDOW_H - rh) / 2);
      ctx.drawImage(this.rulesModalImg, rx0, ry0, rw, rh);

      const inkDark = 'rgb(36, 26, 16)';
      this._setFont(ctx, 26, true);
      ctx.fillStyle = inkDark;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'top';
      ctx.fillText('規則說明', rx0 + 76, ry0 + 46);

      // 古風方印關閉叉叉
      const closeRect = { x: rx0 + rw - 114, y: ry0 + 44, w: 38, h: 38 };
      this.uiButtons.set('close_rules', closeRect);
      const hovered = pointInRect(this.pointer.x, this.pointer.y, closeRect);
      drawRoundedRectPath(
        ctx,
        closeRect.x,
        closeRect.y,
        closeRect.w,
        closeRect.h,
        7
      );
      ctx.fillStyle = hovered ? 'rgb(156, 58, 44)' : 'rgb(136, 46, 34)';
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = 'rgb(92, 32, 22)';
      ctx.stroke();

      const innerClose = inflateRect(closeRect, -6, -6);
      drawRoundedRectPath(
        ctx,
        innerClose.x,
        innerClose.y,
        innerClose.w,
        innerClose.h,
        4
      );
      ctx.lineWidth = 1;
      ctx.strokeStyle = 'rgb(196, 162, 102)';
      ctx.stroke();

      const cx = closeRect.x + closeRect.w / 2;
      const cy = closeRect.y + closeRect.h / 2;
      const arm = 7;
      ctx.strokeStyle = 'rgb(252, 244, 224)';
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(cx - arm, cy - arm);
      ctx.lineTo(cx + arm, cy + arm);
      ctx.moveTo(cx + arm, cy - arm);
      ctx.lineTo(cx - arm, cy + arm);
      ctx.stroke();

      ctx.strokeStyle = 'rgb(112, 86, 56)';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(rx0 + 76, ry0 + 96);
      ctx.lineTo(rx0 + rw - 76, ry0 + 96);
      ctx.stroke();

      ctx.strokeStyle = 'rgb(186, 152, 98)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(rx0 + 76, ry0 + 100);
      ctx.lineTo(rx0 + rw - 76, ry0 + 100);
      ctx.stroke();

      this._drawWrappedText(
        ctx,
        rulesText,
        { x: rx0 + 76, y: ry0 + 118, w: rw - 152, h: rh - 160 },
        15,
        inkDark,
        false,
        5
      );
      return;
    }

    // 備援規則框
    const box = { x: 270, y: 110, w: 740, h: 500 };
    drawRoundedRectPath(ctx, box.x, box.y, box.w, box.h, 14);
    ctx.fillStyle = COL_WASHI;
    ctx.fill();
    ctx.lineWidth = 3;
    ctx.strokeStyle = COL_PINE;
    ctx.stroke();

    this._setFont(ctx, 24, true);
    ctx.fillStyle = COL_PINE;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    ctx.fillText('規則說明', 304, 134);

    const closeRect = { x: 944, y: 130, w: 38, h: 38 };
    this._drawButton(ctx, 'close_rules', closeRect, '✕', COL_VERMILION, COL_WASHI, COL_VERMILION_DARK, 18);
    this._drawWrappedText(ctx, rulesText, { x: 304, y: 186, w: 672, h: 390 }, 16, COL_INK, false, 5);
  }

  _drawUnmeisenBanner(ctx) {
    const bandY = WINDOW_H / 2 - 48;
    ctx.fillStyle = 'rgba(16, 14, 12, 0.74)';
    ctx.fillRect(0, bandY, WINDOW_W, 96);
    ctx.strokeStyle = COL_GOLD;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(0, bandY);
    ctx.lineTo(WINDOW_W, bandY);
    ctx.moveTo(0, bandY + 96);
    ctx.lineTo(WINDOW_W, bandY + 96);
    ctx.stroke();

    this._setFont(ctx, 46, true);
    ctx.fillStyle = 'rgb(252, 238, 196)';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('一 決 勝 負', WINDOW_W / 2, WINDOW_H / 2);
  }

  // --- 九宮格雕花框（9-slice 無變形疊色，與桌面版視覺一致） ---

  _drawAntiqueFrame(ctx, rect, theme = 'pine', alpha = 215) {
    const key = `${rect.w}_${rect.h}_${theme}_${alpha}`;
    let cached = this.frameCache.get(key);

    if (!cached) {
      const pad = 6;
      const scale = 2;
      const cw = (rect.w + pad * 2) * scale;
      const ch = (rect.h + pad * 2) * scale;
      const off = document.createElement('canvas');
      off.width = cw;
      off.height = ch;
      const octx = off.getContext('2d');

      const x0 = pad * scale;
      const y0 = pad * scale;
      const bw = rect.w * scale;
      const bh = rect.h * scale;

      if (this.panelFrameImg) {
        // 1. 溫潤底陰影與半透明宣紙底
        drawRoundedRectPath(octx, x0 + 4, y0 + 6, bw, bh, 4);
        octx.fillStyle = 'rgba(48, 36, 20, 0.13)';
        octx.fill();

        drawRoundedRectPath(octx, x0 + 2, y0 + 2, bw - 4, bh - 4, 2);
        octx.fillStyle = `rgba(252, 247, 234, ${(alpha / 255).toFixed(3)})`;
        octx.fill();

        // 2. 九宮格切分 panel_frame.png
        const src = this.panelFrameImg;
        const srcW = src.naturalWidth || src.width;
        const srcH = src.naturalHeight || src.height;
        const csSrc = Math.min(Math.floor(srcW / 3), Math.floor(srcH / 3));
        const csDst = Math.min(Math.floor(Math.min(bw, bh) * 0.34), 92);
        const midSrcW = srcW - csSrc * 2;
        const midSrcH = srcH - csSrc * 2;
        const midDstW = Math.max(2, bw - csDst * 2);
        const midDstH = Math.max(2, bh - csDst * 2);

        const frameCanvas = document.createElement('canvas');
        frameCanvas.width = bw;
        frameCanvas.height = bh;
        const fctx = frameCanvas.getContext('2d');
        fctx.imageSmoothingEnabled = true;
        fctx.imageSmoothingQuality = 'high';

        const slices = [
          // 四角
          [0, 0, csSrc, csSrc, 0, 0, csDst, csDst],
          [srcW - csSrc, 0, csSrc, csSrc, bw - csDst, 0, csDst, csDst],
          [0, srcH - csSrc, csSrc, csSrc, 0, bh - csDst, csDst, csDst],
          [srcW - csSrc, srcH - csSrc, csSrc, csSrc, bw - csDst, bh - csDst, csDst, csDst],
          // 四直邊
          [csSrc, 0, midSrcW, csSrc, csDst, 0, midDstW, csDst],
          [csSrc, srcH - csSrc, midSrcW, csSrc, csDst, bh - csDst, midDstW, csDst],
          [0, csSrc, csSrc, midSrcH, 0, csDst, csDst, midDstH],
          [srcW - csSrc, csSrc, csSrc, midSrcH, bw - csDst, csDst, csDst, midDstH],
        ];
        for (const [sx, sy, sw, sh, dx, dy, dw, dh] of slices) {
          fctx.drawImage(src, sx, sy, sw, sh, dx, dy, dw, dh);
        }

        // 3. 保留抗鋸齒 alpha，純色疊染為朱紅或松綠
        fctx.globalCompositeOperation = 'source-in';
        fctx.fillStyle =
          theme === 'vermilion' ? 'rgb(162, 42, 34)' : 'rgb(34, 82, 58)';
        fctx.fillRect(0, 0, bw, bh);

        octx.drawImage(frameCanvas, x0, y0);
      } else {
        // 程式備援回紋框
        drawRoundedRectPath(octx, x0, y0, bw, bh, 8);
        octx.fillStyle = `rgba(252, 246, 232, ${(alpha / 255).toFixed(3)})`;
        octx.fill();
        octx.lineWidth = 4;
        octx.strokeStyle =
          theme === 'vermilion' ? 'rgb(148, 42, 32)' : 'rgb(36, 74, 56)';
        octx.stroke();
      }

      if (this.frameCache.size > 40) this.frameCache.clear();
      this.frameCache.set(key, off);
      cached = off;
    }

    ctx.drawImage(cached, rect.x - 6, rect.y - 6, rect.w + 12, rect.h + 12);
  }

  // --- 文字與按鈕小工具 ---

  _setFont(ctx, size, bold = false) {
    ctx.font = `${bold ? 700 : 400} ${size}px ${FONT_FAMILY}`;
  }

  _measureTextWidth(ctx, text, size, bold = false) {
    this._setFont(ctx, size, bold);
    return ctx.measureText(text).width;
  }

  _drawButton(ctx, btnId, r, text, bg, fg, border, fontSize = 15) {
    this.uiButtons.set(btnId, r);
    const hovered = pointInRect(this.pointer.x, this.pointer.y, r);
    drawRoundedRectPath(ctx, r.x, r.y, r.w, r.h, 8);
    ctx.fillStyle = bg;
    ctx.fill();
    if (hovered) {
      ctx.fillStyle = 'rgba(255, 255, 255, 0.12)';
      ctx.fill();
    }
    ctx.lineWidth = 2;
    ctx.strokeStyle = border;
    ctx.stroke();

    this._setFont(ctx, fontSize, true);
    ctx.fillStyle = fg;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, r.x + r.w / 2, r.y + r.h / 2 + 1);
  }

  _formatPoemLines(...parts) {
    const lines = [];
    for (const part of parts) {
      if (!part) continue;
      const text = part.replace(/，/g, '，\n').replace(/。/g, '。\n');
      for (const rawSeg of text.split('\n')) {
        const seg = rawSeg.trim();
        if (seg) lines.push(seg);
      }
    }
    return lines.join('\n');
  }

  _drawWrappedText(ctx, text, rect, size, color, bold = false, lineGap = 5) {
    this._setFont(ctx, size, bold);
    ctx.fillStyle = color;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';

    const lineH = Math.round(size * 1.32) + lineGap;
    let y = rect.y;

    for (const paragraph of text.split('\n')) {
      if (!paragraph) {
        y += Math.floor(lineH / 2);
        continue;
      }
      let buf = '';
      for (const ch of paragraph) {
        if (buf && ctx.measureText(buf + ch).width > rect.w) {
          ctx.fillText(buf, rect.x, y);
          y += lineH;
          buf = ch;
        } else {
          buf += ch;
        }
      }
      if (buf) {
        ctx.fillText(buf, rect.x, y);
        y += lineH;
      }
    }
    return y;
  }
}
