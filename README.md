# 歌牌大作戰・絕句篇｜Tang Poetry Karuta

> **線上直接遊玩（GitHub Pages）**：https://sasa0905.github.io/final/

完整還原日本「競技花牌（競技かるた）」正式賽場規則與京都和室古風書案介面，並將牌面與語音改編為《唐詩三百首》五言／七言絕句的純前端網頁遊戲（同時保留本機 Python Pygame 桌面版）。

---

## 生成式 AI 工具與分工說明

本專案整合多模態生成式 AI 工具協助美術、語音、規格與程式實作，並經人工規劃、迭代調整與實測驗證：

| 應用面向 | 使用工具／模型 | 具體產出與人工引導重點 |
| :--- | :--- | :--- |
| **水墨歌牌與介面美術** | 圖像生成模型（依 [card.md](./card.md) 規格書與 Style Reference 一致性生成） | 製作 24 張「一詩一畫」直書水墨歌牌（`p01`～`p24`）、牌背、封面、古風書案棋盤（`board_ui`）、4 款彈窗與九宮格雕花框。透過鎖定 `#1d4d32` 綠框、15%～22% 薄霧濃度與繁體楷書規則確保高壓搶牌易讀性。 |
| **唐詩詠唱語音** | Microsoft Edge Neural TTS（`zh-TW-HsiaoChenNeural`，語速 `-12%`） | 透過 [`scripts/generate_audio.py`](./scripts/generate_audio.py) 批次預生成 25 首（序詩＋24 首絕句）無延遲靜態 MP3 朗讀檔。 |
| **題庫詩意與程式協作** | 大型語言模型 / AI 程式開發助理（Antigravity） | 協助整理 24 首唐詩決字結構與白話詩意、撰寫有限狀態機（FSM）規則引擎、從 Python Pygame 桌面版 1:1 移植至 HTML5 Canvas 2D 網頁版，並完成素材壓縮（97.2 MB → 4.24 MB）與 GitHub Pages 自動部署。 |

---

## 核心特色

- **古風書案 2D 精準互動**：1280×720 高 DPI 銳利 Canvas 2D 渲染，1:1 還原水墨書案 24 格牌陣、24 張 AI 水墨歌牌、立軸捲軸放大鏡、古風雕花九宮格框與雙環衝擊波紋特效。
- **完整競技花牌正式規則**：
  - 24 首精選唐詩絕句＋李白《望廬山瀑布》序詩。
  - 三段難度（簡易：提示上句＋下句首字／中等：提示上句／困難：無提示），支援 2v2、4v4、6v6 與 20/30/60 秒背牌。
  - 完整實作 **每首限出手一次**、**同陣不罰**、**跨陣犯規**、**空牌犯規**、**雙重罰牌（連送／連收 2 張）**、**雙方犯規抵銷**、**90ms 自陣優先**、**手動送牌**、**受牌選空位**、**1 vs 1 一決勝負**。
- **零延遲語音與合成音效**：預載 25 份 Edge-TTS 朗讀 MP3（支援暫停中斷點續播），搭配 Web Audio API 即時合成拍子木、拍牌、古箏、犯規、太鼓、擺牌 6 種傳統音效。
- **跨裝置與行動端最佳化**：等比自適應任何螢幕、Pointer Events 零點擊延遲、觸控點擊敵陣牌亦支援右側 2 倍放大鏡、直式手機橫轉提示、切頁自動暫停、一鍵靜音與全螢幕。

---

## 本地執行方式

### 網頁版（免 Node.js，僅需 Python 3）
```bash
python scripts/dev_server.py 5173
```
開啟瀏覽器訪問 `http://localhost:5173`。

### 桌面版（Python Pygame）
雙擊 `開始遊戲.bat` 或執行：
```bash
python play_karuta.py
```

### 重新壓縮網頁圖檔（由原圖 `assets/` 轉至 `public/web_assets/`）
```bash
python scripts/optimize_web_assets.py
```

---

## 靜態部署（GitHub Pages）

專案已內建 [`.github/workflows/deploy.yml`](./.github/workflows/deploy.yml)，推送至 `main` 分支即透過 GitHub Actions 自動建置並部署至：
https://sasa0905.github.io/final/
