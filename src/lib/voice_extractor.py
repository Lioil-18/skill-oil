# -*- coding: utf-8 -*-
"""
voice_extractor.py — Audio extraction + noise reduction

Usage:
    python voice_extractor.py input.mp4 [--output audio.wav] [--denoise]
    python voice_extractor.py input.mp3 [--output audio.wav]

Output format: 16-bit PCM WAV, mono, 16 kHz sample rate
"""

import argparse
import os
import subprocess
import sys


def extract_audio(input_path, output_path, denoise=False):
    """Extract audio from a media file into 16 kHz mono WAV."""
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"File not found: {input_path}")

    # Step 1: Extract raw audio stream → 16 kHz mono WAV
    temp_path = output_path + '.raw.wav'
    cmd_extract = [
        'ffmpeg', '-y',
        '-i', input_path,
        '-vn',                   # no video
        '-acodec', 'pcm_s16le',  # 16-bit PCM
        '-ar', '16000',          # 16 kHz
        '-ac', '1',              # mono
        '-loglevel', 'error',
        '-stats',
        temp_path,
    ]
    print(f'[INFO] Extracting audio: {input_path}')
    result = subprocess.run(cmd_extract, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f'ffmpeg extract failed:\n{result.stderr}')

    if not os.path.isfile(temp_path) or os.path.getsize(temp_path) == 0:
        raise RuntimeError('Audio extraction produced empty file')

    # Step 2: Optional noise reduction
    if denoise:
        print('[INFO] Applying noise reduction...')
        denoised_path = output_path + '.denoised.wav'
        # Try arnndn first, fall back to afftdn
        denoise_success = False

        # Method 1: arnndn (requires libtensorflow build — may not be available)
        try:
            cmd_arnndn = [
                'ffmpeg', '-y',
                '-i', temp_path,
                '-af', 'arnndn=m=./tools/rnnoise-models/cb.rnnn',
                '-ar', '16000', '-ac', '1',
                '-c:a', 'pcm_s16le',
                '-loglevel', 'error',
                denoised_path,
            ]
            r = subprocess.run(cmd_arnndn, capture_output=True, text=True)
            if r.returncode == 0 and os.path.isfile(denoised_path):
                denoise_success = True
                print('[OK] Noise reduction: arnndn')
        except Exception:
            pass

        # Method 2: afftdn (always available in Full Build)
        if not denoise_success:
            try:
                cmd_afftdn = [
                    'ffmpeg', '-y',
                    '-i', temp_path,
                    '-af', 'afftdn',
                    '-ar', '16000', '-ac', '1',
                    '-c:a', 'pcm_s16le',
                    '-loglevel', 'error',
                    denoised_path,
                ]
                r = subprocess.run(cmd_afftdn, capture_output=True, text=True)
                if r.returncode == 0 and os.path.isfile(denoised_path):
                    denoise_success = True
                    print('[OK] Noise reduction: afftdn')
            except Exception:
                pass

        if denoise_success:
            os.replace(denoised_path, output_path)
            os.remove(temp_path)
        else:
            print('[WARN] Noise reduction unavailable, using raw audio')
            os.rename(temp_path, output_path)
    else:
        os.rename(temp_path, output_path)

    size_kb = os.path.getsize(output_path) / 1024
    print(f'[OK] Output: {output_path} ({size_kb:.1f} KB)')
    return output_path


def batch_extract(file_list, output_dir, denoise=False):
    """Process multiple files from a list file (one path per line)."""
    results = []
    with open(file_list, 'r', encoding='utf-8') as f:
        paths = [line.strip() for line in f if line.strip() and not line.startswith('#')]

    for path in paths:
        basename = os.path.splitext(os.path.basename(path))[0]
        out_path = os.path.join(output_dir, f'{basename}_audio.wav')
        try:
            extract_audio(path, out_path, denoise=denoise)
            results.append({'input': path, 'output': out_path, 'status': 'ok'})
        except Exception as e:
            print(f'[ERROR] {path}: {e}', file=sys.stderr)
            results.append({'input': path, 'error': str(e), 'status': 'error'})

    return results


def main():
    parser = argparse.ArgumentParser(description='Extract audio from video/audio files')
    parser.add_argument('input', nargs='?', help='Input file path')
    parser.add_argument('--output', '-o', help='Output WAV path')
    parser.add_argument('--denoise', action='store_true',
                        help='Apply noise reduction (arnndn or afftdn)')
    parser.add_argument('--batch', help='Batch mode: file list (one path per line)')
    parser.add_argument('--outdir', default='./audio', help='Output directory for batch mode')
    args = parser.parse_args()

    if not args.input and not args.batch:
        parser.print_help()
        sys.exit(2)

    if args.batch:
        os.makedirs(args.outdir, exist_ok=True)
        results = batch_extract(args.batch, args.outdir, denoise=args.denoise)
        ok = sum(1 for r in results if r['status'] == 'ok')
        print(f'[DONE] {ok}/{len(results)} files processed')
    else:
        output = args.output or f'{os.path.splitext(args.input)[0]}_audio.wav'
        extract_audio(args.input, output, denoise=args.denoise)


if __name__ == '__main__':
    main()