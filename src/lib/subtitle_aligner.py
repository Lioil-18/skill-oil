# -*- coding: utf-8 -*-
"""
subtitle_aligner.py — Merge ASR segments + speaker diarization

Aligns transcription segments with speaker labels, outputs structured dialogue.

Usage:
    python subtitle_aligner.py asr.json diarization.json [--output result.json]

Input:
    asr.json       [{"start":0.5,"end":2.0,"text":"..."}, ...]
    diarization.json {"segments":[{"start":0,"end":1.2,"speaker":"SPEAKER_00"},...]}

Output (JSON):
    {
      "segments": [
        {"start": 0.5, "end": 2.0, "speaker": "Speaker_1", "text": "...", "confidence": 0.95},
        ...
      ],
      "speakers": {"SPEAKER_00": "Speaker_1"},
      "statistics": {"total_duration": 120.0, "segments": 45, "speakers": 3}
    }

Output with --format markdown produces a human-readable dialogue transcript.
"""

import argparse
import json
import os
import sys
from typing import List, Dict, Optional, Tuple


def load_json(path: str) -> dict:
    """Load JSON file with error handling."""
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        raise FileNotFoundError(f'File not found: {path}')
    except json.JSONDecodeError as e:
        raise ValueError(f'Invalid JSON in {path}: {e}')


def overlap_ratio(a_start: float, a_end: float,
                  b_start: float, b_end: float) -> float:
    """Compute overlap ratio between two time intervals [0..1]."""
    overlap = max(0.0, min(a_end, b_end) - max(a_start, b_start))
    a_dur = a_end - a_start
    return overlap / a_dur if a_dur > 0 else 0.0


def assign_speaker(
    asr_start: float,
    asr_end: float,
    diarization_segments: List[dict],
) -> Optional[str]:
    """Find the speaker with the largest time overlap with the ASR segment."""
    best_speaker = None
    best_overlap = 0.0

    for dseg in diarization_segments:
        overlap = overlap_ratio(asr_start, asr_end, dseg['start'], dseg['end'])
        if overlap > best_overlap:
            best_overlap = overlap
            best_speaker = dseg['speaker']

    # Require at least 30% overlap to assign
    if best_overlap >= 0.3:
        return best_speaker
    return None


def align(
    asr_data: dict,
    diarization_data: dict,
) -> dict:
    """Align ASR transcription with diarization speaker labels."""
    asr_segments = asr_data.get('segments', [])
    if not asr_segments:
        raise ValueError('No ASR segments found')

    dia_segments = diarization_data.get('segments', [])
    has_diarization = len(dia_segments) > 0

    if not has_diarization:
        print('[WARN] No diarization data; all segments marked as Speaker_Unknown')

    # Remap speaker labels to human-friendly names
    speaker_map = {}
    speaker_counter = {}
    if has_diarization:
        unique_speakers = sorted(set(d['speaker'] for d in dia_segments))
        for i, spk in enumerate(unique_speakers):
            speaker_map[spk] = f'Speaker_{i + 1}'

    # Align
    aligned = []
    total_duration = 0.0

    for seg in asr_segments:
        start = seg.get('start', 0)
        end = seg.get('end', 0)
        text = seg.get('text', '').strip()

        if not text:
            continue

        speaker_label = None
        if has_diarization:
            raw_speaker = assign_speaker(start, end, dia_segments)
            if raw_speaker:
                speaker_label = speaker_map.get(raw_speaker, raw_speaker)
                if raw_speaker not in speaker_counter:
                    speaker_counter[raw_speaker] = 0
                speaker_counter[raw_speaker] += 1

        if speaker_label is None:
            speaker_label = 'Unknown'

        aligned.append({
            'start': start,
            'end': end,
            'speaker': speaker_label,
            'text': text,
            'confidence': seg.get('avg_logprob'),
        })

        total_duration += (end - start)

    # Build speaker statistics
    stats = {
        'total_duration': round(total_duration, 2),
        'segments': len(aligned),
        'speakers': len(speaker_counter) if speaker_counter else 1,
        'speaker_count': {
            speaker_map.get(k, k): v
            for k, v in speaker_counter.items()
        },
    }

    return {
        'segments': aligned,
        'speakers': {v: k for k, v in speaker_map.items()},
        'statistics': stats,
    }


def to_markdown(aligned: dict, title: str = 'Transcript') -> str:
    """Convert aligned segments to Markdown dialogue format."""
    lines = [
        f'# {title}',
        '',
        '---',
        '',
    ]

    # Statistics table
    stats = aligned.get('statistics', {})
    lines.append(f'- **Duration**: {stats.get("total_duration", 0)}s')
    lines.append(f'- **Segments**: {stats.get("segments", 0)}')
    lines.append(f'- **Speakers**: {stats.get("speakers", 0)}')
    lines.append('')

    # Segments in chronological order
    lines.append('---')
    lines.append('')
    for seg in aligned['segments']:
        ts = f'[{seg["start"]:.1f}-{seg["end"]:.1f}]'
        speaker = seg['speaker']
        text = seg['text']
        lines.append(f'**{speaker}** {ts}')
        lines.append(f'> {text}')
        lines.append('')

    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(
        description='Align ASR segments with speaker diarization',
    )
    parser.add_argument('asr_json', nargs='?', help='ASR result JSON (from asr_pipeline.py)')
    parser.add_argument('diarization_json', nargs='?', help='Diarization JSON (from diarization_pipeline.py)')
    parser.add_argument('--output', '-o', help='Output JSON file')
    parser.add_argument('--format', choices=['json', 'markdown'], default='json',
                        help='Output format (default: json)')
    parser.add_argument('--title', default='Video Transcript',
                        help='Title for Markdown output')
    args = parser.parse_args()

    if not args.asr_json:
        parser.print_help()
        sys.exit(2)

    asr_data = load_json(args.asr_json)

    # Diarization is optional
    dia_data = {'segments': []}
    if args.diarization_json:
        try:
            dia_data = load_json(args.diarization_json)
        except FileNotFoundError:
            print(f'[WARN] Diarization file not found: {args.diarization_json}')
            print('[INFO] Proceeding without speaker labels')

    result = align(asr_data, dia_data)

    if args.format == 'markdown':
        output_str = to_markdown(result, title=args.title)
    else:
        output_str = json.dumps(result, ensure_ascii=False, indent=2)

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(output_str + ('\n' if args.format == 'json' else ''))
        print(f'[OK] Written: {args.output}')
    else:
        print(output_str)


if __name__ == '__main__':
    main()