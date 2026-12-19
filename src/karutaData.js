/**
 * karutaData.js — 競技唐詩花牌：資料結構、JSON 載入與 2D 物理動畫
 * 1:1 移植自 python_karuta/karuta_data.py
 */

// 棋盤與卡牌尺寸常數（精準對齊 board_ui 1280x720 的 24 格卡槽）
export const WINDOW_W = 1280;
export const WINDOW_H = 720;

export const CARD_W = 104;
export const CARD_H = 142;

export const ROWS_PER_SIDE = 2; // 敵我各 2 排（共 4 排）
export const COLS_PER_SIDE = 6; // 每排 6 欄（共 24 格）

export const TATAMI_LEFT = 106;
export const TATAMI_TOP = 72;
export const TATAMI_W = 740;
export const TATAMI_H = 620;
export const CENTER_Y = 381;

export class Card {
  constructor(poem, owner, slot, enemyUpsideDown = true) {
    this.id = poem.id;
    this.poem = poem;
    this.owner = owner;
    this.slot = slot;

    this.x = slot.cx;
    this.y = slot.cy;
    this.angle = owner === 'ai' && enemyUpsideDown ? 180.0 : 0.0;

    // 2D 物理狀態（拍飛滑行與綠背/白面翻轉）
    this.vx = 0.0;
    this.vy = 0.0;
    this.vAngle = 0.0;
    this.flipPhase = 0.0; // cos(flipPhase) >= 0 顯示正面，否則顯示牌背
    this.flipSpeed = 0.0;

    // 狀態與補間動畫
    this.mode = 'idle'; // 'idle' | 'physics' | 'tween' | 'removed'
    this.highlight = null; // null | 'selected' | 'sendable' | 'target' | 'foul'
    this._tween = null;
  }

  containsPoint(px, py, pad = 0.0) {
    if (this.mode === 'removed') return false;
    const halfW = CARD_W / 2 + pad;
    const halfH = CARD_H / 2 + pad;
    return (
      px >= this.x - halfW &&
      px <= this.x + halfW &&
      py >= this.y - halfH &&
      py <= this.y + halfH
    );
  }

  launchPhysics(dirX, dirY, power = 1.0, isTarget = false) {
    if (this.mode === 'removed') return;
    this.mode = 'physics';
    this._tween = null;

    let dx = dirX;
    let dy = dirY;
    let length = Math.hypot(dx, dy);
    if (length < 1e-4) {
      dx = 0.7;
      dy = -0.7;
      length = 1.0;
    }
    const nx = dx / length;
    const ny = dy / length;

    const spread = (Math.random() * 2 - 1) * 0.28;
    const cosS = Math.cos(spread);
    const sinS = Math.sin(spread);
    const rx = nx * cosS - ny * sinS;
    const ry = nx * sinS + ny * cosS;

    const clampedPower = Math.max(0.85, Math.min(1.8, power));
    const speed = (isTarget ? 520.0 : 380.0) * clampedPower;
    this.vx = rx * speed;
    this.vy = ry * speed;
    const spinSign = Math.random() < 0.5 ? -1 : 1;
    this.vAngle = spinSign * (220.0 + Math.random() * 200.0);
    this.flipSpeed = (10.0 + Math.random() * 6.0) * (isTarget ? 1.25 : 1.0);
  }

  startTween(targetX, targetY, targetAngle, duration = 0.36, onDone = null) {
    this.mode = 'tween';
    this.vx = 0.0;
    this.vy = 0.0;
    this.vAngle = 0.0;
    this.flipSpeed = 0.0;
    this.flipPhase = 0.0;
    this._tween = {
      elapsed: 0.0,
      duration: Math.max(0.05, duration),
      sx: this.x,
      sy: this.y,
      sa: this.angle,
      tx: targetX,
      ty: targetY,
      ta: targetAngle,
      onDone,
    };
  }

  update(dt) {
    if (this.mode === 'physics') {
      this.x += this.vx * dt;
      this.y += this.vy * dt;
      this.angle = (((this.angle + this.vAngle * dt) % 360.0) + 360.0) % 360.0;
      this.flipPhase += this.flipSpeed * dt;

      const damping = Math.pow(0.91, dt * 60.0);
      this.vx *= damping;
      this.vy *= damping;
      this.vAngle *= damping;
      this.flipSpeed *= damping;

      if (Math.hypot(this.vx, this.vy) < 18.0) {
        this.vx = 0.0;
        this.vy = 0.0;
        this.vAngle = 0.0;
        this.flipSpeed = 0.0;
      }
    } else if (this.mode === 'tween' && this._tween !== null) {
      const tw = this._tween;
      tw.elapsed += dt;
      const u = Math.min(1.0, tw.elapsed / tw.duration);
      const ease = 1.0 - Math.pow(1.0 - u, 3);
      const arcLift = Math.sin(u * Math.PI) * 28.0;

      this.x = tw.sx + (tw.tx - tw.sx) * ease;
      this.y = tw.sy + (tw.ty - tw.sy) * ease - arcLift;
      this.angle = tw.sa + (tw.ta - tw.sa) * ease;

      if (u >= 1.0) {
        this.x = tw.tx;
        this.y = tw.ty;
        this.angle = tw.ta;
        this.mode = 'idle';
        const cb = tw.onDone;
        this._tween = null;
        if (cb) cb();
      }
    }
  }
}

export function buildBoardSlots() {
  const slots = [];
  const colCenters = [171, 293, 415, 537, 659, 781];
  const rowCenters = {
    ai: { 0: 303, 1: 153 },
    player: { 0: 462, 1: 612 },
  };

  for (const owner of ['player', 'ai']) {
    for (let row = 0; row < ROWS_PER_SIDE; row++) {
      const cy = rowCenters[owner][row];
      for (let col = 0; col < COLS_PER_SIDE; col++) {
        const cx = colCenters[col];
        slots.push({
          id: `${owner}_${row}_${col}`,
          owner,
          row,
          col,
          cx,
          cy,
        });
      }
    }
  }
  return slots;
}

export async function loadPoemsDataset() {
  // 同時相容 Vite/GitHub Actions (./data/poems.json) 與 GitHub Pages 直接部署 main 分支 (./public/data/poems.json)
  let assetBase = '.';
  let res = await fetch('./data/poems.json');
  if (!res.ok) {
    const fallbackRes = await fetch('./public/data/poems.json');
    if (fallbackRes.ok) {
      assetBase = './public';
      res = fallbackRes;
    } else {
      throw new Error(`無法載入題庫 poems.json (${res.status})`);
    }
  }
  const raw = await res.json();

  const introRaw = raw.introPoem;
  const introPoem = {
    id: introRaw.id,
    title: introRaw.title,
    author: introRaw.author,
    poemType: '序詩',
    upper: introRaw.upper,
    lower: introRaw.lower,
    lowerLines: introRaw.lowerLines,
    kimariji: '序詩',
    kimarijiMs: 1000,
    meaning: '開賽序詩，供選手適應讀手語速與節奏（不計分）。',
    audio: `${assetBase}/${introRaw.audio}`,
  };

  const poems = raw.poems.map((item) => ({
    id: item.id,
    title: item.title,
    author: item.author,
    poemType: item.type,
    upper: item.upper,
    lower: item.lower,
    lowerLines: item.lowerLines,
    kimariji: item.kimariji,
    kimarijiMs: item.kimarijiMs,
    meaning: item.meaning,
    audio: `${assetBase}/${item.audio}`,
  }));

  return { assetBase, introPoem, poems };
}
