"""
karuta_app.py — 競技唐詩花牌（純 Python Pygame 京都和室・純點擊手速版）
【報告重點對應】：
1. 遊戲主迴圈（Game Loop）與 Delta Time（dt）60fps 動畫更新
2. 純拚手速點擊搶牌（每首限出手一次＋同陣不罰）與拍飛翻面動畫
3. 原生微軟正黑體粗體（msjhbd.ttc）直書大字歌牌，徹底消除假粗體扭曲
4. 下句首字決字提示、三段分明 AI 速度、25 份 Edge-TTS 朗讀 MP3 與合成音效
"""
from __future__ import annotations

import array
import math
import random
import sys
import time
from pathlib import Path
from typing import Optional

import pygame

THIS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = THIS_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from python_karuta.karuta_data import (
    CARD_H,
    CARD_W,
    CENTER_Y,
    TATAMI_H,
    TATAMI_LEFT,
    TATAMI_TOP,
    TATAMI_W,
    WINDOW_H,
    WINDOW_W,
    Card,
    Poem,
    load_poems_dataset,
)
from python_karuta.karuta_rules import DIFFICULTY_PRESETS, GameState, KarutaGame


# --- 京都和室和紙與朱印色彩系統 ---
COL_WOOD_BG = (205, 173, 130)
COL_WOOD_LINE = (165, 128, 84)
COL_TATAMI = (216, 206, 152)
COL_TATAMI_WEAVE = (201, 191, 138)
COL_PINE = (24, 75, 48)
COL_PINE_LIGHT = (40, 108, 70)
COL_WASHI = (252, 248, 238)
COL_WASHI_PANEL = (248, 242, 226)
COL_INK = (22, 20, 18)
COL_INK_SOFT = (86, 78, 66)
COL_VERMILION = (184, 51, 42)
COL_VERMILION_DARK = (140, 34, 28)
COL_GOLD = (186, 144, 54)
COL_GOLD_BRIGHT = (232, 192, 86)


def find_crisp_fonts() -> tuple[Optional[str], Optional[str]]:
    """
    【例外防呆】分別尋找原生「粗體」與「標準」中文字型：
    優先採用微軟正黑體粗體（msjhbd.ttc），完全不使用 Pygame 假粗體以免筆畫扭曲糊掉！
    """
    bold_candidates = [
        Path("C:/Windows/Fonts/msjhbd.ttc"),    # 微軟正黑體粗體（最銳利清晰！）
        Path("C:/Windows/Fonts/msjh.ttc"),
        Path("C:/Windows/Fonts/kaiu.ttf"),
    ]
    regular_candidates = [
        Path("C:/Windows/Fonts/msjh.ttc"),
        Path("C:/Windows/Fonts/msjhbd.ttc"),
        Path("C:/Windows/Fonts/kaiu.ttf"),
    ]
    bold_path = next((str(p) for p in bold_candidates if p.exists()), None)
    reg_path = next((str(p) for p in regular_candidates if p.exists()), None)
    return bold_path, reg_path


class SoundBank:
    """管理 25 首 Edge-TTS MP3 語音播放與程式合成傳統音效。"""

    def __init__(self):
        self.muted = False
        self.ready = False
        self.sfx: dict[str, pygame.mixer.Sound] = {}
        try:
            pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)
            self.ready = True
            self._build_procedural_sfx()
        except Exception as exc:
            print(f"[Audio] 音效初始化略過：{exc}")

    def _make_sound(self, samples: list[int]) -> pygame.mixer.Sound:
        return pygame.mixer.Sound(buffer=array.array("h", samples))

    def _build_procedural_sfx(self):
        sr = 22050

        # 1. 拍子木
        clap = []
        for i in range(int(sr * 0.34)):
            t = i / sr
            v = 0.0
            for offset in (0.0, 0.18):
                dt = t - offset
                if 0 <= dt < 0.08:
                    env = math.exp(-dt * 42.0)
                    v += math.sin(2 * math.pi * (1250 - dt * 5000) * dt) * env * 0.65
            clap.append(int(max(-1.0, min(1.0, v)) * 28000))
        self.sfx["clapper"] = self._make_sound(clap)

        # 2. 拍牌撞擊榻榻米聲
        slap = []
        for i in range(int(sr * 0.09)):
            t = i / sr
            env = math.exp(-t * 45.0)
            v = (random.uniform(-0.7, 0.7) + 0.55 * math.sin(2 * math.pi * 135 * t)) * env
            slap.append(int(max(-1.0, min(1.0, v)) * 28000))
        self.sfx["slap"] = self._make_sound(slap)

        # 3. 搶牌成功古箏雙音
        succ = []
        for i in range(int(sr * 0.38)):
            t = i / sr
            v = math.sin(2 * math.pi * 587.33 * t) * math.exp(-t * 9.0) * 0.45
            if t >= 0.09:
                dt = t - 0.09
                v += math.sin(2 * math.pi * 880.0 * dt) * math.exp(-dt * 7.5) * 0.45
            succ.append(int(max(-1.0, min(1.0, v)) * 26000))
        self.sfx["success"] = self._make_sound(succ)

        # 4. 犯規低鳴
        foul = []
        for i in range(int(sr * 0.28)):
            t = i / sr
            env = math.exp(-t * 6.5)
            v = (math.sin(2 * math.pi * 220 * t) + math.sin(2 * math.pi * 207 * t)) * 0.3 * env
            foul.append(int(max(-1.0, min(1.0, v)) * 26000))
        self.sfx["foul"] = self._make_sound(foul)

        # 5. 1 vs 1 命運戰太鼓
        taiko = []
        for i in range(int(sr * 0.52)):
            t = i / sr
            freq = 120.0 * math.exp(-t * 2.2) + 46.0
            v = math.sin(2 * math.pi * freq * t) * math.exp(-t * 4.5) * 0.85
            taiko.append(int(max(-1.0, min(1.0, v)) * 30000))
        self.sfx["taiko"] = self._make_sound(taiko)

        # 6. 擺牌輕響
        place = []
        for i in range(int(sr * 0.06)):
            t = i / sr
            v = math.sin(2 * math.pi * 460 * t) * math.exp(-t * 50.0) * 0.45
            place.append(int(v * 24000))
        self.sfx["place"] = self._make_sound(place)

    def play_poem_audio(self, poem: Poem):
        if not self.ready or self.muted:
            return
        try:
            if poem.audio_path.exists():
                pygame.mixer.music.load(str(poem.audio_path))
                pygame.mixer.music.play()
        except Exception as exc:
            print(f"[Audio] 無法播放 {poem.audio_path.name}: {exc}")

    def stop_poem_audio(self):
        if not self.ready:
            return
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass

    def pause_poem_audio(self):
        if not self.ready:
            return
        try:
            pygame.mixer.music.pause()
        except Exception:
            pass

    def unpause_poem_audio(self):
        if not self.ready or self.muted:
            return
        try:
            pygame.mixer.music.unpause()
        except Exception:
            pass

    def is_music_busy(self) -> bool:
        if not self.ready or self.muted:
            return False
        try:
            return pygame.mixer.music.get_busy()
        except Exception:
            return False

    def play_sfx(self, name: str):
        if not self.ready or self.muted:
            return
        snd = self.sfx.get(name)
        if snd:
            snd.play()


