"""Hardware encoder detection for video-batch-toolkit.

Detects NVIDIA NVENC and other hardware-accelerated encoders via FFmpeg.
"""

import subprocess
import sys
import json
import os
import re

# Known hardware encoders to probe
NVENC_ENCODERS = [
    {'id': 'h264_nvenc', 'label': 'H.264 (NVENC)', 'codec': 'h264', 'vendor': 'NVIDIA'},
    {'id': 'hevc_nvenc', 'label': 'HEVC/H.265 (NVENC)', 'codec': 'hevc', 'vendor': 'NVIDIA'},
    {'id': 'av1_nvenc', 'label': 'AV1 (NVENC)', 'codec': 'av1', 'vendor': 'NVIDIA'},
]

SOFTWARE_ENCODERS = [
    {'id': 'libx264', 'label': 'H.264 (libx264)', 'codec': 'h264', 'vendor': 'Software'},
    {'id': 'libx265', 'label': 'HEVC/H.265 (libx265)', 'codec': 'h265', 'vendor': 'Software'},
]

AMF_ENCODERS = [
    {'id': 'h264_amf', 'label': 'H.264 (AMF)', 'codec': 'h264', 'vendor': 'AMD'},
    {'id': 'hevc_amf', 'label': 'HEVC/H.265 (AMF)', 'codec': 'hevc', 'vendor': 'AMD'},
]

QSV_ENCODERS = [
    {'id': 'h264_qsv', 'label': 'H.264 (QSV)', 'codec': 'h264', 'vendor': 'Intel'},
    {'id': 'hevc_qsv', 'label': 'HEVC/H.265 (QSV)', 'codec': 'hevc', 'vendor': 'Intel'},
]


def _run_ffmpeg_cmd(args, timeout=8):
    """Run ffmpeg and return stdout text."""
    try:
        creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
        r = subprocess.run(
            ['ffmpeg'] + args,
            capture_output=True, text=True,
            creationflags=creationflags,
            timeout=timeout,
        )
        return r.stdout + '\n' + r.stderr
    except FileNotFoundError:
        return ''
    except Exception:
        return ''


def _check_encoder(encoder_id, all_encoders_text=''):
    """Check if a specific encoder is available.

    Strategy: first try `ffmpeg -hide_banner -h encoder=<id>` which exits 0 if found.
    If that fails, fall back to grepping the full encoder list.
    """
    # Fast path: check encoder help page
    output = _run_ffmpeg_cmd(['-hide_banner', '-h', f'encoder={encoder_id}'], timeout=6)
    if f'Encoder {encoder_id}' in output:
        return True

    # Fallback: grep full encoder list
    if not all_encoders_text:
        all_encoders_text = _run_ffmpeg_cmd(['-hide_banner', '-encoders'], timeout=10)
    return encoder_id in all_encoders_text


def _load_all_encoders_text():
    """Load the full ffmpeg encoder list once."""
    return _run_ffmpeg_cmd(['-hide_banner', '-encoders'], timeout=10)


def _get_nvidia_driver_version():
    """Get NVIDIA driver version via nvidia-smi."""
    try:
        creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
        r = subprocess.run(
            ['nvidia-smi', '--query-gpu=driver_version', '--format=csv,noheader'],
            capture_output=True, text=True,
            creationflags=creationflags,
            timeout=8,
        )
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip().split('\n')[0].strip()
    except FileNotFoundError:
        pass
    except Exception:
        pass
    return None


