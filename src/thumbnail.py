"""
thumbnail.py — Disk-cached video thumbnail extraction via ffmpeg.
Exposes: init_cache(dir), set_ffmpeg(path), get_thumbnail(video_path, size='small')
"""
import hashlib
import json
import os
import sys
import subprocess
from pathlib import Path

_cache_dir = None
_ffmpeg_path = None
_ffprobe_path = None


def _default_cache_dir() -> Path:
    """Return platform-appropriate user cache directory for thumbnails."""
    if sys.platform == 'win32':
        base = Path(os.environ.get('APPDATA', str(Path.home() / 'AppData' / 'Roaming')))
    elif sys.platform == 'darwin':
        base = Path.home() / 'Library' / 'Application Support'
    else:
        base = Path(os.environ.get('XDG_CACHE_HOME', str(Path.home() / '.cache')))
    d = base / 'VideoBatchToolkit' / 'thumbnails'
    d.mkdir(parents=True, exist_ok=True)
    return d


def init_cache(cache_dir: str = None):
    """Create/verify thumbnail cache directory."""
    global _cache_dir
    _cache_dir = Path(cache_dir) if cache_dir else _default_cache_dir()
    _cache_dir.mkdir(parents=True, exist_ok=True)


def set_ffmpeg(ffmpeg_path: str):
    """Override auto-detected ffmpeg/ffprobe path."""
    global _ffmpeg_path, _ffprobe_path
    _ffmpeg_path = ffmpeg_path
    ext = '.exe' if sys.platform == 'win32' else ''
    probe_base = ffmpeg_path.replace(f'ffmpeg{ext}', f'ffprobe{ext}')
    _ffprobe_path = probe_base


def _auto_find_ffmpeg():
    """Auto-detect ffmpeg/ffprobe in tools/ or system PATH."""
    # Try tools/ first (relative to project root)
    ext = '.exe' if sys.platform == 'win32' else ''
    project_root = Path(__file__).resolve().parents[1]
    tools_ffmpeg = project_root / 'tools' / 'ffmpeg' / 'bin' / f'ffmpeg{ext}'
    if tools_ffmpeg.exists():
        set_ffmpeg(str(tools_ffmpeg))
        return True
    # Try system PATH
    for exe in ('ffmpeg', 'ffmpeg.exe'):
        try:
            subprocess.run([exe, '-version'], capture_output=True, timeout=5)
            set_ffmpeg(exe)
            return True
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
    return False


def get_thumbnail(video_path: str, size: str = 'small') -> dict:
    """
    Extract and cache a thumbnail from a video.
    Returns { ok, path, cached, error? }
    """
    global _cache_dir, _ffmpeg_path
    video = Path(video_path)
    if not video.exists():
        return {'ok': False, 'error': f'File not found: {video_path}'}

    if not _cache_dir:
        init_cache()

    if not _ffmpeg_path and not _auto_find_ffmpeg():
        return {'ok': False, 'error': 'ffmpeg not found'}

    # Cache key: MD5 of resolved absolute path
    cache_key = hashlib.md5(str(video.resolve()).encode()).hexdigest()
    width = 640 if size == 'large' else 320
    thumb_path = _cache_dir / f'{cache_key}_{width}w.jpg'

    if thumb_path.exists():
        return {'ok': True, 'path': str(thumb_path), 'cached': True}

    # Get duration via ffprobe
    try:
        result = subprocess.run(
            [_ffprobe_path or _ffmpeg_path.replace('ffmpeg', 'ffprobe'),
             '-v', 'quiet', '-print_format', 'json', '-show_format', str(video)],
            capture_output=True, timeout=10, text=True
        )
        info = json.loads(result.stdout) if result.stdout.strip() else {}
        duration = float(info.get('format', {}).get('duration', 60))
    except Exception:
        duration = 60

    seek = max(1, duration * 0.3)  # 30% in
    cmd = [
        _ffmpeg_path,
        '-ss', str(seek),
        '-i', str(video),
        '-v_frames', '1',
        '-vf', f'scale={width}:-1',
        '-f', 'mjpeg',
        '-y',
        str(thumb_path),
    ]

    try:
        subprocess.run(cmd, capture_output=True, timeout=15)
        if thumb_path.exists() and thumb_path.stat().st_size > 0:
            return {'ok': True, 'path': str(thumb_path), 'cached': False}
        return {'ok': False, 'error': 'ffmpeg produced no output'}
    except subprocess.TimeoutExpired:
        return {'ok': False, 'error': 'ffmpeg timed out'}
    except Exception as e:
        return {'ok': False, 'error': str(e)}
