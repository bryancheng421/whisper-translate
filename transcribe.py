"""
Audio-to-text transcription and translation.

Transcribes audio in Japanese, English, Chinese, or Korean to native text,
then optionally translates to another language. Runs entirely offline.

Usage:
    python transcribe.py <audio_file> [options]

Examples:
    python transcribe.py clip.mp3                          # Auto-detect language, transcribe only
    python transcribe.py clip.mp3 --target en               # Transcribe + translate to English
    python transcribe.py clip.mp3 --language ja --target zh  # Japanese audio → Japanese text + Chinese text
    python transcribe.py clip.mp3 --model medium             # Use a smaller/faster model
    python transcribe.py clip.mp3 --start 1:30 --end 4:00   # Transcribe only 1:30–4:00
"""

import argparse
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SUPPORTED_LANGUAGES = {
    "ja": "Japanese",
    "en": "English",
    "zh": "Chinese",
    "ko": "Korean",
}

WHISPER_MODELS = ["tiny", "base", "small", "medium", "large-v3"]


def _parse_timestamp(ts: str) -> float:
    """Parse a timestamp like '1:30', '01:30', '1:30.5', or raw seconds '90' into seconds."""
    ts = ts.strip()
    m = re.match(r"^(?:(\d+):)?(\d+)(?:\.(\d+))?$", ts)
    if not m:
        print(f"Error: invalid timestamp format '{ts}'. Use M:SS, H:MM:SS, or seconds.")
        sys.exit(1)
    minutes = int(m.group(1) or 0)
    seconds = int(m.group(2))
    frac = float(f"0.{m.group(3)}") if m.group(3) else 0.0
    return minutes * 60 + seconds + frac


def _trim_audio(audio_path: str, start: str | None, end: str | None) -> str | None:
    """Use ffmpeg to extract a segment. Returns path to temp file, or None if no trimming needed."""
    if not start and not end:
        return None

    args = ["ffmpeg", "-y", "-i", audio_path]
    if start:
        args += ["-ss", str(_parse_timestamp(start))]
    if end:
        end_sec = _parse_timestamp(end)
        if start:
            start_sec = _parse_timestamp(start)
            args += ["-t", str(end_sec - start_sec)]
        else:
            args += ["-t", str(end_sec)]
    args += ["-c", "copy"]

    suffix = Path(audio_path).suffix or ".wav"
    tmp = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    tmp.close()
    args.append(tmp.name)

    try:
        subprocess.run(args, check=True, capture_output=True)
    except FileNotFoundError:
        print("Error: ffmpeg not found. Install ffmpeg to use --start/--end.")
        sys.exit(1)
    except subprocess.CalledProcessError as e:
        print(f"Error trimming audio: {e.stderr.decode()}")
        sys.exit(1)

    return tmp.name

ARGOS_LANG_CODES = {
    "ja": "ja",
    "en": "en",
    "zh": "zh",
    "ko": "ko",
}


def get_argos_translator(source_lang: str, target_lang: str):
    """Load or download the Argos Translate model for a language pair."""
    import argostranslate.package
    import argostranslate.translate

    installed = argostranslate.translate.get_installed_languages()
    installed_codes = {lang.code for lang in installed}

    src = ARGOS_LANG_CODES[source_lang]
    tgt = ARGOS_LANG_CODES[target_lang]

    if src not in installed_codes or tgt not in installed_codes:
        print(f"Downloading translation model: {SUPPORTED_LANGUAGES[source_lang]} → {SUPPORTED_LANGUAGES[target_lang]}...")
        argostranslate.package.update_package_index()
        available = argostranslate.package.get_available_packages()
        pkg = next(
            (p for p in available if p.from_code == src and p.to_code == tgt),
            None,
        )
        if pkg is None:
            print(f"No direct {src}→{tgt} translation package available.")
            print("Falling back to two-hop translation via English...")
            for hop_code in [src, tgt]:
                if hop_code == "en":
                    continue
                for direction in [(hop_code, "en"), ("en", hop_code)]:
                    hop_pkg = next(
                        (p for p in available if p.from_code == direction[0] and p.to_code == direction[1]),
                        None,
                    )
                    if hop_pkg and direction[0] not in installed_codes or direction[1] not in installed_codes:
                        argostranslate.package.install_from_path(hop_pkg.download())
            installed = argostranslate.translate.get_installed_languages()
            return None  # signal to use two-hop
        argostranslate.package.install_from_path(pkg.download())

    installed = argostranslate.translate.get_installed_languages()
    src_lang_obj = next((l for l in installed if l.code == src), None)
    tgt_lang_obj = next((l for l in installed if l.code == tgt), None)

    if not src_lang_obj or not tgt_lang_obj:
        return None

    translator = src_lang_obj.get_translation(tgt_lang_obj)
    return translator