def detect_encoders():
    """Detect all available encoders and return structured info.

    Returns:
        dict with keys:
        - ok: bool
        - hardware_encoders: list of available hardware encoder dicts
        - software_encoders: list of available software encoder dicts
        - all_encoders: combined list (software first, then hw)
        - default_encoder: recommended default ('libx264' or 'h264_nvenc')
        - nvidia_driver: str or None
        - ffmpeg_found: bool
    """
    result = {
        'ok': True,
        'hardware_encoders': [],
        'software_encoders': [],
        'all_encoders': [],
        'default_encoder': 'libx264',
        'nvidia_driver': None,
        'ffmpeg_found': False,
    }

    # Check ffmpeg exists
    all_text = _load_all_encoders_text()
    if not all_text:
        result['ok'] = False
        result['error'] = 'FFmpeg not found'
        return result
    result['ffmpeg_found'] = True

    # Check NVIDIA driver
    nv_drv = _get_nvidia_driver_version()
    if nv_drv:
        result['nvidia_driver'] = nv_drv

    # Probe hardware encoders
    for enc in NVENC_ENCODERS:
        if _check_encoder(enc['id'], all_text):
            result['hardware_encoders'].append(dict(enc))

    # NVIDIA driver available + at least one NVENC encoder → prefer NVENC
    if nv_drv and result['hardware_encoders']:
        # Prefer h264_nvenc as default
        if any(e['id'] == 'h264_nvenc' for e in result['hardware_encoders']):
            result['default_encoder'] = 'h264_nvenc'
        else:
            result['default_encoder'] = result['hardware_encoders'][0]['id']

    # Probe AMD / Intel encoders
    for enc in AMF_ENCODERS + QSV_ENCODERS:
        if _check_encoder(enc['id'], all_text):
            result['hardware_encoders'].append(dict(enc))

    # Software encoders (always present if ffmpeg is sane)
    for enc in SOFTWARE_ENCODERS:
        if _check_encoder(enc['id'], all_text):
            result['software_encoders'].append(dict(enc))

    # Build combined list: software first, then hardware
    result['all_encoders'] = result['software_encoders'] + result['hardware_encoders']

    return result


def detect_gpu_hardware():
    """Detect GPU hardware via nvidia-smi (independent of PyTorch/CUDA).
    
    Returns dict with:
      has_hardware: bool - GPU hardware present
      gpu_name: str - GPU model name (empty if none)
      driver_version: str - nvidia driver version (empty if none)
      cuda_compatible: bool - driver supports CUDA (rough check)
      software_ready: bool - torch.cuda.is_available() (PyTorch CUDA)
      torch_version: str - PyTorch version (empty if not installed)
    """
    import subprocess, torch
    result = {
        'has_hardware': False,
        'gpu_name': '',
        'driver_version': '',
        'cuda_compatible': False,
        'software_ready': False,
        'torch_version': '',
        'device_name': '',
    }
    
    # Hardware detection via nvidia-smi (no PyTorch needed)
    try:
        r = subprocess.run(
            ['nvidia-smi', '-L'],
            capture_output=True, text=True, timeout=8
        )
        if r.returncode == 0 and r.stdout.strip():
            result['has_hardware'] = True
            # Parse: 'GPU 0: NVIDIA GeForce GTX 1660 Ti with Max-Q Design (UUID: ...)' 
            import re
            m = re.search(r'GPU \d+:\s*(.+)\s*\(', r.stdout)
            if m:
                result['gpu_name'] = m.group(1).strip()
                result['device_name'] = m.group(1).strip()
            # Also get driver version
            r2 = subprocess.run(
                ['nvidia-smi', '--query-gpu=driver_version', '--format=csv,noheader,nounits'],
                capture_output=True, text=True, timeout=8
            )
            if r2.returncode == 0:
                dv = r2.stdout.strip().split('\n')[0].strip()
                result['driver_version'] = dv
                # Rough CUDA compatibility: driver >= 450 => CUDA 11+ 
                try:
                    dvf = float(dv.split('.')[0] + '.' + dv.split('.')[1] if '.' in dv else dv)
                    result['cuda_compatible'] = dvf >= 450.0
                except: pass
    except Exception:
        pass

    # Software readiness (PyTorch CUDA)
    try:
        result['torch_version'] = torch.__version__
        result['software_ready'] = torch.cuda.is_available()
    except Exception:
        pass

    return result


# Minimal CLI for standalone testing
if __name__ == '__main__':
    print(json.dumps(detect_encoders(), indent=2, ensure_ascii=False))
    print()
    print('=== GPU Hardware ===')
    print(json.dumps(detect_gpu_hardware(), indent=2, ensure_ascii=False))