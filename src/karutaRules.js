/**
 * karutaRules.js — 競技唐詩花牌：有限狀態機、AI 對手與純點擊正式賽場規則
 * 1:1 移植自 python_karuta/karuta_rules.py
 */
import {
  CARD_H,
  CARD_W,
  CENTER_Y,
  TATAMI_LEFT,
  TATAMI_W,
  Card,
  buildBoardSlots,
} from './karutaData.js';

export const GameState = Object.freeze({
  SETUP: 'SETUP',
  MEMORIZE: 'MEMORIZE',
  INTRO_POEM: 'INTRO_POEM',
  COMPETING: 'COMPETING',
  SEND_CARD: 'SEND_CARD',
  PLACE_RECEIVED: 'PLACE_RECEIVED',
  ROUND_SUMMARY: 'ROUND_SUMMARY',
  GAME_OVER: 'GAME_OVER',
});

export const DIFFICULTY_PRESETS = Object.freeze({
  beginner: {
    label: '簡易 (提示上句+首字)',
    showLowerHint: true,
    showUpper: true,
    aiMinS: 5.8,
    aiMaxS: 6.4,
    aiFoulRate: 0.18,
  },
  intermediate: {
    label: '中等 (提示上句)',
    showLowerHint: false,
    showUpper: true,
    aiMinS: 2.4,
    aiMaxS: 3.4,
    aiFoulRate: 0.10,
  },
  master: {
    label: '困難 (無提示)',
    showLowerHint: false,
    showUpper: false,
    aiMinS: 0.9,
    aiMaxS: 1.6,
    aiFoulRate: 0.05,
  },
});

function nowSec() {
  return performance.now() / 1000.0;
}

function shuffleInPlace(arr) {
  for (let i = arr.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [arr[i], arr[j]] = [arr[j], arr[i]];
  }
  return arr;
}

function randomChoice(arr) {
  return arr[Math.floor(Math.random() * arr.length)];
}

function randomUniform(min, max) {
  return min + Math.random() * (max - min);
}

export class KarutaGame {
  constructor({
    introPoem,
    allPoems,
    onPlayAudio,
    onStopAudio,
    onSfx,
    onStrike,
  }) {
    this.introPoem = introPoem;
    this.allPoems = allPoems;
    this.onPlayAudio = onPlayAudio;
    this.onStopAudio = onStopAudio;
    this.onSfx = onSfx;
    this.onStrike = onStrike || (() => {});

    this.slots = buildBoardSlots();
    this.cards = [];
    this.state = GameState.SETUP;

    // 對局設定（預設 4 vs 4，最高 6 vs 6）
    this.difficulty = 'intermediate';
    this.cardsPerSide = 4;
    this.memorizeSec = 30;
    this.enemyUpsideDown = false;
    this.aiFormationName = '雙翼標準陣';

    // 執行期狀態變數
    this.playlist = [];
    this.playlistIdx = 0;
    this.roundNum = 0;
    this.currentPoem = null;
    this.targetCard = null;

    // 計時與每首限出手一次＋雙重犯規控制
    this.stateTimer = 0.0;
    this.memoRemaining = 30.0;
    this.roundStartT = 0.0;
    this.readingStarted = false;
    this.playerStruckThisRound = false;
    this.aiActedThisRound = false;
    this.playerFouledThisRound = false;
    this.aiFouledThisRound = false;
    this.aiFireT = null;
    this.aiWillFoul = false;
    this.roundTimeoutT = null;

    // 互動選取與送收牌狀態
    this.selectedMemoCard = null;
    this.holdingCard = null;
    this.pendingSummary = null;
    this.pendingSendCount = 0;
    this.pendingReceiveCount = 0;
    this._transferInFlight = false;
    this.summaryInfo = null;
    this.unmeisenShown = false;
    this.unmeisenBannerTimer = 0.0;

    // 結算時間與 Toast
    this.summaryDurationS = 10.0;
    this.toastMsg = '';
    this.toastTimer = 0.0;

    // 戰績統計
    this.stats = {
      playerGrabs: 0,
      aiGrabs: 0,
      playerFouls: 0,
      aiFouls: 0,
      reactionMs: [],
    };
  }

