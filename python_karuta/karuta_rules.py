"""
karuta_rules.py — 競技唐詩花牌：有限狀態機、AI 對手與純點擊正式賽場規則
【報告重點對應】：
1. 列舉與有限狀態機（Enum + 狀態分派）：嚴格區分背牌、詠唱、送牌、收牌擺位等階段
2. 內建資料結構（list 切片發牌、set 差集找空位、random.shuffle 洗牌）
3. 高精度計時（time.perf_counter）與三段分明 AI 聽音反應速度
4. 簡潔清楚的純點擊競技花牌裁判邏輯（每首限出手一次＋同陣不罰）
"""
from __future__ import annotations

import random
import time
from enum import Enum, auto
from typing import Callable, Optional

from .karuta_data import (
    CARD_H,
    CARD_W,
    CENTER_Y,
    TATAMI_LEFT,
    TATAMI_W,
    Card,
    Poem,
    Slot,
    build_board_slots,
)


class GameState(Enum):
    """【有限狀態機 FSM】定義整場競技花牌比賽的 8 個階段。"""
    SETUP = auto()           # 開局設定畫面
    MEMORIZE = auto()        # 背牌倒數階段（可點兩張自陣牌互換或移動至空位）
    INTRO_POEM = auto()      # 序詩詠唱（開賽儀式，不計分）
    COMPETING = auto()       # 正式詠唱與即時點擊搶牌（每首限出手 1 次）
    SEND_CARD = auto()       # 送り札：玩家點選 1 張自陣牌送給對手
    PLACE_RECEIVED = auto()  # 受牌擺放：玩家點選自陣發光空位擺放對手送來的牌
    ROUND_SUMMARY = auto()   # 本回合結算＋唐詩白話解析卡片
    GAME_OVER = auto()       # 自陣或敵陣歸零，勝負統計畫面


# 零重疊、體感分明的三難度設定（秒數為「開播後 AI 實際出手秒數」）
DIFFICULTY_PRESETS = {
    "beginner": {
        "label": "簡易 (提示上句+首字)",
        "show_lower_hint": True,
        "show_upper": True,
        "ai_min_s": 5.8,
        "ai_max_s": 6.4,
        "ai_foul_rate": 0.18,
    },
    "intermediate": {
        "label": "中等 (提示上句)",
        "show_lower_hint": False,
        "show_upper": True,
        "ai_min_s": 2.4,
        "ai_max_s": 3.4,
        "ai_foul_rate": 0.10,
    },
    "master": {
        "label": "困難 (無提示)",
        "show_lower_hint": False,
        "show_upper": False,
        "ai_min_s": 0.9,
        "ai_max_s": 1.6,
        "ai_foul_rate": 0.05,
    },
}


