"""
Tang Poetry 3D Karuta — Edge-TTS Audio Batch Generator
Generates classical Chinese poetry recitation MP3 files for every poem
in public/data/poems.json using Microsoft Edge neural TTS.
"""
import asyncio
import json
from pathlib import Path
import edge_tts

# Candidate voices in preference order (Traditional Chinese first)
VOICES = [
    "zh-TW-HsiaoChenNeural",
    "zh-TW-YunJheNeural",
    "zh-TW-HsiaoYuNeural",
    "zh-CN-YunxiNeural",
    "zh-CN-XiaoxiaoNeural",
]
RATE = "-12%"

ROOT = Path(__file__).resolve().parent.parent
POEMS_JSON = ROOT / "public" / "data" / "poems.json"
AUDIO_DIR = ROOT / "public" / "audio"


async def pick_working_voice(test_text: str, out_path: Path) -> str:
    for voice in VOICES:
        try:
            comm = edge_tts.Communicate(test_text, voice=voice, rate=RATE)
            await comm.save(str(out_path))
            if out_path.exists() and out_path.stat().st_size > 1000:
                print(f"Selected working voice: {voice}")
                print(f"Generated: {out_path.name} ({out_path.stat().st_size:,} bytes)")
                return voice
        except Exception as exc:
            print(f"Voice {voice} failed: {exc}")
    raise RuntimeError("No Edge-TTS voice succeeded.")


async def synthesize_with_retry(text: str, out_path: Path, voice: str, retries: int = 3):
    if out_path.exists() and out_path.stat().st_size > 1000:
        print(f"Skipped existing: {out_path.name}")
        return
    for attempt in range(1, retries + 1):
        try:
            comm = edge_tts.Communicate(text, voice=voice, rate=RATE)
            await comm.save(str(out_path))
            if out_path.exists() and out_path.stat().st_size > 1000:
                print(f"Generated: {out_path.name} ({out_path.stat().st_size:,} bytes)")
                return
        except Exception as exc:
            print(f"Attempt {attempt} failed for {out_path.name}: {exc}")
            await asyncio.sleep(1.0 * attempt)
    raise RuntimeError(f"Failed to generate {out_path.name} after {retries} attempts.")


async def main():
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    data = json.loads(POEMS_JSON.read_text(encoding="utf-8"))

    intro = data["introPoem"]
    voice = await pick_working_voice(intro["readingText"], AUDIO_DIR / "intro.mp3")

    for poem in data["poems"]:
        out_path = AUDIO_DIR / f"{poem['id']}.mp3"
        await synthesize_with_retry(poem["upper"], out_path, voice)
        await asyncio.sleep(0.25)

    print(f"\nDone! Total generated: {len(data['poems']) + 1} MP3 files in {AUDIO_DIR}")


if __name__ == "__main__":
    asyncio.run(main())
