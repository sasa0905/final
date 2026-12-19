"""
karuta_data.py — 競技唐詩花牌：資料結構、JSON 載入與簡易 2D 物理動畫
【報告重點對應】：
1. 檔案 I/O 與 JSON 解析（pathlib + json）
2. 物件導向程式設計 OOP（@dataclass、類別封裝、屬性與方法）
3. 簡易 2D 物理與動畫數學（速度阻尼 *= 0.91、餘弦翻面 cos、三次緩動曲線）
"""
from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional


# --- 棋盤與超大卡牌尺寸常數（精準對齊 assets/board_ui.jpg 的 1280x720 24 格卡槽） ---
WINDOW_W = 1280
WINDOW_H = 720

CARD_W = 104  # 精準吻合書案原圖每格金框卡槽寬度
CARD_H = 142  # 精準吻合書案原圖每格金框卡槽高度

ROWS_PER_SIDE = 2   # 敵我各 2 排（共 4 排）
COLS_PER_SIDE = 6   # 每排 6 欄（共 24 格）

# 棋盤區域中心參數（對應 board_ui.jpg 內框）
TATAMI_LEFT = 106
TATAMI_TOP = 72
TATAMI_W = 740
TATAMI_H = 620
CENTER_Y = 381


@dataclass
class Poem:
    """【OOP 資料類別】封裝單首唐詩的完整資訊與決字資料。"""
    id: str
    title: str
    author: str
    poem_type: str
    upper: str
    lower: str
    lower_lines: list[str]
    kimariji: str
    kimariji_ms: int
    meaning: str
    audio_path: Path


@dataclass
class Slot:
    """【OOP 資料類別】代表榻榻米上的單一牌位（陣地、排、欄、中心座標）。"""
    id: str
    owner: str      # "player" (自陣) 或 "ai" (敵陣)
    row: int        # 0 = 靠近中央線的前排, 1 = 靠近選手的後排
    col: int        # 0 ~ 5
    cx: float
    cy: float


class Card:
    """
    【OOP 類別】代表場上的一張實體花牌。
    同時管理三種運作模式：
    - 'idle'    : 整齊平放在牌位上
    - 'physics' : 被「掃牌（払い手）」拍飛，依速度、阻力與翻面角滑行
    - 'tween'   : 沿平滑曲線移動（背牌換位、送牌、收牌、回合結束歸位）
    - 'removed' : 已被搶走移出場外
    """

    def __init__(self, poem: Poem, owner: str, slot: Slot, enemy_upside_down: bool = True):
        self.id = poem.id
        self.poem = poem
        self.owner = owner
        self.slot: Optional[Slot] = slot

        self.x: float = slot.cx
        self.y: float = slot.cy
        self.angle: float = 180.0 if (owner == "ai" and enemy_upside_down) else 0.0

        # 簡易 2D 物理狀態（掃牌飛散與綠背/白面翻轉）
        self.vx: float = 0.0
        self.vy: float = 0.0
        self.v_angle: float = 0.0
        self.flip_phase: float = 0.0     # cos(flip_phase) >= 0 顯示白面，否則顯示綠背
        self.flip_speed: float = 0.0

        # 平滑補間動畫狀態
        self.mode: str = "idle"
        self.highlight: Optional[str] = None  # None | 'selected' | 'sendable' | 'target' | 'foul'
        self._tween: Optional[dict] = None

    def contains_point(self, px: float, py: float, pad: float = 0.0) -> bool:
        """檢查座標 (px, py) 是否落在卡牌範圍內（用於點擊與掃牌取樣碰撞）。"""
        if self.mode == "removed":
            return False
        half_w = CARD_W / 2 + pad
        half_h = CARD_H / 2 + pad
        return (self.x - half_w <= px <= self.x + half_w) and (self.y - half_h <= py <= self.y + half_h)

    def launch_physics(self, dir_x: float, dir_y: float, power: float = 1.0, is_target: bool = False):
        """受到掃牌衝擊時，給予初速度、微幅扇形散射與翻面角速度。"""
        if self.mode == "removed":
            return
        self.mode = "physics"
        self._tween = None

        # 正規化方向並加入少許自然散射角
        length = math.hypot(dir_x, dir_y)
        if length < 1e-4:
            dir_x, dir_y = 0.7, -0.7
            length = 1.0
        nx, ny = dir_x / length, dir_y / length

        spread = random.uniform(-0.28, 0.28)
        cos_s, sin_s = math.cos(spread), math.sin(spread)
        rx = nx * cos_s - ny * sin_s
        ry = nx * sin_s + ny * cos_s

        speed = (520.0 if is_target else 380.0) * max(0.85, min(1.8, power))
        self.vx = rx * speed
        self.vy = ry * speed
        self.v_angle = random.choice([-1, 1]) * random.uniform(220.0, 420.0)
        self.flip_speed = random.uniform(10.0, 16.0) * (1.25 if is_target else 1.0)

    def start_tween(
        self,
        target_x: float,
        target_y: float,
        target_angle: float,
        duration: float = 0.36,
        on_done: Optional[Callable[[], None]] = None,
    ):
        """啟動平滑飛行補間動畫（用於換位、送牌、收牌擺放與回合歸位）。"""
        self.mode = "tween"
        self.vx = self.vy = self.v_angle = self.flip_speed = 0.0
        self.flip_phase = 0.0
        self._tween = {
            "elapsed": 0.0,
            "duration": max(0.05, duration),
            "sx": self.x,
            "sy": self.y,
            "sa": self.angle,
            "tx": target_x,
            "ty": target_y,
            "ta": target_angle,
            "on_done": on_done,
        }

    def update(self, dt: float):
        """每幀依時間差 dt 更新卡牌物理滑行或補間動畫。"""
        if self.mode == "physics":
            self.x += self.vx * dt
            self.y += self.vy * dt
            self.angle = (self.angle + self.v_angle * dt) % 360.0
            self.flip_phase += self.flip_speed * dt

            # 簡易摩擦力阻尼：讓卡牌在榻榻米上自然減速停下
            damping = 0.91 ** (dt * 60.0)
            self.vx *= damping
            self.vy *= damping
            self.v_angle *= damping
            self.flip_speed *= damping

            # 若速度夠慢就停止翻轉並保持當前朝向
            if math.hypot(self.vx, self.vy) < 18.0:
                self.vx = self.vy = self.v_angle = self.flip_speed = 0.0

        elif self.mode == "tween" and self._tween is not None:
            tw = self._tween
            tw["elapsed"] += dt
            u = min(1.0, tw["elapsed"] / tw["duration"])
            # 三次緩動曲線 (Cubic Ease-Out)：起手快、落地輕柔
            ease = 1.0 - (1.0 - u) ** 3
            arc_lift = math.sin(u * math.pi) * 28.0  # 飛行弧線視覺抬升

            self.x = tw["sx"] + (tw["tx"] - tw["sx"]) * ease
            self.y = tw["sy"] + (tw["ty"] - tw["sy"]) * ease - arc_lift
            self.angle = tw["sa"] + (tw["ta"] - tw["sa"]) * ease

            if u >= 1.0:
                self.x, self.y, self.angle = tw["tx"], tw["ty"], tw["ta"]
                self.mode = "idle"
                cb = tw["on_done"]
                self._tween = None
                if cb:
                    cb()


