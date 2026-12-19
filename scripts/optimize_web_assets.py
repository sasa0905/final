"""
將桌面版 assets/ 中的高解析原圖壓縮與縮放為網頁最佳化圖檔，輸出至 public/web_assets/。
- 不透明圖（封面、書案底圖、牌背、24 張歌牌）：輸出高畫質 JPEG
- 透明圖（彈窗底圖、九宮格雕花框）：裁切與縮放後輸出透明 PNG
（完全不改動原 assets/，桌面版 play_karuta.py 可照常運行）

使用方式：python scripts/optimize_web_assets.py
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path
import pygame

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "assets"
OUT_DIR = ROOT / "public" / "web_assets"


def crop_panel_frame(raw: pygame.Surface) -> pygame.Surface:
    """與 karuta_app.py 相同的透明邊界裁切（alpha > 40），讓前端無須啟動時逐像素掃描。"""
    w, h = raw.get_size()
    mnx, mny, mxx, mxy = w, h, 0, 0
    for y in range(0, h, 2):
        for x in range(0, w, 2):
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


def scale_surface(surf: pygame.Surface, target_size: tuple[int, int]) -> pygame.Surface:
    if surf.get_size() == target_size:
        return surf
    return pygame.transform.smoothscale(surf, target_size)


def main():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((1, 1))

    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # (原檔名, 目標尺寸, 輸出副檔名, 是否保留透明通道)
    jobs: list[tuple[str, tuple[int, int] | None, str, bool]] = [
        ("cover.jpg", None, ".jpg", False),                 # 原圖已 148 KB，直接沿用
        ("board_ui.jpg", (1600, 900), ".jpg", False),       # 1.25x 棋盤清晰底圖
        ("back.jpg", (360, 492), ".jpg", False),            # ~1.75x 放大鏡解析度
        ("modal_setup.png", (920, 518), ".png", True),
        ("modal_pause.png", (560, 315), ".png", True),
        ("modal_rules_bg.png", (900, 506), ".png", True),
        ("modal_win.png", (720, 540), ".png", True),
        ("modal_lose.png", (720, 540), ".png", True),
        ("panel_frame.png", None, ".png", True),            # 裁切後縮至 560px 寬
    ]

    for i in range(1, 25):
        jobs.append((f"p{i:02d}.jpg", (360, 492), ".jpg", False))

    total_src = 0
    total_out = 0

    for filename, target_size, out_ext, has_alpha in jobs:
        src_path = SRC_DIR / filename
        if not src_path.exists():
            print(f"[SKIP] {filename} 不存在")
            continue

        total_src += src_path.stat().st_size
        out_path = OUT_DIR / f"{src_path.stem}{out_ext}"

        if filename == "cover.jpg":
            shutil.copy2(src_path, out_path)
            raw_sz = pygame.image.load(str(src_path)).get_size()
            out_size = out_path.stat().st_size
            total_out += out_size
            print(
                f"[COPY] {filename:18s} {src_path.stat().st_size/1024:7.1f} KB -> "
                f"{out_path.name:20s} {raw_sz!s:12s} {out_size/1024:6.1f} KB"
            )
            continue

        raw = pygame.image.load(str(src_path))
        raw = raw.convert_alpha() if has_alpha else raw.convert()

        if filename == "panel_frame.png":
            cropped = crop_panel_frame(raw)
            cw, ch = cropped.get_size()
            scale = min(1.0, 560.0 / max(cw, ch))
            out_surf = scale_surface(
                cropped,
                (max(1, round(cw * scale)), max(1, round(ch * scale))),
            )
        elif target_size is not None:
            out_surf = scale_surface(raw, target_size)
        else:
            out_surf = raw

        pygame.image.save(out_surf, str(out_path))
        out_size = out_path.stat().st_size
        total_out += out_size
        print(
            f"[OK]   {filename:18s} {src_path.stat().st_size/1024:7.1f} KB -> "
            f"{out_path.name:20s} {out_surf.get_size()!s:12s} {out_size/1024:6.1f} KB"
        )

    print("-" * 72)
    print(
        f"總體積：{total_src/1048576:.2f} MB -> {total_out/1048576:.2f} MB "
        f"（減少 {(1 - total_out / max(1, total_src)) * 100:.1f}%）"
    )
    pygame.quit()


if __name__ == "__main__":
    main()