  activeCards(owner = null) {
    return this.cards.filter(
      (c) => c.mode !== 'removed' && (owner === null || c.owner === owner)
    );
  }

  counts() {
    return [this.activeCards('player').length, this.activeCards('ai').length];
  }

  emptySlots(owner) {
    const occupiedIds = new Set(
      this.cards
        .filter((c) => c.mode !== 'removed' && c.slot !== null)
        .map((c) => c.slot.id)
    );
    return this.slots.filter((s) => s.owner === owner && !occupiedIds.has(s.id));
  }

  getSlot(owner, row, col) {
    const slot = this.slots.find(
      (s) => s.owner === owner && s.row === row && s.col === col
    );
    if (!slot) throw new Error(`Slot not found: ${owner} ${row} ${col}`);
    return slot;
  }

  showToast(msg, duration = 2.4) {
    this.toastMsg = msg;
    this.toastTimer = duration;
  }

  clearHighlights() {
    for (const c of this.cards) {
      c.highlight = null;
    }
  }

  setEnemyUpsideDown(upsideDown) {
    this.enemyUpsideDown = upsideDown;
    for (const c of this.activeCards('ai')) {
      if (c.mode === 'idle') {
        c.angle = upsideDown ? 180.0 : 0.0;
      }
    }
  }

  // --- 1. 開局洗牌與發牌 ---

  startMatch() {
    this.onStopAudio();
    this.cards = [];
    this.roundNum = 0;
    this.selectedMemoCard = null;
    this.holdingCard = null;
    this.pendingSummary = null;
    this.summaryInfo = null;
    this.unmeisenShown = false;
    this.unmeisenBannerTimer = 0.0;
    this.stats = {
      playerGrabs: 0,
      aiGrabs: 0,
      playerFouls: 0,
      aiFouls: 0,
      reactionMs: [],
    };

    const deck = shuffleInPlace([...this.allPoems]);
    const n = Math.min(this.cardsPerSide, Math.floor(deck.length / 2));

    const playerPoems = deck.slice(0, n);
    const aiPoems = deck.slice(n, n * 2);
    const deadPoems = deck.slice(n * 2, n * 4);

    this.playlist = shuffleInPlace([...playerPoems, ...aiPoems, ...deadPoems]);
    this.playlistIdx = 0;

    this._dealSide('player', playerPoems);
    this._dealSide('ai', aiPoems);

    this.memoRemaining = Math.max(5, Math.min(900, this.memorizeSec));
    this.state = GameState.MEMORIZE;
    this.showToast('背牌開始：滑鼠移到牌上或點擊可看放大鏡，點自陣兩張牌可互換！');
  }

  _dealSide(owner, poems) {
    let coords;
    if (owner === 'player') {
      coords = [
        [1, 0], [1, 1], [1, 4], [1, 5], [1, 2], [1, 3],
        [0, 0], [0, 5], [0, 1], [0, 4], [0, 2], [0, 3],
      ];
    } else {
      const all12 = [];
      for (let r = 0; r < 2; r++) {
        for (let c = 0; c < 6; c++) all12.push([r, c]);
      }
      const randomLayout = shuffleInPlace([...all12]);
      const formations = [
        [
          '雙翼標準陣',
          [
            [1, 0], [1, 1], [1, 4], [1, 5], [0, 0], [0, 5],
            [0, 1], [0, 4], [1, 2], [1, 3], [0, 2], [0, 3],
          ],
        ],
        [
          '前壓速攻陣',
          [
            [0, 0], [0, 1], [0, 2], [0, 3], [0, 4], [0, 5],
            [1, 0], [1, 5], [1, 1], [1, 4], [1, 2], [1, 3],
          ],
        ],
        [
          '後守穩健陣',
          [
            [1, 0], [1, 1], [1, 2], [1, 3], [1, 4], [1, 5],
            [0, 0], [0, 5], [0, 1], [0, 4], [0, 2], [0, 3],
          ],
        ],
        ['隨機奇襲陣', randomLayout],
      ];
      const [name, picked] = randomChoice(formations);
      this.aiFormationName = name;
      coords = picked;
    }

    poems.forEach((poem, idx) => {
      const [row, col] = coords[idx];
      const slot = this.getSlot(owner, row, col);
      this.cards.push(new Card(poem, owner, slot, this.enemyUpsideDown));
    });
  }