def build_board_slots() -> list[Slot]:
    """建立敵陣與自陣各 2 排 × 6 欄（共 24 格），像素級精準對齊 board_ui.jpg 的金框卡槽。"""
    slots: list[Slot] = []
    # 經由 board_ui.jpg (1280x720) 實測之 6 欄與 4 排精確中心座標
    col_centers = [171, 293, 415, 537, 659, 781]
    row_centers = {
        "ai": {0: 303, 1: 153},      # row 0 靠中央線，row 1 靠上方外緣
        "player": {0: 462, 1: 612},  # row 0 靠中央線，row 1 靠下方外緣
    }

    for owner in ("player", "ai"):
        for row in range(ROWS_PER_SIDE):
            cy = float(row_centers[owner][row])
            for col in range(COLS_PER_SIDE):
                cx = float(col_centers[col])
                slots.append(
                    Slot(
                        id=f"{owner}_{row}_{col}",
                        owner=owner,
                        row=row,
                        col=col,
                        cx=cx,
                        cy=cy,
                    )
                )
    return slots


def load_poems_dataset(project_root: Path) -> tuple[Poem, list[Poem]]:
    """【檔案 I/O 與 JSON 解析】從 public/data/poems.json 載入序詩與 24 首唐詩題庫。"""
    json_path = project_root / "public" / "data" / "poems.json"
    raw = json.loads(json_path.read_text(encoding="utf-8"))

    intro_raw = raw["introPoem"]
    intro_poem = Poem(
        id=intro_raw["id"],
        title=intro_raw["title"],
        author=intro_raw["author"],
        poem_type="序詩",
        upper=intro_raw["upper"],
        lower=intro_raw["lower"],
        lower_lines=intro_raw["lowerLines"],
        kimariji="序詩",
        kimariji_ms=1000,
        meaning="開賽序詩，供選手適應讀手語速與節奏（不計分）。",
        audio_path=project_root / "public" / intro_raw["audio"],
    )

    poems: list[Poem] = []
    for item in raw["poems"]:
        poems.append(
            Poem(
                id=item["id"],
                title=item["title"],
                author=item["author"],
                poem_type=item["type"],
                upper=item["upper"],
                lower=item["lower"],
                lower_lines=item["lowerLines"],
                kimariji=item["kimariji"],
                kimariji_ms=item.get("kimarijiMs", 850),
                meaning=item["meaning"],
                audio_path=project_root / "public" / item["audio"],
            )
        )
    return intro_poem, poems
