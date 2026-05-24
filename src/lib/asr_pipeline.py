# -*- coding: utf-8 -*-
"""
asr_pipeline.py — Speech-to-text using faster-whisper

Usage:
    python asr_pipeline.py audio.wav [--output result.json]
    python asr_pipeline.py audio.wav --model medium --language zh

Models (default: medium):
    tiny   (39 MB,  ~1 GB VRAM,  70% Chinese accuracy)
    base   (74 MB,  ~1 GB VRAM,  80% Chinese accuracy)
    small  (244 MB, ~2 GB VRAM,  88% Chinese accuracy)
    medium (769 MB, ~5 GB VRAM,  93% Chinese accuracy)
    large-v3 (1.55 GB, ~10 GB VRAM,  96% Chinese accuracy)

Auto-downloads model on first run (~5-15 minutes).
Device: CUDA if available, else CPU (float16 or int8).
"""

import argparse
import json
import os
import sys
from pathlib import Path


def get_model_size(model_name: str) -> str:
    """Return model size in MB, or 'unknown'."""
    sizes = {
        'tiny': 39, 'base': 74, 'small': 244,
        'medium': 769, 'large-v3': 1550,
    }
    return sizes.get(model_name, 'unknown')


def load_whisper(model_name='medium', device='auto', compute_type='float16'):
    """Load faster-whisper model. Auto-download if missing."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise ImportError(
            'faster-whisper not installed. Run: pip install faster-whisper'
        )

    # Determine device
    if device == 'auto':
        try:
            import torch
            device = 'cuda' if torch.cuda.is_available() else 'cpu'
        except ImportError:
            device = 'cpu'

    # Adjust compute type for CPU
    if device == 'cpu':
        compute_type = 'int8'

    print(f'[INFO] Loading faster-whisper model: {model_name}')
    print(f'       Device: {device}, Compute: {compute_type}')

    try:
        model = WhisperModel(
            model_name,
            device=device,
            compute_type=compute_type,
        )
        print(f'[OK] Model loaded: {model_name}')
        return model
    except Exception as e:
        raise RuntimeError(f'Failed to load model {model_name}: {e}')


def transcribe(model, audio_path, language=None, beam_size=5, vad_filter=True):
    """Transcribe audio file. Returns segments list."""
    print(f'[INFO] Transcribing: {audio_path}')

    kwargs = {
        'beam_size': beam_size,
        'vad_filter': vad_filter,
    }
    if language:
        kwargs['language'] = language

    try:
        segments, info = model.transcribe(audio_path, **kwargs)
    except Exception as e:
        raise RuntimeError(f'Transcription failed: {e}')

    # Collect all segments
    results = []
    for seg in segments:
        results.append({
            'start': round(seg.start, 2),
            'end': round(seg.end, 2),
            'text': seg.text.strip(),
            'avg_logprob': round(seg.avg_logprob, 3) if hasattr(seg, 'avg_logprob') else None,
            'no_speech_prob': round(seg.no_speech_prob, 3) if hasattr(seg, 'no_speech_prob') else None,
        })

    duration = round(info.duration, 2) if hasattr(info, 'duration') else 0
    language_detected = info.language if hasattr(info, 'language') else 'unknown'
    language_prob = round(info.language_probability, 2) if hasattr(info, 'language_probability') else 0

    print(f'[OK] {len(results)} segments, {duration}s, lang={language_detected} ({language_prob:.0%})')

    return {
        'segments': results,
        'duration': duration,
        'language': language_detected,
        'language_probability': language_prob,
    }


def main():
    parser = argparse.ArgumentParser(
        description='faster-whisper speech-to-text',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument('audio', nargs='?', help='Input audio file (WAV/MP3/etc)')
    parser.add_argument('--output', '-o', help='Output JSON file')
    parser.add_argument('--model', default='medium',
                        choices=['tiny', 'base', 'small', 'medium', 'large-v3'],
                        help='Whisper model (default: medium)')
    parser.add_argument('--language', '-l', help='Language code (e.g., zh, en) or auto-detect')
    parser.add_argument('--device', default='auto',
                        choices=['auto', 'cuda', 'cpu'],
                        help='Compute device (default: auto)')
    parser.add_argument('--compute', default='float16',
                        choices=['float16', 'int8'],
                        help='Compute type (default: float16)')
    args = parser.parse_args()

    if not args.audio:
        parser.print_help()
        sys.exit(2)

    # Load model
    model = load_whisper(args.model, args.device, args.compute)

    # Transcribe
    result = transcribe(model, args.audio, language=args.language)

    # Output
    json_str = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(json_str + '\n')
        print(f'[OK] Written: {args.output}')
    else:
        print(json_str)


if __name__ == '__main__':
    main()