  // --- 2. 階段轉移 ---

  skipMemorize() {
    if (this.state !== GameState.MEMORIZE) return;
    this.selectedMemoCard = null;
    this.clearHighlights();
    this._enterIntroPoem();
  }

  _enterIntroPoem() {
    this.state = GameState.INTRO_POEM;
    this.stateTimer = 0.0;
    this.onSfx('clapper');
    this.onPlayAudio(this.introPoem);
  }

  skipIntro() {
    if (this.state !== GameState.INTRO_POEM) return;
    this.onStopAudio();
    this.startNextRound();
  }

  startNextRound() {
    this.clearHighlights();
    this._tidyScatteredCards();

    if (this._checkVictory()) return;

    const [pCnt, aCnt] = this.counts();
    if (pCnt === 1 && aCnt === 1 && !this.unmeisenShown) {
      this.unmeisenShown = true;
      this.unmeisenBannerTimer = 2.4;
      this.onSfx('taiko');
    }

    if (this.playlistIdx >= this.playlist.length) {
      const remPoems = this.activeCards().map((c) => c.poem);
      const remIds = new Set(remPoems.map((p) => p.id));
      const deadExtra = shuffleInPlace(
        this.allPoems.filter((p) => !remIds.has(p.id))
      );
      this.playlist = shuffleInPlace([...remPoems, ...deadExtra.slice(0, 2)]);
      this.playlistIdx = 0;
    }

    this.currentPoem = this.playlist[this.playlistIdx];
    this.playlistIdx += 1;
    this.roundNum += 1;

    this.targetCard =
      this.activeCards().find((c) => c.id === this.currentPoem.id) || null;
    this.state = GameState.COMPETING;
    this.stateTimer = 0.0;
    this.readingStarted = false;
    this.playerStruckThisRound = false;
    this.aiActedThisRound = false;
    this.playerFouledThisRound = false;
    this.aiFouledThisRound = false;
    this.pendingSendCount = 0;
    this.pendingReceiveCount = 0;
    this._transferInFlight = false;
    this.aiFireT = null;
    this.roundTimeoutT = null;
  }

  _beginReading() {
    this.readingStarted = true;
    this.roundStartT = nowSec();
    this.onPlayAudio(this.currentPoem);

    const preset = DIFFICULTY_PRESETS[this.difficulty];
    const aiDelayS = randomUniform(preset.aiMinS, preset.aiMaxS);

    if (this.targetCard === null) {
      this.aiWillFoul = Math.random() < preset.aiFoulRate;
      this.aiFireT = this.aiWillFoul
        ? this.roundStartT + Math.min(aiDelayS, 5.5)
        : null;
      this.roundTimeoutT = null;
    } else {
      this.aiWillFoul = Math.random() < preset.aiFoulRate;
      this.aiFireT = this.roundStartT + aiDelayS;
      this.roundTimeoutT = null;
    }
  }

  _tidyScatteredCards() {
    for (const c of this.activeCards()) {
      if (c.slot && c.mode === 'physics') {
        const targetAngle =
          c.owner === 'ai' && this.enemyUpsideDown ? 180.0 : 0.0;
        c.startTween(c.slot.cx, c.slot.cy, targetAngle, 0.36);
      }
    }
  }

  // --- 3. 每幀更新 ---

