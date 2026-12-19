/**
 * main.js — 歌牌大作戰・絕句篇（網頁版入口）
 */
import { KarutaWebApp } from './karutaApp.js';

const canvas = document.getElementById('game-canvas');
const errorBanner = document.getElementById('error-banner');
const portraitDismissBtn = document.getElementById('btn-dismiss-portrait');
const portraitOverlay = document.getElementById('portrait-overlay');

if (portraitDismissBtn && portraitOverlay) {
  portraitDismissBtn.addEventListener('click', () => {
    portraitOverlay.classList.add('dismissed');
  });
}

const app = new KarutaWebApp(canvas);
app.init().catch((err) => {
  console.error('[KarutaWebApp] 初始化失敗:', err);
  if (errorBanner) {
    errorBanner.textContent = `載入失敗：${err.message || err}`;
    errorBanner.classList.remove('hidden');
  }
});