class KarutaApp:
    """京都和室競技唐詩花牌 Pygame 主應用程式（純點擊拚手速版）。"""

    def __init__(self):
        pygame.init()
        pygame.display.set_caption("歌牌大作戰・絕句篇｜Tang Poetry Karuta")
        self.screen = pygame.display.set_mode((WINDOW_W, WINDOW_H))
        self.clock = pygame.time.Clock()

        self.bold_font_path, self.reg_font_path = find_crisp_fonts()
        self.fonts: dict[tuple[int, bool], pygame.font.Font] = {}
        self.text_cache: dict[tuple[str, int, bool, tuple[int, int, int]], pygame.Surface] = {}
        self.frame_cache: dict[tuple[int, int, str, int], pygame.Surface] = {}

        self.sound = SoundBank()
        intro_poem, poems = load_poems_dataset(PROJECT_ROOT)
        self.game = KarutaGame(
            intro_poem=intro_poem,
            all_poems=poems,
            on_play_audio=self.sound.play_poem_audio,
            on_stop_audio=self.sound.stop_poem_audio,
            on_sfx=self.sound.play_sfx,
            on_strike=self._spawn_strike_effect,
        )

        self.assets_dir = PROJECT_ROOT / "assets"
        self.custom_board_ui = False
        self.bg_surface = self._build_dojo_background()
        self.card_back_surf = self._render_card_back(CARD_W, CARD_H)
        self.card_front_cache: dict[tuple[str, int, int], pygame.Surface] = {}
        self.card_raw_images: dict[str, pygame.Surface] = {}
        self.cover_surface = self._load_cover_surface()
        self.setup_modal_surf = self._load_modal_surface("modal_setup", (920, 518))
        self.pause_modal_surf = self._load_modal_surface("modal_pause", (560, 315))
        self.rules_modal_surf = self._load_modal_surface("modal_rules_bg", (900, 506))
        self.win_modal_surf = self._load_modal_surface("modal_win", (720, 540))
        self.lose_modal_surf = self._load_modal_surface("modal_lose", (720, 540))
        self.panel_frame_src = self._load_panel_frame()

        # 點擊波紋特效清單
        self.click_ripples: list[dict] = []

        # 開場封面、暫停、規則與設定彈窗（開啟時皆會觸發完整暫停）
        self.show_cover_screen = self.cover_surface is not None
        self.show_pause_modal = False
        self.show_rules_modal = False
        self.show_settings_modal = not self.show_cover_screen
        self.pause_started_t: Optional[float] = None
        self.ui_buttons: dict[str, pygame.Rect] = {}

    def get_font(self, size: int, bold: bool = False) -> pygame.font.Font:
        """一律載入原生字體檔，絕不使用 set_bold(True) 假粗體避免筆畫扭曲。"""
        key = (size, bold)
        if key not in self.fonts:
            path = self.bold_font_path if bold else self.reg_font_path
            if path:
                self.fonts[key] = pygame.font.Font(path, size)
            else:
                self.fonts[key] = pygame.font.SysFont("microsoftjhenghei,simhei", size)
        return self.fonts[key]

    def render_text(self, text: str, size: int, color: tuple[int, int, int], bold: bool = False) -> pygame.Surface:
        """
        【2 倍超取樣抗鋸齒文字渲染（Supersampling）】
        先以 2 倍字級繪製（避開小字號 Hinting 1px/2px 粗細跳動問題），
        再以 smoothscale 縮回原尺寸並快取，讓每一個漢字筆畫粗細 100% 均勻滑順！
        """
        key = (text, size, bold, color)
        cached = self.text_cache.get(key)
        if cached is not None:
            return cached

        hi_font = self.get_font(size * 2, bold=bold)
        hi_surf = hi_font.render(text, True, color)
        target_w = max(1, round(hi_surf.get_width() / 2))
        target_h = max(1, round(hi_surf.get_height() / 2))
        smooth = pygame.transform.smoothscale(hi_surf, (target_w, target_h))

        if len(self.text_cache) > 700:
            self.text_cache.clear()
        self.text_cache[key] = smooth
        return smooth

    def measure_text_width(self, text: str, size: int, bold: bool = False) -> int:
        return round(self.get_font(size * 2, bold=bold).size(text)[0] / 2)

    # --- 1. 京都和室場景與清晰銳利正黑粗體歌牌 ---

    def _build_dojo_background(self) -> pygame.Surface:
        """優先載入 AI 古風書案與立軸捲軸介面圖 assets/board_ui.jpg；若無則退回程式繪製和室。"""
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            p = self.assets_dir / f"board_ui{ext}"
            if p.exists():
                try:
                    raw = pygame.image.load(str(p)).convert()
                    self.custom_board_ui = True
                    return pygame.transform.smoothscale(raw, (WINDOW_W, WINDOW_H))
                except Exception as exc:
                    print(f"[BoardUI] 無法載入 {p.name}: {exc}")

        surf = pygame.Surface((WINDOW_W, WINDOW_H))
        surf.fill(COL_WOOD_BG)

        for y in range(0, WINDOW_H, 48):
            pygame.draw.line(surf, COL_WOOD_LINE, (0, y), (WINDOW_W, y), 2)

        pygame.draw.rect(surf, (246, 239, 222), (0, 0, WINDOW_W, 54))
        pygame.draw.line(surf, COL_PINE, (0, 54), (WINDOW_W, 54), 2)

        frame_rect = pygame.Rect(TATAMI_LEFT - 10, TATAMI_TOP - 8, TATAMI_W + 20, TATAMI_H + 16)
        pygame.draw.rect(surf, (142, 102, 58), frame_rect, border_radius=6)

        tatami_rect = pygame.Rect(TATAMI_LEFT, TATAMI_TOP, TATAMI_W, TATAMI_H)
        pygame.draw.rect(surf, COL_TATAMI, tatami_rect)
        for y in range(TATAMI_TOP, TATAMI_TOP + TATAMI_H, 4):
            pygame.draw.line(surf, COL_TATAMI_WEAVE, (TATAMI_LEFT, y), (TATAMI_LEFT + TATAMI_W, y), 1)

        hem = 14
        pygame.draw.rect(surf, COL_PINE, (TATAMI_LEFT, TATAMI_TOP, TATAMI_W, hem))
        pygame.draw.rect(surf, COL_PINE, (TATAMI_LEFT, TATAMI_TOP + TATAMI_H - hem, TATAMI_W, hem))
        pygame.draw.rect(surf, COL_PINE, (TATAMI_LEFT, TATAMI_TOP, hem, TATAMI_H))
        pygame.draw.rect(surf, COL_PINE, (TATAMI_LEFT + TATAMI_W - hem, TATAMI_TOP, hem, TATAMI_H))

        inner_hem = pygame.Rect(TATAMI_LEFT + hem + 2, TATAMI_TOP + hem + 2, TATAMI_W - hem * 2 - 4, TATAMI_H - hem * 2 - 4)
        pygame.draw.rect(surf, COL_GOLD, inner_hem, 1)

        pygame.draw.line(surf, COL_PINE, (TATAMI_LEFT + hem, CENTER_Y), (TATAMI_LEFT + TATAMI_W - hem, CENTER_Y), 4)
        pygame.draw.line(surf, COL_GOLD_BRIGHT, (TATAMI_LEFT + hem, CENTER_Y), (TATAMI_LEFT + TATAMI_W - hem, CENTER_Y), 1)

        # 敵我標示置於中央線左右兩側，乾淨不擋任何牌
        f_zone = self.get_font(14, bold=True)
        for text, y_off, col in (("敵 陣 ▲", -24, COL_VERMILION), ("自 陣 ▼", 4, COL_PINE)):
            badge = pygame.Rect(TATAMI_LEFT + 18, CENTER_Y + y_off, 68, 20)
            pygame.draw.rect(surf, COL_WASHI, badge, border_radius=4)
            pygame.draw.rect(surf, col, badge, 1, border_radius=4)
            t_surf = f_zone.render(text, True, col)
            surf.blit(t_surf, t_surf.get_rect(center=badge.center))

        return surf

    def _load_custom_card_image(self, poem_id: str) -> Optional[pygame.Surface]:
        """若 assets/{poem_id}.jpg 或 .png 存在，則載入 AI 生成的完整成品牌圖片。"""
        if poem_id in self.card_raw_images:
            return self.card_raw_images[poem_id]
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            p = self.assets_dir / f"{poem_id}{ext}"
            if p.exists():
                try:
                    img = pygame.image.load(str(p)).convert_alpha()
                    self.card_raw_images[poem_id] = img
                    return img
                except Exception as exc:
                    print(f"[CardImage] 無法載入 {p.name}: {exc}")
        return None

    def get_card_front(self, poem: Poem, w: int = CARD_W, h: int = CARD_H) -> pygame.Surface:
        """
        優先載入 assets/{id}.jpg/.png 的 AI 完整水墨成品牌（自動平滑縮放並快取）；
        尚未提供圖片的詩詞則自動退回原程式繪製牌面。
        """
        key = (poem.id, w, h)
        if key in self.card_front_cache:
            return self.card_front_cache[key]

        custom_img = self._load_custom_card_image(poem.id)
        if custom_img is not None:
            surf = pygame.transform.smoothscale(custom_img, (w, h))
            self.card_front_cache[key] = surf
            return surf

        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        border = max(5, int(w * 0.05))

        pygame.draw.rect(surf, COL_PINE, (0, 0, w, h), border_radius=4)
        inner = pygame.Rect(border, border, w - border * 2, h - border * 2)
        pygame.draw.rect(surf, COL_WASHI, inner, border_radius=2)
        pygame.draw.rect(surf, COL_PINE_LIGHT, inner.inflate(-4, -4), 1)

        lines = poem.lower_lines
        n_chars = max(len(lines[0]), len(lines[1]))
        is_seven = n_chars >= 7

        # 2 倍超取樣繪製歌牌每個漢字＋精確墨水邊界置中，筆畫 100% 均勻對齊
        font_size = int(h * (0.112 if is_seven else 0.148))
        hi_font = self.get_font(font_size * 2, bold=True)

        top_pad = int(h * (0.125 if is_seven else 0.15))
        bot_pad = int(h * (0.125 if is_seven else 0.15))
        usable_h = h - top_pad - bot_pad
        step_y = usable_h / max(1, n_chars - 1)
        col_xs = [int(w * 0.69), int(w * 0.31)]

        for col_idx, line in enumerate(lines):
            cx = col_xs[col_idx]
            for row_idx, ch in enumerate(line):
                cy = int(top_pad + row_idx * step_y)
                raw_hi = hi_font.render(ch, True, COL_INK)
                bbox = raw_hi.get_bounding_rect()
                if bbox.width > 0 and bbox.height > 0:
                    glyph_hi = raw_hi.subsurface(bbox)
                    glyph = pygame.transform.smoothscale(
                        glyph_hi,
                        (max(1, round(bbox.width / 2)), max(1, round(bbox.height / 2))),
                    )
                    surf.blit(glyph, glyph.get_rect(center=(cx, cy)))
                else:
                    surf.blit(self.render_text(ch, font_size, COL_INK, bold=True), (cx, cy))

        self.card_front_cache[key] = surf
        return surf

    def _render_card_back(self, w: int, h: int) -> pygame.Surface:
        """優先載入 assets/back.jpg（灑金深綠和紙統一牌背），無圖時自動退回程式牌背。"""
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            p = self.assets_dir / f"back{ext}"
            if p.exists():
                try:
                    raw = pygame.image.load(str(p)).convert()
                    surf = pygame.transform.smoothscale(raw, (w, h)).convert_alpha()
                    pygame.draw.rect(surf, (24, 52, 38), (0, 0, w, h), 1)
                    return surf
                except Exception as exc:
                    print(f"[CardBack] 無法載入 {p.name}: {exc}")

        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(surf, COL_PINE, (0, 0, w, h), border_radius=4)
        pygame.draw.rect(surf, COL_GOLD, (6, 6, w - 12, h - 12), 2, border_radius=2)

        step = 18
        for y in range(10, h - 10, step):
            for x in range(10, w - 10, step):
                pts = [(x, y - 7), (x + 7, y), (x, y + 7), (x - 7, y)]
                pygame.draw.polygon(surf, (62, 110, 80), pts, 1)

        pygame.draw.circle(surf, COL_GOLD, (w // 2, h // 2), 20, 2)
        emblem = self.get_font(20, bold=True).render("唐", True, COL_GOLD_BRIGHT)
        surf.blit(emblem, emblem.get_rect(center=(w // 2, h // 2)))
        return surf

    def _load_cover_surface(self) -> Optional[pygame.Surface]:
        """載入 assets/cover.jpg 並平滑縮放至全視窗 1280x720。"""
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            p = self.assets_dir / f"cover{ext}"
            if p.exists():
                try:
                    raw = pygame.image.load(str(p)).convert()
                    return pygame.transform.smoothscale(raw, (WINDOW_W, WINDOW_H))
                except Exception as exc:
                    print(f"[Cover] 無法載入 {p.name}: {exc}")
        return None

    def _load_modal_surface(self, stem: str, size: tuple[int, int]) -> Optional[pygame.Surface]:
        """載入帶透明通道的彈窗底圖（assets/{stem}.png）並平滑縮放。"""
        for ext in (".png", ".webp", ".jpg", ".jpeg"):
            p = self.assets_dir / f"{stem}{ext}"
            if p.exists():
                try:
                    raw = pygame.image.load(str(p)).convert_alpha()
                    return pygame.transform.smoothscale(raw, size)
                except Exception as exc:
                    print(f"[Modal] 無法載入 {p.name}: {exc}")
        return None

    def _load_panel_frame(self) -> Optional[pygame.Surface]:
        """載入 assets/panel_frame.png 並自動裁切至精準對稱的不透明邊界，供九宮格無變形縮放。"""
        for ext in (".png", ".webp"):
            p = self.assets_dir / f"panel_frame{ext}"
            if p.exists():
                try:
                    raw = pygame.image.load(str(p)).convert_alpha()
                    w, h = raw.get_size()
                    # 用 alpha > 40 找對稱實線外框（過濾極淡雜點）
                    mnx, mny, mxx, mxy = w, h, 0, 0
                    for y in range(0, h, 4):
                        for x in range(0, w, 4):
                            if raw.get_at((x, y)).a > 40:
                                if x < mnx:
                                    mnx = x
                                if x > mxx:
                                    mxx = x
                                if y < mny:
                                    mny = y
                                if y > mxy:
                                    mxy = y
                    if mxx > mnx and mxy > mny:
                        mnx = max(0, mnx - 2)
                        mny = max(0, mny - 2)
                        mxx = min(w - 1, mxx + 2)
                        mxy = min(h - 1, mxy + 2)
                        return raw.subsurface(pygame.Rect(mnx, mny, mxx - mnx + 1, mxy - mny + 1)).copy()
                    return raw
                except Exception as exc:
                    print(f"[Frame] 無法載入 {p.name}: {exc}")
        return None

    def _draw_cover_screen(self):
        """獨立開場封面頁：全螢幕水墨主視覺＋下方半透明呼吸字樣「— 點擊開始遊戲 —」。"""
        self.ui_buttons.clear()
        if self.cover_surface is not None:
            self.screen.blit(self.cover_surface, (0, 0))
        else:
            self.screen.fill(COL_WASHI)

        # 輕柔半透明呼吸墨字（透明度在 125~215 之間緩慢起伏，典雅不搶封面）
        pulse = 0.5 + 0.5 * math.sin(time.perf_counter() * 2.6)
        alpha = int(125 + 90 * pulse)

        prompt_surf = self.render_text("— 點擊開始遊戲 —", 26, COL_INK, bold=True).copy()
        prompt_surf.set_alpha(alpha)
        rect = prompt_surf.get_rect(centerx=WINDOW_W // 2, centery=612)
        self.screen.blit(prompt_surf, rect)

    # --- 2. 畫面渲染管線 ---

    def render(self):
        if self.show_cover_screen:
            self._draw_cover_screen()
            pygame.display.flip()
            return

        # 若尚未開始對局且正在設定頁，以柔和封面當底圖更有整體感
        if self.game.state == GameState.SETUP and self.cover_surface is not None:
            self.screen.blit(self.cover_surface, (0, 0))
            self.ui_buttons.clear()
            if self.show_settings_modal:
                self._draw_setup_modal()
            if self.show_rules_modal:
                self._draw_rules_modal()
            pygame.display.flip()
            return

        self.screen.blit(self.bg_surface, (0, 0))
        self.ui_buttons.clear()

        self._draw_slots()
        self._draw_cards()
        self._draw_click_ripples()
        self._draw_top_hud()
        self._draw_right_panel()

        if self.game.unmeisen_banner_timer > 0:
            self._draw_unmeisen_banner()

        if self.game.state == GameState.GAME_OVER and not self.show_settings_modal:
            self._draw_gameover_modal()

        if self.show_pause_modal:
            self._draw_pause_modal()

        if self.show_settings_modal:
            self._draw_setup_modal()

        if self.show_rules_modal:
            self._draw_rules_modal()

        pygame.display.flip()

    def _draw_slots(self):
        highlight_empty = (
            self.game.state == GameState.PLACE_RECEIVED
            or (self.game.state == GameState.MEMORIZE and self.game.selected_memo_card is not None)
        )
        empty_ids = {s.id for s in self.game.empty_slots("player")} if highlight_empty else set()
        pulse = 0.5 + 0.5 * math.sin(time.perf_counter() * 6.0)

        for s in self.game.slots:
            rect = pygame.Rect(int(s.cx - CARD_W / 2), int(s.cy - CARD_H / 2), CARD_W, CARD_H)
            if s.id in empty_ids:
                glow = pygame.Surface((CARD_W, CARD_H), pygame.SRCALPHA)
                glow.fill((236, 194, 92, int(68 + 64 * pulse)))
                self.screen.blit(glow, rect.topleft)
                pygame.draw.rect(self.screen, COL_GOLD_BRIGHT, rect, 3, border_radius=4)
                hint = self.render_text("點此擺放", 15, COL_WASHI, bold=True)
                self.screen.blit(hint, hint.get_rect(center=rect.center))
            elif not self.custom_board_ui:
                pygame.draw.rect(self.screen, (186, 176, 126), rect, 1, border_radius=4)

    def _draw_cards(self):
        order = sorted(
            self.game.active_cards(),
            key=lambda c: 2 if c.mode in ("physics", "tween") else (1 if c.highlight else 0),
        )

        for card in order:
            flip_cos = math.cos(card.flip_phase)
            show_front = flip_cos >= 0
            base_surf = self.get_card_front(card.poem) if show_front else self.card_back_surf

            scale_x = max(0.08, abs(flip_cos))
            if scale_x < 0.99:
                work_surf = pygame.transform.smoothscale(base_surf, (max(4, int(CARD_W * scale_x)), CARD_H))
            else:
                work_surf = base_surf

            rot_surf = pygame.transform.rotate(work_surf, -card.angle)
            rect = rot_surf.get_rect(center=(int(card.x), int(card.y)))

            # 陰影隨卡牌同步旋轉（避免傾斜飛出時出現方形黑框陰影）
            shadow_off = 7 if card.mode in ("physics", "tween") else 3
            base_shadow = pygame.Surface(work_surf.get_size(), pygame.SRCALPHA)
            base_shadow.fill((45, 36, 20, 50))
            rot_shadow = pygame.transform.rotate(base_shadow, -card.angle) if abs(card.angle) > 0.5 else base_shadow
            self.screen.blit(rot_shadow, rot_shadow.get_rect(center=(int(card.x) + shadow_off, int(card.y) + shadow_off)).topleft)

            # 僅於靜止／可選狀態繪製發光框，已刪除犯規紅框且飛出旋轉中不畫方框
            if card.highlight in ("selected", "sendable", "target") and card.mode != "physics":
                hl_colors = {
                    "selected": COL_GOLD_BRIGHT,
                    "sendable": COL_GOLD_BRIGHT,
                    "target": (42, 168, 92),
                }
                pygame.draw.rect(self.screen, hl_colors[card.highlight], rect.inflate(10, 10), 4, border_radius=6)

            self.screen.blit(rot_surf, rect.topleft)

    def _spawn_strike_effect(self, actor: str, x: float, y: float, kind: str):
        """我方或對手出手拍牌時，在牌位產生明顯的雙環衝擊波紋＋角色浮動標示。"""
        self.click_ripples.append({
            "pos": (int(x), int(y)),
            "actor": actor,
            "kind": kind,
            "life": 0.95,
            "max_life": 0.95,
        })

    def _draw_click_ripples(self):
        """繪製我方（松綠流金）與對手（朱紅墨影）出手時的雙環衝擊波紋、飛白放射紋與浮動小印標。"""
        palette = {
            ("player", "hit"):  ((42, 162, 104), (244, 206, 98),  COL_PINE,      COL_GOLD_BRIGHT, "我方搶牌"),
            ("player", "miss"): ((214, 174, 84), (168, 150, 118), (96, 84, 62),  COL_GOLD,        "我方・同陣免罰"),
            ("player", "foul"): ((216, 52, 42),  (246, 178, 92),  COL_VERMILION, COL_GOLD_BRIGHT, "我方・犯規"),
            ("ai", "hit"):      ((208, 46, 38),  (246, 198, 102), (146, 34, 28), (246, 204, 116), "對手搶牌"),
            ("ai", "foul"):     ((224, 110, 42), (244, 206, 98),  (164, 72, 26), COL_GOLD_BRIGHT, "對手・犯規"),
        }

        for rp in self.click_ripples:
            u = 1.0 - (rp["life"] / rp["max_life"])
            ease = 1.0 - (1.0 - u) ** 2
            cx, cy = rp["pos"]
            key = (rp.get("actor", "player"), rp.get("kind", "hit"))
            ring1, ring2, pill_bg, pill_border, label = palette.get(key, palette[("player", "hit")])

            # 1. 雙環衝擊波紋＋落點瞬閃＋八方飛白線
            fx_size = 180
            half = fx_size // 2
            fx = pygame.Surface((fx_size, fx_size), pygame.SRCALPHA)

            ring_alpha = int(235 * max(0.0, 1.0 - u * 1.15))
            if ring_alpha > 4:
                if u < 0.28:
                    flash_a = int(130 * (1.0 - u / 0.28))
                    pygame.draw.circle(fx, (*ring2, flash_a), (half, half), int(20 + u * 50))

                r_outer = int(16 + ease * 62)
                w_outer = max(1, int(5 * (1.0 - u)))
                pygame.draw.circle(fx, (*ring1, ring_alpha), (half, half), r_outer, w_outer)

                r_inner = int(8 + ease * 42)
                w_inner = max(1, int(3 * (1.0 - u)))
                pygame.draw.circle(fx, (*ring2, int(ring_alpha * 0.9)), (half, half), r_inner, w_inner)

                if u < 0.48:
                    spark_a = int(210 * (1.0 - u / 0.48))
                    r0 = int(18 + u * 44)
                    r1 = int(32 + u * 72)
                    for k in range(8):
                        ang = k * (math.pi / 4.0) + (0.2 if key[0] == "ai" else 0.0)
                        p0 = (half + int(math.cos(ang) * r0), half + int(math.sin(ang) * r0))
                        p1 = (half + int(math.cos(ang) * r1), half + int(math.sin(ang) * r1))
                        pygame.draw.line(fx, (*ring2, spark_a), p0, p1, 2)

            self.screen.blit(fx, (cx - half, cy - half))

            # 2. 浮動角色印標（清楚顯示我方／對手出手）
            badge_alpha = int(255 * max(0.0, min(1.0, (1.0 - u) / 0.42)))
            if badge_alpha > 6:
                txt = self.render_text(label, 14, COL_WASHI, bold=True)
                pw, ph = txt.get_width() + 20, txt.get_height() + 10
                pill = pygame.Surface((pw, ph), pygame.SRCALPHA)
                pygame.draw.rect(pill, (*pill_bg, 232), (0, 0, pw, ph), border_radius=ph // 2)
                pygame.draw.rect(pill, (*pill_border, 255), (0, 0, pw, ph), 2, border_radius=ph // 2)
                pill.blit(txt, txt.get_rect(center=(pw // 2, ph // 2)))
                pill.set_alpha(badge_alpha)
                float_y = int(cy - 22 - ease * 30)
                self.screen.blit(pill, pill.get_rect(centerx=cx, centery=max(62, float_y)))

    def _draw_top_hud(self):
        p_cnt, a_cnt = self.game.counts()

        phase_map = {
            GameState.SETUP: "開局準備",
            GameState.MEMORIZE: f"背牌階段  倒數 {int(max(0, self.game.memo_remaining)):02d} 秒",
            GameState.INTRO_POEM: "序詩詠唱《望廬山瀑布》",
            GameState.COMPETING: f"第 {self.game.round_num} 首",
            GameState.SEND_CARD: (
                f"雙重罰牌：請連續點擊「自陣」牌送給對手（剩 {self.game.pending_send_count} 張）"
                if self.game.pending_send_count > 1
                else "手動送牌：請點擊一張「自陣」牌送給對手"
            ),
            GameState.PLACE_RECEIVED: "受牌擺放：請點擊「自陣」發光空位放置",
            GameState.ROUND_SUMMARY: "本回合結算",
            GameState.GAME_OVER: "對局結束",
        }
        phase_str = phase_map.get(self.game.state, "")

        if self.custom_board_ui:
            # 1. 精準填入原圖左上「敵陣 [N] 張」與「自陣 [N] 張」的數字留白區
            num_color = (252, 238, 198)
            a_surf = self.render_text(str(a_cnt), 21, num_color, bold=True)
            p_surf = self.render_text(str(p_cnt), 21, num_color, bold=True)
            self.screen.blit(a_surf, a_surf.get_rect(center=(89, 24)))
            self.screen.blit(p_surf, p_surf.get_rect(center=(217, 24)))

            # 2. 精準填入中央和紙捲軸條（x=396..884, y=6..44）
            st_surf = self.render_text(phase_str, 16, COL_PINE, bold=True)
            self.screen.blit(st_surf, st_surf.get_rect(center=(640, 25)))

            # 3. 直接綁定原圖右上角「暫停 ||」與「規則 ?」按鈕（懸停時顯示細緻金光框）
            pause_rect = pygame.Rect(1088, 8, 80, 34)
            rules_rect = pygame.Rect(1178, 8, 80, 34)
            self.ui_buttons["open_pause"] = pause_rect
            self.ui_buttons["open_rules"] = rules_rect
            mpos = pygame.mouse.get_pos()
            for r in (pause_rect, rules_rect):
                if r.collidepoint(mpos):
                    pygame.draw.rect(self.screen, COL_GOLD_BRIGHT, r, 2, border_radius=6)
            return

        # 若無 board_ui.jpg 時之程式備援 HUD
        f_sm = self.get_font(15, bold=True)
        f_num = self.get_font(20, bold=True)
        enemy_pill = pygame.Rect(20, 10, 118, 34)
        self._draw_pill(enemy_pill, COL_WASHI, COL_VERMILION)
        self.screen.blit(f_sm.render("敵陣", True, COL_INK), (32, 17))
        self.screen.blit(f_num.render(str(a_cnt), True, COL_VERMILION), (74, 13))
        self.screen.blit(f_sm.render("張", True, COL_INK), (104, 17))

        self_pill = pygame.Rect(148, 10, 118, 34)
        self._draw_pill(self_pill, COL_WASHI, COL_PINE)
        self.screen.blit(f_sm.render("自陣", True, COL_INK), (160, 17))
        self.screen.blit(f_num.render(str(p_cnt), True, COL_PINE), (202, 13))
        self.screen.blit(f_sm.render("張", True, COL_INK), (232, 17))

        status_rect = pygame.Rect(284, 10, 560, 34)
        self._draw_pill(status_rect, COL_WASHI, COL_PINE)
        st_text = f_sm.render(phase_str, True, COL_PINE)
        self.screen.blit(st_text, st_text.get_rect(center=status_rect.center))
        self._draw_button("open_rules", pygame.Rect(1094, 10, 74, 34), "規則", bg=COL_WASHI, fg=COL_PINE, border=COL_PINE)
        self._draw_button("back_setup", pygame.Rect(1178, 10, 82, 34), "設定", bg=COL_PINE, fg=COL_WASHI, border=COL_PINE)

    def _draw_scroll_bottom_button(self, btn_id: Optional[str], label: str):
        """直接對齊右側立軸捲軸最底部的原圖朱紅金框按鈕（x=974..1220, y=626..668）。"""
        rect = pygame.Rect(974, 626, 246, 42)
        if not self.custom_board_ui:
            pygame.draw.rect(self.screen, COL_VERMILION, rect, border_radius=8)
            pygame.draw.rect(self.screen, COL_VERMILION_DARK, rect, 2, border_radius=8)

        if btn_id is not None:
            self.ui_buttons[btn_id] = rect
            if rect.collidepoint(pygame.mouse.get_pos()):
                hover_glow = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
                hover_glow.fill((255, 232, 168, 38))
                self.screen.blit(hover_glow, rect.topleft)
                pygame.draw.rect(self.screen, COL_GOLD_BRIGHT, rect, 2, border_radius=5)

        fsize = 16
        while fsize > 12 and self.measure_text_width(label, fsize, bold=True) > rect.w - 38:
            fsize -= 1
        txt = self.render_text(label, fsize, (252, 246, 232), bold=True)
        self.screen.blit(txt, txt.get_rect(center=rect.center))

    def _draw_right_panel(self):
        """直接繪製在右側水墨立軸捲軸宣紙區內（x=954..1240, centerx=1097, y=92..680）。"""
        scroll_cx = 1097
        content_left = 972
        content_w = 250

        if not self.custom_board_ui:
            panel = pygame.Rect(926, 66, 334, 634)
            pygame.draw.rect(self.screen, COL_WASHI_PANEL, panel, border_radius=10)
            pygame.draw.rect(self.screen, COL_PINE, panel, 2, border_radius=10)

        def draw_header(title: str, color=COL_PINE):
            fsize = 19
            while fsize > 14 and self.measure_text_width(title, fsize, bold=True) > content_w:
                fsize -= 1
            ts = self.render_text(title, fsize, color, bold=True)
            self.screen.blit(ts, ts.get_rect(centerx=scroll_cx, centery=118))
            pygame.draw.line(self.screen, COL_GOLD, (content_left, 138), (content_left + content_w, 138), 1)

        if self.game.state == GameState.MEMORIZE:
            draw_header("背牌即時放大鏡", COL_PINE)

            mx, my = pygame.mouse.get_pos()
            hovered = self.game.hovered_card(mx, my) or self.game.selected_memo_card
            if hovered is not None:
                zoom = self.get_card_front(hovered.poem, w=206, h=282)
                self.screen.blit(zoom, (scroll_cx - 103, 152))
                owner_tag = "自陣牌（可點選換位）" if hovered.owner == "player" else "敵陣牌（放大預覽）"
                tag_surf = self.render_text(owner_tag, 15, COL_VERMILION if hovered.owner == "ai" else COL_PINE, bold=True)
                self.screen.blit(tag_surf, tag_surf.get_rect(centerx=scroll_cx, top=446))
            else:
                self._draw_wrapped_text(
                    "將滑鼠移到場上任一張牌，此處將以 2 倍特大字預覽，方便快速記憶！\n\n點擊自陣兩張牌可互換位置，或點擊空位調整陣形。",
                    pygame.Rect(content_left, 168, content_w, 260),
                    15,
                    COL_INK_SOFT,
                    bold=False,
                )

            self._draw_scroll_bottom_button("skip_memo", "立即開始")

        elif self.game.state == GameState.INTRO_POEM:
            draw_header("序詩詠唱", COL_PINE)
            intro = self.game.intro_poem
            meta = self.render_text(f"《{intro.title}》唐・{intro.author}", 15, COL_VERMILION, bold=True)
            self.screen.blit(meta, meta.get_rect(centerx=scroll_cx, top=152))
            intro_lines = self._format_poem_lines(intro.upper, intro.lower)
            end_y = self._draw_wrapped_text(intro_lines, pygame.Rect(content_left + 8, 192, content_w - 12, 160), 18, COL_INK, bold=True)
            self._draw_wrapped_text(
                "本首為正式開賽前之序詩，不計分、不可搶牌，請適應讀手語速與節奏。",
                pygame.Rect(content_left, max(352, end_y + 18), content_w, 120),
                14,
                COL_INK_SOFT,
                bold=False,
            )
            self._draw_scroll_bottom_button("skip_intro", "立即開始")

        elif self.game.state == GameState.COMPETING:
            draw_header(f"第 {self.game.round_num} 首", COL_PINE)

            preset = DIFFICULTY_PRESETS[self.game.difficulty]
            poem = self.game.current_poem
            if poem and preset["show_lower_hint"]:
                # 簡易：古風朱文印章框（下句首字提示）＋上句詠唱
                lower_first_char = poem.lower_lines[0][0]
                seal = pygame.Rect(scroll_cx - 88, 150, 176, 142)
                self._draw_antique_frame(seal, theme="vermilion", alpha=224)
                lbl = self.render_text("下句首字提示", 14, COL_VERMILION, bold=True)
                self.screen.blit(lbl, lbl.get_rect(centerx=seal.centerx, top=164))
                pygame.draw.line(self.screen, (206, 152, 112), (seal.left + 32, 188), (seal.right - 32, 188), 1)
                k_surf = self.render_text(lower_first_char, 62, COL_VERMILION_DARK, bold=True)
                self.screen.blit(k_surf, k_surf.get_rect(centerx=seal.centerx, centery=240))

                if preset["show_upper"]:
                    upper_lines = self._format_poem_lines(poem.upper)
                    self._draw_wrapped_text(
                        f"上句詠唱：\n{upper_lines}",
                        pygame.Rect(content_left + 4, 310, content_w - 4, 110),
                        16,
                        COL_INK,
                        bold=True,
                    )
            elif poem and preset["show_upper"]:
                # 中等：古風松綠回紋雕花框（僅提示上句詠唱）
                card_box = pygame.Rect(content_left - 4, 214, content_w + 8, 160)
                self._draw_antique_frame(card_box, theme="pine", alpha=220)
                lbl = self.render_text("上句詠唱提示", 15, COL_PINE, bold=True)
                self.screen.blit(lbl, lbl.get_rect(centerx=card_box.centerx, top=232))
                pygame.draw.line(self.screen, COL_GOLD, (card_box.left + 26, 260), (card_box.right - 26, 260), 1)
                upper_lines = self._format_poem_lines(poem.upper)
                self._draw_wrapped_text(
                    upper_lines,
                    pygame.Rect(card_box.left + 24, 276, card_box.width - 48, 84),
                    18,
                    COL_INK,
                    bold=True,
                )

            btn_lbl = "本首已出手・等待對手" if self.game.player_struck_this_round else "點擊歌牌搶牌"
            self._draw_scroll_bottom_button(None, btn_lbl)

        elif self.game.state == GameState.SEND_CARD:
            rem_send = max(1, self.game.pending_send_count)
            send_title = f"雙重罰牌・送牌（剩 {rem_send} 張）" if rem_send > 1 else "手動送牌"
            draw_header(send_title, COL_VERMILION)
            send_desc = (
                f"觸發雙重罰牌！請連續點擊亮起黃框的「自陣」卡牌送給對手（尚須送出 {rem_send} 張）。"
                if rem_send > 1
                else "你成功攻破敵陣或對手犯規！\n\n請點擊亮起黃框的「自陣」任一張卡牌，將它送往敵陣（自陣張數 -1）。"
            )
            text_end_y = self._draw_wrapped_text(
                send_desc,
                pygame.Rect(content_left, 152, content_w, 160),
                15,
                COL_INK,
                bold=False,
            )
            mx, my = pygame.mouse.get_pos()
            hovered = self.game.hovered_card(mx, my)
            if hovered and hovered.owner == "player":
                card_top = max(276, text_end_y + 14)
                avail_h = max(160, 610 - card_top)
                zh = min(246, avail_h)
                zw = round(zh * 180 / 246)
                zoom = self.get_card_front(hovered.poem, w=zw, h=zh)
                self.screen.blit(zoom, (scroll_cx - zw // 2, card_top))
            self._draw_scroll_bottom_button(None, f"請點「自陣」黃框牌（剩 {rem_send} 張）" if rem_send > 1 else "請點「自陣」黃框牌送出")

        elif self.game.state == GameState.PLACE_RECEIVED:
            rem_recv = 1 + max(0, self.game.pending_receive_count)
            recv_title = f"雙重罰牌・受牌（剩 {rem_recv} 張）" if rem_recv > 1 else "受牌擺放（選空位）"
            draw_header(recv_title, COL_VERMILION)
            if self.game.holding_card:
                p = self.game.holding_card.poem
                extra_note = f"\n（尚有 {self.game.pending_receive_count} 張待收）" if self.game.pending_receive_count > 0 else ""
                text_end_y = self._draw_wrapped_text(
                    f"對手送來《{p.title}》{extra_note}\n請點「自陣」發光空位擺放：",
                    pygame.Rect(content_left, 148, content_w, 120),
                    15,
                    COL_INK,
                    bold=True,
                )
                card_top = max(214, text_end_y + 12)
                avail_h = max(180, 610 - card_top)
                zh = min(266, avail_h)
                zw = round(zh * 194 / 266)
                zoom = self.get_card_front(p, w=zw, h=zh)
                self.screen.blit(zoom, (scroll_cx - zw // 2, card_top))
            self._draw_scroll_bottom_button(None, "請點「自陣」發光空位")

        elif self.game.state == GameState.ROUND_SUMMARY and self.game.summary_info:
            info = self.game.summary_info
            poem: Poem = info["poem"]
            badge_col = COL_PINE if info["kind"] == "win" else (COL_VERMILION if info["kind"] == "foul" else COL_INK_SOFT)
            draw_header(info["badge"], badge_col)

            title_sz = 15
            while title_sz > 13 and self.measure_text_width(info["title"], title_sz, bold=True) > content_w:
                title_sz -= 1
            title_end_y = self._draw_wrapped_text(
                info["title"], pygame.Rect(content_left, 146, content_w, 60), title_sz, badge_col, bold=True, line_gap=3
            )
            detail_end_y = self._draw_wrapped_text(
                info["detail"], pygame.Rect(content_left, title_end_y + 4, content_w, 72), 13, COL_INK_SOFT, bold=False, line_gap=3
            )

            # 古風回紋雕花宣紙學習卡（完全動態對齊，確保任何長詩題與長詳解都不重疊）
            study_top = max(254, detail_end_y + 8)
            study_bottom = 612
            study = pygame.Rect(content_left - 8, study_top, content_w + 16, max(260, study_bottom - study_top))
            self._draw_antique_frame(study, theme="pine", alpha=210)

            inner_x = study.left + 26
            inner_w = study.width - 52
            title_str = f"《{poem.title}》"
            t_sz = 17
            while t_sz > 13 and self.measure_text_width(title_str, t_sz, bold=True) > inner_w:
                t_sz -= 1
            t_surf = self.render_text(title_str, t_sz, COL_PINE, bold=True)
            t_y = study.top + 20
            self.screen.blit(t_surf, (inner_x, t_y))

            a_y = t_y + t_surf.get_height() + 4
            a_surf = self.render_text(f"唐・{poem.author}", 13, COL_VERMILION, bold=False)
            self.screen.blit(a_surf, (inner_x, a_y))

            div_y = a_y + a_surf.get_height() + 7
            pygame.draw.line(self.screen, (206, 178, 122), (inner_x, div_y), (study.right - 26, div_y), 1)

            full_four_lines = self._format_poem_lines(poem.upper, poem.lower)
            poem_end_y = self._draw_wrapped_text(
                full_four_lines,
                pygame.Rect(inner_x, div_y + 8, inner_w, 140),
                15,
                COL_INK,
                bold=True,
                line_gap=4,
            )
            meaning_top = poem_end_y + 8
            meaning_avail = max(40, study.bottom - 20 - meaning_top)
            m_sz = 13 if meaning_avail >= 80 else 12
            self._draw_wrapped_text(
                f"詩意：{poem.meaning}",
                pygame.Rect(inner_x, meaning_top, inner_w, meaning_avail),
                m_sz,
                COL_INK_SOFT,
                bold=False,
                line_gap=3,
            )

            rem_sec = max(1, math.ceil(self.game.summary_duration_s - self.game.state_timer))
            self._draw_scroll_bottom_button("next_round", f"下一首詠唱 ({rem_sec}s)")

    def _draw_setup_modal(self):
        self.ui_buttons.clear()
        dim = pygame.Surface((WINDOW_W, WINDOW_H), pygame.SRCALPHA)
        dim.fill((36, 28, 18, 140))
        self.screen.blit(dim, (0, 0))

        if self.setup_modal_surf is not None:
            mw, mh = self.setup_modal_surf.get_size()
            mx0 = (WINDOW_W - mw) // 2
            my0 = (WINDOW_H - mh) // 2
            self.screen.blit(self.setup_modal_surf, (mx0, my0))

            def nrect(nx: float, ny: float, nw: float, nh: float) -> pygame.Rect:
                return pygame.Rect(mx0 + round(nx * mw), my0 + round(ny * mh), round(nw * mw), round(nh * mh))

            mpos = pygame.mouse.get_pos()
            options = [
                ("set_diff_beginner", nrect(0.1316, 0.4020, 0.2368, 0.0837), "簡易 (提示上句+首字)", self.game.difficulty == "beginner", 17, False),
                ("set_diff_intermediate", nrect(0.3816, 0.4020, 0.2368, 0.0837), "中等 (提示上句)", self.game.difficulty == "intermediate", 18, False),
                ("set_diff_master", nrect(0.6309, 0.4020, 0.2368, 0.0837), "困難 (無提示)", self.game.difficulty == "master", 18, False),
                ("set_cards_2", nrect(0.1316, 0.5908, 0.1096, 0.0837), "2 vs 2", self.game.cards_per_side == 2, 18, True),
                ("set_cards_4", nrect(0.2515, 0.5908, 0.1096, 0.0837), "4 vs 4", self.game.cards_per_side == 4, 18, True),
                ("set_cards_6", nrect(0.3713, 0.5908, 0.1096, 0.0837), "6 vs 6", self.game.cards_per_side == 6, 18, True),
                ("set_memo_20", nrect(0.5184, 0.5908, 0.1096, 0.0837), "20 秒", self.game.memorize_sec == 20, 18, False),
                ("set_memo_30", nrect(0.6390, 0.5908, 0.1088, 0.0837), "30 秒", self.game.memorize_sec == 30, 18, False),
                ("set_memo_60", nrect(0.7588, 0.5908, 0.1088, 0.0837), "60 秒", self.game.memorize_sec == 60, 18, False),
            ]
            for btn_id, r, label, active, fsize, cover_bg in options:
                self.ui_buttons[btn_id] = r
                hovered = r.collidepoint(mpos)
                if active:
                    inner = r.inflate(-6, -6)
                    pygame.draw.rect(self.screen, COL_PINE, inner, border_radius=6)
                    pygame.draw.rect(self.screen, COL_GOLD, inner.inflate(-4, -4), 1, border_radius=4)
                    txt = self.render_text(label, fsize, COL_WASHI, bold=True)
                    self.screen.blit(txt, txt.get_rect(center=r.center))
                else:
                    if cover_bg:
                        # 以同色宣紙底無縫覆蓋原圖舊牌數文字，完整保留外框雕花與金線
                        patch = r.inflate(-14, -14)
                        pygame.draw.rect(self.screen, (244, 236, 217), patch, border_radius=4)
                        txt = self.render_text(label, fsize, COL_INK, bold=True)
                        self.screen.blit(txt, txt.get_rect(center=r.center))
                    if hovered:
                        glow = pygame.Surface((r.w - 6, r.h - 6), pygame.SRCALPHA)
                        glow.fill((214, 176, 86, 48))
                        self.screen.blit(glow, (r.x + 3, r.y + 3))
                        pygame.draw.rect(self.screen, COL_GOLD_BRIGHT, r.inflate(-2, -2), 2, border_radius=7)

            r_start = nrect(0.3713, 0.7320, 0.2596, 0.0928)
            self.ui_buttons["start_game"] = r_start
            if r_start.collidepoint(mpos):
                glow = pygame.Surface((r_start.w, r_start.h), pygame.SRCALPHA)
                glow.fill((255, 234, 172, 38))
                self.screen.blit(glow, r_start.topleft)
                pygame.draw.rect(self.screen, COL_GOLD_BRIGHT, r_start, 2, border_radius=7)
            return

        # 若無 modal_setup.png 時之程式備援設定視窗
        box = pygame.Rect(250, 146, 780, 428)
        pygame.draw.rect(self.screen, COL_WASHI, box, border_radius=14)
        pygame.draw.rect(self.screen, COL_PINE, box, 3, border_radius=14)
        pygame.draw.rect(self.screen, COL_GOLD, box.inflate(-14, -14), 1, border_radius=10)

        seal = pygame.Rect(286, 178, 58, 58)
        pygame.draw.rect(self.screen, COL_VERMILION, seal, border_radius=8)
        t_em = self.render_text("唐", 34, COL_WASHI, bold=True)
        self.screen.blit(t_em, t_em.get_rect(center=seal.center))

        title_surf = self.render_text("遊戲設定", 32, COL_INK, bold=True)
        self.screen.blit(title_surf, title_surf.get_rect(left=362, centery=seal.centery))
        pygame.draw.line(self.screen, COL_GOLD, (286, 252), (994, 252), 1)

        # 1. 難度
        self.screen.blit(self.render_text("1. 難度", 16, COL_PINE, bold=True), (292, 270))
        diffs = [
            ("beginner", "簡易 (提示上句+首字)"),
            ("intermediate", "中等 (提示上句)"),
            ("master", "困難 (無提示)"),
        ]
        for i, (key, label) in enumerate(diffs):
            r = pygame.Rect(292 + i * 234, 302, 224, 44)
            active = self.game.difficulty == key
            self._draw_button(
                f"set_diff_{key}", r, label,
                bg=COL_PINE if active else COL_WASHI_PANEL,
                fg=COL_WASHI if active else COL_INK,
                border=COL_PINE,
                font_size=15,
            )

        # 2. 每方上場牌數 & 3. 背牌時間
        self.screen.blit(self.render_text("2. 每方上場牌數", 16, COL_PINE, bold=True), (292, 372))
        for i, n in enumerate((2, 4, 6)):
            r = pygame.Rect(292 + i * 108, 404, 98, 40)
            active = self.game.cards_per_side == n
            self._draw_button(
                f"set_cards_{n}", r, f"{n} vs {n}",
                bg=COL_PINE if active else COL_WASHI_PANEL,
                fg=COL_WASHI if active else COL_INK,
                border=COL_PINE,
            )

        self.screen.blit(self.render_text("3. 背牌時間", 16, COL_PINE, bold=True), (656, 372))
        for i, sec in enumerate((20, 30, 60)):
            r = pygame.Rect(656 + i * 106, 404, 96, 40)
            active = self.game.memorize_sec == sec
            self._draw_button(
                f"set_memo_{sec}", r, f"{sec} 秒",
                bg=COL_PINE if active else COL_WASHI_PANEL,
                fg=COL_WASHI if active else COL_INK,
                border=COL_PINE,
            )

        self._draw_button("start_game", pygame.Rect(480, 484, 320, 56), "開 啟 新 對 局", bg=COL_VERMILION, fg=COL_WASHI, border=COL_VERMILION_DARK, font_size=21)

    def _draw_pause_modal(self):
        """對局暫停彈窗：使用古紙主視覺（assets/modal_pause.png），僅保留「繼續」與「結束」。"""
        self.ui_buttons.clear()
        dim = pygame.Surface((WINDOW_W, WINDOW_H), pygame.SRCALPHA)
        dim.fill((36, 28, 18, 150))
        self.screen.blit(dim, (0, 0))

        if self.pause_modal_surf is not None:
            pw, ph = self.pause_modal_surf.get_size()
            px0 = (WINDOW_W - pw) // 2
            py0 = (WINDOW_H - ph) // 2
            self.screen.blit(self.pause_modal_surf, (px0, py0))

            r_resume = pygame.Rect(px0 + round(0.103 * pw), py0 + round(0.480 * ph), round(0.370 * pw), round(0.236 * ph))
            r_end = pygame.Rect(px0 + round(0.527 * pw), py0 + round(0.480 * ph), round(0.370 * pw), round(0.236 * ph))
            self.ui_buttons["resume_game"] = r_resume
            self.ui_buttons["end_match"] = r_end

            mpos = pygame.mouse.get_pos()
            for r in (r_resume, r_end):
                if r.collidepoint(mpos):
                    glow = pygame.Surface((r.w - 6, r.h - 6), pygame.SRCALPHA)
                    glow.fill((255, 236, 178, 36))
                    self.screen.blit(glow, (r.x + 3, r.y + 3))
                    pygame.draw.rect(self.screen, COL_GOLD_BRIGHT, r.inflate(-2, -2), 2, border_radius=10)
            return

        # 備援程式暫停框
        box = pygame.Rect(420, 250, 440, 220)
        pygame.draw.rect(self.screen, COL_WASHI, box, border_radius=14)
        pygame.draw.rect(self.screen, COL_PINE, box, 3, border_radius=14)
        pygame.draw.rect(self.screen, COL_GOLD, box.inflate(-14, -14), 1, border_radius=10)

        title_surf = self.render_text("遊戲暫停", 28, COL_INK, bold=True)
        self.screen.blit(title_surf, title_surf.get_rect(centerx=box.centerx, top=282))
        pygame.draw.line(self.screen, COL_GOLD, (462, 336), (818, 336), 1)

        self._draw_button("resume_game", pygame.Rect(462, 368, 166, 58), "繼 續", bg=COL_PINE, fg=COL_WASHI, border=COL_PINE, font_size=22)
        self._draw_button("end_match", pygame.Rect(652, 368, 166, 58), "結 束", bg=COL_VERMILION, fg=COL_WASHI, border=COL_VERMILION_DARK, font_size=22)

    def _draw_gameover_modal(self):
        self.ui_buttons.clear()
        dim = pygame.Surface((WINDOW_W, WINDOW_H), pygame.SRCALPHA)
        dim.fill((36, 28, 18, 155))
        self.screen.blit(dim, (0, 0))

        p_cnt, a_cnt = self.game.counts()
        won = p_cnt == 0
        title = "恭喜獲勝！自陣清零！" if won else "惜敗！敵陣率先清空"
        st = self.game.stats
        avg_ms = int(sum(st["reaction_ms"]) / len(st["reaction_ms"])) if st["reaction_ms"] else None
        avg_str = f"{avg_ms / 1000:.2f} 秒" if avg_ms is not None else "--"
        lines = [
            f"我方成功搶牌：{st['player_grabs']} 次　｜　對手搶牌：{st['ai_grabs']} 次",
            f"我方犯規次數：{st['player_fouls']} 次　｜　對手犯規：{st['ai_fouls']} 次",
            f"平均反應時間：{avg_str}",
        ]

        modal_surf = self.win_modal_surf if won else self.lose_modal_surf
        if modal_surf is not None:
            mw, mh = modal_surf.get_size()
            mx0 = (WINDOW_W - mw) // 2
            my0 = (WINDOW_H - mh) // 2
            cx = WINDOW_W // 2
            self.screen.blit(modal_surf, (mx0, my0))

            t_surf = self.render_text(title, 25, COL_INK, bold=True)
            self.screen.blit(t_surf, t_surf.get_rect(centerx=cx, top=my0 + 206))

            pygame.draw.line(self.screen, COL_GOLD, (mx0 + 145, my0 + 252), (mx0 + mw - 145, my0 + 252), 1)

            for idx, text in enumerate(lines):
                ls = self.render_text(text, 16, COL_PINE, bold=True)
                self.screen.blit(ls, ls.get_rect(centerx=cx, top=my0 + 272 + idx * 34))

            r_replay = pygame.Rect(mx0 + round(0.2029 * mw), my0 + round(0.7215 * mh), round(0.2783 * mw), round(0.1050 * mh))
            r_setup = pygame.Rect(mx0 + round(0.5180 * mw), my0 + round(0.7220 * mh), round(0.2783 * mw), round(0.1045 * mh))
            self.ui_buttons["replay_game"] = r_replay
            self.ui_buttons["back_setup"] = r_setup

            mpos = pygame.mouse.get_pos()
            for r in (r_replay, r_setup):
                if r.collidepoint(mpos):
                    glow = pygame.Surface((r.w - 6, r.h - 6), pygame.SRCALPHA)
                    glow.fill((255, 236, 178, 36))
                    self.screen.blit(glow, (r.x + 3, r.y + 3))
                    pygame.draw.rect(self.screen, COL_GOLD_BRIGHT, r.inflate(-2, -2), 2, border_radius=8)
            return

        # 備援程式勝敗框
        box = pygame.Rect(380, 140, 520, 440)
        pygame.draw.rect(self.screen, COL_WASHI, box, border_radius=14)
        pygame.draw.rect(self.screen, COL_PINE, box, 3, border_radius=14)

        seal = pygame.Rect(606, 168, 68, 68)
        pygame.draw.rect(self.screen, COL_VERMILION if won else COL_INK_SOFT, seal, border_radius=10)
        em = self.get_font(40, bold=True).render("勝" if won else "敗", True, COL_WASHI)
        self.screen.blit(em, em.get_rect(center=seal.center))

        t_surf = self.get_font(26, bold=True).render(title, True, COL_INK)
        self.screen.blit(t_surf, t_surf.get_rect(centerx=box.centerx, top=262))

        for idx, text in enumerate(lines):
            ls = self.get_font(16, bold=True).render(text, True, COL_PINE)
            self.screen.blit(ls, ls.get_rect(centerx=box.centerx, top=326 + idx * 38))

        self._draw_button("replay_game", pygame.Rect(434, 490, 196, 50), "再來一局", bg=COL_VERMILION, fg=COL_WASHI, border=COL_VERMILION_DARK, font_size=18)
        self._draw_button("back_setup", pygame.Rect(650, 490, 196, 50), "調整設定", bg=COL_WASHI_PANEL, fg=COL_PINE, border=COL_PINE, font_size=18)

    def _draw_rules_modal(self):
        self.ui_buttons.clear()
        dim = pygame.Surface((WINDOW_W, WINDOW_H), pygame.SRCALPHA)
        dim.fill((36, 28, 18, 150))
        self.screen.blit(dim, (0, 0))

        rules_text = (
            "1. 勝負條件：先將「自陣」所有卡牌清空至 0 張者獲勝！\n\n"
            "2. 背牌與排陣：背牌倒數期間點擊自陣兩張牌可互換位置、點空位可移動；"
            "滑鼠停在任一張牌上，右側會自動出現 2 倍放大鏡。\n\n"
            "3. 每首限出手 1 次。\n\n"
            "4. 同陣不罰：若點錯與目標牌「同一陣地」的其他牌，不扣分也不罰牌，但本首無法再次出手。\n\n"
            "5. 犯規與雙重犯規：點錯另一側牌陣、或空牌誤點皆判犯規（罰受 1 張）；"
            "一方犯規不中斷本首，若犯規又被攻破將受 2 張雙重罰牌，雙方皆犯規則互相抵銷。\n\n"
            "6. 手動送牌與收牌擺位：攻破敵陣或對手犯規時，由你選 1 張自陣牌送給對手；"
            "收到對手送來的牌時，請點擊自陣任一發光空位擺放。"
        )

        if self.rules_modal_surf is not None:
            rw, rh = self.rules_modal_surf.get_size()
            rx0 = (WINDOW_W - rw) // 2
            ry0 = (WINDOW_H - rh) // 2
            self.screen.blit(self.rules_modal_surf, (rx0, ry0))

            ink_dark = (36, 26, 16)
            title_surf = self.render_text("規則說明", 26, ink_dark, bold=True)
            self.screen.blit(title_surf, (rx0 + 76, ry0 + 46))

            # 向量繪製古風方印叉叉（避免字型缺字，且完全銳利）
            close_rect = pygame.Rect(rx0 + rw - 114, ry0 + 44, 38, 38)
            self.ui_buttons["close_rules"] = close_rect
            hovered = close_rect.collidepoint(pygame.mouse.get_pos())
            bg_col = (156, 58, 44) if hovered else (136, 46, 34)
            pygame.draw.rect(self.screen, bg_col, close_rect, border_radius=7)
            pygame.draw.rect(self.screen, (92, 32, 22), close_rect, 2, border_radius=7)
            pygame.draw.rect(self.screen, (196, 162, 102), close_rect.inflate(-6, -6), 1, border_radius=4)
            cx, cy = close_rect.center
            arm = 7
            x_col = (252, 244, 224)
            pygame.draw.line(self.screen, x_col, (cx - arm, cy - arm), (cx + arm, cy + arm), 3)
            pygame.draw.line(self.screen, x_col, (cx + arm, cy - arm), (cx - arm, cy + arm), 3)

            pygame.draw.line(self.screen, (112, 86, 56), (rx0 + 76, ry0 + 96), (rx0 + rw - 76, ry0 + 96), 2)
            pygame.draw.line(self.screen, (186, 152, 98), (rx0 + 76, ry0 + 100), (rx0 + rw - 76, ry0 + 100), 1)

            self._draw_wrapped_text(
                rules_text,
                pygame.Rect(rx0 + 76, ry0 + 118, rw - 152, rh - 160),
                15,
                ink_dark,
                bold=False,
            )
            return

        # 備援程式規則框
        box = pygame.Rect(270, 110, 740, 500)
        pygame.draw.rect(self.screen, COL_WASHI, box, border_radius=14)
        pygame.draw.rect(self.screen, COL_PINE, box, 3, border_radius=14)
        self.screen.blit(self.render_text("規則說明", 24, COL_PINE, bold=True), (304, 134))
        close_rect = pygame.Rect(944, 130, 38, 38)
        self.ui_buttons["close_rules"] = close_rect
        pygame.draw.rect(self.screen, COL_VERMILION, close_rect, border_radius=7)
        cx, cy = close_rect.center
        pygame.draw.line(self.screen, COL_WASHI, (cx - 7, cy - 7), (cx + 7, cy + 7), 3)
        pygame.draw.line(self.screen, COL_WASHI, (cx + 7, cy - 7), (cx - 7, cy + 7), 3)
        self._draw_wrapped_text(rules_text, pygame.Rect(304, 186, 672, 390), self.get_font(16), COL_INK)

    def _draw_unmeisen_banner(self):
        band = pygame.Rect(0, WINDOW_H // 2 - 48, WINDOW_W, 96)
        surf = pygame.Surface((band.w, band.h), pygame.SRCALPHA)
        surf.fill((16, 14, 12, 188))
        self.screen.blit(surf, band.topleft)
        pygame.draw.line(self.screen, COL_GOLD, (0, band.top), (WINDOW_W, band.top), 2)
        pygame.draw.line(self.screen, COL_GOLD, (0, band.bottom), (WINDOW_W, band.bottom), 2)
        main = self.render_text("一 決 勝 負", 46, (252, 238, 196), bold=True)
        self.screen.blit(main, main.get_rect(center=band.center))

    # --- UI 繪圖小工具 ---

    def _draw_antique_frame(self, rect: pygame.Rect, theme: str = "pine", alpha: int = 215):
        """
        優先以 assets/panel_frame.png 進行「九宮格（9-slice）無變形縮放」並疊色渲染
        （四角盤長結與祥雲雕紋在任何長寬比皆不拉伸變形），並搭配溫潤半透明宣紙底。
        """
        key = (rect.w, rect.h, theme, alpha)
        cached = self.frame_cache.get(key)
        if cached is None:
            pad = 6
            if self.panel_frame_src is not None:
                sw, sh = (rect.w + pad * 2) * 2, (rect.h + pad * 2) * 2
                hi = pygame.Surface((sw, sh), pygame.SRCALPHA)
                x0, y0 = pad * 2, pad * 2
                bw, bh = rect.w * 2, rect.h * 2

                # 1. 溫潤底陰影與半透明宣紙底色（貼齊外框內緣）
                pygame.draw.rect(hi, (48, 36, 20, 34), pygame.Rect(x0 + 4, y0 + 6, bw, bh), border_radius=4)
                pygame.draw.rect(hi, (252, 247, 234, alpha), pygame.Rect(x0 + 2, y0 + 2, bw - 4, bh - 4), border_radius=2)

                # 2. 九宮格切分 assets/panel_frame.png（四角固定 1:1 比例，僅拉長四條直邊）
                src = self.panel_frame_src
                src_w, src_h = src.get_size()
                cs_src = min(350, src_w // 3, src_h // 3)
                cs_dst = min(int(min(bw, bh) * 0.34), 92)
                mid_src_w = src_w - cs_src * 2
                mid_src_h = src_h - cs_src * 2
                mid_dst_w = max(2, bw - cs_dst * 2)
                mid_dst_h = max(2, bh - cs_dst * 2)

                frame_hi = pygame.Surface((bw, bh), pygame.SRCALPHA)
                slices = [
                    # 四個角落（保持正方不變形）
                    (pygame.Rect(0, 0, cs_src, cs_src), (0, 0, cs_dst, cs_dst)),
                    (pygame.Rect(src_w - cs_src, 0, cs_src, cs_src), (bw - cs_dst, 0, cs_dst, cs_dst)),
                    (pygame.Rect(0, src_h - cs_src, cs_src, cs_src), (0, bh - cs_dst, cs_dst, cs_dst)),
                    (pygame.Rect(src_w - cs_src, src_h - cs_src, cs_src, cs_src), (bw - cs_dst, bh - cs_dst, cs_dst, cs_dst)),
                    # 四條直邊（沿著邊線平滑延展）
                    (pygame.Rect(cs_src, 0, mid_src_w, cs_src), (cs_dst, 0, mid_dst_w, cs_dst)),
                    (pygame.Rect(cs_src, src_h - cs_src, mid_src_w, cs_src), (cs_dst, bh - cs_dst, mid_dst_w, cs_dst)),
                    (pygame.Rect(0, cs_src, cs_src, mid_src_h), (0, cs_dst, cs_dst, mid_dst_h)),
                    (pygame.Rect(src_w - cs_src, cs_src, cs_src, mid_src_h), (bw - cs_dst, cs_dst, cs_dst, mid_dst_h)),
                ]
                for s_rect, (dx, dy, dw, dh) in slices:
                    part = pygame.transform.smoothscale(src.subsurface(s_rect), (dw, dh))
                    frame_hi.blit(part, (dx, dy))

                # 3. 依主題疊上專屬古風色調（保留原圖平滑抗鋸齒透明通道）
                tint_rgb = (162, 42, 34) if theme == "vermilion" else (34, 82, 58)
                frame_hi.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
                frame_hi.fill((*tint_rgb, 255), special_flags=pygame.BLEND_RGBA_MULT)

                hi.blit(frame_hi, (x0, y0))
                cached = pygame.transform.smoothscale(hi, (rect.w + pad * 2, rect.h + pad * 2))
                self.frame_cache[key] = cached
                self.screen.blit(cached, (rect.x - pad, rect.y - pad))
                return

            sw, sh = (rect.w + pad * 2) * 2, (rect.h + pad * 2) * 2
            hi = pygame.Surface((sw, sh), pygame.SRCALPHA)
            x0, y0 = pad * 2, pad * 2
            x1, y1 = x0 + rect.w * 2, y0 + rect.h * 2

            def notched_poly(ax: int, ay: int, bx: int, by: int, c: int) -> list[tuple[int, int]]:
                """中式牌匾內凹切角多邊形（呼應按鈕與書案邊框風格）。"""
                return [
                    (ax + c, ay),
                    (bx - c, ay),
                    (bx - c, ay + c),
                    (bx, ay + c),
                    (bx, by - c),
                    (bx - c, by - c),
                    (bx - c, by),
                    (ax + c, by),
                    (ax + c, by - c),
                    (ax, by - c),
                    (ax, ay + c),
                    (ax + c, ay + c),
                ]

            cut = 12
            if theme == "vermilion":
                outer_col = (148, 42, 32, 255)
                inner_col = (196, 146, 90, 235)
                orn_col = (162, 56, 42, 225)
                fill_col = (252, 246, 232, alpha)
            else:
                outer_col = (36, 74, 56, 255)
                inner_col = (188, 152, 86, 235)
                orn_col = (162, 126, 68, 225)
                fill_col = (251, 246, 232, alpha)

            # 1. 溫潤底陰影
            shadow_pts = [(px + 4, py + 6) for px, py in notched_poly(x0, y0, x1, y1, cut)]
            pygame.draw.polygon(hi, (48, 36, 20, 42), shadow_pts)

            # 2. 半透明宣紙底色
            outer_pts = notched_poly(x0, y0, x1, y1, cut)
            pygame.draw.polygon(hi, fill_col, outer_pts)

            # 3. 外層主邊框（松綠／朱紅）
            pygame.draw.polygon(hi, outer_col, outer_pts, 4)

            # 4. 內層流金細框
            inset = 10
            inner_pts = notched_poly(x0 + inset, y0 + inset, x1 - inset, y1 - inset, max(6, cut - 4))
            pygame.draw.polygon(hi, inner_col, inner_pts, 2)

            # 5. 四角中式回紋角飾
            corners = [
                (x0 + inset + 6, y0 + inset + 6, 1, 1),
                (x1 - inset - 6, y0 + inset + 6, -1, 1),
                (x0 + inset + 6, y1 - inset - 6, 1, -1),
                (x1 - inset - 6, y1 - inset - 6, -1, -1),
            ]
            for cx, cy, sx, sy in corners:
                # 折角回紋筆劃（呼應捲軸與按鈕四角雕紋）
                p1 = (cx, cy + sy * 20)
                p2 = (cx, cy)
                p3 = (cx + sx * 20, cy)
                pygame.draw.lines(hi, orn_col, False, [p1, p2, p3], 3)
                q1 = (cx + sx * 8, cy + sy * 14)
                q2 = (cx + sx * 8, cy + sy * 8)
                q3 = (cx + sx * 14, cy + sy * 8)
                pygame.draw.lines(hi, orn_col, False, [q1, q2, q3], 2)

            cached = pygame.transform.smoothscale(hi, (rect.w + pad * 2, rect.h + pad * 2))
            self.frame_cache[key] = cached

        self.screen.blit(cached, (rect.x - 6, rect.y - 6))

    def _draw_pill(self, rect: pygame.Rect, bg, border):
        pygame.draw.rect(self.screen, bg, rect, border_radius=17)
        pygame.draw.rect(self.screen, border, rect, 2, border_radius=17)

    def _draw_button(self, btn_id: str, rect: pygame.Rect, text: str, bg, fg, border, font_size: int = 15):
        self.ui_buttons[btn_id] = rect
        hovered = rect.collidepoint(pygame.mouse.get_pos())
        draw_bg = tuple(min(255, c + 14) for c in bg) if hovered else bg
        pygame.draw.rect(self.screen, draw_bg, rect, border_radius=8)
        pygame.draw.rect(self.screen, border, rect, 2, border_radius=8)
        surf = self.render_text(text, font_size, fg, bold=True)
        self.screen.blit(surf, surf.get_rect(center=rect.center))

    def _format_poem_lines(self, *parts: str) -> str:
        """將詩句依標點（，、。）切分為每句單獨成行，避免標點掉行。"""
        lines: list[str] = []
        for part in parts:
            text = part.replace("，", "，\n").replace("。", "。\n")
            for seg in text.splitlines():
                seg = seg.strip()
                if seg:
                    lines.append(seg)
        return "\n".join(lines)

    def _draw_wrapped_text(self, text: str, rect: pygame.Rect, font_or_size, color, bold: bool = False, line_gap: int = 5) -> int:
        """支援 2 倍超取樣抗鋸齒的中文自動換行繪製，並回傳最後一行底部 y 座標供動態排版。"""
        if isinstance(font_or_size, int):
            size = font_or_size
        else:
            size = max(12, font_or_size.get_height() - 4)
        line_h = round(self.get_font(size * 2, bold=bold).get_linesize() / 2) + line_gap
        measure = lambda s: self.measure_text_width(s, size, bold=bold)
        draw_line = lambda s: self.render_text(s, size, color, bold=bold)

        y = rect.top
        for paragraph in text.split("\n"):
            if not paragraph:
                y += line_h // 2
                continue
            buf = ""
            for ch in paragraph:
                if measure(buf + ch) > rect.width:
                    self.screen.blit(draw_line(buf), (rect.left, y))
                    y += line_h
                    buf = ch
                else:
                    buf += ch
            if buf:
                self.screen.blit(draw_line(buf), (rect.left, y))
                y += line_h
        return y

    # --- 3. 暫停控制與事件處理 ---

    def _is_paused(self) -> bool:
        return self.show_cover_screen or self.show_pause_modal or self.show_rules_modal or self.show_settings_modal

    def _enter_pause(self):
        if self.pause_started_t is None and self.game.state not in (GameState.SETUP, GameState.GAME_OVER):
            self.pause_started_t = time.perf_counter()
            self.sound.pause_poem_audio()

    def _leave_pause_if_clear(self):
        if not self._is_paused() and self.pause_started_t is not None:
            paused_sec = time.perf_counter() - self.pause_started_t
            self.pause_started_t = None
            self.game.shift_timers_after_pause(paused_sec)
            self.sound.unpause_poem_audio()

    def _handle_ui_click(self, pos: tuple[int, int]) -> bool:
        for btn_id, rect in self.ui_buttons.items():
            if not rect.collidepoint(pos):
                continue
            if btn_id == "close_rules":
                self.show_rules_modal = False
                self._leave_pause_if_clear()
            elif btn_id == "open_rules":
                self._enter_pause()
                self.show_rules_modal = True
            elif btn_id == "toggle_mute":
                self.sound.muted = not self.sound.muted
                if self.sound.muted:
                    self.sound.stop_poem_audio()
            elif btn_id == "toggle_orient":
                self.game.set_enemy_upside_down(not self.game.enemy_upside_down)
                self.game.show_toast("已切換敵陣方向：" + ("真實倒置" if self.game.enemy_upside_down else "正向閱讀"))
            elif btn_id == "open_pause":
                self._enter_pause()
                self.show_pause_modal = True
            elif btn_id == "resume_game":
                self.show_pause_modal = False
                self.show_settings_modal = False
                self._leave_pause_if_clear()
            elif btn_id == "end_match" or btn_id == "back_setup":
                self.sound.stop_poem_audio()
                self.show_pause_modal = False
                self.show_rules_modal = False
                self.pause_started_t = None
                self.click_ripples.clear()
                self.game.state = GameState.SETUP
                self.show_settings_modal = True
            elif btn_id == "start_game" or btn_id == "replay_game":
                self.show_pause_modal = False
                self.show_settings_modal = False
                self.show_rules_modal = False
                self.pause_started_t = None
                self.click_ripples.clear()
                self.game.start_match()
            elif btn_id == "skip_memo":
                self.game.skip_memorize()
            elif btn_id == "skip_intro":
                self.game.skip_intro()
            elif btn_id == "next_round":
                self.game._start_next_round()
            elif btn_id.startswith("set_diff_"):
                self.game.difficulty = btn_id.removeprefix("set_diff_")
            elif btn_id.startswith("set_cards_"):
                self.game.cards_per_side = int(btn_id.removeprefix("set_cards_"))
            elif btn_id.startswith("set_memo_"):
                self.game.memorize_sec = int(btn_id.removeprefix("set_memo_"))
            elif btn_id.startswith("set_orient_"):
                self.game.set_enemy_upside_down(btn_id.endswith("True"))
            return True
        return False

    def run(self):
        """Pygame 60fps 主迴圈。"""
        running = True
        while running:
            dt = min(self.clock.tick(60) / 1000.0, 0.05)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False

                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        if self.show_rules_modal:
                            self.show_rules_modal = False
                            self._leave_pause_if_clear()
                        elif self.show_pause_modal:
                            self.show_pause_modal = False
                            self._leave_pause_if_clear()
                        elif self.show_settings_modal and self.game.state not in (GameState.SETUP, GameState.GAME_OVER):
                            self.show_settings_modal = False
                            self._leave_pause_if_clear()
                        else:
                            running = False
                    elif event.key == pygame.K_m:
                        self.sound.muted = not self.sound.muted
                        if self.sound.muted:
                            self.sound.stop_poem_audio()

                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if self.show_cover_screen:
                        self.sound.play_sfx("place")
                        self.show_cover_screen = False
                        self.show_settings_modal = True
                        continue
                    if self._is_paused():
                        self._handle_ui_click(event.pos)
                        continue
                    if self._handle_ui_click(event.pos):
                        continue
                    if self.game.state not in (GameState.SETUP, GameState.GAME_OVER):
                        self.game.handle_click(event.pos[0], event.pos[1])

            if not self._is_paused():
                for rp in self.click_ripples:
                    rp["life"] -= dt
                self.click_ripples = [rp for rp in self.click_ripples if rp["life"] > 0]
                self.game.update(dt, self.sound.is_music_busy())

            self.render()

        pygame.quit()


def main():
    app = KarutaApp()
    app.run()


if __name__ == "__main__":
    main()