  shiftTimersAfterPause(pausedSec) {
    if (pausedSec <= 0) return;
    if (this.readingStarted) this.roundStartT += pausedSec;
    if (this.aiFireT !== null) this.aiFireT += pausedSec;
    if (this.roundTimeoutT !== null) this.roundTimeoutT += pausedSec;
  }

  update(dt, audioBusy) {
    for (const c of this.cards) {
      c.update(dt);
    }

    if (this.toastTimer > 0) {
      this.toastTimer = Math.max(0.0, this.toastTimer - dt);
    }
    if (this.unmeisenBannerTimer > 0) {
      this.unmeisenBannerTimer = Math.max(0.0, this.unmeisenBannerTimer - dt);
    }

    if (this.state === GameState.MEMORIZE) {
      this.memoRemaining -= dt;
      if (this.memoRemaining <= 0) {
        this.skipMemorize();
      }
    } else if (this.state === GameState.INTRO_POEM) {
      this.stateTimer += dt;
      if (this.stateTimer > 1.2 && !audioBusy) {
        this.startNextRound();
      }
    } else if (this.state === GameState.COMPETING) {
      this.stateTimer += dt;
      if (!this.readingStarted) {
        if (this.stateTimer >= 0.5) {
          this._beginReading();
        }
        return;
      }

      const now = nowSec();
      if (this.aiFireT !== null && now >= this.aiFireT) {
        this.aiFireT = null;
        this._executeAiAction();
        return;
      }

      if (this.targetCard === null || this.aiFouledThisRound) {
        if (
          this.roundTimeoutT === null &&
          !audioBusy &&
          now - this.roundStartT >= 1.0
        ) {
          this.roundTimeoutT = Math.max(now + 3.0, this.roundStartT + 6.5);
        }
      }

      if (this.roundTimeoutT !== null && now >= this.roundTimeoutT) {
        this.roundTimeoutT = null;
        this._resolveRoundTimeout();
      }
    } else if (this.state === GameState.ROUND_SUMMARY) {
      this.stateTimer += dt;
      if (this.stateTimer >= this.summaryDurationS) {
        this.startNextRound();
      }
    }
  }

  // --- 4. 玩家點擊分派 ---

  handleClick(px, py) {
    const hitCard = this._cardAt(px, py);
    const hitSlot = this._slotAt(px, py);

    if (this.state === GameState.MEMORIZE) {
      this._onMemorizeClick(hitCard, hitSlot);
    } else if (this.state === GameState.SEND_CARD) {
      this._onSendCardClick(hitCard);
    } else if (this.state === GameState.PLACE_RECEIVED) {
      this._onPlaceReceivedClick(hitSlot);
    } else if (this.state === GameState.ROUND_SUMMARY) {
      this.startNextRound();
    } else if (this.state === GameState.COMPETING && this.readingStarted) {
      if (!hitCard) return;
      if (this.playerStruckThisRound) {
        this.showToast('本首已出手過一次，等待對手動作判定！');
        return;
      }
      this.onSfx('slap');
      const dx = px >= TATAMI_LEFT + TATAMI_W / 2 ? 1.0 : -1.0;
      this._judgePlayerClick(hitCard, dx, -0.8);
    }
  }

  // --- 5. 正式規則裁判 ---

  _resolveMutualFoul() {
    this.onStopAudio();
    this.aiFireT = null;
    this.roundTimeoutT = null;
    this._enterSummary({
      badge: '雙方犯規',
      kind: 'neutral',
      title: '雙方犯規・互相抵銷！',
      detail: '本首你與對手皆誤觸犯規，依正式規則互相抵銷，雙方皆無須送牌。',
      poem: this.currentPoem,
    });
  }

