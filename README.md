# Audio Transcriber & Translator

Turns audio (in Japanese, English, Chinese, or Korean) into text — and optionally translates it to another language. Everything runs on your computer, no internet needed after first setup, completely free.

## What you need before starting

- **Windows PC with an NVIDIA GPU** (any modern one works)
- **Python** already installed (if you're in this repo, you have it)
- **An audio or video file** to transcribe (`.mp3`, `.wav`, `.m4a`, `.mp4`, `.ts` — almost any format works)

## First-time setup (do this once)

Open a terminal (PowerShell or Command Prompt) and run these commands one at a time:

```
cd D:\projects\test
.venv\Scripts\pip install -r requirements.txt
```

That's it. The first time you actually run the tool, it will download the speech recognition model (~3GB). This only happens once.

## How to use it

### The basics

Open a terminal, go to the transcriber folder, and run:

```
.venv\Scripts\python transcribe.py "path\to\your\audio.mp3"
```

Replace `path\to\your\audio.mp3` with the actual path to your file. You can drag and drop a file into the terminal window to paste its path.

This will:
1. Auto-detect the language being spoken
2. Show you the text in the original language (with timestamps)

By default it only transcribes — no translation. To also translate, pass `--target` with a language code (e.g. `--target en` for English).

### Common scenarios

**Transcribe only** (the default):
```
.venv\Scripts\python transcribe.py "clip.mp3"
```

**Transcribe + translate to English**:
```
.venv\Scripts\python transcribe.py "clip.mp3" --target en
```

**Japanese audio → Japanese text + Chinese translation**:
```
.venv\Scripts\python transcribe.py "clip.mp3" --target zh
```

**Specify the source language** (instead of auto-detect):
```
.venv\Scripts\python transcribe.py "clip.mp3" --language ko --target en
```

**Save results to a file**:
```
.venv\Scripts\python transcribe.py "clip.mp3" -o results.txt
```

**Use a faster (but less accurate) model** if large-v3 is too slow:
```
.venv\Scripts\python transcribe.py "clip.mp3" --model medium
```

**Transcribe only a specific part** (e.g. 1:30 to 4:00):
```
.venv\Scripts\python transcribe.py "clip.mp3" --start 1:30 --end 4:00
```

You can use just `--start` (from that point to the end) or just `--end` (from the beginning to that point). Timestamps can be `M:SS` or plain seconds (e.g. `90` for 1:30).

### Language codes

| Code | Language |
|------|----------|
| `en` | English  |
| `ja` | Japanese |
| `zh` | Chinese  |
| `ko` | Korean   |

### What the output looks like

```
============================================================
  TRANSCRIPTION (Japanese)
============================================================
[0:00 → 0:05]  こんにちは、今日はゲームをやります
[0:06 → 0:10]  まずはこのステージから始めましょう

============================================================
  TRANSLATION (Japanese → English)
============================================================
[0:00 → 0:05]  Hello, today we're going to play a game
[0:06 → 0:10]  Let's start from this stage first
```

## Options reference

| Flag | Short | What it does | Default |
|------|-------|-------------|---------|
| `--language` | `-l` | Tell it what language is being spoken (`ja`, `en`, `zh`, `ko`) | Auto-detect |
| `--target` | `-t` | Translate to this language (`ja`, `en`, `zh`, `ko`). If omitted, transcribe only. | Off |
| `--model` | `-m` | Model size: `tiny`, `base`, `small`, `medium`, `large-v3` | `large-v3` |
| `--start` | `-s` | Start timestamp (e.g. `1:30`, `90`) | Beginning |
| `--end` | `-e` | End timestamp (e.g. `4:00`, `240`) | End of file |
| `--output` | `-o` | Save results to a text file | Print only |

## Model sizes

| Model | Speed | Accuracy | VRAM needed | Good for |
|-------|-------|----------|-------------|----------|
| `tiny` | Very fast | Low | ~1 GB | Quick test, English only |
| `base` | Fast | Fair | ~1 GB | English, okay for others |
| `small` | Moderate | Good | ~2 GB | Decent for all languages |
| `medium` | Slower | Great | ~5 GB | Good balance |
| `large-v3` | Slowest | Best | ~5 GB | Best quality, recommended |

## How translation works

Transcribes in the original language first, then translates the text line-by-line using Argos Translate (free, offline) — including for English targets. Whisper has a built-in translate-to-English mode that's slightly higher quality, but it re-segments the audio independently, so the translation ends up with a different number of lines than the transcription. Argos translates each line in place, keeping timestamps aligned 1:1 between the transcription and translation. The first time you translate to a new language, it downloads a small model (~200MB).

## Troubleshooting

**"CUDA not available"** — Make sure you have an NVIDIA GPU and up-to-date drivers. The tool needs a GPU to run at reasonable speed.

**It's slow on the first run** — Normal. It's downloading the model (~3GB). After that, it loads from cache in a few seconds.

**Wrong language detected** — Use `--language` to specify it manually: `--language ja` for Japanese, etc.

**Translation quality is rough for non-English targets** — Argos Translate is free and offline, but not as polished as Google Translate or DeepL. For English output, quality is excellent (Whisper handles it natively).