def translate_text(text: str, source_lang: str, target_lang: str) -> str:
    """Translate text between supported languages using Argos Translate."""
    if source_lang == target_lang:
        return text

    translator = get_argos_translator(source_lang, target_lang)

    if translator:
        return translator.translate(text)

    # Two-hop via English
    if source_lang != "en":
        to_en = get_argos_translator(source_lang, "en")
        if to_en:
            text = to_en.translate(text)
        else:
            print(f"Warning: cannot translate {source_lang}→en, returning original text.")
            return text

    if target_lang != "en":
        from_en = get_argos_translator("en", target_lang)
        if from_en:
            return from_en.translate(text)
        else:
            print(f"Warning: cannot translate en→{target_lang}, returning English text.")

    return text


def transcribe(
    audio_path: str,
    language: str | None = None,
    target_lang: str = "en",
    model_size: str = "large-v3",
    no_translate: bool = False,
    output_file: str | None = None,
    start: str | None = None,
    end: str | None = None,
) -> dict:
    """
    Transcribe an audio file and optionally translate.

    Returns a dict with keys: detected_language, native_text, translated_text (if applicable).
    """
    from faster_whisper import WhisperModel

    audio = Path(audio_path)
    if not audio.exists():
        print(f"Error: file not found: {audio_path}")
        sys.exit(1)

    trimmed = _trim_audio(audio_path, start, end)
    if trimmed:
        effective_audio = trimmed
        label = f"{audio.name}"
        if start:
            label += f" from {start}"
        if end:
            label += f" to {end}"
        print(f"Trimmed audio: {label}")
    else:
        effective_audio = str(audio)

    print(f"Loading Whisper model '{model_size}' (first run downloads ~3GB for large-v3)...")
    t0 = time.time()
    model = WhisperModel(model_size, device="cuda", compute_type="float16")
    print(f"Model loaded in {time.time() - t0:.1f}s")

    print(f"Transcribing: {audio.name}")
    if language:
        print(f"Source language: {SUPPORTED_LANGUAGES.get(language, language)}")
    else:
        print("Source language: auto-detect")

    t0 = time.time()
    segments, info = model.transcribe(
        effective_audio,
        language=language,
        beam_size=5,
        vad_filter=True,
    )

    detected = info.language
    detected_name = SUPPORTED_LANGUAGES.get(detected, detected)
    if not language:
        print(f"Detected language: {detected_name} ({info.language_probability:.0%} confidence)")

    native_lines = []
    for segment in segments:
        ts = f"[{_fmt_time(segment.start)} → {_fmt_time(segment.end)}]"
        native_lines.append(f"{ts}  {segment.text.strip()}")

    native_text = "\n".join(native_lines)
    elapsed = time.time() - t0
    print(f"Transcription complete in {elapsed:.1f}s")

    result = {
        "detected_language": detected,
        "native_text": native_text,
        "translated_text": None,
    }

    # Translation step
    effective_source = language or detected
    if not no_translate and effective_source != target_lang:
        print(f"\nTranslating: {SUPPORTED_LANGUAGES.get(effective_source, effective_source)} → {SUPPORTED_LANGUAGES.get(target_lang, target_lang)}...")

        t0 = time.time()
        plain_text = "\n".join(
            line.split("  ", 1)[1] if "  " in line else line
            for line in native_lines
        )
        translated_plain = translate_text(plain_text, effective_source, target_lang)

        translated_lines_raw = translated_plain.split("\n")
        translated_lines = []
        for i, line in enumerate(native_lines):
            ts = line.split("  ", 1)[0] if "  " in line else ""
            t_text = translated_lines_raw[i] if i < len(translated_lines_raw) else ""
            translated_lines.append(f"{ts}  {t_text}" if ts else t_text)

        result["translated_text"] = "\n".join(translated_lines)
        print(f"Translation complete in {time.time() - t0:.1f}s")

    # Output
    _print_results(result, effective_source, target_lang, no_translate)

    if output_file:
        _save_results(result, effective_source, target_lang, no_translate, output_file)

    if trimmed:
        Path(trimmed).unlink(missing_ok=True)

    return result