  _resolveRoundTimeout() {
    this.onStopAudio();
    this.aiFireT = null;
    if (this.playerFouledThisRound && this.aiFouledThisRound) {
      this._resolveMutualFoul();
    } else if (this.playerFouledThisRound) {
      const badge = this.targetCard === null ? '空牌犯規' : '跨陣犯規';
      const detail =
        this.targetCard === null
          ? '本首為未上場的空牌，你誤觸犯規而對手忍住未點，須承受 1 張罰牌！'
          : '你跨陣誤觸犯規，須承受對手送來的 1 張罰牌！';
      this._beginReceiveFromAi(
        {
          badge,
          kind: 'foul',
          title: `${badge}（罰受 1 張）`,
          detail,
          poem: this.currentPoem,
        },
        1
      );
    } else if (this.aiFouledThisRound) {
      const detail =
        this.targetCard === null
          ? '本首為空牌，對手誤觸犯規！你已挑選 1 張自陣牌送給對手。'
          : '對手先誤觸犯規！你已挑選 1 張自陣牌送給對手。';
      this._beginSendToAi(
        {
          badge: '敵方犯規',
          kind: 'win',
          title: '對手誤觸犯規！',
          detail,
          poem: this.currentPoem,
        },
        1
      );
    } else {
      this._enterSummary({
        badge: '空牌通過',
        kind: 'neutral',
        title: '空牌安全通過',
        detail: '本首詩不在場上，雙方皆未誤觸，進入下一首。',
        poem: this.currentPoem,
      });
    }
  }

  _judgePlayerClick(clicked, dx, dy) {
    this.playerStruckThisRound = true;
    const now = nowSec();
    const reactionMs = Math.max(0, Math.floor((now - this.roundStartT) * 1000));

    const sx = clicked.x;
    const sy = clicked.y;
    const isTarget = this.targetCard !== null && clicked.id === this.targetCard.id;
    clicked.launchPhysics(dx, dy, 1.15, isTarget);

    // 規則 1：空牌誤觸犯規
    if (this.targetCard === null) {
      this.playerFouledThisRound = true;
      this.onStrike('player', sx, sy, 'foul');
      this.onSfx('foul');
      this.stats.playerFouls += 1;
      clicked.highlight = 'foul';
      if (this.aiFouledThisRound) {
        this._resolveMutualFoul();
        return;
      }
      if (this.aiFireT !== null) {
        this.aiFireT = Math.min(this.aiFireT, now + 1.2);
      } else {
        this.roundTimeoutT =
          this.roundTimeoutT !== null
            ? Math.min(this.roundTimeoutT, now + 1.5)
            : now + 1.5;
      }
      return;
    }

    const targetOwner = this.targetCard.owner;

    // 規則 2：精準點中目標牌
    if (isTarget) {
      if (
        !this.aiActedThisRound &&
        this.aiFireT !== null &&
        !this.aiWillFoul &&
        targetOwner === 'ai' &&
        Math.abs(now - this.aiFireT) <= 0.09
      ) {
        this._executeAiGrab(true);
        return;
      }

      this.onStrike('player', sx, sy, 'hit');
      this.onStopAudio();
      this.onSfx('success');
      this.stats.playerGrabs += 1;
      this.stats.reactionMs.push(reactionMs);
      this.aiFireT = null;
      this.roundTimeoutT = null;
      this._removeCard(this.targetCard);

      const sendN =
        (targetOwner === 'ai' ? 1 : 0) + (this.aiFouledThisRound ? 1 : 0);
      const secStr = (reactionMs / 1000).toFixed(2);

      if (sendN === 0) {
        this._enterSummary({
          badge: '自陣守備',
          kind: 'win',
          title: `搶牌成功！（自陣守備・${secStr} 秒）`,
          detail: '成功守住自陣卡牌，自陣張數 -1，無須送牌。',
          poem: this.currentPoem,
        });
      } else if (sendN === 2) {
        this._beginSendToAi(
          {
            badge: '雙重罰牌',
            kind: 'win',
            title: `雙重罰牌！突破＋對手犯規（${secStr} 秒）`,
            detail:
              '對手犯規且你攻破敵陣！依正式規則一次送出 2 張自陣牌給對手！',
            poem: this.currentPoem,
          },
          2
        );
      } else if (this.aiFouledThisRound) {
        this._beginSendToAi(
          {
            badge: '守備＋罰牌',
            kind: 'win',
            title: `自陣守備＋對手犯規！（${secStr} 秒）`,
            detail:
              '守住自陣牌（-1）並因對手犯規再送出 1 張自陣牌，共減少 2 張！',
            poem: this.currentPoem,
          },
          1
        );
      } else {
        this._beginSendToAi(
          {
            badge: '敵陣突破',
            kind: 'win',
            title: `突破敵陣成功！（${secStr} 秒）`,
            detail: '攻下敵陣卡牌！已送出 1 張自陣牌給對手，自陣張數 -1。',
            poem: this.currentPoem,
          },
          1
        );
      }
      return;
    }

    // 規則 3：跨陣誤觸犯規
    if (clicked.owner !== targetOwner) {
      this.playerFouledThisRound = true;
      this.onStrike('player', sx, sy, 'foul');
      this.onSfx('foul');
      this.stats.playerFouls += 1;
      clicked.highlight = 'foul';
      if (this.aiFouledThisRound) {
        this._resolveMutualFoul();
        return;
      }
      if (!this.aiActedThisRound && this.aiFireT !== null) {
        this.aiFireT = Math.min(this.aiFireT, now + 1.25);
      } else {
        this._resolveRoundTimeout();
      }
      return;
    }

    // 規則 4：同陣不罰
    this.onStrike('player', sx, sy, 'miss');
    if (this.aiFouledThisRound) {
      this._resolveRoundTimeout();
      return;
    }
    if (this.aiFireT !== null) {
      this.aiFireT = Math.min(this.aiFireT, now + 1.1);
    }
  }

