# -*- coding: utf-8 -*-
"""
diarization_pipeline.py — Speaker diarization using pyannote.audio

Usage:
    python diarization_pipeline.py audio.wav [--output diarization.json]
    python diarization_pipeline.py audio.wav --hf_token YOUR_TOKEN

Requires:
    pip install pyannote.audio
    HuggingFace token with access to pyannote/speaker-diarization-3.1
    Accept model agreements at:
      https://huggingface.co/pyannote/speaker-diarization-3.1
      https://huggingface.co/pyannote/segmentation-3.0
    Create token: https://huggingface.co/settings/tokens
"""

import argparse
import json
import os
import sys
import warnings

# Suppress pyannote audio warnings during import
warnings.filterwarnings('ignore')


def load_pipeline(hf_token=None, device='auto'):
    """Load pyannote speaker diarization pipeline."""
    try:
        from pyannote.audio import Pipeline
    except ImportError:
        raise ImportError(
            'pyannote.audio not installed. Run: pip install pyannote.audio'
        )

    if not hf_token:
        # Try reading from config.yaml
        config_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            'config.yaml',
        )
        if os.path.isfile(config_path):
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    import yaml
                    cfg = yaml.safe_load(f)
                    hf_token = cfg.get('subtitle', {}).get('hf_token', '')
            except Exception:
                pass

    if not hf_token:
        raise ValueError(
            'HuggingFace token required. '
            'Pass --hf_token or set subtitle.hf_token in config.yaml.\n'
            'Get token: https://huggingface.co/settings/tokens'
        )

    # Import torch early so it's available for both auto-detect and explicit 'cuda'
    try:
        import torch
        _has_torch = True
    except ImportError:
        _has_torch = False

    model_name = 'pyannote/speaker-diarization-3.1'
    print(f'[INFO] Loading diarization pipeline: {model_name}')
    print(f'       Device: {device}')

    try:
        pipeline = Pipeline.from_pretrained(
            model_name,
            use_auth_token=hf_token,
        )
    except Exception as e:
        raise RuntimeError(f'Failed to load pipeline: {e}')

    if device == 'auto':
        if _has_torch:
            device = 'cuda' if torch.cuda.is_available() else 'cpu'
        else:
            device = 'cpu'

    if device == 'cuda':
        if not _has_torch:
            raise RuntimeError(
                'CUDA device requested but PyTorch is not installed. '
                'Run: pip install torch'
            )
        pipeline.to(torch.device('cuda'))
        print('[INFO] Pipeline moved to CUDA')

    print('[OK] Pipeline loaded')
    return pipeline


def diarize(pipeline, audio_path, num_speakers=None, min_speakers=1, max_speakers=10):
    """Run speaker diarization. Returns list of {start, end, speaker}."""
    print(f'[INFO] Diarizing: {audio_path}')

    kwargs = {
        'min_speakers': min_speakers,
        'max_speakers': max_speakers,
    }
    if num_speakers:
        kwargs['min_speakers'] = num_speakers
        kwargs['max_speakers'] = num_speakers

    try:
        diarization = pipeline(audio_path, **kwargs)
    except Exception as e:
        raise RuntimeError(f'Diarization failed: {e}')

    results = []
    for turn, _, speaker in diarization.itertracks(yield_label=True):
        results.append({
            'start': round(turn.start, 2),
            'end': round(turn.end, 2),
            'speaker': speaker,
        })

    # Sort by start time
    results.sort(key=lambda x: x['start'])

    speakers = sorted(set(r['speaker'] for r in results))
    print(f'[OK] {len(results)} segments, {len(speakers)} speakers: {speakers}')

    return {
        'segments': results,
        'speakers': speakers,
        'num_speakers': len(speakers),
    }


def main():
    parser = argparse.ArgumentParser(
        description='Speaker diarization using pyannote.audio',
    )
    parser.add_argument('audio', nargs='?', help='Input audio file')
    parser.add_argument('--output', '-o', help='Output JSON file')
    parser.add_argument('--hf_token', '-t', help='HuggingFace access token')
    parser.add_argument('--num_speakers', '-n', type=int,
                        help='Expected number of speakers')
    parser.add_argument('--device', default='auto',
                        choices=['auto', 'cuda', 'cpu'],
                        help='Compute device')
    args = parser.parse_args()

    if not args.audio:
        parser.print_help()
        sys.exit(2)

    # Load pipeline
    pipeline = load_pipeline(hf_token=args.hf_token, device=args.device)

    # Diarize
    result = diarize(
        pipeline, args.audio,
        num_speakers=args.num_speakers,
    )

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