def _fmt_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def _print_results(result: dict, source_lang: str, target_lang: str, no_translate: bool):
    source_name = SUPPORTED_LANGUAGES.get(source_lang, source_lang)

    print("\n" + "=" * 60)
    print(f"  TRANSCRIPTION ({source_name})")
    print("=" * 60)
    print(result["native_text"])

    if result["translated_text"] and not no_translate:
        target_name = SUPPORTED_LANGUAGES.get(target_lang, target_lang)
        print("\n" + "=" * 60)
        print(f"  TRANSLATION ({source_name} → {target_name})")
        print("=" * 60)
        print(result["translated_text"])


def _save_results(result: dict, source_lang: str, target_lang: str, no_translate: bool, output_file: str):
    source_name = SUPPORTED_LANGUAGES.get(source_lang, source_lang)
    lines = []
    lines.append(f"TRANSCRIPTION ({source_name})")
    lines.append("-" * 40)
    lines.append(result["native_text"])

    if result["translated_text"] and not no_translate:
        target_name = SUPPORTED_LANGUAGES.get(target_lang, target_lang)
        lines.append("")
        lines.append(f"TRANSLATION ({source_name} → {target_name})")
        lines.append("-" * 40)
        lines.append(result["translated_text"])

    Path(output_file).write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved to: {output_file}")


def main():
    parser = argparse.ArgumentParser(
        description="Transcribe audio to text and optionally translate. Runs fully offline.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python transcribe.py clip.mp3                           Auto-detect language, transcribe only
  python transcribe.py clip.mp3 --target en                Transcribe + translate to English
  python transcribe.py clip.mp3 --language ja --target zh  Japanese audio → Japanese + Chinese text
  python transcribe.py clip.mp3 --model medium             Faster, less accurate model
  python transcribe.py clip.mp3 -o output.txt              Save results to file
  python transcribe.py clip.mp3 --start 1:30 --end 4:00   Transcribe only 1:30–4:00
  python transcribe.py clip.mp3 --start 5:00              Transcribe from 5:00 to end
        """,
    )
    parser.add_argument("audio", help="Path to audio/video file (mp3, wav, m4a, mp4, ts, etc.)")
    parser.add_argument("--language", "-l", choices=SUPPORTED_LANGUAGES.keys(),
                        help="Source language (default: auto-detect)")
    parser.add_argument("--target", "-t", choices=SUPPORTED_LANGUAGES.keys(), default=None,
                        help="Translate to this language (e.g. en, zh). If omitted, transcribe only.")
    parser.add_argument("--model", "-m", choices=WHISPER_MODELS, default="large-v3",
                        help="Whisper model size (default: large-v3)")
    parser.add_argument("--start", "-s", help="Start timestamp (e.g. 1:30, 90)")
    parser.add_argument("--end", "-e", help="End timestamp (e.g. 4:00, 240)")
    parser.add_argument("--output", "-o", help="Save results to a text file")

    args = parser.parse_args()

    transcribe(
        audio_path=args.audio,
        language=args.language,
        target_lang=args.target or "en",
        model_size=args.model,
        no_translate=args.target is None,
        output_file=args.output,
        start=args.start,
        end=args.end,
    )


if __name__ == "__main__":
    main()