  // --- 6. AI 對手動作 ---

  _executeAiAction() {
    if (this.state !== GameState.COMPETING) return;
    this.aiActedThisRound = true;
    if (this.aiWillFoul) {
      this._executeAiFoul();
    } else if (this.targetCard !== null) {
      this._executeAiGrab(false);
    }
  }

  _executeAiGrab(byTieBreaker = false) {
    if (this.targetCard === null || this.targetCard.mode === 'removed') return;
    this.aiActedThisRound = true;
    this.onStopAudio();
    this.onSfx('slap');
    this.stats.aiGrabs += 1;
    this.roundTimeoutT = null;

    const card = this.targetCard;
    const owner = card.owner;
    this.onStrike('ai', card.x, card.y, 'hit');
    card.launchPhysics(
      card.x >= TATAMI_LEFT + TATAMI_W / 2 ? 0.7 : -0.7,
      0.85,
      1.2,
      true
    );
    this._removeCard(card);

    const tieNote = byTieBreaker
      ? '（同時觸碰，依正式規則「自陣優先」判敵方得牌）'
      : '';
    const recvN =
      (owner === 'player' ? 1 : 0) + (this.playerFouledThisRound ? 1 : 0);

    if (recvN === 0) {
      this._enterSummary({
        badge: '敵方得牌',
        kind: 'foul',
        title: '對手搶先守住敵陣',
        detail: `對手拍下敵陣目標牌，敵陣張數 -1。${tieNote}`,
        poem: this.currentPoem,
      });
    } else if (recvN === 2) {
      this._beginReceiveFromAi(
        {
          badge: '雙重罰牌',
          kind: 'foul',
          title: '雙重罰牌！犯規＋敵方突破',
          detail:
            '你跨陣犯規且對手搶走你的自陣牌！依正式規則須連收 2 張罰牌。',
          poem: this.currentPoem,
        },
        2
      );
    } else if (this.playerFouledThisRound) {
      this._beginReceiveFromAi(
        {
          badge: '犯規＋失牌',
          kind: 'foul',
          title: '我方跨陣犯規＋對手守備',
          detail: '你跨陣誤觸且對手順勢收下敵陣目標牌，須承受 1 張罰牌！',
          poem: this.currentPoem,
        },
        1
      );
    } else {
      this._beginReceiveFromAi(
        {
          badge: '敵方突破',
          kind: 'foul',
          title: '對手突破自陣！',
          detail: '對手搶走你的自陣牌並送來 1 張牌，已完成受牌擺放。',
          poem: this.currentPoem,
        },
        1
      );
    }
  }