class KarutaGame:
    """【主遊戲控制器】管理整局牌陣、狀態轉移、AI 對手與正式賽場判定。"""

    def __init__(
        self,
        intro_poem: Poem,
        all_poems: list[Poem],
        on_play_audio: Callable[[Poem], None],
        on_stop_audio: Callable[[], None],
        on_sfx: Callable[[str], None],
        on_strike: Optional[Callable[[str, float, float, str], None]] = None,
    ):
        self.intro_poem = intro_poem
        self.all_poems = all_poems
        self.on_play_audio = on_play_audio
        self.on_stop_audio = on_stop_audio
        self.on_sfx = on_sfx
        self.on_strike = on_strike or (lambda actor, x, y, kind: None)

        self.slots: list[Slot] = build_board_slots()
        self.cards: list[Card] = []
        self.state: GameState = GameState.SETUP

        # 對局設定（預設 4 vs 4，最高 6 vs 6 確保極端情況也不超過 12 格上限）
        self.difficulty: str = "intermediate"
        self.cards_per_side: int = 4
        self.memorize_sec: int = 30
        self.enemy_upside_down: bool = False
        self.ai_formation_name: str = "雙翼標準陣"

        # 執行期狀態變數
        self.playlist: list[Poem] = []
        self.playlist_idx: int = 0
        self.round_num: int = 0
        self.current_poem: Optional[Poem] = None
        self.target_card: Optional[Card] = None  # None 代表本首是「空牌」

        # 計時與每首限出手一次＋正式雙重犯規狀態控制
        self.state_timer: float = 0.0
        self.memo_remaining: float = 30.0
        self.round_start_t: float = 0.0
        self.reading_started: bool = False
        self.player_struck_this_round: bool = False
        self.ai_acted_this_round: bool = False
        self.player_fouled_this_round: bool = False
        self.ai_fouled_this_round: bool = False
        self.ai_fire_t: Optional[float] = None
        self.ai_will_foul: bool = False
        self.round_timeout_t: Optional[float] = None

        # 互動選取與送收牌狀態（支援雙重罰牌連續送／收 2 張）
        self.selected_memo_card: Optional[Card] = None
        self.holding_card: Optional[Card] = None
        self.pending_summary: Optional[dict] = None
        self.pending_send_count: int = 0
        self.pending_receive_count: int = 0
        self._transfer_in_flight: bool = False
        self.summary_info: Optional[dict] = None
        self.unmeisen_shown: bool = False
        self.unmeisen_banner_timer: float = 0.0

        # 提示 Toast
        self.summary_duration_s: float = 10.0
        self.toast_msg: str = ""
        self.toast_timer: float = 0.0

        # 戰績統計
        self.stats = {
            "player_grabs": 0,
            "ai_grabs": 0,
            "player_fouls": 0,
            "ai_fouls": 0,
            "reaction_ms": [],
        }

    # --- 查詢輔助函式（list comprehension 與 set 集合運算） ---

    def active_cards(self, owner: Optional[str] = None) -> list[Card]:
        return [
            c for c in self.cards
            if c.mode != "removed" and (owner is None or c.owner == owner)
        ]

    def counts(self) -> tuple[int, int]:
        return len(self.active_cards("player")), len(self.active_cards("ai"))

    def empty_slots(self, owner: str) -> list[Slot]:
        """【set 集合差集】快速找出該陣地所有尚未放置卡牌的空位。"""
        occupied_ids = {c.slot.id for c in self.cards if c.mode != "removed" and c.slot is not None}
        return [s for s in self.slots if s.owner == owner and s.id not in occupied_ids]

    def get_slot(self, owner: str, row: int, col: int) -> Slot:
        for s in self.slots:
            if s.owner == owner and s.row == row and s.col == col:
                return s
        raise ValueError(f"Slot not found: {owner} {row} {col}")

    def show_toast(self, msg: str, duration: float = 2.4):
        self.toast_msg = msg
        self.toast_timer = duration

    def clear_highlights(self):
        for c in self.cards:
            c.highlight = None

    def set_enemy_upside_down(self, upside_down: bool):
        self.enemy_upside_down = upside_down
        for c in self.active_cards("ai"):
            if c.mode == "idle":
                c.angle = 180.0 if upside_down else 0.0

    # --- 1. 開局洗牌與發牌 ---

    def start_match(self):
        """隨機洗牌並分發自陣、敵陣與空牌（List 切片應用）。"""
        self.on_stop_audio()
        self.cards.clear()
        self.round_num = 0
        self.selected_memo_card = None
        self.holding_card = None
        self.pending_summary = None
        self.summary_info = None
        self.unmeisen_shown = False
        self.unmeisen_banner_timer = 0.0
        self.stats = {"player_grabs": 0, "ai_grabs": 0, "player_fouls": 0, "ai_fouls": 0, "reaction_ms": []}

        deck = list(self.all_poems)
        random.shuffle(deck)
        n = min(self.cards_per_side, len(deck) // 2)

        # 若 assets/ 中已放入部分成品牌（尚未集齊 24 張），優先讓這些成品牌上場方便即時檢視；
        # 集齊 24 張後所有牌權重完全相同，即為 100% 純隨機發牌。
        assets_dir = self.all_poems[0].audio_path.parent.parent.parent / "assets" if self.all_poems else None
        if assets_dir and assets_dir.exists():
            def _has_art(p: Poem) -> bool:
                return any((assets_dir / f"{p.id}{ext}").exists() for ext in (".jpg", ".jpeg", ".png", ".webp"))
            with_art = [p for p in deck if _has_art(p)]
            without_art = [p for p in deck if not _has_art(p)]
            if 0 < len(with_art) < len(deck):
                deck = with_art + without_art

        player_poems = deck[:n]
        ai_poems = deck[n : n * 2]
        # 依上場總牌數 1:1 配置空牌數（2v2→4+4首、4v4→8+8首、6v6→12+12首，比照正式賽場 50:50 比例）
        dead_poems = deck[n * 2 : n * 4]

        self.playlist = player_poems + ai_poems + dead_poems
        random.shuffle(self.playlist)
        self.playlist_idx = 0

        self._deal_side("player", player_poems)
        self._deal_side("ai", ai_poems)

        self.memo_remaining = float(max(5, min(900, self.memorize_sec)))
        self.state = GameState.MEMORIZE
        self.show_toast("背牌開始：滑鼠移到牌上可看放大鏡，點自陣兩張牌可互換！")

    def _deal_side(self, owner: str, poems: list[Poem]):
        """
        發牌配置：
        - 自陣（player）：整齊雙翼標準排法，方便玩家後續手動互換調整
        - 敵陣（ai）：每局隨機採用 4 種競技陣形之一，增加對局變化與記憶挑戰
        """
        if owner == "player":
            coords = [
                (1, 0), (1, 1), (1, 4), (1, 5), (1, 2), (1, 3),
                (0, 0), (0, 5), (0, 1), (0, 4), (0, 2), (0, 3),
            ]
        else:
            all_12 = [(r, c) for r in range(2) for c in range(6)]
            random_layout = list(all_12)
            random.shuffle(random_layout)

            ai_formations = {
                "雙翼標準陣": [
                    (1, 0), (1, 1), (1, 4), (1, 5), (0, 0), (0, 5),
                    (0, 1), (0, 4), (1, 2), (1, 3), (0, 2), (0, 3),
                ],
                "前壓速攻陣": [
                    (0, 0), (0, 1), (0, 2), (0, 3), (0, 4), (0, 5),
                    (1, 0), (1, 5), (1, 1), (1, 4), (1, 2), (1, 3),
                ],
                "後守穩健陣": [
                    (1, 0), (1, 1), (1, 2), (1, 3), (1, 4), (1, 5),
                    (0, 0), (0, 5), (0, 1), (0, 4), (0, 2), (0, 3),
                ],
                "隨機奇襲陣": random_layout,
            }
            self.ai_formation_name, coords = random.choice(list(ai_formations.items()))

        for idx, poem in enumerate(poems):
            row, col = coords[idx]
            slot = self.get_slot(owner, row, col)
            self.cards.append(Card(poem, owner, slot, self.enemy_upside_down))

    # --- 2. 階段轉移 ---

    def skip_memorize(self):
        if self.state != GameState.MEMORIZE:
            return
        self.selected_memo_card = None
        self.clear_highlights()
        self._enter_intro_poem()

    def _enter_intro_poem(self):
        self.state = GameState.INTRO_POEM
        self.state_timer = 0.0
        self.on_sfx("clapper")
        self.on_play_audio(self.intro_poem)

    def skip_intro(self):
        if self.state != GameState.INTRO_POEM:
            return
        self.on_stop_audio()
        self._start_next_round()

    def _start_next_round(self):
        self.clear_highlights()
        self._tidy_scattered_cards()

        if self._check_victory():
            return

        p_cnt, a_cnt = self.counts()
        if p_cnt == 1 and a_cnt == 1 and not self.unmeisen_shown:
            self.unmeisen_shown = True
            self.unmeisen_banner_timer = 2.4
            self.on_sfx("taiko")

        # 若題庫唸完仍未分勝負，將場上剩餘牌＋2 張空牌重新洗牌續戰
        if self.playlist_idx >= len(self.playlist):
            rem_poems = [c.poem for c in self.active_cards()]
            rem_ids = {p.id for p in rem_poems}
            dead_extra = [p for p in self.all_poems if p.id not in rem_ids]
            random.shuffle(dead_extra)
            self.playlist = rem_poems + dead_extra[:2]
            random.shuffle(self.playlist)
            self.playlist_idx = 0

        self.current_poem = self.playlist[self.playlist_idx]
        self.playlist_idx += 1
        self.round_num += 1

        self.target_card = next((c for c in self.active_cards() if c.id == self.current_poem.id), None)
        self.state = GameState.COMPETING
        self.state_timer = 0.0
        self.reading_started = False
        self.player_struck_this_round = False
        self.ai_acted_this_round = False
        self.player_fouled_this_round = False
        self.ai_fouled_this_round = False
        self.pending_send_count = 0
        self.pending_receive_count = 0
        self._transfer_in_flight = False
        self.ai_fire_t = None
        self.round_timeout_t = None

    def _begin_reading(self):
        """詠唱正式開始：播放 MP3 並依難度精準設定 AI 出手時間。"""
        assert self.current_poem is not None
        self.reading_started = True
        self.round_start_t = time.perf_counter()
        self.on_play_audio(self.current_poem)

        preset = DIFFICULTY_PRESETS[self.difficulty]
        ai_delay_s = random.uniform(preset["ai_min_s"], preset["ai_max_s"])

        if self.target_card is None:
            # 空牌：AI 僅有機率誤觸犯規，否則等語音完整播完後再停留 3.0 秒安全通過
            self.ai_will_foul = random.random() < preset["ai_foul_rate"]
            self.ai_fire_t = (self.round_start_t + min(ai_delay_s, 5.5)) if self.ai_will_foul else None
            self.round_timeout_t = None
        else:
            # 上場牌：直接採用該難度區間（初階 ~6s / 中階 2.4~3.4s / 高階 0.9~1.6s）
            self.ai_will_foul = random.random() < preset["ai_foul_rate"]
            self.ai_fire_t = self.round_start_t + ai_delay_s
            self.round_timeout_t = None

    def _tidy_scattered_cards(self):
        """回合結束後，將被拍飛但仍留在場上的牌以平滑弧線歸回原位。"""
        for c in self.active_cards():
            if c.slot and c.mode == "physics":
                target_angle = 180.0 if (c.owner == "ai" and self.enemy_upside_down) else 0.0
                c.start_tween(c.slot.cx, c.slot.cy, target_angle, duration=0.36)

    # --- 3. 每幀更新（Game Loop） ---

    def shift_timers_after_pause(self, paused_sec: float):
        """暫停結束回到遊戲時，將所有高精度時間戳向後平移，避免 AI 在恢復瞬間搶牌。"""
        if paused_sec <= 0:
            return
        if self.reading_started:
            self.round_start_t += paused_sec
        if self.ai_fire_t is not None:
            self.ai_fire_t += paused_sec
        if self.round_timeout_t is not None:
            self.round_timeout_t += paused_sec

    def update(self, dt: float, audio_busy: bool):
        for c in self.cards:
            c.update(dt)

        if self.toast_timer > 0:
            self.toast_timer = max(0.0, self.toast_timer - dt)
        if self.unmeisen_banner_timer > 0:
            self.unmeisen_banner_timer = max(0.0, self.unmeisen_banner_timer - dt)

        if self.state == GameState.MEMORIZE:
            self.memo_remaining -= dt
            if self.memo_remaining <= 0:
                self.skip_memorize()

        elif self.state == GameState.INTRO_POEM:
            self.state_timer += dt
            if self.state_timer > 1.2 and not audio_busy:
                self._start_next_round()

        elif self.state == GameState.COMPETING:
            self.state_timer += dt
            if not self.reading_started:
                if self.state_timer >= 0.5:
                    self._begin_reading()
                return

            now = time.perf_counter()
            if self.ai_fire_t is not None and now >= self.ai_fire_t:
                self.ai_fire_t = None
                self._execute_ai_action()
                return

            # 空牌，或對手先犯規後玩家尚未出手時，等語音播完再停留 3.0 秒結算
            if self.target_card is None or self.ai_fouled_this_round:
                if self.round_timeout_t is None and not audio_busy and (now - self.round_start_t) >= 1.0:
                    self.round_timeout_t = max(now + 3.0, self.round_start_t + 6.5)

            if self.round_timeout_t is not None and now >= self.round_timeout_t:
                self.round_timeout_t = None
                self._resolve_round_timeout()

        elif self.state == GameState.ROUND_SUMMARY:
            self.state_timer += dt
            if self.state_timer >= self.summary_duration_s:
                self._start_next_round()

    # --- 4. 玩家純點擊輸入分派（有限狀態機核心示範） ---

    def handle_click(self, px: float, py: float):
        """依當前 GameState 決定滑鼠點擊的語意。"""
        hit_card = self._card_at(px, py)
        hit_slot = self._slot_at(px, py)

        if self.state == GameState.MEMORIZE:
            self._on_memorize_click(hit_card, hit_slot)
        elif self.state == GameState.SEND_CARD:
            self._on_send_card_click(hit_card)
        elif self.state == GameState.PLACE_RECEIVED:
            self._on_place_received_click(hit_slot)
        elif self.state == GameState.ROUND_SUMMARY:
            self._start_next_round()
        elif self.state == GameState.COMPETING and self.reading_started:
            if hit_card is None:
                return
            if self.player_struck_this_round:
                self.show_toast("本首已出手過一次，等待對手動作判定！")
                return
            self.on_sfx("slap")
            dx = 1.0 if px >= TATAMI_LEFT + TATAMI_W / 2 else -1.0
            self._judge_player_click(hit_card, dx, -0.8)

    # --- 5. 純點擊正式競技花牌規則裁判函式（支援雙重犯規與雙方抵銷） ---

    def _resolve_mutual_foul(self):
        """雙方同回合皆犯規（相お手つき）→ 犯規互相抵銷，雙方皆無須送牌。"""
        self.on_stop_audio()
        self.ai_fire_t = None
        self.round_timeout_t = None
        self._enter_summary({
            "badge": "雙方犯規",
            "kind": "neutral",
            "title": "雙方犯規・互相抵銷！",
            "detail": "本首你與對手皆誤觸犯規，依正式規則互相抵銷，雙方皆無須送牌。",
            "poem": self.current_poem,
        })

    def _resolve_round_timeout(self):
        """空牌或一方先犯規後時間結束之統一結算。"""
        self.on_stop_audio()
        self.ai_fire_t = None
        if self.player_fouled_this_round and self.ai_fouled_this_round:
            self._resolve_mutual_foul()
        elif self.player_fouled_this_round:
            badge = "空牌犯規" if self.target_card is None else "跨陣犯規"
            detail = (
                "本首為未上場的空牌，你誤觸犯規而對手忍住未點，須承受 1 張罰牌！"
                if self.target_card is None
                else "你跨陣誤觸犯規，須承受對手送來的 1 張罰牌！"
            )
            self._begin_receive_from_ai({
                "badge": badge,
                "kind": "foul",
                "title": f"{badge}（罰受 1 張）",
                "detail": detail,
                "poem": self.current_poem,
            }, count=1)
        elif self.ai_fouled_this_round:
            detail = (
                "本首為空牌，對手誤觸犯規！你已挑選 1 張自陣牌送給對手。"
                if self.target_card is None
                else "對手先誤觸犯規！你已挑選 1 張自陣牌送給對手。"
            )
            self._begin_send_to_ai({
                "badge": "敵方犯規",
                "kind": "win",
                "title": "對手誤觸犯規！",
                "detail": detail,
                "poem": self.current_poem,
            }, count=1)
        else:
            self._enter_summary({
                "badge": "空牌通過",
                "kind": "neutral",
                "title": "空牌安全通過",
                "detail": "本首詩不在場上，雙方皆未誤觸，進入下一首。",
                "poem": self.current_poem,
            })

    def _judge_player_click(self, clicked: Card, dx: float, dy: float):
        """
        正式競技花牌規則裁判（每首限出手 1 次＋同陣不罰＋雙重犯規＋雙方抵銷）：
        1. 空牌點擊 → 標記我方犯規；若對手也犯規則互相抵銷，否則不立即中止待結算
        2. 點中目標牌（含 90ms 自陣優先判定）→ 得分（若對手先前已犯規，疊加罰牌最多一次送 2 張！）
        3. 點錯另一側陣地 → 標記跨陣犯規；若對手已犯規則抵銷，否則讓對手繼續出手（可能觸發雙重罰牌！）
        4. 點錯與目標牌「同陣」的其他牌 → 同陣不罰！鎖定本首出手權
        """
        self.player_struck_this_round = True
        now = time.perf_counter()
        reaction_ms = max(0, int((now - self.round_start_t) * 1000))

        # 拍飛被點擊的卡牌，給予爽快翻面回饋
        sx, sy = clicked.x, clicked.y
        is_target = (self.target_card is not None and clicked.id == self.target_card.id)
        clicked.launch_physics(dx, dy, power=1.15, is_target=is_target)

        # 規則 1：空牌誤觸犯規（不立刻中斷，讓對手仍可能同時犯規抵銷）
        if self.target_card is None:
            self.player_fouled_this_round = True
            self.on_strike("player", sx, sy, "foul")
            self.on_sfx("foul")
            self.stats["player_fouls"] += 1
            clicked.highlight = "foul"
            if self.ai_fouled_this_round:
                self._resolve_mutual_foul()
                return
            if self.ai_fire_t is not None:
                self.ai_fire_t = min(self.ai_fire_t, now + 1.2)
            else:
                self.round_timeout_t = min(self.round_timeout_t, now + 1.5) if self.round_timeout_t else (now + 1.5)
            return

        target_owner = self.target_card.owner

        # 規則 2：精準點中目標牌！
        if is_target:
            # 同時搶牌 90ms 內「自陣優先」
            if (
                not self.ai_acted_this_round
                and self.ai_fire_t is not None
                and not self.ai_will_foul
                and target_owner == "ai"
                and abs(now - self.ai_fire_t) <= 0.09
            ):
                self._execute_ai_grab(by_tie_breaker=True)
                return

            self.on_strike("player", sx, sy, "hit")
            self.on_stop_audio()
            self.on_sfx("success")
            self.stats["player_grabs"] += 1
            self.stats["reaction_ms"].append(reaction_ms)
            self.ai_fire_t = None
            self.round_timeout_t = None
            self._remove_card(self.target_card)

            send_n = (1 if target_owner == "ai" else 0) + (1 if self.ai_fouled_this_round else 0)
            if send_n == 0:
                self._enter_summary({
                    "badge": "自陣守備",
                    "kind": "win",
                    "title": f"搶牌成功！（自陣守備・{reaction_ms / 1000:.2f} 秒）",
                    "detail": "成功守住自陣卡牌，自陣張數 -1，無須送牌。",
                    "poem": self.current_poem,
                })
            elif send_n == 2:
                self._begin_send_to_ai({
                    "badge": "雙重罰牌",
                    "kind": "win",
                    "title": f"雙重罰牌！突破＋對手犯規（{reaction_ms / 1000:.2f} 秒）",
                    "detail": "對手犯規且你攻破敵陣！依正式規則一次送出 2 張自陣牌給對手！",
                    "poem": self.current_poem,
                }, count=2)
            elif self.ai_fouled_this_round:
                self._begin_send_to_ai({
                    "badge": "守備＋罰牌",
                    "kind": "win",
                    "title": f"自陣守備＋對手犯規！（{reaction_ms / 1000:.2f} 秒）",
                    "detail": "守住自陣牌（-1）並因對手犯規再送出 1 張自陣牌，共減少 2 張！",
                    "poem": self.current_poem,
                }, count=1)
            else:
                self._begin_send_to_ai({
                    "badge": "敵陣突破",
                    "kind": "win",
                    "title": f"突破敵陣成功！（{reaction_ms / 1000:.2f} 秒）",
                    "detail": "攻下敵陣卡牌！已送出 1 張自陣牌給對手，自陣張數 -1。",
                    "poem": self.current_poem,
                }, count=1)
            return

        # 規則 3：跨陣誤觸犯規（不立刻中止！若對手尚未出手，對手仍可搶牌觸發雙重罰牌，或也犯規抵銷）
        if clicked.owner != target_owner:
            self.player_fouled_this_round = True
            self.on_strike("player", sx, sy, "foul")
            self.on_sfx("foul")
            self.stats["player_fouls"] += 1
            clicked.highlight = "foul"
            if self.ai_fouled_this_round:
                self._resolve_mutual_foul()
                return
            if not self.ai_acted_this_round and self.ai_fire_t is not None:
                self.ai_fire_t = min(self.ai_fire_t, now + 1.25)
            else:
                self._resolve_round_timeout()
            return

        # 規則 4：同陣不罰！鎖定玩家出手權；若對手先前已犯規則立即結算敵方犯規
        self.on_strike("player", sx, sy, "miss")
        if self.ai_fouled_this_round:
            self._resolve_round_timeout()
            return
        if self.ai_fire_t is not None:
            self.ai_fire_t = min(self.ai_fire_t, now + 1.1)

    # --- 6. AI 對手動作 ---

    def _execute_ai_action(self):
        if self.state != GameState.COMPETING:
            return
        self.ai_acted_this_round = True
        if self.ai_will_foul:
            self._execute_ai_foul()
        elif self.target_card is not None:
            self._execute_ai_grab(by_tie_breaker=False)

    def _execute_ai_grab(self, by_tie_breaker: bool = False):
        if self.target_card is None or self.target_card.mode == "removed":
            return
        self.ai_acted_this_round = True
        self.on_stop_audio()
        self.on_sfx("slap")
        self.stats["ai_grabs"] += 1
        self.round_timeout_t = None

        card = self.target_card
        owner = card.owner
        self.on_strike("ai", card.x, card.y, "hit")
        card.launch_physics(0.7 if card.x >= TATAMI_LEFT + TATAMI_W / 2 else -0.7, 0.85, power=1.2, is_target=True)
        self._remove_card(card)

        tie_note = "（同時觸碰，依正式規則「自陣優先」判敵方得牌）" if by_tie_breaker else ""
        recv_n = (1 if owner == "player" else 0) + (1 if self.player_fouled_this_round else 0)

        if recv_n == 0:
            self._enter_summary({
                "badge": "敵方得牌",
                "kind": "foul",
                "title": "對手搶先守住敵陣",
                "detail": f"對手拍下敵陣目標牌，敵陣張數 -1。{tie_note}",
                "poem": self.current_poem,
            })
        elif recv_n == 2:
            self._begin_receive_from_ai({
                "badge": "雙重罰牌",
                "kind": "foul",
                "title": "雙重罰牌！犯規＋敵方突破",
                "detail": "你跨陣犯規且對手搶走你的自陣牌！依正式規則須連收 2 張罰牌。",
                "poem": self.current_poem,
            }, count=2)
        elif self.player_fouled_this_round:
            self._begin_receive_from_ai({
                "badge": "犯規＋失牌",
                "kind": "foul",
                "title": "我方跨陣犯規＋對手守備",
                "detail": "你跨陣誤觸且對手順勢收下敵陣目標牌，須承受 1 張罰牌！",
                "poem": self.current_poem,
            }, count=1)
        else:
            self._begin_receive_from_ai({
                "badge": "敵方突破",
                "kind": "foul",
                "title": "對手突破自陣！",
                "detail": "對手搶走你的自陣牌並送來 1 張牌，已完成受牌擺放。",
                "poem": self.current_poem,
            }, count=1)

    def _execute_ai_foul(self):
        self.ai_acted_this_round = True
        self.ai_fouled_this_round = True
        self.on_sfx("foul")
        self.stats["ai_fouls"] += 1
        candidates = self.active_cards()
        if candidates:
            wrong = random.choice(candidates)
            self.on_strike("ai", wrong.x, wrong.y, "foul")
            wrong.launch_physics(0.5, 0.9, power=1.0)
            wrong.highlight = "foul"

        if self.player_fouled_this_round:
            self._resolve_mutual_foul()
            return
        if self.player_struck_this_round:
            # 玩家先前已用掉出手（同陣免罰），本首直接結算敵方犯規
            self._resolve_round_timeout()
            return
        # 玩家尚未出手：不中斷本首！玩家仍可搶下目標牌觸發「雙重罰牌」（一次送 2 張）！

    # --- 7. 背牌換位、手動送牌（送り札）與收牌選空位擺放 ---

    def _on_memorize_click(self, card: Optional[Card], slot: Optional[Slot]):
        if card and card.owner == "player":
            if self.selected_memo_card is None:
                self.selected_memo_card = card
                card.highlight = "selected"
                self.on_sfx("place")
                self.show_toast(f"已選取《{card.poem.title}》，點另一張自陣牌互換或點空位移動")
            elif self.selected_memo_card.id == card.id:
                self.clear_highlights()
                self.selected_memo_card = None
            else:
                a, b = self.selected_memo_card, card
                slot_a, slot_b = a.slot, b.slot
                a.slot, b.slot = slot_b, slot_a
                a.start_tween(slot_b.cx, slot_b.cy, 0.0, 0.28)
                b.start_tween(slot_a.cx, slot_a.cy, 0.0, 0.28)
                self.clear_highlights()
                self.selected_memo_card = None
                self.on_sfx("place")
                self.show_toast("已互換兩張牌位")
            return

        if self.selected_memo_card and slot and slot.owner == "player":
            if slot in self.empty_slots("player"):
                card_move = self.selected_memo_card
                card_move.slot = slot
                card_move.start_tween(slot.cx, slot.cy, 0.0, 0.28)
                self.clear_highlights()
                self.selected_memo_card = None
                self.on_sfx("place")
                self.show_toast("已移至指定空位")

    def _begin_send_to_ai(self, summary_info: dict, count: int = 1):
        self.pending_summary = summary_info
        self.pending_send_count = max(1, count)
        self._start_next_send_step()

    def _start_next_send_step(self):
        self._transfer_in_flight = False
        p_cnt, _ = self.counts()
        # 攻破敵陣最後 1 張時敵陣暫時為 0，必須先讓玩家把自陣牌送完後再判勝負；
        # 只有「自陣已歸零」或「全部送牌次數完成」時才檢查勝負！
        if p_cnt == 0:
            self._check_victory()
            return
        if self.pending_send_count <= 0:
            if self._check_victory():
                return
            self._enter_summary(self.pending_summary)
            return
        if not self.empty_slots("ai"):
            self.pending_send_count = 0
            if self._check_victory():
                return
            self._enter_summary(self.pending_summary)
            return
        self._tidy_scattered_cards()
        self.clear_highlights()
        for c in self.active_cards("player"):
            c.highlight = "sendable"
        self.state = GameState.SEND_CARD

    def _on_send_card_click(self, card: Optional[Card]):
        if self._transfer_in_flight:
            return
        if not card or card.owner != "player":
            return

        ai_empty = self.empty_slots("ai")
        if not ai_empty:
            self.pending_send_count = 0
            self._enter_summary(self.pending_summary)
            return

        self._transfer_in_flight = True
        self.pending_send_count = max(0, self.pending_send_count - 1)
        target_slot = random.choice(ai_empty)
        card.owner = "ai"
        card.slot = target_slot
        self.clear_highlights()
        self.on_sfx("place")
        target_angle = 180.0 if self.enemy_upside_down else 0.0
        card.start_tween(
            target_slot.cx,
            target_slot.cy,
            target_angle,
            0.38,
            on_done=lambda: self._start_next_send_step(),
        )

    def _begin_receive_from_ai(self, summary_info: dict, count: int = 1):
        self.pending_summary = summary_info
        self.pending_receive_count = max(1, count)
        self._start_next_receive_step()

    def _start_next_receive_step(self):
        self._transfer_in_flight = False
        _, a_cnt = self.counts()
        # 敵方攻破自陣最後 1 張時自陣暫時為 0，必須先完成敵方送牌後再判勝負；
        # 只有「敵陣已歸零」或「全部受牌次數完成」時才檢查勝負！
        if a_cnt == 0:
            self._check_victory()
            return
        if self.pending_receive_count <= 0:
            if self._check_victory():
                return
            self._enter_summary(self.pending_summary)
            return
        ai_cards = self.active_cards("ai")
        if not ai_cards:
            self._check_victory()
            return
        self._tidy_scattered_cards()
        self.clear_highlights()

        sent_card = random.choice(ai_cards)
        self.pending_receive_count = max(0, self.pending_receive_count - 1)
        if not self.empty_slots("player"):
            # 防呆保護：若自陣已滿 12 格無空位，直接移出該牌並自待唸清單剔除，絕不卡死
            self._remove_card(sent_card)
            self.playlist = [
                p for i, p in enumerate(self.playlist)
                if i < self.playlist_idx or p.id != sent_card.poem.id
            ]
            self._start_next_receive_step()
            return

        sent_card.slot = None
        sent_card.highlight = "selected"
        sent_card.start_tween(TATAMI_LEFT + TATAMI_W / 2, CENTER_Y, 0.0, 0.32)
        self.holding_card = sent_card
        self.state = GameState.PLACE_RECEIVED

    def _on_place_received_click(self, slot: Optional[Slot]):
        if self._transfer_in_flight or not self.holding_card:
            return
        if not slot or slot.owner != "player" or slot not in self.empty_slots("player"):
            return

        self._transfer_in_flight = True
        card = self.holding_card
        self.holding_card = None
        card.owner = "player"
        card.slot = slot
        self.clear_highlights()
        self.on_sfx("place")
        card.start_tween(
            slot.cx,
            slot.cy,
            0.0,
            0.34,
            on_done=lambda: self._start_next_receive_step(),
        )

    def _after_transfer(self):
        if self._check_victory():
            return
        if self.pending_summary:
            self._enter_summary(self.pending_summary)

    # --- 8. 結算與勝負 ---

    def _remove_card(self, card: Card):
        card.mode = "removed"
        card.slot = None
        card.highlight = None

    def _enter_summary(self, info: dict):
        if self._check_victory():
            return
        self._tidy_scattered_cards()
        self.clear_highlights()
        self.toast_timer = 0.0
        self.toast_msg = ""
        self.summary_info = info
        self.state = GameState.ROUND_SUMMARY
        self.state_timer = 0.0

    def _check_victory(self) -> bool:
        p_cnt, a_cnt = self.counts()
        if p_cnt > 0 and a_cnt > 0:
            return False
        self.on_stop_audio()
        self.clear_highlights()
        self.state = GameState.GAME_OVER
        self.on_sfx("success" if p_cnt == 0 else "foul")
        return True

    # --- 座標反查輔助 ---

    def _card_at(self, px: float, py: float) -> Optional[Card]:
        for c in reversed(self.active_cards()):
            if c.contains_point(px, py):
                return c
        return None

    def _slot_at(self, px: float, py: float) -> Optional[Slot]:
        for s in self.slots:
            if abs(px - s.cx) <= CARD_W / 2 + 6 and abs(py - s.cy) <= CARD_H / 2 + 6:
                return s
        return None

    def hovered_card(self, px: float, py: float) -> Optional[Card]:
        return self._card_at(px, py)