  _executeAiFoul() {
    this.aiActedThisRound = true;
    this.aiFouledThisRound = true;
    this.onSfx('foul');
    this.stats.aiFouls += 1;
    const candidates = this.activeCards();
    if (candidates.length > 0) {
      const wrong = randomChoice(candidates);
      this.onStrike('ai', wrong.x, wrong.y, 'foul');
      wrong.launchPhysics(0.5, 0.9, 1.0);
      wrong.highlight = 'foul';
    }

    if (this.playerFouledThisRound) {
      this._resolveMutualFoul();
      return;
    }
    if (this.playerStruckThisRound) {
      this._resolveRoundTimeout();
    }
  }

  // --- 7. 背牌換位、手動送牌與受牌擺放 ---

  _onMemorizeClick(card, slot) {
    if (card && card.owner === 'player') {
      if (this.selectedMemoCard === null) {
        this.selectedMemoCard = card;
        card.highlight = 'selected';
        this.onSfx('place');
        this.showToast(
          `已選取《${card.poem.title}》，點另一張自陣牌互換或點空位移動`
        );
      } else if (this.selectedMemoCard.id === card.id) {
        this.clearHighlights();
        this.selectedMemoCard = null;
      } else {
        const a = this.selectedMemoCard;
        const b = card;
        const slotA = a.slot;
        const slotB = b.slot;
        a.slot = slotB;
        b.slot = slotA;
        a.startTween(slotB.cx, slotB.cy, 0.0, 0.28);
        b.startTween(slotA.cx, slotA.cy, 0.0, 0.28);
        this.clearHighlights();
        this.selectedMemoCard = null;
        this.onSfx('place');
        this.showToast('已互換兩張牌位');
      }
      return;
    }

    if (this.selectedMemoCard && slot && slot.owner === 'player') {
      const emptyIds = new Set(this.emptySlots('player').map((s) => s.id));
      if (emptyIds.has(slot.id)) {
        const cardMove = this.selectedMemoCard;
        cardMove.slot = slot;
        cardMove.startTween(slot.cx, slot.cy, 0.0, 0.28);
        this.clearHighlights();
        this.selectedMemoCard = null;
        this.onSfx('place');
        this.showToast('已移至指定空位');
      }
    }
  }

  _beginSendToAi(summaryInfo, count = 1) {
    this.pendingSummary = summaryInfo;
    this.pendingSendCount = Math.max(1, count);
    this._startNextSendStep();
  }

  _startNextSendStep() {
    this._transferInFlight = false;
    const [pCnt] = this.counts();
    if (pCnt === 0) {
      this._checkVictory();
      return;
    }
    if (this.pendingSendCount <= 0) {
      if (this._checkVictory()) return;
      this._enterSummary(this.pendingSummary);
      return;
    }
    if (this.emptySlots('ai').length === 0) {
      this.pendingSendCount = 0;
      if (this._checkVictory()) return;
      this._enterSummary(this.pendingSummary);
      return;
    }
    this._tidyScatteredCards();
    this.clearHighlights();
    for (const c of this.activeCards('player')) {
      c.highlight = 'sendable';
    }
    this.state = GameState.SEND_CARD;
  }

  _onSendCardClick(card) {
    if (this._transferInFlight) return;
    if (!card || card.owner !== 'player') return;

    const aiEmpty = this.emptySlots('ai');
    if (aiEmpty.length === 0) {
      this.pendingSendCount = 0;
      this._enterSummary(this.pendingSummary);
      return;
    }

    this._transferInFlight = true;
    this.pendingSendCount = Math.max(0, this.pendingSendCount - 1);
    const targetSlot = randomChoice(aiEmpty);
    card.owner = 'ai';
    card.slot = targetSlot;
    this.clearHighlights();
    this.onSfx('place');
    const targetAngle = this.enemyUpsideDown ? 180.0 : 0.0;
    card.startTween(targetSlot.cx, targetSlot.cy, targetAngle, 0.38, () =>
      this._startNextSendStep()
    );
  }

  _beginReceiveFromAi(summaryInfo, count = 1) {
    this.pendingSummary = summaryInfo;
    this.pendingReceiveCount = Math.max(1, count);
    this._startNextReceiveStep();
  }

  _startNextReceiveStep() {
    this._transferInFlight = false;
    const [, aCnt] = this.counts();
    if (aCnt === 0) {
      this._checkVictory();
      return;
    }
    if (this.pendingReceiveCount <= 0) {
      if (this._checkVictory()) return;
      this._enterSummary(this.pendingSummary);
      return;
    }
    const aiCards = this.activeCards('ai');
    if (aiCards.length === 0) {
      this._checkVictory();
      return;
    }
    this._tidyScatteredCards();
    this.clearHighlights();

    const sentCard = randomChoice(aiCards);
    this.pendingReceiveCount = Math.max(0, this.pendingReceiveCount - 1);
    if (this.emptySlots('player').length === 0) {
      this._removeCard(sentCard);
      this.playlist = this.playlist.filter(
        (p, i) => i < this.playlistIdx || p.id !== sentCard.poem.id
      );
      this._startNextReceiveStep();
      return;
    }

    sentCard.slot = null;
    sentCard.highlight = 'selected';
    sentCard.startTween(TATAMI_LEFT + TATAMI_W / 2, CENTER_Y, 0.0, 0.32);
    this.holdingCard = sentCard;
    this.state = GameState.PLACE_RECEIVED;
  }

  _onPlaceReceivedClick(slot) {
    if (this._transferInFlight || !this.holdingCard) return;
    if (!slot || slot.owner !== 'player') return;
    const emptyIds = new Set(this.emptySlots('player').map((s) => s.id));
    if (!emptyIds.has(slot.id)) return;

    this._transferInFlight = true;
    const card = this.holdingCard;
    this.holdingCard = null;
    card.owner = 'player';
    card.slot = slot;
    this.clearHighlights();
    this.onSfx('place');
    card.startTween(slot.cx, slot.cy, 0.0, 0.34, () =>
      this._startNextReceiveStep()
    );
  }

  // --- 8. 結算與勝負 ---

  _removeCard(card) {
    card.mode = 'removed';
    card.slot = null;
    card.highlight = null;
  }

  _enterSummary(info) {
    if (this._checkVictory()) return;
    this._tidyScatteredCards();
    this.clearHighlights();
    this.toastTimer = 0.0;
    this.toastMsg = '';
    this.summaryInfo = info;
    this.state = GameState.ROUND_SUMMARY;
    this.stateTimer = 0.0;
  }

  _checkVictory() {
    const [pCnt, aCnt] = this.counts();
    if (pCnt > 0 && aCnt > 0) return false;
    this.onStopAudio();
    this.clearHighlights();
    this.state = GameState.GAME_OVER;
    this.onSfx(pCnt === 0 ? 'success' : 'foul');
    return true;
  }

  // --- 座標反查 ---

  _cardAt(px, py) {
    const active = this.activeCards();
    for (let i = active.length - 1; i >= 0; i--) {
      if (active[i].containsPoint(px, py)) return active[i];
    }
    return null;
  }

  _slotAt(px, py) {
    for (const s of this.slots) {
      if (
        Math.abs(px - s.cx) <= CARD_W / 2 + 6 &&
        Math.abs(py - s.cy) <= CARD_H / 2 + 6
      ) {
        return s;
      }
    }
    return null;
  }

  hoveredCard(px, py) {
    return this._cardAt(px, py);
  }
}
