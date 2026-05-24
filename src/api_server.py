# -*- coding: utf-8 -*-
"""
api_server.py — Video Batch Toolkit REST API Server

Flask bridge between Electron frontend and backend batch scripts.

Endpoints:
    GET  /api/health              - server health check
    GET  /api/environment         - check FFmpeg/Python/disk environment
    POST /api/merge-all           - one-shot: gather + sort + merge
    POST /api/extract-subtitles   - extract subtitles from video
    POST /api/llm/optimize        - LLM optimize transcript
    POST /api/llm/summarize       - LLM analyze transcript
    POST /api/llm/sort            - LLM semantic reorder
    GET  /api/jobs/<id>           - job status/results

Start:
    python api_server.py [--port 5000] [--host 127.0.0.1]
"""

import argparse
import json
import logging
import logging.handlers
import os
import re
import socket
import subprocess
import sys
import threading
import time
import traceback
import uuid
from datetime import datetime
from pathlib import Path

if getattr(sys, 'frozen', False):
    # PyInstaller single-file: exe at resources/backend/api_server.exe -> PROJECT_ROOT = resources/
    PROJECT_ROOT = Path(sys.executable).parent.parent
else:
    PROJECT_ROOT = Path(__file__).parent.parent  # video-batch-toolkit/

LIB_DIR = PROJECT_ROOT / 'src' / 'lib'

# ── Logging ────────────────────────────────────────────────────────
LOG_DIR = PROJECT_ROOT / 'logs'
LOG_DIR.mkdir(parents=True, exist_ok=True)

_log_fmt = logging.Formatter('[%(asctime)s] [%(levelname)-5s] %(message)s', datefmt='%Y-%m-%d %H:%M:%S')

# File handler: daily rotation, keep 30 days
_log_file = LOG_DIR / f'api_{datetime.now().strftime("%Y-%m-%d")}.log'
_file_handler = logging.handlers.TimedRotatingFileHandler(
    str(LOG_DIR / 'api.log'), when='midnight', interval=1, backupCount=30, encoding='utf-8'
)
_file_handler.setFormatter(_log_fmt)
_file_handler.setLevel(logging.DEBUG)

# Console handler: INFO+ only
_console_handler = logging.StreamHandler(sys.stdout)
_console_handler.setFormatter(_log_fmt)
_console_handler.setLevel(logging.INFO)

logger = logging.getLogger('vbt')
logger.setLevel(logging.DEBUG)
logger.addHandler(_file_handler)
logger.addHandler(_console_handler)


def _ffmpeg_bin(name: str) -> str:
    """Return path to bundled ffmpeg/ffprobe binary (platform-aware)."""
    ext = '.exe' if sys.platform == 'win32' else ''
    return str(PROJECT_ROOT / 'tools' / 'ffmpeg' / 'bin' / f'{name}{ext}')


sys.path.insert(0, str(PROJECT_ROOT / 'src'))  # for 'from lib.dedup' package imports
sys.path.insert(0, str(LIB_DIR))               # for 'from llm_client' direct imports

from llm_client import get_client, call_llm
from hash_store import compute_and_store, compute_and_store_batch, get_hashes, lookup_by_hash
from meta_bindings import bind_batch, get_by_hash, get_by_file, unbind, unbind_file, get_meta, unbind_preview, unbind_file_preview
from thumbnail import init_cache, set_ffmpeg, get_thumbnail

# Desktop as default output directory
DESKTOP = Path.home() / 'Desktop'
OUTPUT_DIR = Path(os.environ.get('VBT_OUTPUT_DIR', str(DESKTOP / 'VBT_Output')))
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ── HuggingFace cache: use app data dir for offline-first model storage ──
_HF_CACHE = Path(os.environ.get('APPDATA', str(Path.home()))) / 'VideoBatchToolkit' / 'huggingface'
_HF_CACHE.mkdir(parents=True, exist_ok=True)
os.environ.setdefault('HF_HOME', str(_HF_CACHE))
_TRANSFORMERS_CACHE = _HF_CACHE / 'transformers'
_TRANSFORMERS_CACHE.mkdir(parents=True, exist_ok=True)
os.environ.setdefault('TRANSFORMERS_CACHE', str(_TRANSFORMERS_CACHE))

# Legacy migration: copies old JSON records for db.py's _maybe_migrate()


RECORDS = []

JOBS = {}         # job_id -> {status, result, error, created}
JOBS_LOCK = threading.Lock()
JOB_PROCESSES = {}  # job_id -> subprocess.Popen (for abort)

REQ_LOG = OUTPUT_DIR / '_api_requests.log'

def _log_req(endpoint, data=None, extra=''):
    try:
        ts = datetime.now().isoformat()
        entry = f"{ts} | {endpoint} | {extra}"
        if data:
            entry += f" | extras={len(data.get('extra_files', []))} dirs={data.get('directories', [])} sort={len(data.get('sort_order', []))}"
        if REQ_LOG.exists() and REQ_LOG.stat().st_size > 500 * 1024:
            with open(REQ_LOG, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            with open(REQ_LOG, 'w', encoding='utf-8') as f:
                f.writelines(lines[-200:])
        with open(REQ_LOG, 'a', encoding='utf-8') as f:
            f.write(entry + '\n')
    except:
        pass


def _job_id() -> str:
    return uuid.uuid4().hex[:12]


def _load_records():
    """Load records from SQLite DB (with JSON fallback)."""
    global RECORDS
    try:
        sys.path.insert(0, str(PROJECT_ROOT / 'src' / 'lib'))
        from db import init_db, fetch_all
        init_db()
        rows = fetch_all('SELECT id, task_type, status, description, mode, phases, created_at, '
                        'config, result, error, input_count, extra FROM jobs ORDER BY created_at DESC')
        RECORDS = []
        for r in rows:
            rec = {
                'id': r['id'], 'task_type': r['task_type'], 'status': r['status'],
                'description': r['description'], 'mode': r['mode'],
                'phases': json.loads(r['phases'] or '[]'),
                'created': r['created_at'],
                'config': json.loads(r['config'] or '{}'),
                'result': json.loads(r['result'] or '{}'),
                'error': r['error'],
                'input_count': r['input_count'] or 0,
            }
            # Restore extra fields (audio_errors, text_errors, etc.)
            extra = json.loads(r['extra'] or '{}')
            if isinstance(extra, dict):
                rec.update(extra)
            # Load sources/outputs from job_files
            from db import get_db
            sf = get_db().execute(
                "SELECT role, filepath, name FROM job_files WHERE job_id=?", (r['id'],)
            ).fetchall()
            rec['sources'] = [{'path': s['filepath'], 'name': s['name']} for s in sf if s['role'] == 'input']
            rec['outputs'] = [{'path': o['filepath'], 'name': o['name']} for o in sf if o['role'] == 'output']
            RECORDS.append(rec)
    except:
        RECORDS = []


def _save_records():
    """Persist records to SQLite DB atomically."""
    try:
        sys.path.insert(0, str(PROJECT_ROOT / 'src' / 'lib'))
        from db import transaction as _txn, execute as _ex
        with _txn():
            for rec in RECORDS:
                if isinstance(rec, dict) and 'id' in rec:
                    _ex(
                        """INSERT OR REPLACE INTO jobs
                           (id, task_type, status, description, mode, phases, config, result, error, input_count, extra)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                        (rec['id'], rec.get('task_type', 'unknown'),
                         rec.get('status', 'completed'), rec.get('description'),
                         rec.get('mode'), json.dumps(rec.get('phases', []), ensure_ascii=False),
                         json.dumps(rec.get('config', {}), ensure_ascii=False),
                         json.dumps(rec.get('result', {}), ensure_ascii=False),
                         rec.get('error'), rec.get('input_count', 0),
                         json.dumps({k: v for k, v in rec.items()
                                    if k in ('audio_errors', 'text_errors')}, ensure_ascii=False))
                    )
                    # Delete old job_files to prevent duplicates, then re-insert
                    _ex('DELETE FROM job_files WHERE job_id=?', (rec['id'],))
                    # Save sources/outputs
                    for s in rec.get('sources', []):
                        _ex(
                            'INSERT OR IGNORE INTO job_files (job_id, role, filepath, name) VALUES (?,?,?,?)',
                            (rec['id'], 'input', s.get('path'), s.get('name'))
                        )
                    for o in rec.get('outputs', []):
                        _ex(
                            'INSERT OR IGNORE INTO job_files (job_id, role, filepath, name) VALUES (?,?,?,?)',
                            (rec['id'], 'output', o.get('path'), o.get('name'))
                        )
    except:
        pass


def _kill_tree(proc: subprocess.Popen):
    """Kill entire process tree on Windows (taskkill /T), fallback to kill elsewhere."""
    try:
        if sys.platform == 'win32':
            subprocess.run(
                ['taskkill', '/F', '/T', '/PID', str(proc.pid)],
                capture_output=True, timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        else:
            proc.kill()
    except Exception:
        pass


def _run_cmd(cmd: list, timeout: int = 600, cwd: str = None, env: dict = None) -> dict:
    """Run a command with process-tree cleanup on Windows timeout.

    On Windows, subprocess.run(timeout=...) only kills the direct child;
    grandchild processes (e.g. FFmpeg spawned from a .bat script) become
    orphans and produce corrupt output.  This wrapper uses Popen +
    taskkill /F /T to guarantee full tree cleanup.
    """
    if cwd is None:
        cwd = str(PROJECT_ROOT)

    creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding='utf-8', errors='replace',
            creationflags=creationflags,
            cwd=cwd,
            env=env if env else None,
        )
    except Exception as e:
        return {'ok': False, 'stdout': '', 'stderr': str(e), 'code': -1}

    try:
        stdout, stderr = proc.communicate(timeout=timeout)
        # P2-22: cap output before truncation to limit memory spike on long runs
        MAX_OUT = 200_000  # 200KB cap per stream
        def _clip(s: str) -> str:
            if len(s) > MAX_OUT:
                return f'...[truncated {len(s) - MAX_OUT} bytes]...\n' + s[-MAX_OUT:]
            return s
        return {
            'ok': proc.returncode == 0,
            'stdout': _clip(stdout or ''),
            'stderr': _clip(stderr or ''),
            'code': proc.returncode,
        }
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        try:
            proc.communicate(timeout=5)
        except Exception:
            pass
        return {'ok': False, 'stdout': '', 'stderr': 'Command timed out', 'code': -1}
    except Exception as e:
        _kill_tree(proc)
        return {'ok': False, 'stdout': '', 'stderr': str(e), 'code': -1}

def _run_py(script_name: str, *args, timeout: int = 600, env: dict = None) -> dict:
    """Run a Python script in lib/ and return {ok, stdout, stderr, code}."""
    script_path = LIB_DIR / script_name
    return _run_cmd([sys.executable, str(script_path)] + list(args), timeout=timeout, env=env)


def _run_bat(script_name: str, *args, timeout: int = 600) -> dict:
    """Run a .bat script in src/."""
    script_path = PROJECT_ROOT / 'src' / script_name
    return _run_cmd([str(script_path)] + list(args), timeout=timeout)


def _parse_ffmpeg_time(stderr_path: str) -> float | None:
    """Read stderr log and return latest time= value in seconds, or None."""
    try:
        with open(stderr_path, 'r', encoding='utf-8', errors='replace') as f:
            f.seek(0, 2)  # end
            size = f.tell()
            chunk_size = 8192
            f.seek(max(0, size - chunk_size))
            tail = f.read(chunk_size)
            matches = re.findall(r'time=(\d+):(\d+):(\d+(?:\.\d+)?)', tail)
            if matches:
                h, m, s = matches[-1]
                return int(h) * 3600 + int(m) * 60 + float(s)
    except Exception:
        pass
    return None


def _probe_total_duration(file_paths: list) -> float:
    """Sum duration (seconds) of all input files via ffprobe. Returns 0 on failure."""
    total = 0.0
    for fp in file_paths:
        try:
            r = _run_cmd(
                ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                 '-of', 'default=noprint_wrappers=1:nokey=1', str(fp)],
                timeout=15,
            )
            if r['ok']:
                total += float(r['stdout'].strip())
        except Exception:
            pass
    return total


def _fmt_ts(seconds: float) -> str:
    """Format seconds to HH:MM:SS."""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    return f'{h:02d}:{m:02d}:{s:02d}'


def _ensure_transcription(vp: str):
    """Discover or create audio + transcription for a video file.
    Returns (audio_path, text_path, text_content) or (None, None, None) on failure."""
    vp = str(vp)
    base = os.path.splitext(os.path.basename(vp))[0]

    # --- find or extract audio ---
    ap = None
    for fext in ('.m4a', '.mp3'):
        candidate = str(OUTPUT_DIR / f'{base}{fext}')
        if os.path.isfile(candidate) and os.path.getsize(candidate) > 0:
            ap = candidate
            break
    if not ap:
        ap = str(OUTPUT_DIR / f'{base}.m4a')
        cmd = ['ffmpeg', '-y', '-i', vp, '-vn', '-acodec', 'aac', '-ab', '192k', '-ar', '48000', '-ac', '2', ap]
        r = _run_cmd(cmd, timeout=300)
        if not r['ok'] or not os.path.isfile(ap) or os.path.getsize(ap) == 0:
            return (None, None, None)
    # ensure hash tracking for source video
    try:
        compute_and_store(vp)
        compute_and_store(ap)
        from lib.hash_store import associate_multi
        associate_multi(vp, ap, 'audio')
    except Exception:
        pass

    # --- find or create transcription ---
    tp = str(OUTPUT_DIR / f'{base}.md')
    if os.path.isfile(tp) and os.path.getsize(tp) > 0:
        try:
            with open(tp, 'r', encoding='utf-8') as fh:
                content = fh.read()
            # P1-3: ensure cached transcript has DB entries
            try:
                compute_and_store(tp)
                from lib.hash_store import associate_multi, save_text_content
                associate_multi(vp, tp, 'text')
                save_text_content(tp, content, 'transcript', vp)
            except Exception as e:
                logger.warning('save_text_content(transcript-cached) failed: %s', e)
            return (ap, tp, content[:5000])
        except Exception:
            pass

    # transcribe with whisper
    try:
        from whisper_manager import get_manager
        wm = get_manager()
        seg_result = wm.transcribe(ap)
        segments = seg_result.get('segments', [])
        if not segments:
            return (ap, None, None)
        text_content = '\n'.join(seg['text'] for seg in segments)
        with open(tp, 'w', encoding='utf-8') as fh:
            fh.write(text_content)
        # P1-3: save text + associate after fresh transcription
        try:
            compute_and_store(tp)
            from lib.hash_store import associate_multi, save_text_content
            associate_multi(vp, tp, 'text')
            save_text_content(tp, text_content, 'transcript', vp)
        except Exception as e:
            logger.warning('save_text_content(transcript-fresh) failed: %s', e)
        return (ap, tp, text_content[:5000])
    except Exception:
        return (ap, None, None)

# ── Unified Error Codes ──────────────────────────────────────
# 400xx: client / validation errors
ERR_VALIDATION      = 40000
ERR_MODEL_REQUIRED  = 40001
ERR_FILES_REQUIRED  = 40002
ERR_PATH_REQUIRED   = 40003
ERR_INVALID_DEVICE  = 40004
ERR_INVALID_ALGO    = 40005
ERR_PARAM_REQUIRED  = 40006
ERR_JOB_STATUS      = 40007
ERR_API_KEY         = 40008
ERR_DIR_NOT_FOUND   = 40009
ERR_FORMAT_INVALID  = 40010
ERR_PATHS_EMPTY     = 40011
ERR_RATE_LIMITED    = 40012
# 404xx: not found
ERR_NOT_FOUND       = 40400
ERR_FILE_NOT_FOUND  = 40401
ERR_HASH_NOT_FOUND  = 40402
ERR_ENTRY_NOT_FOUND = 40403
ERR_JOB_NOT_FOUND   = 40404
ERR_NO_ACTIVE_JOB   = 40405
# 500xx: server / internal errors
ERR_INTERNAL        = 50000
# 503xx: third-party unavailable
ERR_LLM_FAILED      = 50301


# ================================================================

def create_app():
    """Create and configure Flask app."""
    try:
        from flask import Flask, request, jsonify
        from flask_cors import CORS
    except ImportError as e:
        logger.critical('Missing dependency: %s', e)
        logger.critical('Run: pip install flask flask-cors')
        sys.exit(1)

    app = Flask(__name__)
    CORS(app)

    import gzip

    @app.after_request
    def _gzip_response(response):
        if 'Content-Encoding' in response.headers or not response.is_json or response.status_code != 200:
            return response
        if 'gzip' not in request.headers.get('Accept-Encoding', ''):
            return response
        raw_data = response.get_data()
        if len(raw_data) < 1024:
            return response
        response.set_data(gzip.compress(raw_data))
        response.headers['Content-Encoding'] = 'gzip'
        response.headers['Vary'] = 'Accept-Encoding'
        return response

    # Read port from config.yaml as fallback (CLI args override later in main)
    _cfg_port = 5000
    try:
        import yaml
        cfg_path = PROJECT_ROOT / 'config.yaml'
        if cfg_path.exists():
            with open(cfg_path, 'r', encoding='utf-8') as _f:
                _cfg = yaml.safe_load(_f) or {}
            _api_cfg = _cfg.get('api', {}) or {}
            _cfg_port = int(_api_cfg.get('port', 5000))
    except Exception:
        pass
    app.config['PORT'] = _cfg_port

    # Unified error response: {code, message, data}
    def _api_error(code, message, detail='', status=None):
        msg = f'{message}: {detail}'[:500] if detail else message
        body = {'code': code, 'message': msg, 'data': None}
        return jsonify(body), (status or (400 if code < 50000 else 500))

    @app.errorhandler(Exception)
    def _handle_exception(e):
        """Global error handler: catch unhandled exceptions in request threads."""
        import traceback as _tb
        _tb.print_exc()
        logger.error('Unhandled server error: %s', e, exc_info=True)
        return _api_error(ERR_INTERNAL, f'Unhandled server error: {e}')

    # ── Config Validation Helpers ──────────────────────────────────
    _VALID_DEVICES = {'cpu', 'cuda'}
    _VALID_PORT_RANGE = (1, 65535)

    def _validate_config_section(section: str, values: dict) -> list:
        """Validate section update. Returns list of error strings."""
        errors = []
        if section == 'api':
            for port_key in ('port', 'port_range_start', 'port_range_end'):
                if port_key in values:
                    try:
                        p = int(values[port_key])
                        if not (_VALID_PORT_RANGE[0] <= p <= _VALID_PORT_RANGE[1]):
                            errors.append(f'api.{port_key}: 端口范围 1-65535，收到 {p}')
                    except (TypeError, ValueError):
                        errors.append(f'api.{port_key}: 必须是数字，收到 {type(values[port_key]).__name__}')
        if section == 'whisper':
            if 'device' in values and values['device'] not in _VALID_DEVICES:
                errors.append(f'whisper.device: 必须是 cpu 或 cuda，收到 {values["device"]}')
        if section == 'merge':
            if 'spec_mode' in values and values['spec_mode'] not in ('A', 'B', 'C'):
                errors.append(f'merge.spec_mode: 必须是 A/B/C，收到 {values["spec_mode"]}')
        return errors

    def _validate_config_key(key_path: str, value) -> str | None:
        """Validate a dotted key. Returns error string or None."""
        if key_path == 'whisper.device' and value not in _VALID_DEVICES:
            return f'{key_path}: 必须是 cpu 或 cuda，收到 {value}'
        if key_path in ('api.port', 'api.port_range_start', 'api.port_range_end'):
            try:
                p = int(value)
                if not (_VALID_PORT_RANGE[0] <= p <= _VALID_PORT_RANGE[1]):
                    return f'{key_path}: 端口范围 1-65535，收到 {p}'
            except (TypeError, ValueError):
                return f'{key_path}: 必须是数字，收到 {type(value).__name__}'
        return None

    # Thumbnail cache
    init_cache(str(PROJECT_ROOT))
    _ff_bin = _ffmpeg_bin('ffmpeg')
    if os.path.isfile(_ff_bin):
        set_ffmpeg(_ff_bin)

    # ================================================================
    #  Health & Environment
    # ================================================================
    @app.route('/api/health')
    def health():
        return jsonify({'status': 'ok', 'time': datetime.now().isoformat()})

    @app.route('/api/environment')
    def environment():
        env_info = {
            'python': sys.version,
            'platform': sys.platform,
            'output_dir': str(OUTPUT_DIR),
        }
        ff_result = _run_cmd(['ffmpeg', '-version'], timeout=10)
        env_info['ffmpeg'] = ff_result['stdout'][:200] if ff_result['ok'] else 'Not found'
        try:
            import shutil
            usage = shutil.disk_usage(OUTPUT_DIR)
            env_info['disk_free_gb'] = round(usage.free / (1024**3), 1)
            env_info['disk_total_gb'] = round(usage.total / (1024**3), 1)
        except:
            env_info['disk_free_gb'] = -1
        return jsonify({'ok': True, **env_info})

    @app.route('/api/env/check', methods=['GET'])
    def env_check():
        """Comprehensive environment check for Settings > Environment tab."""
        items = []

        # 1. Python
        py_ver = sys.version.split()[0]
        py_ok = sys.version_info >= (3, 10)
        items.append({
            'id': 'python', 'name': 'Python',
            'status': 'ok' if py_ok else 'missing',
            'value': py_ver if py_ok else '未安装或版本过低',
            'hint': '需 Python 3.10+',
            'action': 'install-python' if not py_ok else None,
        })

        # 2. FFmpeg
        ff_ok = _run_cmd(['ffmpeg', '-version'], timeout=8)['ok']
        items.append({
            'id': 'ffmpeg', 'name': 'FFmpeg',
            'status': 'ok' if ff_ok else 'missing',
            'value': '已安装' if ff_ok else '未安装',
            'hint': '用于视频编码/解码',
            'action': 'install-ffmpeg',
        })

        # 3. Node.js
        node_ok = _run_cmd(['node', '--version'], timeout=5)['ok']
        node_ver = ''
        if node_ok:
            nr = _run_cmd(['node', '--version'], timeout=5)
            node_ver = (nr['stdout'] or '').strip()
        items.append({
            'id': 'node', 'name': 'Node.js',
            'status': 'ok' if node_ok else 'missing',
            'value': node_ver or '未安装',
            'hint': 'Electron 前端运行环境',
            'action': 'install-node' if not node_ok else None,
        })

        # 4. CUDA
        cuda_ok = False
        try:
            import torch
            cuda_ok = torch.cuda.is_available()
        except Exception:
            pass
        items.append({
            'id': 'cuda', 'name': 'CUDA / GPU',
            'status': 'ok' if cuda_ok else 'disabled',
            'value': '可用' if cuda_ok else '不可用',
            'hint': '加速 Whisper 推理',
            'action': None,
        })

        # 5. Whisper models
        try:
            from whisper_manager import WhisperManager
            wm = WhisperManager()
            models = wm.get_models()
            downloaded = [m for m in models if m.get('is_downloaded')]
            w_status = 'ok' if downloaded else 'missing'
            w_val = f'{len(downloaded)}/{len(models)} 已下载' if downloaded else '未下载'
            w_action = None if w_status == 'ok' else 'goto-whisper'
        except Exception:
            w_status = 'error'
            w_val = '无法检测'
            w_action = None
        items.append({
            'id': 'whisper', 'name': 'Whisper 模型',
            'status': w_status, 'value': w_val,
            'hint': '语音识别引擎',
            'action': w_action,
        })

        # 6. LLM config
        try:
            import yaml
            cfg_path = PROJECT_ROOT / 'config.yaml'
            if cfg_path.exists():
                with open(cfg_path, 'r', encoding='utf-8') as f:
                    cfg = yaml.safe_load(f) or {}
                has_key = bool(cfg.get('llm', {}).get('api_key', '').strip())
            else:
                has_key = False
        except Exception:
            has_key = False
        items.append({
            'id': 'llm', 'name': 'LLM 配置',
            'status': 'ok' if has_key else 'missing',
            'value': '已配置' if has_key else '未配置',
            'hint': 'AI 排序与文案处理',
            'action': 'goto-llm',
        })

        # 7. Disk space
        try:
            import shutil
            usage = shutil.disk_usage(OUTPUT_DIR)
            free_gb = round(usage.free / (1024**3), 1)
            items.append({
                'id': 'disk', 'name': '磁盘空间',
                'status': 'ok' if free_gb > 5 else 'warning',
                'value': f'{free_gb} GB 可用 / {round(usage.total/(1024**3),1)} GB',
                'hint': '视频处理需充足空间',
                'action': None,
            })
        except Exception:
            items.append({'id': 'disk', 'name': '磁盘空间', 'status': 'error', 'value': '无法检测', 'hint': '', 'action': None})

        # 8. FFprobe
        probe_ok = _run_cmd(['ffprobe', '-version'], timeout=8)['ok']
        if not probe_ok:
            probe_ok = _run_cmd([_ffmpeg_bin('ffprobe'), '-version'], timeout=8)['ok']
        items.append({
            'id': 'ffprobe', 'name': 'FFprobe',
            'status': 'ok' if probe_ok else 'missing',
            'value': '已安装' if probe_ok else '未安装',
            'hint': '视频元信息读取',
            'action': 'install-ffmpeg' if not probe_ok else None,
        })

        # 9. VC++ Redistributable
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\X64') as k:
                vc_installed = winreg.QueryValueEx(k, 'Installed')[0] == 1
        except Exception:
            vc_installed = False
        items.append({
            'id': 'vc_redist', 'name': 'VC++ Redist',
            'status': 'ok' if vc_installed else 'missing',
            'value': '已安装' if vc_installed else '未安装',
            'hint': 'Python 扩展运行环境',
            'action': 'install-vc-redist' if not vc_installed else None,
        })

        # 10. Port availability (from config or CLI)
        import socket
        port_free = True
        _api_port = app.config.get('PORT', 5000)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(('127.0.0.1', _api_port))
            except OSError:
                port_free = False
        items.append({
            'id': 'port', 'name': f'API 端口 ({_api_port})',
            'status': 'ok' if port_free else 'warning',
            'value': '可用' if port_free else '已被占用',
            'hint': 'Flask API 服务端口',
            'action': None,
        })

        # 11. HuggingFace token
        hf_token_ok = False
        try:
            import yaml
            cfg_path = PROJECT_ROOT / 'config.yaml'
            if cfg_path.exists():
                with open(cfg_path, 'r', encoding='utf-8') as f:
                    cfg = yaml.safe_load(f) or {}
                hf_tok = (cfg.get('subtitle', {}) or {}).get('hf_token', '').strip()
                if hf_tok:
                    try:
                        from huggingface_hub import HfApi
                        HfApi().whoami(token=hf_tok)
                        hf_token_ok = True
                    except Exception:
                        pass
        except Exception:
            pass
        items.append({
            'id': 'hf_token', 'name': 'HuggingFace Token',
            'status': 'ok' if hf_token_ok else 'missing',
            'value': '已验证' if hf_token_ok else '未配置或无效',
            'hint': 'pyannote 说话人分离所需',
            'action': 'hf-token-guide' if not hf_token_ok else None,
        })

        # 12. pyannote authorization
        pyannote_ok = False
        try:
            from pyannote.audio import Pipeline
            # Just test import — don't load the full model
            pyannote_ok = True
        except Exception:
            pass
        items.append({
            'id': 'pyannote', 'name': 'pyannote.audio',
            'status': 'ok' if pyannote_ok else 'missing',
            'value': '可导入' if pyannote_ok else '未安装',
            'hint': '说话人分离（需接受协议）',
            'action': 'pyannote-guide' if not pyannote_ok else None,
        })

        # 13. Chinese path encoding
        proj_path = str(PROJECT_ROOT)
        has_cjk = any('\u4e00' <= c <= '\u9fff' for c in proj_path)
        ch_path_ok = True
        if has_cjk:
            try:
                proj_path.encode('gbk').decode('gbk')
            except (UnicodeEncodeError, UnicodeDecodeError):
                ch_path_ok = False
        items.append({
            'id': 'chinese_path', 'name': '中文路径兼容',
            'status': 'ok' if ch_path_ok else 'warning',
            'value': '正常' if ch_path_ok else '含不兼容字符',
            'hint': 'FFmpeg 路径编码兼容',
            'action': None,
        })

        # 14. pip dependencies
        pip_ok = True
        pip_detail = ''
        try:
            req_path = PROJECT_ROOT / 'requirements.txt'
            if req_path.exists():
                pr = _run_cmd([sys.executable, '-m', 'pip', 'check'], timeout=15)
                pip_ok = pr['ok'] and 'No broken' in (pr['stdout'] or '') + (pr['stderr'] or '')
                pip_detail = '正常' if pip_ok else '存在冲突'
        except Exception:
            pip_detail = '无法检测'
        items.append({
            'id': 'pip_deps', 'name': 'Python 依赖',
            'status': 'ok' if pip_ok else 'warning',
            'value': pip_detail,
            'hint': 'pip install -r requirements.txt',
            'action': None,
        })

        return jsonify({'ok': True, 'items': items})

    @app.route('/api/ffmpeg/detail', methods=['GET'])
    def ffmpeg_detail():
        """Detailed FFmpeg/ffprobe status for Settings > Environment drawer."""
        import re

        def _get_ffmpeg_info():
            r = _run_cmd(['ffmpeg', '-version'], timeout=8)
            if not r['ok']:
                r2 = _run_cmd([_ffmpeg_bin('ffmpeg'), '-version'], timeout=8)
                if r2['ok']:
                    r = r2
            if not r['ok']:
                return {'version': '', 'path': '', 'status': 'missing'}
            stdout = r['stdout']
            m = re.search(r'ffmpeg version (\S+)', stdout)
            version = m.group(1) if m else ''
            # Check minimum version >= 4.0
            status = 'ok'
            if version:
                try:
                    major = int(version.split('.')[0])
                    if major < 4:
                        status = 'outdated'
                except Exception:
                    pass
            return {'version': version, 'path': 'PATH 中可用', 'status': status}

        def _get_ffprobe_info():
            r = _run_cmd(['ffprobe', '-version'], timeout=8)
            if not r['ok']:
                r2 = _run_cmd([_ffmpeg_bin('ffprobe'), '-version'], timeout=8)
                if r2['ok']:
                    r = r2
            if not r['ok']:
                return {'version': '', 'path': '', 'status': 'missing'}
            stdout = r['stdout']
            m = re.search(r'ffprobe version (\S+)', stdout)
            version = m.group(1) if m else ''
            return {'version': version, 'path': 'PATH 中可用', 'status': 'ok'}

        ffmpeg = _get_ffmpeg_info()
        ffprobe = _get_ffprobe_info()

        # Overall status
        if ffmpeg['status'] == 'missing' or ffprobe['status'] == 'missing':
            overall = 'missing'
        elif ffmpeg['status'] == 'outdated':
            overall = 'outdated'
        elif ffmpeg['status'] == 'ok' and ffprobe['status'] == 'ok':
            overall = 'ok'
        else:
            overall = 'error'

        # Check built-in
        builtin_ffmpeg = Path(_ffmpeg_bin('ffmpeg'))
        has_builtin = builtin_ffmpeg.exists()

        return jsonify({
            'ok': True,
            'overall': overall,
            'ffmpeg': ffmpeg,
            'ffprobe': ffprobe,
            'has_builtin': has_builtin,
            'builtin_path': str(builtin_ffmpeg) if has_builtin else '',
        })


    def _install_runtime(installer_url, installer_name, install_args, download_timeout=600, install_timeout=600):
        """Download + silently install a runtime (Python / Node.js / VC++ Redist).
        Returns {ok, stdout, stderr, code}."""
        import tempfile
        tmpdir = tempfile.gettempdir()
        installer_path = os.path.join(tmpdir, installer_name)
        # Step 1: Download
        ps_dl = (
            f"[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; "
            f"Invoke-WebRequest -Uri '{installer_url}' -OutFile '{installer_path}' -UseBasicParsing"
        )
        dl_result = _run_cmd(['powershell', '-NoProfile', '-Command', ps_dl], timeout=download_timeout)
        if not dl_result['ok'] or not os.path.isfile(installer_path):
            return {'ok': False, 'stderr': f'下载失败: {dl_result.get("stderr","")}', 'stdout': dl_result.get('stdout', '')}
        # Step 2: Install silently
        cmd = [installer_path] + install_args
        inst_result = _run_cmd(cmd, timeout=install_timeout)
        # Step 3: Cleanup
        try:
            os.unlink(installer_path)
        except Exception:
            pass
        return {'ok': inst_result['ok'], 'stdout': inst_result.get('stdout', ''), 'stderr': inst_result.get('stderr', '')}

    @app.route('/api/env/install-ffmpeg', methods=['POST'])
    def env_install_ffmpeg():
        """Install FFmpeg via bundled install script."""
        logger.info('Dependency install: ffmpeg requested')
        script = PROJECT_ROOT / 'scripts' / 'install_ffmpeg.ps1'
        if not script.exists():
            return _api_error(ERR_FILE_NOT_FOUND, 'install_ffmpeg.ps1 未找到')
        result = _run_cmd(
            ['powershell', '-ExecutionPolicy', 'Bypass', '-File', str(script)],
            timeout=300,
        )
        logger.info('Dependency install: ffmpeg %s', 'OK' if result['ok'] else 'FAILED')
        return jsonify({
            'ok': result['ok'],
            'stderr': result['stderr'],
            'stdout': result['stdout'],
        })

    @app.route('/api/env/install-python', methods=['POST'])
    def env_install_python():
        """Download & silently install Python 3.12 (64-bit, per-user, add to PATH)."""
        result = _install_runtime(
            installer_url='https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe',
            installer_name='python-3.12.10-amd64.exe',
            install_args=['/quiet', 'InstallAllUsers=0', 'PrependPath=1', 'Include_test=0', 'Include_pip=1'],
        )
        return jsonify(result)

    @app.route('/api/env/install-node', methods=['POST'])
    def env_install_node():
        """Download & silently install Node.js 22 LTS (64-bit)."""
        result = _install_runtime(
            installer_url='https://nodejs.org/dist/v22.15.0/node-v22.15.0-x64.msi',
            installer_name='node-v22.15.0-x64.msi',
            install_args=['/quiet', '/norestart'],
        )
        return jsonify(result)

    @app.route('/api/env/install-vc-redist', methods=['POST'])
    def env_install_vc_redist():
        """Download & silently install VC++ Redistributable (VS 2015-2022, x64)."""
        result = _install_runtime(
            installer_url='https://aka.ms/vs/17/release/vc_redist.x64.exe',
            installer_name='vc_redist.x64.exe',
            install_args=['/quiet', '/norestart'],
        )
        return jsonify(result)

    # ================================================================
    #  Whisper Management
    # ================================================================
    @app.route('/api/whisper/models', methods=['GET'])
    def whisper_models():
        try:
            from whisper_manager import WhisperManager
            wm = WhisperManager()
            models = wm.get_models()
            current = wm.get_current_model()
            return jsonify({'ok': True, 'models': models, 'current': current})
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))

    @app.route('/api/whisper/switch', methods=['POST'])
    def whisper_switch():
        data = request.json or {}
        model_name = data.get('model', '')
        if not model_name:
            return _api_error(ERR_MODEL_REQUIRED, 'model required')
        try:
            from whisper_manager import WhisperManager
            wm = WhisperManager()
            wm.switch_model(model_name)
            return jsonify({'ok': True, 'model': model_name, 'active': wm._download_state.get('active', False)})
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))

    @app.route('/api/whisper/download/<model_name>', methods=['POST'])
    def whisper_download(model_name):
        try:
            from whisper_manager import WhisperManager
            wm = WhisperManager()
            wm.download_model(model_name)
            return jsonify({'ok': True, 'model': model_name, 'active': wm._download_state.get('active', False)})
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))

    @app.route('/api/whisper/models/<model_name>', methods=['DELETE'])
    def whisper_delete(model_name):
        try:
            from whisper_manager import WhisperManager
            wm = WhisperManager()
            result = wm.delete_model(model_name)
            return jsonify(result)
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))

    @app.route('/api/whisper/progress', methods=['GET'])
    def whisper_progress():
        try:
            from whisper_manager import WhisperManager
            wm = WhisperManager()
            state = wm.get_download_progress()
            return jsonify({
                'active': state.get('active', False),
                'stage': state.get('stage', 'idle'),
                'progress': state.get('progress', 0),
                'model': state.get('model', ''),
                'error': state.get('error', ''),
            })
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))

    @app.route('/api/whisper/reset', methods=['POST'])
    def whisper_reset():
        errors = []
        try:
            from whisper_manager import WhisperManager
        except ImportError as e:
            return _api_error(ERR_INTERNAL, 'WhisperManager import failed', detail=str(e))
        try:
            wm = WhisperManager()
            wm._download_state = {'active': False, 'stage': 'idle', 'progress': 0, 'model': '', 'error': ''}
        except Exception as e:
            errors.append(str(e))
        # If we at least imported the module and modified state, return ok with warnings
        return jsonify({'ok': True, 'warnings': errors} if errors else {'ok': True})

    # ================================================================
    #  CUDA
    # ================================================================
    @app.route('/api/cuda/status', methods=['GET'])
    def cuda_status():
        result = {
            'ok': True, 'cuda_available': False,
            'torch_installed': False, 'torch_version': None,
            'device': 'cpu', 'cuda_version': None, 'gpu_name': None,
        }
        try:
            import torch
            result['torch_installed'] = True
            result['torch_version'] = torch.__version__
            result['cuda_available'] = torch.cuda.is_available()
            if result['cuda_available']:
                result['cuda_version'] = torch.version.cuda
                try:
                    result['gpu_name'] = torch.cuda.get_device_name(0)
                except Exception:
                    pass
        except ImportError:
            result['error'] = 'torch not installed'
        except Exception as e:
            result['error'] = str(e)
        try:
            from whisper_manager import get_manager
            wm = get_manager()
            result['device'] = wm.get_current_device()
        except Exception as e:
            result['device'] = 'cpu'
            if 'error' not in result:
                result['error'] = str(e)
        return jsonify(result)

    @app.route('/api/cuda/switch', methods=['POST'])
    def cuda_switch():
        data = request.json or {}
        device = data.get('device', 'cpu')
        if device not in ('cuda', 'cpu'):
            return _api_error(ERR_INVALID_DEVICE, f'Invalid device: {device}')
        try:
            from whisper_manager import get_manager
            wm = get_manager()
            return jsonify(wm.switch_device(device))
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))

    @app.route('/api/cuda/detect', methods=['POST'])
    def cuda_detect():
        """Hardware-level GPU detection (nvidia-smi), independent of PyTorch."""
        try:
            sys.path.insert(0, str(PROJECT_ROOT / 'src'))
            from lib.hw_detector import detect_gpu_hardware
            info = detect_gpu_hardware()
            return jsonify({'ok': True, **info})
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))

    @app.route('/api/hw/encoders', methods=['GET'])
    def hw_encoders():
        """Return available hardware/software video encoders detected via FFmpeg."""
        try:
            from lib.hw_detector import detect_encoders
            return jsonify(detect_encoders())
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))

    # ================================================================
    #  Config Manager (unified)
    # ================================================================
    @app.route('/api/config', methods=['GET'])
    def config_get():
        """Get full config (sensitive fields masked)."""
        try:
            from config_manager import get_all, migrate_from_yaml
            migrate_from_yaml(PROJECT_ROOT)
            cfg = get_all(mask_sensitive=True)
            return jsonify({'ok': True, 'config': cfg})
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))

    @app.route('/api/config', methods=['POST'])
    def config_update():
        """Update config sections and flat keys."""
        data = request.json or {}
        try:
            from config_manager import update_section, set_value, get_all
            errors = []
            known_sections = {'llm', 'whisper', 'subtitle', 'api', 'paths', 'gpu', 'merge'}
            # Log sensitive-key values masked
            safe_keys = {k: ('***' if any(s in k.lower() for s in ('token', 'key', 'secret', 'password')) else v) for k, v in data.items()}
            logger.info('Config update: %s', safe_keys)

            for key, val in data.items():
                if key in known_sections and isinstance(val, dict):
                    # Validate section fields
                    errs = _validate_config_section(key, val)
                    if errs:
                        errors.extend(errs)
                        continue
                    update_section(key, val)
                elif '.' in key:
                    if err := _validate_config_key(key, val):
                        errors.append(err)
                        continue
                    set_value(key, val)
                else:
                    set_value(key, val)
            cfg = get_all(mask_sensitive=True)
            resp = {'ok': True, 'config': cfg}
            if errors:
                resp['ok'] = False
                resp['errors'] = errors
                return jsonify(resp), 400
            return jsonify(resp)
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))

    # ── HuggingFace Token Verification (enhanced) ────────────────
    @app.route('/api/config/test-hf', methods=['POST'])
    def config_test_hf():
        """Test HuggingFace token validity + pyannote model agreement acceptance."""
        data = request.json or {}
        token = data.get('token', '').strip()
        if not token:
            return _api_error(ERR_API_KEY, '请提供 HuggingFace Access Token')

        PYANNOTE_MODELS = [
            'pyannote/speaker-diarization-3.1',
            'pyannote/segmentation-3.0',
        ]

        try:
            from huggingface_hub import HfApi, utils as hf_utils
            api = HfApi()
            user_info = api.whoami(token=token)
            user_name = user_info.get('name', 'unknown')
        except hf_utils.HTTPError as e:
            status = getattr(getattr(e, 'response', None), 'status_code', None)
            if status == 401:
                return _api_error(ERR_API_KEY, 'Token 无效或已过期')
            if status == 429:
                return _api_error(ERR_RATE_LIMITED, '请求过于频繁，请稍后再试')
            return _api_error(ERR_LLM_FAILED, f'HF API 异常 (HTTP {status})')
        except Exception as e:
            msg = str(e).lower()
            if 'timeout' in msg or 'connect' in msg or 'name' in msg:
                return _api_error(ERR_LLM_FAILED, '无法连接到 HuggingFace API')
            return _api_error(ERR_INTERNAL, 'HF API error', detail=str(e)[:200])

        # Verify agreement acceptance for pyannote models
        agreements = {}
        for model_id in PYANNOTE_MODELS:
            try:
                api.model_info(model_id, token=token)
                agreements[model_id] = True
            except Exception as e:
                status = getattr(getattr(e, 'response', None), 'status_code', None)
                if status == 403:
                    agreements[model_id] = False
                else:
                    agreements[model_id] = None  # indeterminate

        return jsonify({
            'ok': True,
            'user': user_name,
            'agreements': agreements,
        })

    @app.route('/api/config/test-hf-stored', methods=['POST'])
    def config_test_hf_stored():
        """Test stored HuggingFace token (server-side) + pyannote agreement acceptance."""
        try:
            from config_manager import get_all
            cfg = get_all(mask_sensitive=False)
            token = (cfg.get('subtitle', {}) or {}).get('hf_token', '').strip()
        except Exception:
            token = ''
        if not token or token == '***':
            return _api_error(ERR_API_KEY, '未保存 Token')

        PYANNOTE_MODELS = [
            'pyannote/speaker-diarization-3.1',
            'pyannote/segmentation-3.0',
        ]

        try:
            from huggingface_hub import HfApi, utils as hf_utils
            api = HfApi()
            user_info = api.whoami(token=token)
            user_name = user_info.get('name', 'unknown')
        except hf_utils.HTTPError as e:
            status = getattr(getattr(e, 'response', None), 'status_code', None)
            if status == 401:
                return _api_error(ERR_API_KEY, '已保存 Token 无效或已过期')
            if status == 429:
                return _api_error(ERR_RATE_LIMITED, '请求过于频繁，请稍后再试')
            return _api_error(ERR_LLM_FAILED, f'HF API 异常 (HTTP {status})')
        except Exception as e:
            msg = str(e).lower()
            if 'timeout' in msg or 'connect' in msg or 'name' in msg:
                return _api_error(ERR_LLM_FAILED, '无法连接到 HuggingFace API')
            return _api_error(ERR_INTERNAL, 'HF API error', detail=str(e)[:200])

        agreements = {}
        for model_id in PYANNOTE_MODELS:
            try:
                api.model_info(model_id, token=token)
                agreements[model_id] = True
            except Exception as e:
                status = getattr(getattr(e, 'response', None), 'status_code', None)
                if status == 403:
                    agreements[model_id] = False
                else:
                    agreements[model_id] = None

        return jsonify({
            'ok': True,
            'user': user_name,
            'agreements': agreements,
        })

    # ── GPU / CUDA Status ────────────────────────────────────────
    @app.route('/api/gpu/status', methods=['GET'])
    def gpu_status():
        """Return GPU/CUDA availability, device info, and settings.

        Calls whisper_manager.get_cuda_status() for live detection.
        Merges with persisted config (gpu.acceleration_enabled).
        """
        try:
            from whisper_manager import get_manager
            from config_manager import get_all

            manager = get_manager()
            cuda_info = manager.get_cuda_status()  # dict with available, cuda_version, devices, etc.
            cfg = get_all(mask_sensitive=True)
            gpu_cfg = cfg.get('gpu', {})

            return jsonify({
                'ok': True,
                'cuda_available': cuda_info.get('available', False),
                'gpu_name': cuda_info.get('device_name', ''),
                'vram_gb': cuda_info.get('vram_total_gb', 0),
                'cuda_version': cuda_info.get('cuda_version', ''),
                'acceleration_enabled': gpu_cfg.get('acceleration_enabled', False),
            })
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))

    @app.route('/api/gpu/detect', methods=['POST'])
    def gpu_detect():
        """Force re-detect GPU hardware and update config."""
        try:
            from whisper_manager import get_manager
            from config_manager import update_section, get_all

            manager = get_manager()
            cuda_info = manager.get_cuda_status()
            update_section('gpu', {
                'device_info': {
                    'gpu_name': cuda_info.get('device_name', ''),
                    'vram_gb': cuda_info.get('vram_total_gb', 0),
                    'cuda_version': cuda_info.get('cuda_version', ''),
                    'supported': cuda_info.get('available', False),
                },
                'last_detection': datetime.utcnow().isoformat() + 'Z',
            })
            cfg = get_all(mask_sensitive=True)
            gpu_cfg = cfg.get('gpu', {})
            return jsonify({
                'ok': True,
                'cuda_available': cuda_info.get('available', False),
                'gpu_name': cuda_info.get('device_name', ''),
                'vram_gb': cuda_info.get('vram_total_gb', 0),
                'cuda_version': cuda_info.get('cuda_version', ''),
                'acceleration_enabled': gpu_cfg.get('acceleration_enabled', False),
            })
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))

    # ================================================================
    #  pyannote Async Job Engine
    # ================================================================

    # ── Model download job tracker ──
    _pyannote_model_jobs = {}
    _pyannote_model_lock = threading.Lock()

    def _pyannote_download_model_async(job_id, model_id, hf_token, save_dir):
        """Download a pyannote model to local cache, updating job status."""
        try:
            with _pyannote_model_lock:
                _pyannote_model_jobs[job_id]['status'] = 'running'
                _pyannote_model_jobs[job_id]['message'] = f'Downloading {model_id}...'
            save_path = Path(save_dir)
            save_path.mkdir(parents=True, exist_ok=True)
            try:
                from huggingface_hub import snapshot_download
                snapshot_download(
                    repo_id=model_id, token=hf_token,
                    cache_dir=save_dir, local_files_only=False,
                    resume_download=True,
                )
            except Exception:
                from pyannote.audio import Pipeline
                pip = Pipeline.from_pretrained(model_id, token=hf_token)
                pip.save_pretrained(save_dir)
            with _pyannote_model_lock:
                _pyannote_model_jobs[job_id]['status'] = 'completed'
                _pyannote_model_jobs[job_id]['progress'] = 100
                _pyannote_model_jobs[job_id]['message'] = f'{model_id} download complete'
        except Exception as e:
            with _pyannote_model_lock:
                _pyannote_model_jobs[job_id]['status'] = 'failed'
                _pyannote_model_jobs[job_id]['message'] = str(e)[:200]

    _pyannote_jobs = {}
    _pyannote_lock = threading.Lock()

    def _pyannote_run_async(job_id, cmd, timeout):
        """Run pip command in background thread, updating _pyannote_jobs."""
        try:
            with _pyannote_lock:
                _pyannote_jobs[job_id]['status'] = 'running'
                _pyannote_jobs[job_id]['message'] = '正在执行...'
            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding='utf-8', errors='replace'
            )
            out_lines = []
            try:
                for line in proc.stdout:
                    line = line.rstrip()
                    if line:
                        out_lines.append(line)
                        with _pyannote_lock:
                            _pyannote_jobs[job_id]['message'] = line[:120]
            except Exception:
                pass
            proc.wait(timeout=timeout)
            ok = proc.returncode == 0
            with _pyannote_lock:
                _pyannote_jobs[job_id]['status'] = 'completed' if ok else 'failed'
                _pyannote_jobs[job_id]['progress'] = 100
                _pyannote_jobs[job_id]['message'] = '安装完成' if ok else '\n'.join(out_lines[-3:]) or '执行失败'
                _pyannote_jobs[job_id]['stdout'] = '\n'.join(out_lines)
        except subprocess.TimeoutExpired:
            _kill_tree(proc)
            with _pyannote_lock:
                _pyannote_jobs[job_id]['status'] = 'failed'
                _pyannote_jobs[job_id]['message'] = '安装超时'
        except Exception as e:
            with _pyannote_lock:
                _pyannote_jobs[job_id]['status'] = 'failed'
                _pyannote_jobs[job_id]['message'] = str(e)[:200]

    # ================================================================
    #  pyannote Management (enhanced)
    # ================================================================
    @app.route('/api/pyannote/status', methods=['GET'])
    def pyannote_status():
        """Check pyannote.audio installation status with updatable check."""
        installed = False
        version = ''
        updatable = False
        try:
            import pyannote.audio
            installed = True
            version = getattr(pyannote.audio, '__version__', 'unknown')
            # Check if update is available via pip
            try:
                import importlib.metadata
                from packaging.version import Version
                dist = importlib.metadata.distribution('pyannote.audio')
                current = Version(dist.version)
                # Query PyPI for latest (non-blocking cache check)
                import subprocess as _sp
                result = _sp.run(
                    [sys.executable, '-m', 'pip', 'index', 'versions', 'pyannote.audio'],
                    capture_output=True, text=True, timeout=15
                )
                for line in result.stdout.split('\n'):
                    if 'Available versions:' in line:
                        latest_str = line.split(':')[1].strip().split(',')[0].strip()
                        if latest_str:
                            latest = Version(latest_str)
                            updatable = latest > current
                        break
            except Exception:
                pass  # can't determine, leave updatable=false
        except ImportError:
            pass

        # Check model cache status
        model_cached = False
        cache_path = ''
        try:
            from config_manager import get
            offline_mode = get('subtitle.offline_mode', 'auto')
            model_dir = get('subtitle.pyannote_model_dir', '')
            if model_dir and Path(model_dir).exists():
                model_cached = True
                cache_path = model_dir
            else:
                # Check HF cache via scan_cache_dir
                try:
                    from huggingface_hub import scan_cache_dir
                    hf_cache = scan_cache_dir()
                    for repo in hf_cache.repos:
                        if repo.repo_id == 'pyannote/speaker-diarization-3.1':
                            model_cached = True
                            cache_path = str(Path.home() / '.cache' / 'huggingface' / 'hub' / repo.repo_folder_name)
                            break
                except Exception:
                    pass
                # Also check our custom cache dir
                if not model_cached:
                    hf_home = os.environ.get('HF_HOME', str(Path.home() / '.cache' / 'huggingface'))
                    cand = Path(hf_home) / 'hub' / 'models--pyannote--speaker-diarization-3.1'
                    if cand.exists():
                        model_cached = True
                        cache_path = str(cand)
        except Exception:
            offline_mode = 'auto'

        return jsonify({
            'ok': True,
            'installed': installed,
            'version': version,
            'updatable': updatable,
            'model_cached': model_cached,
            'cache_path': cache_path,
            'offline_mode': offline_mode,
        })

    @app.route('/api/pyannote/install', methods=['POST'])
    def pyannote_install():
        """Install pyannote.audio (async). Requires saved HF token."""
        # Pre-flight: check HF token is saved
        try:
            from config_manager import get
            hf_token = get('subtitle.hf_token', '')
            if not hf_token:
                return _api_error(ERR_API_KEY, '请先配置 HuggingFace Token')
        except Exception:
            pass

        job_id = str(uuid.uuid4())[:8]
        with _pyannote_lock:
            _pyannote_jobs[job_id] = {
                'status': 'pending', 'message': '准备安装...', 'progress': 0,
                'type': 'install',
            }
        thread = threading.Thread(
            target=_pyannote_run_async,
            args=(job_id, [sys.executable, '-m', 'pip', 'install', 'pyannote.audio'], 300),
            daemon=True,
        )
        with _pyannote_lock:
            _pyannote_jobs[job_id]['thread'] = thread
        thread.start()
        return jsonify({'ok': True, 'job_id': job_id,
                       'note': 'pyannote.audio 已开始安装。安装完成后，模型文件（~500MB）将在首次使用时自动下载到 HF 缓存目录。'})

    @app.route('/api/pyannote/uninstall', methods=['POST'])
    def pyannote_uninstall():
        """Uninstall pyannote.audio via pip."""
        result = _run_cmd(
            [sys.executable, '-m', 'pip', 'uninstall', '-y', 'pyannote.audio'],
            timeout=120,
        )
        return jsonify({
            'ok': result['ok'],
            'stdout': result.get('stdout', ''),
            'stderr': result.get('stderr', ''),
        })

    @app.route('/api/pyannote/update', methods=['POST'])
    def pyannote_update():
        """Update pyannote.audio to latest (async)."""
        job_id = str(uuid.uuid4())[:8]
        with _pyannote_lock:
            _pyannote_jobs[job_id] = {
                'status': 'pending', 'message': '准备更新...', 'progress': 0,
                'type': 'update',
            }
        thread = threading.Thread(
            target=_pyannote_run_async,
            args=(job_id, [sys.executable, '-m', 'pip', 'install', '--upgrade', 'pyannote.audio'], 300),
            daemon=True,
        )
        with _pyannote_lock:
            _pyannote_jobs[job_id]['thread'] = thread
        thread.start()
        return jsonify({'ok': True, 'job_id': job_id})

    @app.route('/api/pyannote/clear-cache', methods=['POST'])
    def pyannote_clear_cache():
        """Clear huggingface_hub cache for pyannote models."""
        try:
            from huggingface_hub import scan_cache_dir
            hf_cache = scan_cache_dir()
            deleted = 0
            freed_bytes = 0
            for repo in hf_cache.repos:
                if repo.repo_id.startswith('pyannote/'):
                    for rev in repo.revisions:
                        freed_bytes += rev.size
                    strategy = repo.delete_cache()
                    if strategy:
                        deleted += 1
            return jsonify({'ok': True, 'deleted_repos': deleted,
                          'freed_mb': round(freed_bytes / (1024 * 1024), 1)})
        except ImportError:
            # Fallback: manual path deletion
            import shutil
            cache_root = Path.home() / '.cache' / 'huggingface' / 'hub'
            models_dir = cache_root / 'models--pyannote--speaker-diarization-3.1'
            seg_dir = cache_root / 'models--pyannote--segmentation-3.0'
            deleted = 0
            for d in [models_dir, seg_dir]:
                if d.exists():
                    shutil.rmtree(str(d), ignore_errors=True)
                    deleted += 1
            return jsonify({'ok': True, 'deleted_repos': deleted, 'freed_mb': 0,
                          'note': '使用手动清理（请重新安装 huggingface_hub 以获取精确统计）'})
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e)[:200])

    @app.route('/api/pyannote/progress', methods=['GET'])
    def pyannote_progress():
        """Get progress of active pyannote job."""
        job_id = request.args.get('job_id', '')
        with _pyannote_lock:
            if job_id and job_id in _pyannote_jobs:
                j = dict(_pyannote_jobs[job_id])
                j.pop('thread', None)
                return jsonify({'ok': True, 'job': j})
            # Return latest active job if no id specified
            active = {k: v for k, v in _pyannote_jobs.items()
                     if v.get('status') in ('pending', 'running')}
            if active:
                latest = max(active.keys(), key=lambda k: _pyannote_jobs[k].get('progress', 0))
                j = dict(_pyannote_jobs[latest])
                j.pop('thread', None)
                return jsonify({'ok': True, 'job': j, 'job_id': latest})
        return jsonify({'ok': True, 'job': None})

    @app.route('/api/pyannote/cancel', methods=['POST'])
    def pyannote_cancel():
        """Cancel an active pyannote install/update job."""
        job_id = request.args.get('job_id', '')
        with _pyannote_lock:
            if job_id and job_id in _pyannote_jobs:
                t = _pyannote_jobs[job_id].get('thread')
                if t and t.is_alive():
                    # Thread is blocking on subprocess; we mark it cancelled,
                    # the next progress poll will show it as cancelled
                    _pyannote_jobs[job_id]['status'] = 'cancelled'
                    _pyannote_jobs[job_id]['message'] = '已取消'
                    return jsonify({'ok': True})
            # Find any running job and cancel it
            for jid, j in _pyannote_jobs.items():
                if j.get('status') in ('pending', 'running'):
                    j['status'] = 'cancelled'
                    j['message'] = '已取消'
                    return jsonify({'ok': True, 'job_id': jid})
        return _api_error(ERR_NO_ACTIVE_JOB, 'No active job to cancel')

    @app.route('/api/pyannote/download-model', methods=['POST'])
    def pyannote_download_model():
        """Download pyannote model to local cache (async)."""
        try:
            from config_manager import get
            hf_token = get('subtitle.hf_token', '')
            if not hf_token:
                return _api_error(ERR_API_KEY, '未配置 HuggingFace Token，无法下载模型')
            offline_mode = get('subtitle.offline_mode', 'auto')
            if offline_mode == 'offline':
                return _api_error(ERR_LLM_FAILED, '当前为离线模式，请切换到 auto 或 online 后重试')
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e)[:200])

        model_id = request.json.get('model_id', 'pyannote/speaker-diarization-3.1') if request.is_json else 'pyannote/speaker-diarization-3.1'
        save_dir = request.json.get('save_dir', '') if request.is_json else ''
        if not save_dir:
            from config_manager import get
            save_dir = get('subtitle.pyannote_model_dir', '') or str(
                Path(os.environ.get('APPDATA', str(Path.home())))
                / 'VideoBatchToolkit' / 'pyannote_models'
            )

        job_id = str(uuid.uuid4())[:8]
        with _pyannote_model_lock:
            _pyannote_model_jobs[job_id] = {
                'status': 'pending', 'message': '准备下载...', 'progress': 0,
                'type': 'model_download', 'model_id': model_id,
            }
        thread = threading.Thread(
            target=_pyannote_download_model_async,
            args=(job_id, model_id, hf_token, save_dir),
            daemon=True,
        )
        with _pyannote_model_lock:
            _pyannote_model_jobs[job_id]['thread'] = thread
        thread.start()
        return jsonify({'ok': True, 'job_id': job_id,
                       'note': f'正在下载 {model_id}，请稍候...（约 500MB）'})

    @app.route('/api/pyannote/download-model/progress', methods=['GET'])
    def pyannote_download_model_progress():
        """Get progress of model download job."""
        job_id = request.args.get('job_id', '')
        with _pyannote_model_lock:
            if job_id and job_id in _pyannote_model_jobs:
                j = dict(_pyannote_model_jobs[job_id])
                j.pop('thread', None)
                return jsonify({'ok': True, 'job': j})
            # Return latest active model download job
            active = {k: v for k, v in _pyannote_model_jobs.items()
                      if v.get('status') in ('pending', 'running')}
            if active:
                latest = max(active.keys(),
                              key=lambda k: _pyannote_model_jobs[k].get('progress', 0))
                j = dict(_pyannote_model_jobs[latest])
                j.pop('thread', None)
                return jsonify({'ok': True, 'job': j, 'job_id': latest})
        return jsonify({'ok': True, 'job': None})

    # ================================================================
    #  Whisper cache path
    # ================================================================
    @app.route('/api/whisper/cache-path', methods=['GET'])
    def whisper_cache_path():
        """Return actual whisper model cache directory path."""
        try:
            from pathlib import Path
            # faster-whisper downloads to HF cache
            hf_cache = Path.home() / '.cache' / 'huggingface' / 'hub'
            if hf_cache.exists():
                return jsonify({'ok': True, 'path': str(hf_cache)})
            # fallback: check platform-specific
            import platform
            if platform.system() == 'Windows':
                local = os.environ.get('LOCALAPPDATA', '')
                alt = Path(local) / 'huggingface' / 'hub' if local else None
                if alt and alt.exists():
                    return jsonify({'ok': True, 'path': str(alt)})
            return jsonify({'ok': True, 'path': str(Path.home() / '.cache' / 'huggingface' / 'hub')})
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))

    # ================================================================
    #  Extract Audio
    # ================================================================
    @app.route('/api/extract-audio', methods=['POST'])
    def extract_audio():
        data = request.json or {}
        files = data.get('files', [])
        fmt = data.get('format', 'm4a')
        sample_rate = int(data.get('sample_rate', 48000))
        channels = int(data.get('channels', 2))
        bitrate = data.get('bitrate', '192k')

        if not files or not isinstance(files, list):
            return _api_error(ERR_FILES_REQUIRED, 'files required')
        if fmt not in ('m4a', 'mp3'):
            return _api_error(ERR_FORMAT_INVALID, 'format must be m4a or mp3')

        results = []
        ap_refs = {}   # {video_path: ap} for post-store after loop
        # Pre-load dedup module for caching
        try:
            from lib.dedup import pre_check as _dedup_pre, post_store as _dedup_post
        except ImportError:
            _dedup_pre = _dedup_post = None

        for vp in files:
            vp = str(vp)
            if not os.path.isfile(vp):
                results.append({'video_path': vp, 'audio_path': None, 'success': False, 'error': '视频文件不存在'})
                continue
            base = os.path.splitext(os.path.basename(vp))[0]
            ext = '.m4a' if fmt == 'm4a' else '.mp3'
            ap = str(OUTPUT_DIR / f'{base}{ext}')

            # -- Dedup: check cache first
            if _dedup_pre:
                cached = _dedup_pre(vp, 'audio_extract',
                                    {'format': fmt, 'sample_rate': sample_rate, 'channels': channels, 'bitrate': bitrate})
                if cached and os.path.isfile(cached['output_path']):
                    results.append({'video_path': vp, 'audio_path': cached['output_path'], 'success': True, 'cached': True})
                    try:
                        compute_and_store(cached['output_path'])
                        associate_multi(vp, cached['output_path'], 'audio')
                        compute_and_store(vp)
                    except Exception:
                        pass
                    continue

            # Check if video has audio stream
            chk_cmd = ['ffprobe', '-v', 'quiet', '-select_streams', 'a', '-show_entries', 'stream=codec_type', '-of', 'csv=p=0', vp]
            chk = _run_cmd(chk_cmd, timeout=10)
            if not chk['ok'] or 'audio' not in (chk['stdout'] or ''):
                results.append({'video_path': vp, 'audio_path': None, 'success': False, 'error': '无有效音频流'})
                continue

            # Build ffmpeg command
            codec = 'aac' if fmt == 'm4a' else 'libmp3lame'
            cmd = ['ffmpeg', '-y', '-i', vp, '-vn', '-acodec', codec, '-ab', bitrate, '-ar', str(sample_rate), '-ac', str(channels), ap]
            r = _run_cmd(cmd, timeout=300)
            if r['ok'] and os.path.isfile(ap) and os.path.getsize(ap) > 0:
                results.append({'video_path': vp, 'audio_path': ap, 'success': True})
                ap_refs[vp] = ap
                # Compute hash & associate
                try:
                    compute_and_store(ap)
                    associate_multi(vp, ap, 'audio')
                    compute_and_store(vp)  # ensure source video hash exists
                except Exception:
                    pass
            else:
                results.append({'video_path': vp, 'audio_path': None, 'success': False, 'error': r.get('stderr', 'FFmpeg 提取失败')})

        ok = any(r['success'] for r in results)
        # -- Dedup: store cache entries for new extractions
        if _dedup_post and ap_refs:
            p = {'format': fmt, 'sample_rate': sample_rate, 'channels': channels, 'bitrate': bitrate}
            for vp, ap in ap_refs.items():
                try:
                    _dedup_post(vp, 'audio_extract', ap, p)
                except Exception:
                    pass
        return jsonify({'ok': ok, 'results': results})

    # ================================================================
    #  Transcribe Text
    # ================================================================
    @app.route('/api/transcribe-text', methods=['POST'])
    def transcribe_text():
        data = request.json or {}
        files = data.get('files', [])
        with_timestamps = bool(data.get('with_timestamps', False))
        role_detection = bool(data.get('role_detection', False))

        if not files or not isinstance(files, list):
            return _api_error(ERR_FILES_REQUIRED, 'files required')

        # Default audio params for auto-extraction
        DEFAULT_AUDIO = {'format': 'm4a', 'sample_rate': 48000, 'channels': 2, 'bitrate': '192k'}

        results = []
        audio_errors = []
        text_errors = []
        role_available = True  # set to False if pyannote fails

        # -- Dedup: pre-load cache module
        try:
            from lib.dedup import pre_check as _dedup_pre, post_store as _dedup_post
        except ImportError:
            _dedup_pre = _dedup_post = None

        transcribe_params = {'with_timestamps': with_timestamps, 'role_detection': role_detection}
        text_refs = {}  # {video_path: tp} for post-store

        for vp in files:
            vp = str(vp)
            if not os.path.isfile(vp):
                results.append({'video_path': vp, 'audio_path': None, 'text_path': None, 'success': False, 'error': '视频文件不存在'})
                text_errors.append(os.path.basename(vp) + ': 视频文件不存在')
                continue

            base = os.path.splitext(os.path.basename(vp))[0]
            ap = None

            # -- Dedup: check cache for this video + transcribe params
            if _dedup_pre:
                cached = _dedup_pre(vp, 'transcribe', transcribe_params)
                if cached and os.path.isfile(cached['output_path']):
                    tp = cached['output_path']
                    results.append({'video_path': vp, 'audio_path': ap, 'text_path': tp, 'success': True, 'cached': True})
                    try:
                        compute_and_store(tp)
                        associate_multi(vp, tp, 'text')
                        compute_and_store(vp)
                    except Exception:
                        pass
                    continue

            # Step 1: Find or extract audio
            for fext in ('.m4a', '.mp3'):
                candidate = str(OUTPUT_DIR / f'{base}{fext}')
                if os.path.isfile(candidate) and os.path.getsize(candidate) > 0:
                    ap = candidate
                    break

            if not ap:
                # Auto-extract with defaults
                ap = str(OUTPUT_DIR / f'{base}.m4a')
                codec = 'aac'
                cmd = ['ffmpeg', '-y', '-i', vp, '-vn', '-acodec', codec, '-ab', DEFAULT_AUDIO['bitrate'], '-ar', str(DEFAULT_AUDIO['sample_rate']), '-ac', str(DEFAULT_AUDIO['channels']), ap]
                r = _run_cmd(cmd, timeout=300)
                if not r['ok'] or not os.path.isfile(ap) or os.path.getsize(ap) == 0:
                    results.append({'video_path': vp, 'audio_path': None, 'text_path': None, 'success': False, 'error': '音频提取失败，无法转译'})
                    audio_errors.append(os.path.basename(vp) + ': 无有效音频')
                    continue

            # Step 2: Transcribe
            try:
                from whisper_manager import get_manager
                wm = get_manager()
                seg_result = wm.transcribe(ap)
            except Exception as e:
                results.append({'video_path': vp, 'audio_path': ap, 'text_path': None, 'success': False, 'error': f'语音转文字失败: {e}'})
                text_errors.append(os.path.basename(vp) + ': 无有效声音/声音模糊，转译失败')
                continue

            segments = seg_result.get('segments', [])
            if not segments:
                results.append({'video_path': vp, 'audio_path': ap, 'text_path': None, 'success': False, 'error': '未检测到语音内容'})
                text_errors.append(os.path.basename(vp) + ': 无有效声音/声音模糊，转译失败')
                continue

            # Step 3: Role detection — offline-first with progressive fallback
            speaker_groups = None
            role_error = None
            if role_detection:
                try:
                    from pyannote.audio import Pipeline
                    from config_manager import get

                    model_id = 'pyannote/speaker-diarization-3.1'
                    hf_token = get('subtitle.hf_token', '')
                    model_dir = get('subtitle.pyannote_model_dir', '')
                    offline_mode = get('subtitle.offline_mode', 'auto')

                    pipeline = None
                    tried_online = False

                    # ── Layer 1: Try local cache (zero network) ──
                    if offline_mode in ('auto', 'offline'):
                        try:
                            pipeline = Pipeline.from_pretrained(
                                model_id,
                                local_files_only=True,
                            )
                            logger.info('[PYANNOTE] Loaded from local cache (offline)')
                        except (OSError, ValueError, Exception) as _e:
                            pipeline = None
                            if offline_mode == 'offline':
                                raise RuntimeError(
                                    'PYANNOTE_OFFLINE_ONLY: '
                                    'pyannote 模型未缓存到本地，当前为离线模式。'
                                    '请联网后切换为 auto 模式，或手动下载模型。'
                                ) from _e

                    # ── Layer 2: Download with token if not cached ──
                    if pipeline is None and offline_mode in ('auto', 'online'):
                        tried_online = True
                        if not hf_token:
                            raise RuntimeError(
                                'PYANNOTE_NO_TOKEN: pyannote 模型未下载到本地，'
                                '且未配置 HuggingFace Token。'
                                '请在设置中配置 Token 并联网下载模型。'
                            )
                        try:
                            pipeline = Pipeline.from_pretrained(
                                model_id,
                                token=hf_token,
                            )
                            logger.info('[PYANNOTE] Downloaded / loaded with token')
                            # Save full pipeline for future offline use
                            save_to = model_dir or str(
                                Path(os.environ.get('APPDATA', str(Path.home())))
                                / 'VideoBatchToolkit' / 'pyannote_models'
                            )
                            Path(save_to).mkdir(parents=True, exist_ok=True)
                            pipeline.save_pretrained(save_to)
                            logger.info('[PYANNOTE] Pipeline saved to %s', save_to)
                        except Exception as _dl_err:
                            # Check for gated repo (403)
                            msg = str(_dl_err).lower()
                            if 'gated' in msg or '403' in msg or 'forbidden' in msg:
                                raise RuntimeError(
                                    'PYANNOTE_GATED: 需在 HuggingFace 网站接受模型协议。'
                                    '请访问以下链接并点击 "Agree and access repository":\n'
                                    '1. https://huggingface.co/pyannote/speaker-diarization-3.1\n'
                                    '2. https://huggingface.co/pyannote/segmentation-3.0'
                                ) from _dl_err
                            if '401' in msg or 'invalid' in msg:
                                raise RuntimeError(
                                    'PYANNOTE_BAD_TOKEN: HuggingFace Token 无效或已过期。'
                                    '请在设置中重新配置 Token。'
                                ) from _dl_err
                            raise

                    if pipeline is None:
                        raise RuntimeError('PYANNOTE_UNAVAILABLE: 无法加载 pyannote 模型')

                    diarization = pipeline(ap)
                    speaker_groups = []
                    for turn, _, speaker in diarization.itertracks(yield_label=True):
                        speaker_groups.append({
                            'start': round(turn.start, 2),
                            'end': round(turn.end, 2),
                            'speaker': speaker,
                        })

                except Exception as _e:
                    role_available = False
                    speaker_groups = None
                    err_msg = str(_e)
                    # Classify error for user-friendly message
                    if 'PYANNOTE_OFFLINE_ONLY' in err_msg:
                        role_error = err_msg.replace('PYANNOTE_OFFLINE_ONLY: ', '')
                    elif 'PYANNOTE_NO_TOKEN' in err_msg:
                        role_error = err_msg.replace('PYANNOTE_NO_TOKEN: ', '')
                    elif 'PYANNOTE_GATED' in err_msg:
                        role_error = err_msg.replace('PYANNOTE_GATED: ', '')
                    elif 'PYANNOTE_BAD_TOKEN' in err_msg:
                        role_error = err_msg.replace('PYANNOTE_BAD_TOKEN: ', '')
                    elif 'timeout' in err_msg.lower() or 'connect' in err_msg.lower():
                        role_error = '网络不可用，请检查网络连接后重试。'
                    else:
                        role_error = f'pyannote 加载失败: {err_msg[:120]}'
                    logger.warning('[PYANNOTE] %s', role_error)

            # Step 4: Build .md content
            tp = str(OUTPUT_DIR / f'{base}.md')
            lines = [f'# {base} 转录文案', '']

            if speaker_groups:
                # Output with speaker labels
                current_speaker = None
                for seg in segments:
                    seg_start = seg['start']
                    seg_end = seg['end']
                    seg_text = seg['text']
                    # Find matching speaker
                    speaker = 'Unknown'
                    for sg in speaker_groups:
                        if sg['start'] <= seg_start <= sg['end'] or sg['start'] <= seg_end <= sg['end'] or (seg_start <= sg['start'] and seg_end >= sg['end']):
                            speaker = sg['speaker']
                            break
                    if speaker != current_speaker:
                        current_speaker = speaker
                        lines.append(f'## {speaker}')
                        lines.append('')
                    if with_timestamps:
                        ts = f"[{_fmt_ts(seg_start)}] "
                        lines.append(f'{ts}{seg_text}')
                    else:
                        lines.append(seg_text)
                    lines.append('')
            elif with_timestamps:
                for seg in segments:
                    ts = f"[{_fmt_ts(seg['start'])}] "
                    lines.append(f'{ts}{seg["text"]}')
                    lines.append('')
            else:
                for seg in segments:
                    lines.append(seg['text'])
                    lines.append('')

            with open(tp, 'w', encoding='utf-8') as f:
                f.write('\n'.join(lines))

            # P0-4: save text content to DB (transcribe_text uses content_type='transcript')
            full_content = '\n'.join(lines)
            try:
                from lib.hash_store import save_text_content, associate_multi
                save_text_content(tp, full_content, 'transcript', vp)
                associate_multi(vp, tp, 'text')
            except Exception as e:
                logger.warning('save_text_content(transcribe_text) failed: %s', e)

            # Compute hash & associate
            try:
                compute_and_store(tp)
                associate_multi(vp, tp, 'text')
                compute_and_store(vp)  # ensure source video hash exists
                if ap:
                    compute_and_store(ap)
                    associate_multi(vp, ap, 'audio')
            except Exception:
                pass

            text_refs[vp] = tp
            results.append({'video_path': vp, 'audio_path': ap, 'text_path': tp, 'success': True})

        ok = any(r['success'] for r in results)
        role_failed = bool(role_detection and not role_available)
        # -- Dedup: store cache entries for new transcriptions
        if _dedup_post and text_refs:
            for vp, tp in text_refs.items():
                try:
                    _dedup_post(vp, 'transcribe', tp, transcribe_params)
                except Exception:
                    pass
        return jsonify({
            'ok': ok, 'results': results,
            'audio_errors': audio_errors,
            'text_errors': text_errors,
            'role_failed': role_failed,
            'role_error': role_error,
            'role_warning': role_error or ('角色检测(pyannote)不可用，已使用默认模式转录。' if role_failed else None),
        })

    # ================================================================
    #  Check Video Specs — ffprobe resolution & framerate
    # ================================================================
    @app.route('/api/check-video-specs', methods=['POST'])
    def check_video_specs():
        """Batch ffprobe: return width, height, r_frame_rate for each video."""
        data = request.json or {}
        files = data.get('files', [])
        if not files or not isinstance(files, list):
            return _api_error(ERR_FILES_REQUIRED, 'files required')

        results = []
        widths, heights, framerates, resolutions = set(), set(), set(), set()
        for vp in files:
            vp = str(vp)
            info = {'path': vp, 'name': os.path.basename(vp), 'width': 0, 'height': 0, 'fps': 0.0, 'resolution': '?', 'error': None}
            try:
                cmd = ['ffprobe', '-v', 'quiet', '-select_streams', 'v:0',
                       '-show_entries', 'stream=width,height,r_frame_rate',
                       '-of', 'json', vp]
                r = _run_cmd(cmd, timeout=30)
                if r['ok']:
                    parsed = json.loads(r['stdout'])
                    streams = parsed.get('streams', [])
                    if streams:
                        s = streams[0]
                        w = int(s.get('width', 0))
                        h = int(s.get('height', 0))
                        info['width'] = w
                        info['height'] = h
                        info['resolution'] = f'{w}x{h}' if w and h else '?'
                        widths.add(w); heights.add(h); resolutions.add(info['resolution'])
                        # Parse r_frame_rate (e.g. "30000/1001" or "25/1")
                        fps_str = s.get('r_frame_rate', '0/1')
                        try:
                            num, den = fps_str.split('/')
                            dn = int(den)
                            fps = round(int(num) / dn, 2) if dn != 0 else None
                        except Exception:
                            fps = None
                        info['fps'] = fps
                        framerates.add(fps)
                    else:
                        info['error'] = '无视频流'
                else:
                    info['error'] = r.get('stderr', 'ffprobe 失败')[:200]
            except Exception as e:
                info['error'] = str(e)[:200]
            results.append(info)

        uniform = len(resolutions) <= 1 and len(framerates) <= 1
        return jsonify({
            'ok': True,
            'uniform': uniform,
            'files': results,
            'resolutions': sorted(list(resolutions)),
            'framerates': sorted(list(framerates)),
        })

    # ================================================================
    #  Detect Duplicates — compare name/size/duration/creation_time
    # ================================================================
    @app.route('/api/detect-duplicates', methods=['POST'])
    def detect_duplicates():
        """Detect duplicate videos based on ≥2 matching attributes, with hash-level priority."""
        data = request.json or {}
        files = data.get('files', [])
        if not files or not isinstance(files, list):
            return _api_error(ERR_FILES_REQUIRED, 'files required')
        logger.info('Dedup detection started: %d files', len(files))

        # Gather metadata for each file
        infos = []
        for idx, vp in enumerate(files):
            vp = str(vp)
            info = {
                'index': idx, 'path': vp, 'name': os.path.basename(vp),
                'size': 0, 'duration': 0.0, 'creation_time': '',
                'encoder': '', 'text_path': '', 'text_content': '',
                'md5': '', 'sha256': '',
            }
            # Hash — highest priority criterion
            he = get_hashes(vp)
            if he.get('md5'):
                info['md5'] = he['md5']
                info['sha256'] = he.get('sha256', '')
            # File size
            try:
                info['size'] = os.path.getsize(vp)
            except Exception:
                pass
            # P2: check metadata cache before ffprobe
            try:
                from lib.meta_bindings import get_by_file
                binding = get_by_file(vp)
                if binding and binding.get('extra'):
                    extra = json.loads(binding['extra']) if isinstance(binding['extra'], str) else binding['extra']
                    if extra.get('duration'):
                        info['duration'] = round(float(extra['duration']), 1)
                    info['creation_time'] = extra.get('creation_time', '')
                    info['encoder'] = extra.get('encoder', '')
            except Exception:
                pass

            # ffprobe for duration and creation_time (skip if cache hit)
            if not info.get('duration'):
                try:
                    cmd = ['ffprobe', '-v', 'quiet', '-show_entries',
                           'format=duration:stream_tags=creation_time:format_tags=creation_time,encoder',
                           '-of', 'json', vp]
                    r = _run_cmd(cmd, timeout=30)
                    if r['ok']:
                        parsed = json.loads(r['stdout'])
                        fmt = parsed.get('format', {})
                        if 'duration' in fmt:
                            try:
                                info['duration'] = round(float(fmt['duration']), 1)
                            except Exception:
                                pass
                        tags = fmt.get('tags', {})
                        info['creation_time'] = tags.get('creation_time', '')
                        info['encoder'] = tags.get('encoder', '')
                        # Also check stream tags
                        if not info['creation_time']:
                            for s in parsed.get('streams', []):
                                st = s.get('tags', {})
                                if st.get('creation_time'):
                                    info['creation_time'] = st['creation_time']
                                    break
                except Exception:
                    pass
            # Check for transcribed text (.md file)
            base = os.path.splitext(os.path.basename(vp))[0]
            tp = str(OUTPUT_DIR / f'{base}.md')
            if os.path.isfile(tp):
                info['text_path'] = tp
                try:
                    with open(tp, 'r', encoding='utf-8') as f:
                        info['text_content'] = f.read()[:500]
                except Exception:
                    pass
            infos.append(info)

        # Compare pairs — at least 2 of 5 criteria must match (or hash match = auto-dup)
        MATCH_KEYS = [
            ('name', '文件名'),
            ('size', '文件大小'),
            ('duration', '时长'),
            ('creation_time', '创建时间'),
            ('text_content', '文案内容'),
        ]
        # Union-Find for grouping duplicates
        parent = list(range(len(infos)))

        def _find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def _union(a, b):
            ra, rb = _find(a), _find(b)
            if ra != rb:
                parent[ra] = rb

        for i in range(len(infos)):
            for j in range(i + 1, len(infos)):
                ai, aj = infos[i], infos[j]

                # Hash match → immediate duplicate (strongest criterion)
                hash_match_fields = []
                if ai['md5'] and aj['md5'] and ai['md5'] == aj['md5']:
                    hash_match_fields = ['MD5', 'SHA256']
                elif ai['sha256'] and aj['sha256'] and ai['sha256'] == aj['sha256']:
                    hash_match_fields = ['SHA256']

                if hash_match_fields:
                    _union(i, j)
                    ai.setdefault('_matches', {})[j] = hash_match_fields + ['哈希一致(直接判定相同文件)']
                    aj.setdefault('_matches', {})[i] = hash_match_fields + ['哈希一致(直接判定相同文件)']
                    continue  # hash match alone is sufficient, skip other checks

                match_count = 0
                match_fields = []
                for key, label in MATCH_KEYS:
                    vi, vj = ai.get(key), aj.get(key)
                    if key == 'size':
                        if vi and vj and vi == vj:
                            match_count += 1
                            match_fields.append(label)
                    elif key == 'duration':
                        if vi and vj and abs(vi - vj) < 0.5:
                            match_count += 1
                            match_fields.append(label)
                    elif key == 'text_content':
                        if vi and vj and vi.strip() == vj.strip():
                            match_count += 1
                            match_fields.append(label)
                    else:
                        if vi and vj and vi == vj:
                            match_count += 1
                            match_fields.append(label)
                if match_count >= 2:
                    _union(i, j)
                    ai.setdefault('_matches', {})[j] = match_fields
                    aj.setdefault('_matches', {})[i] = match_fields

        # Group by root
        groups = {}
        for i in range(len(parent)):
            root = _find(i)
            groups.setdefault(root, []).append(i)

        # Only keep groups with >1 member
        duplicate_groups = []
        for root, members in groups.items():
            if len(members) > 1:
                entries = []
                for idx in members:
                    info = infos[idx]
                    match_info = info.pop('_matches', {})
                    entry = {
                        'index': info['index'], 'path': info['path'],
                        'name': info['name'], 'size': info['size'],
                        'duration': info['duration'],
                        'creation_time': info['creation_time'],
                        'encoder': info['encoder'],
                    }
                    # Build match detail string
                    match_detail = []
                    for other_idx in members:
                        if other_idx in match_info:
                            match_detail.append({
                                'with_index': infos[other_idx]['index'],
                                'with_name': infos[other_idx]['name'],
                                'fields': match_info[other_idx],
                            })
                    entry['match_detail'] = match_detail
                    entries.append(entry)
                duplicate_groups.append(entries)

        logger.info('Dedup detection completed: %d groups found', len(duplicate_groups))
        return jsonify({
            'ok': True,
            'has_duplicates': len(duplicate_groups) > 0,
            'duplicate_groups': duplicate_groups,
        })

    # ================================================================
    #  Merge (Legacy single-directory)
    # ================================================================

    # ================================================================
    #  File Hash — compute MD5 & SHA256, persist to data/hashes.json
    # ================================================================
    @app.route('/api/compute-hashes', methods=['POST'])
    def compute_hashes():
        """Compute MD5 + SHA256 for files and persist."""
        data = request.json or {}
        files = data.get('files', [])
        if not files or not isinstance(files, list):
            return _api_error(ERR_FILES_REQUIRED, 'files required')
        logger.info('Hash computation: %d files', len(files))
        results = compute_and_store_batch([str(f) for f in files])
        logger.debug('Hash computation completed: %d results', len(results))
        return jsonify({'ok': True, 'hashes': results})

    @app.route('/api/file-hash/<path:filepath>', methods=['GET'])
    def file_hash(filepath):
        """Look up stored hash + associations for a file."""
        entry = get_hashes(str(filepath))
        return jsonify({'ok': bool(entry), 'entry': entry})

    @app.route('/api/lookup-hash/<hash_value>', methods=['GET'])
    def lookup_hash(hash_value):
        """Find all files matching a given hash (md5|sha256)."""
        algo = request.args.get('algo', 'md5')
        if algo not in ('md5', 'sha256'):
            return _api_error(ERR_INVALID_ALGO, 'algo must be md5 or sha256')
        paths = lookup_by_hash(hash_value, algo)
        return jsonify({'ok': True, 'algo': algo, 'hash': hash_value, 'files': paths})

    @app.route('/api/relations', methods=['GET'])
    def get_relations():
        """Query file_relations table with optional type filter and search."""
        try:
            import db as _db
            typ = request.args.get('type', '').strip()
            search = request.args.get('search', '').strip()
            page = int(request.args.get('page', '1') or '1')
            limit = int(request.args.get('limit', '50') or '50')
            offset = (page - 1) * limit

            where_clauses = []
            params = []

            if typ:
                where_clauses.append('fr.relation_type = ?')
                params.append(typ)

            where_sql = ''
            if where_clauses:
                where_sql = 'WHERE ' + ' AND '.join(where_clauses)

            base_query = f'''
                SELECT fr.id, f1.filepath AS source_path, f1.md5 AS source_md5,
                       f2.filepath AS target_path, f2.md5 AS related_md5,
                       fr.relation_type
                FROM file_relations fr
                JOIN files f1 ON fr.source_md5 = f1.md5
                JOIN files f2 ON fr.related_md5 = f2.md5
                {where_sql}
                ORDER BY fr.id
                LIMIT ? OFFSET ?
            '''
            rows = _db.fetch_all(base_query, (*params, limit, offset))

            # Apply search filter in Python (SQLite FTS not set up for files table)
            if search:
                s = search.lower()
                rows = [r for r in rows
                        if s in (r.get('source_path', '') or '').lower()
                        or s in (r.get('target_path', '') or '').lower()
                        or s in (r.get('source_md5', '') or '').lower()
                        or s in (r.get('related_md5', '') or '').lower()]

            total = len(rows)
            # Re-apply pagination after search filter
            if search:
                rows = rows[offset:offset + limit]
            else:
                count_row = _db.fetch_one(
                    f'SELECT COUNT(*) AS n FROM file_relations fr {where_sql}',
                    (*params,))
                total = count_row['n'] if count_row else 0

            return jsonify({
                'ok': True,
                'total': total,
                'page': page,
                'limit': limit,
                'relations': [dict(r) for r in rows]
            })
        except Exception as e:
            import traceback
            traceback.print_exc()
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))

    # ── File reveal ────────────────────────────────────────────────
    @app.route('/api/reveal-file', methods=['POST'])
    def reveal_file():
        """Open the file's parent directory in the system file manager."""
        data = request.json or {}
        filepath = (data.get('path') or '').strip()
        if not filepath:
            return _api_error(ERR_PATH_REQUIRED, 'path required')
        if not os.path.exists(filepath):
            return _api_error(ERR_FILE_NOT_FOUND, f'file not found: {filepath}')
        try:
            if sys.platform == 'win32':
                subprocess.Popen(['explorer', '/select,', os.path.normpath(filepath)])
            elif sys.platform == 'darwin':
                subprocess.Popen(['open', '-R', filepath])
            else:
                subprocess.Popen(['xdg-open', os.path.dirname(filepath)])
            return jsonify({'ok': True})
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))

    # ================================================================
    #  Meta Bindings — hash → metadata 1:N persistent store
    # ================================================================
    @app.route('/api/meta/bind', methods=['POST'])
    def meta_bind():
        """Bind metadata for files under their MD5 hash."""
        data = request.json or {}
        files = data.get('files', [])
        if not files or not isinstance(files, list):
            return _api_error(ERR_FILES_REQUIRED, 'files required')
        results = bind_batch([str(f) for f in files])
        return jsonify({'ok': True, 'bound': results, 'total': len(files)})

    @app.route('/api/meta/by-hash/<md5>', methods=['GET'])
    def meta_by_hash(md5):
        """Get all metadata entries for a given MD5 hash."""
        binding = get_by_hash(md5)
        if not binding:
            return _api_error(ERR_HASH_NOT_FOUND, 'hash not found')
        return jsonify({'ok': True, 'md5': md5, 'binding': binding})

    @app.route('/api/meta/by-file/<path:filepath>', methods=['GET'])
    def meta_by_file(filepath):
        """Get metadata for a file + info about same-hash copies."""
        result = get_by_file(str(filepath))
        if not result:
            return _api_error(ERR_NOT_FOUND, 'file not found in bindings')
        return jsonify({'ok': True, **result})

    @app.route('/api/meta/unbind', methods=['DELETE'])
    def meta_unbind():
        """Remove binding by entry_id or file_path.
        Requires confirm=true for destructive operations.
        Without confirm, returns a preview of what would be deleted.
        """
        data = request.json or {}
        entry_id = data.get('entry_id')
        filepath = data.get('file_path')
        confirmed = data.get('confirm') in (True, 'true')

        if entry_id:
            # Single entry — preview first, confirm to delete
            preview = unbind_preview(entry_id)
            if not preview:
                return _api_error(ERR_ENTRY_NOT_FOUND, 'entry not found', detail=f'entry_id: {entry_id}')
            if not confirmed:
                return jsonify({'ok': True, 'preview': True, 'entry_id': entry_id, 'rows': preview, 'count': len(preview),
                                'hint': 'Set confirm=true to proceed with deletion'})
            ok = unbind(entry_id)
            return jsonify({'ok': ok, 'entry_id': entry_id, 'deleted_rows': len(preview) if ok else 0})

        elif filepath:
            # Bulk delete — preview first, confirm to delete
            preview = unbind_file_preview(str(filepath))
            if not preview:
                return _api_error(ERR_ENTRY_NOT_FOUND, 'no matching entries', detail=f'file_path: {filepath}')
            if not confirmed:
                return jsonify({'ok': True, 'preview': True, 'file_path': filepath, 'rows': preview, 'count': len(preview),
                                'hint': 'Set confirm=true to proceed with deletion'})
            count = unbind_file(str(filepath))
            return jsonify({'ok': True if count >= 0 else False, 'file_path': filepath, 'deleted_rows': count})

        return _api_error(ERR_PARAM_REQUIRED, 'entry_id or file_path required')

    @app.route('/api/thumbnail', methods=['GET'])
    def thumbnail():
        """Extract a 240px thumbnail for a video path, cached locally."""
        from urllib.parse import unquote
        path = request.args.get('path', '')
        try: path = unquote(path)
        except Exception: pass
        if not path or not os.path.isfile(path):
            return _api_error(ERR_FILE_NOT_FOUND, 'file not found')
        r = get_thumbnail(path)
        if not r['ok']:
            return _api_error(ERR_INTERNAL, r.get('error', 'unknown'))
        return jsonify({'ok': True, 'path': r['path'], 'cached': r['cached']})

    # ================================================================
    #  Unify & Merge (legacy .bat wrapper — superseded by /api/merge-all)
    # ================================================================
    @app.route('/api/unify', methods=['POST'])
    def unify():
        data = request.json or {}
        result = _run_bat('unify_and_merge.bat', data.get('directory', ''), '--encoder', data.get('encoder', 'libx264'), '--crf', str(data.get('crf', 23)))
        return jsonify(result)

    # ================================================================
    #  Smart Sort
    # ================================================================
    @app.route('/api/sort', methods=['POST'])
    def sort():
        data = request.json or {}
        directory = data.get('directory', '')
        if not directory or not os.path.isdir(directory):
            return _api_error(ERR_DIR_NOT_FOUND, '目录不存在')
        result = _run_py('smart_sorter.py', directory)
        return jsonify(result)

    # ================================================================
    #  Extract Subtitles
    # ================================================================
    @app.route('/api/extract-subtitles', methods=['POST'])
    def extract_subtitles():
        data = request.json or {}
        video_path = data.get('video', '')
        if not video_path or not os.path.isfile(video_path):
            return _api_error(ERR_FILE_NOT_FOUND, '视频文件不存在')
        wav_path = str(OUTPUT_DIR / f'_audio_{_job_id()}.wav')
        srt_path = str(OUTPUT_DIR / f'_subtitle_{_job_id()}.srt')
        
        _run_cmd(['ffmpeg', '-y', '-i', video_path, '-vn', '-acodec', 'pcm_s16le', '-ar', '16000', '-ac', '1', wav_path], timeout=120)
        if not os.path.isfile(wav_path):
            return _api_error(ERR_INTERNAL, '音频提取失败')
        
        asr_result = _run_py('asr_pipeline.py', wav_path, '--output', srt_path, timeout=600)
        if asr_result['ok']:
            with open(srt_path, 'r', encoding='utf-8') as f:
                transcript = f.read()
            # P0-4: save subtitle content to DB
            try:
                from lib.hash_store import save_text_content, associate_multi, compute_and_store
                compute_and_store(video_path)
                save_text_content(srt_path, transcript, 'subtitle', video_path)
                associate_multi(video_path, srt_path, 'subtitle')
            except Exception as e:
                logger.warning('save_text_content(subtitle) failed: %s', e)
            return jsonify({'ok': True, 'transcript': transcript, 'srt_path': srt_path})
        return jsonify(asr_result)

    # ================================================================
    #  LLM Optimize (7 styles)
    # ================================================================
    @app.route('/api/llm/optimize', methods=['POST'])
    def llm_optimize():
        data = request.json or {}
        transcript = data.get('transcript')
        style = data.get('style', 'polish')
        api_key = data.get('api_key', '')
        model = data.get('model')
        if isinstance(transcript, dict):
            transcript = json.dumps(transcript, ensure_ascii=False)
        if isinstance(transcript, str) and transcript.strip().startswith(('{', '[')):
            temp_path = str(OUTPUT_DIR / f'_temp_transcript_{_job_id()}.json')
            with open(temp_path, 'w', encoding='utf-8') as f:
                f.write(transcript)
            transcript = temp_path
        args = ['--style', style]
        if model:
            args += ['--model', model]
        result = _run_py('llm_optimizer.py', transcript, *args, env={'LLM_API_KEY': api_key} if api_key else None)
        # P0-4: save optimized text content to DB
        if result.get('ok') and result.get('stdout'):
            try:
                from lib.hash_store import save_text_content
                opt_path = str(OUTPUT_DIR / f'_optimized_{_job_id()}.md')
                with open(opt_path, 'w', encoding='utf-8') as f:
                    f.write(result['stdout'])
                save_text_content(opt_path, result['stdout'], 'optimized',
                                  transcript if isinstance(transcript, str) and os.path.isfile(transcript) else None)
            except Exception as e:
                logger.warning('save_text_content(llm_optimize) failed: %s', e)
                pass
        return jsonify(result)

    # ================================================================
    #  LLM Summarize
    # ================================================================
    @app.route('/api/llm/summarize', methods=['POST'])
    def llm_summarize():
        data = request.json or {}
        transcript = data.get('transcript')
        topic = data.get('topic', '')
        api_key = data.get('api_key', '')
        model = data.get('model')
        if isinstance(transcript, dict):
            transcript = json.dumps(transcript, ensure_ascii=False)
        if isinstance(transcript, str) and transcript.strip().startswith(('{', '[')):
            temp_path = str(OUTPUT_DIR / f'_temp_transcript_{_job_id()}.json')
            with open(temp_path, 'w', encoding='utf-8') as f:
                f.write(transcript)
            transcript = temp_path
        args = []
        if topic:
            args += ['--topic', topic]
        if model:
            args += ['--model', model]
        result = _run_py('llm_summarizer.py', transcript, *args, env={'LLM_API_KEY': api_key} if api_key else None)
        # P0-4: save summary text content to DB
        if result.get('ok') and result.get('stdout'):
            try:
                from lib.hash_store import save_text_content
                sum_path = str(OUTPUT_DIR / f'_summary_{_job_id()}.md')
                with open(sum_path, 'w', encoding='utf-8') as f:
                    f.write(result['stdout'])
                save_text_content(sum_path, result['stdout'], 'summary',
                                  transcript if isinstance(transcript, str) and os.path.isfile(transcript) else None)
            except Exception as e:
                logger.warning('save_text_content(llm_summarize) failed: %s', e)
                pass
        return jsonify(result)

    # ================================================================
    #  LLM Semantic Sort
    # ================================================================
    # ================================================================
    #  AI Sort (full pipeline: audio → transcribe → LLM)
    # ================================================================
    @app.route('/api/llm/sort', methods=['POST'])
    def llm_sort():
        """Full pipeline: extract audio → transcribe → LLM sort by content.
        Falls back to filename-only if any step fails."""
        data = request.json or {}
        files = data.get('files', [])
        api_key = data.get('api_key', '')
        model = data.get('model', 'gpt-4o')
        api_base = data.get('api_base', 'https://api.openai.com/v1')
        if not api_key:
            return _api_error(ERR_API_KEY, 'API Key 未填写')
        if not files or len(files) < 2:
            return _api_error(ERR_FILES_REQUIRED, 'files required (min 2)')

        # Phase 1: extract audio + transcribe for every file
        texts = {}          # video_path → text_content
        text_paths = {}     # video_path → .md path
        audio_paths = {}    # video_path → audio path
        audio_errors = []
        text_errors = []
        phases = []

        for vp in files:
            vp = str(vp)
            if not os.path.isfile(vp):
                audio_errors.append(os.path.basename(vp))
                continue
            ap, tp, txt = _ensure_transcription(vp)
            if ap:
                audio_paths[vp] = ap
            else:
                audio_errors.append(os.path.basename(vp))
                continue
            if txt:
                texts[vp] = txt
                text_paths[vp] = tp
            else:
                text_errors.append(os.path.basename(vp))
                continue

        phases.append(f'audio:{len(audio_paths)}')
        phases.append(f'transcribe:{len(texts)}')

        # Phase 2: LLM analysis
        if len(texts) >= 2:
            # Build a rich content-aware prompt
            prompt = (
                '以下是多个视频文件的语音转录文案。请根据内容的叙事逻辑、时间线或语义关联，'
                '将它们重新排列为合理的观看顺序。\n'
                '只返回一个 JSON 数组，数组元素为对应的文件名（不含路径），不要返回任何其他文字。\n\n'
            )
            for vp, txt in texts.items():
                name = os.path.basename(vp)
                prompt += f'=== FILE: {name} ===\n{txt}\n\n'

            client = get_client(api_base, api_key)
            try:
                response = call_llm(
                    client, prompt, model,
                    system_prompt='你是专业视频剪辑师。根据视频内容排序，只输出JSON数组。',
                    temperature=0.3, max_tokens=2048,
                )
            except Exception as e:
                traceback.print_exc()
                phases.append('llm:error')
                sorted_names = [os.path.basename(str(f)) for f in files]
                return jsonify({
                    'ok': True, 'sorted': sorted_names, 'mode': 'fallback-filename',
                    'fallback_reason': f'LLM\u8c03\u7528\u5931\u8d25: {e}',
                    'phases': phases, 'audio_errors': audio_errors, 'text_errors': text_errors,
                })

            # Parse JSON response
            if not response:
                sorted_names = [os.path.basename(str(f)) for f in files]
                phases.append('llm:empty')
            else:
                cleaned = response.strip()
                if cleaned.startswith('```json'):
                    cleaned = cleaned[7:]
                elif cleaned.startswith('```'):
                    cleaned = cleaned[3:]
                if cleaned.endswith('```'):
                    cleaned = cleaned[:-3]
                cleaned = cleaned.strip()
                try:
                    sorted_names = json.loads(cleaned)
                    if not isinstance(sorted_names, list):
                        raise ValueError
                    phases.append('llm:ok')
                except Exception:
                    phases.append('llm:parse_error')
                    sorted_names = [os.path.basename(str(f)) for f in files]
        else:
            phases.append('llm:skip')
            sorted_names = [os.path.basename(str(f)) for f in files]

        # Phase 3: map names to full paths (case-insensitive + Unicode normalized)
        def _match_name(name, vp):
            """Match LLM-returned filename against actual path, handling encoding variants."""
            import unicodedata
            n1 = unicodedata.normalize('NFKD', name).lower()
            n2 = unicodedata.normalize('NFKD', os.path.basename(str(vp))).lower()
            return n1 == n2
        sorted_paths = []
        for name in sorted_names:
            found = None
            for vp in files:
                if _match_name(name, vp):
                    found = str(vp)
                    break
            if found:
                sorted_paths.append(found)
        # Append unmatched files preserving original order
        seen = set(sorted_paths)
        for vp in files:
            if str(vp) not in seen:
                sorted_paths.append(str(vp))
                seen.add(str(vp))

        is_fallback = 'llm:ok' not in phases
        desc_parts = [f'AI\u6392\u5e8f: {len(sorted_paths)} \u4e2a\u6587\u4ef6']
        if is_fallback:
            desc_parts.append('(\u56de\u9000\u5230\u6587\u4ef6\u540d\u6392\u5e8f)')
        desc_parts.append('|  ' + '\u2192'.join(phases))

        record = {
            'id': _job_id(),
            'created': datetime.now().isoformat(),
            'task_type': 'ai-sort',
            'description': ''.join(desc_parts),
            'sources': [{'name': os.path.basename(str(f)), 'path': str(f), 'folder': os.path.dirname(str(f)) or '.'} for f in files],
            'outputs': [{'name': os.path.basename(p), 'path': p, 'type': 'video'} for p in sorted_paths],
            'input_count': len(files),
            'status': 'completed',
            'mode': 'content' if not is_fallback else 'filename-fallback',
            'phases': phases,
            'audio_errors': audio_errors,
            'text_errors': text_errors,
        }
        _load_records()
        RECORDS.insert(0, record)
        _save_records()

        return jsonify({
            'ok': True,
            'sorted': sorted_names,
            'sorted_paths': sorted_paths,
            'mode': 'content' if not is_fallback else 'filename-fallback',
            'phases': phases,
            'audio_errors': audio_errors,
            'text_errors': text_errors,
        })

    # ================================================================
    #  LLM Test Connection
    # ================================================================
    @app.route('/api/llm/test', methods=['POST'])
    def llm_test():
        data = request.json or {}
        api_key = data.get('api_key', '')
        api_base = data.get('api_base', 'https://api.openai.com/v1')
        model = data.get('model', 'gpt-4o')
        if not api_key:
            return _api_error(ERR_API_KEY, 'API Key 未填写')
        try:
            from openai import OpenAI
            client = OpenAI(api_key=api_key, base_url=api_base)
            # Use httpx.Timeout for connect+read timeout (handles DNS)
            try:
                import httpx
                req_timeout = httpx.Timeout(15.0, connect=8.0)
            except ImportError:
                req_timeout = 15
            resp = client.chat.completions.create(
                model=model,
                messages=[{'role': 'user', 'content': 'ping'}],
                max_tokens=1,
                timeout=req_timeout,
            )
            return jsonify({'ok': True, 'stdout': f'连接成功 \u2713 \u2014 {model} 正常响应'})
        except Exception as e:
            return _api_error(ERR_LLM_FAILED, 'LLM 连接失败', detail=str(e)[:300], status=503)

    # ================================================================
    #  All-in-One Merge (ASYNC — returns job_id immediately)
    # ================================================================
    @app.route('/api/merge-all', methods=['POST'])
    def merge_all():
        """Start a merge-all job. Returns job_id immediately; process runs in background thread."""
        data = request.json or {}
        job_id = _job_id()
        _log_req('merge-all', data, f'job={job_id}')
        logger.info('Merge job created: %s', job_id)

        with JOBS_LOCK:
            JOBS[job_id] = {
                'status': 'running',
                'created': time.time(),
                'step': 'init',
                'progress': 0,
            }

        threading.Thread(target=_do_merge_all, args=(job_id, data), daemon=True).start()
        return jsonify({'ok': True, 'job_id': job_id})

    # ================================================================
    #  List Files in Directory
    # ================================================================
    @app.route('/api/list-files', methods=['POST'])
    def list_files():
        data = request.json or {}
        directory = data.get('directory', '')
        pattern = data.get('pattern', '*')
        if not directory or not os.path.isdir(directory):
            return _api_error(ERR_DIR_NOT_FOUND, '目录不存在', detail=f'path={directory}')
        import fnmatch
        files = []
        for name in sorted(os.listdir(directory)):
            fp = os.path.join(directory, name)
            if os.path.isfile(fp) and fnmatch.fnmatch(name, pattern):
                st = os.stat(fp)
                files.append({
                    'name': name,
                    'path': fp,
                    'size': st.st_size,
                    'size_mb': round(st.st_size / (1024 * 1024), 2),
                })
        return jsonify({'ok': True, 'files': files, 'directory': directory})

    # ================================================================
    #  Video Metadata (batch ffprobe)
    # ================================================================
    @app.route('/api/video-meta', methods=['POST'])
    def video_meta():
        """Batch read video codec/resolution/duration via ffprobe.
        P1-1: checks metadata cache first, only ffprobe uncached files.
        P1-2: persists ffprobe results to metadata table."""
        data = request.json or {}
        paths = data.get('paths', [])
        if not paths or not isinstance(paths, list):
            return _api_error(ERR_PATHS_EMPTY, 'paths 为空或格式错误')

        # P1-1: split paths into cached vs uncached
        cached_files = []
        uncached_paths = []
        try:
            from lib.meta_bindings import get_by_file
            for p in paths:
                p = str(p)
                if not os.path.isfile(p):
                    continue
                binding = get_by_file(p)
                if binding and binding.get('extra'):
                    try:
                        extra = json.loads(binding['extra']) if isinstance(binding['extra'], str) else binding['extra']
                    except Exception:
                        extra = {}
                    he = get_hashes(p)
                    cached_files.append({
                        'path': p, 'name': os.path.basename(p),
                        'width': extra.get('width'), 'height': extra.get('height'),
                        'duration': extra.get('duration'), 'fps': extra.get('fps'),
                        'codec': extra.get('codec'), 'md5': he.get('md5', ''),
                    })
                else:
                    uncached_paths.append(p)
        except Exception:
            uncached_paths = list(paths)

        # Run ffprobe only for uncached files (if any)
        if not uncached_paths:
            return jsonify({'ok': True, 'meta': {'total': len(cached_files), 'files': cached_files}})

        batch_path = str(OUTPUT_DIR / f'_meta_{uuid.uuid4().hex[:8]}.txt')
        try:
            with open(batch_path, 'w', encoding='utf-8') as f:
                for p in uncached_paths:
                    f.write(p + '\n')
            result = _run_py('ffprobe_reader.py', '--batch', batch_path, timeout=60)
            if result.get('ok') and result.get('stdout'):
                try:
                    parsed = json.loads(result['stdout'])
                except json.JSONDecodeError:
                    parsed = None
                if parsed:
                    if isinstance(parsed, dict) and 'files' not in parsed:
                        parsed = {'total': 1, 'files': [parsed]}
                if parsed and 'files' in parsed:
                    for finfo in parsed['files']:
                        fp = finfo.get('path', '')
                        if fp and os.path.isfile(fp):
                            he = get_hashes(fp)
                            if he.get('md5'):
                                finfo['md5'] = he['md5']
                        finfo['name'] = os.path.basename(fp) if fp else ''
                    # P1-2: persist metadata to DB
                    try:
                        from lib.meta_bindings import bind_batch
                        bind_batch([f['path'] for f in parsed.get('files', []) if f.get('path')])
                    except Exception:
                        pass
                # Merge cached + fresh results
                all_files = cached_files + parsed.get('files', [])
                return jsonify({'ok': True, 'meta': {'total': len(all_files), 'files': all_files}})
            return _api_error(ERR_INTERNAL, result.get('stderr', 'ffprobe 执行失败'))
        except Exception as e:
            return _api_error(ERR_INTERNAL, 'Operation failed', detail=str(e))
        finally:
            try: os.remove(batch_path)
            except: pass

    # ================================================================
    #  Job Status (poll async jobs)
    # ================================================================
    @app.route('/api/jobs')
    def list_jobs():
        """List all jobs (active + completed)."""
        with JOBS_LOCK:
            jobs = {}
            for jid, job in JOBS.items():
                jobs[jid] = {
                    'status': job.get('status', 'unknown'),
                    'step': job.get('step', ''),
                    'progress': job.get('progress', 0),
                    'created': job.get('created'),
                }
        return jsonify({'ok': True, 'jobs': jobs, 'count': len(jobs)})

    @app.route('/api/jobs/<job_id>')
    def job_status(job_id):
        with JOBS_LOCK:
            job = JOBS.get(job_id)
        if not job:
            return _api_error(ERR_JOB_NOT_FOUND, 'Job not found')
        result = dict(job)
        # Add ETA if running
        if result.get('status') == 'running':
            created = result.get('created', time.time())
            progress = result.get('progress', 0)
            if progress > 0:
                elapsed = time.time() - created
                estimated_total = elapsed / (progress / 100.0)
                result['eta_seconds'] = round(max(0, estimated_total - elapsed))
                result['elapsed_seconds'] = round(elapsed)
        return jsonify(result)

    @app.route('/api/jobs/<job_id>/abort', methods=['POST'])
    def job_abort(job_id):
        with JOBS_LOCK:
            job = JOBS.get(job_id)
            if not job:
                return _api_error(ERR_JOB_NOT_FOUND, 'Job not found')
            if job.get('status') != 'running':
                return _api_error(ERR_JOB_STATUS, f"Job already {job.get('status', 'unknown')}")
            JOBS[job_id]['status'] = 'aborted'
            JOBS[job_id]['step'] = 'aborting'
        # Kill subprocess if alive
        proc = JOB_PROCESSES.pop(job_id, None)
        if proc and proc.poll() is None:
            _kill_tree(proc)
        # Clean up temp files
        concat_path = OUTPUT_DIR / f'_concat_{job_id}.txt'
        stderr_path = OUTPUT_DIR / f'_ffmpeg_err_{job_id}.log'
        for fp in [concat_path, stderr_path]:
            try: os.remove(str(fp))
            except: pass
        return jsonify({'ok': True, 'status': 'aborted'})

    # ================================================================
    #  Dedup Cache Management
    # ================================================================
    @app.route('/api/dedup/cleanup', methods=['POST'])
    def dedup_cleanup():
        """Manually flush stale dedup cache entries."""
        from lib.dedup import flush_stale, get_stats
        before = get_stats()
        removed = flush_stale()
        after = get_stats()
        return jsonify({
            'ok': True,
            'removed': removed,
            'before': before,
            'after': after,
        })

    @app.route('/api/dedup/stats', methods=['GET'])
    def dedup_stats():
        """Return dedup cache statistics."""
        from lib.dedup import get_stats
        return jsonify({'ok': True, 'stats': get_stats()})

    # ================================================================
    #  Text Content Validation & Cleanup
    # ================================================================
    @app.route('/api/text-content/validate', methods=['GET'])
    def text_content_validate():
        """Validate all text_content file references."""
        from lib.hash_store import validate_text_content
        result = validate_text_content()
        return jsonify({'ok': True, **result})

    @app.route('/api/text-content/cleanup', methods=['POST'])
    def text_content_cleanup():
        """Remove stale text_content entries whose files no longer exist."""
        from lib.hash_store import validate_text_content, clean_stale_text_content
        before = validate_text_content()
        removed = clean_stale_text_content()
        after = validate_text_content()
        return jsonify({'ok': True, 'removed': removed, 'before': before, 'after': after})

    # ================================================================
    #  Records / File History
    # ================================================================
    @app.route('/api/records', methods=['GET'])
    def get_records():
        _load_records()
        enriched = []
        for rec in RECORDS:
            r = dict(rec)
            # Enrich sources with MD5 + size from DB/filesystem
            for src in r.get('sources', []):
                fp = src.get('path', '')
                if fp and os.path.isfile(fp):
                    he = get_hashes(fp)
                    src['md5'] = he.get('md5', '')
                    src['sha256'] = he.get('sha256', '')
                    try:
                        st = os.stat(fp)
                        src['size'] = st.st_size
                        src['size_mb'] = round(st.st_size / (1024 * 1024), 2)
                        src['mtime'] = datetime.fromtimestamp(st.st_mtime).isoformat()
                    except Exception:
                        pass
            # Enrich outputs with exists/size/mtime + MD5
            for out in r.get('outputs', []):
                fp = out.get('path', '')
                out['exists'] = bool(fp and os.path.isfile(fp))
                if out['exists']:
                    try:
                        st = os.stat(fp)
                        out['size'] = st.st_size
                        out['size_mb'] = round(st.st_size / (1024 * 1024), 2)
                        out['mtime'] = datetime.fromtimestamp(st.st_mtime).isoformat()
                    except Exception:
                        pass
                    he = get_hashes(fp)
                    out['md5'] = he.get('md5', '')
                    out['sha256'] = he.get('sha256', '')
            enriched.append(r)
        return jsonify({'ok': True, 'records': enriched})

    @app.route('/api/records', methods=['POST'])
    def save_record():
        data = request.json or {}
        _load_records()
        rec = {
            'id': _job_id(),
            'created': datetime.now().isoformat(),
            'task_type': data.get('task_type', 'merge'),
            'description': data.get('description', ''),
            'sources': data.get('sources', []),
            'outputs': data.get('outputs', []),
            'input_count': data.get('input_count', 0),
            'status': data.get('status', 'completed'),
        }
        RECORDS.insert(0, rec)
        _save_records()
        return jsonify({'ok': True, 'record': rec})

    @app.route('/api/records/clear', methods=['POST'])
    def clear_records():
        """Clear user operation records without affecting source files or associations."""
        global RECORDS
        logger.info('Records: clearing all')
        try:
            sys.path.insert(0, str(PROJECT_ROOT / 'src' / 'lib'))
            from db import get_conn
            conn = get_conn()
            cur = conn.execute('SELECT COUNT(*) AS n FROM jobs')
            n = cur.fetchone()['n']
            conn.execute('DELETE FROM jobs')
            conn.commit()
            RECORDS = []
            return jsonify({'ok': True, 'cleared': n})
        except Exception as e:
            RECORDS = []
            return _api_error(ERR_INTERNAL, 'Clear failed', detail=str(e))

    @app.route('/api/records/refresh', methods=['POST'])
    def refresh_records():
        _load_records()
        results = []
        for rec in RECORDS:
            r = dict(rec)
            all_exist = True
            for out in r.get('outputs', []):
                fp = out.get('path', '')
                exists = bool(fp and os.path.isfile(fp))
                out['exists'] = exists
                if not exists:
                    all_exist = False
            r['all_exist'] = all_exist
            # Enrich sources with MD5
            for src in r.get('sources', []):
                fp = src.get('path', '')
                if fp and os.path.isfile(fp):
                    he = get_hashes(fp)
                    src['md5'] = he.get('md5', '')
            results.append(r)
        return jsonify({'ok': True, 'records': results})

    return app


def _is_hardware_encoder(encoder_id: str) -> bool:
    """Return True if encoder is GPU-accelerated (presets differ from x264)."""
    hw_markers = ('nvenc', 'amf', 'qsv', 'vaapi', 'videotoolbox')
    return any(m in encoder_id.lower() for m in hw_markers)


# ====================================================================
#  MODULE-LEVEL: Background worker for async merge
# ====================================================================
def _do_merge_all(job_id: str, data: dict):
    """Background thread: execute the full merge pipeline."""
    logger.info('[Merge:%s] Starting merge pipeline', job_id)
    directories = data.get('directories', [])
    sort_order = data.get('sort_order', None)
    encoder = data.get('encoder', 'libx264')
    preset = data.get('preset', 'veryfast')
    crf = int(data.get('crf', 23))
    output_name = data.get('output_name', 'merged')
    target_width = data.get('target_width', None)
    target_height = data.get('target_height', None)
    target_fps = data.get('target_fps', None)
    output_path = str(OUTPUT_DIR / f'{output_name}.mp4')

    try:
        # Step 1: Gather all .mp4 files from directories
        if isinstance(directories, str):
            directories = [directories]
        video_files = []
        for d in directories:
            d = d.strip()
            if not d or not os.path.isdir(d):
                continue
            for f in sorted(os.listdir(d)):
                fp = os.path.join(d, f)
                if os.path.isfile(fp) and f.lower().endswith('.mp4'):
                    video_files.append(fp)

        extra_files = data.get('extra_files', [])
        if isinstance(extra_files, list):
            for ef in extra_files:
                if os.path.isfile(ef) and ef not in video_files:
                    video_files.append(ef)

        if not video_files:
            logger.warning('[Merge:%s] No .mp4 files found in directories', job_id)
            with JOBS_LOCK:
                JOBS[job_id] = {
                    'status': 'failed', 'ok': False,
                    'stderr': '未找到 .mp4 文件',
                    'created': JOBS[job_id]['created'],
                }
            return

        # Step 2: Sort
        if sort_order and isinstance(sort_order, list) and len(sort_order) > 0:
            sorted_files = sort_order
            missing = [f for f in sorted_files if f not in video_files]
            if missing:
                sorted_files = video_files
        else:
            import re
            def _natural_key(p):
                name = os.path.basename(p)
                digits = re.search(r'\d+', name)
                return (0, int(digits.group()), name.lower()) if digits else (1, 0, name.lower())
            sorted_files = sorted(video_files, key=_natural_key)

        logger.info('[Merge:%s] Gathered %d videos, encoder=%s crf=%d', job_id, len(sorted_files), encoder, crf)

        with JOBS_LOCK:
            JOBS[job_id].update({
                'step': 'sorted', 'progress': 10,
                'files': sorted_files, 'file_count': len(sorted_files),
            })
            if 'created' in JOBS[job_id]:
                pass  # preserve original created time

        with JOBS_LOCK:
            JOBS[job_id].update({'step': 'analyzed', 'progress': 30})

        # Step 4: Build FFmpeg command (complex filter if unifying, else simple concat)
        use_unify = bool(target_width and target_height)

        if use_unify:
            # Build filter_complex for scale+fps+concat
            # Pre-probe each input to check for audio streams
            has_audio = []
            for vf in sorted_files:
                probe = _run_cmd(['ffprobe', '-v', 'quiet', '-print_format', 'json', '-show_streams', vf], timeout=10)
                has_a = False
                if probe['ok']:
                    try:
                        probe_data = json.loads(probe['stdout'])
                        has_a = any(s.get('codec_type') == 'audio' for s in probe_data.get('streams', []))
                    except: pass
                has_audio.append(has_a)

            scale_filter = f'scale={target_width}:{target_height}'
            fps_filter = f'fps={target_fps}' if target_fps else ''
            filter_parts = []
            concat_inputs = ''
            for i in range(len(sorted_files)):
                vf = sorted_files[i]
                # Build per-stream filter chain
                v_chain = f'[{i}:v]'
                if target_width and target_height:
                    v_chain += scale_filter + ','
                if target_fps:
                    v_chain += fps_filter + ','
                v_chain += f'setpts=PTS-STARTPTS[v{i}]'
                filter_parts.append(v_chain)
                if has_audio[i]:
                    concat_inputs += f'[v{i}][{i}:a]'
                else:
                    # Create silent audio for videos without audio track
                    a_src = f'a{i}'
                    filter_parts.append(f'anullsrc=channel_layout=stereo:sample_rate=44100[{a_src}]')
                    concat_inputs += f'[v{i}][{a_src}]'

            filter_parts.append(f'{concat_inputs}concat=n={len(sorted_files)}:v=1:a=1[outv][outa]')
            filtergraph = ';'.join(filter_parts)

            cmd = ['ffmpeg', '-y']
            for vf in sorted_files:
                cmd += ['-i', vf]
            cmd += ['-filter_complex', filtergraph,
                    '-map', '[outv]', '-map', '[outa]',
                    '-c:v', encoder]
            if not _is_hardware_encoder(encoder):
                cmd += ['-preset', preset]
            cmd += ['-crf', str(crf),
                    '-c:a', 'aac', '-b:a', '128k',
                    '-movflags', '+faststart', output_path]
        else:
            concat_path = str(OUTPUT_DIR / f'_concat_{job_id}.txt')
            with open(concat_path, 'w', encoding='utf-8') as f:
                for vf in sorted_files:
                    f.write(f"file '{vf}'\n")

            cmd = [
                'ffmpeg', '-y',
                '-f', 'concat', '-safe', '0', '-i', concat_path,
                '-c:v', encoder,
            ]
            if not _is_hardware_encoder(encoder):
                cmd += ['-preset', preset]
            cmd += ['-crf', str(crf),
                '-c:a', 'aac', '-b:a', '128k',
                '-movflags', '+faststart', output_path,
            ]
        creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
        stderr_path = str(LOG_DIR / f'ffmpeg_{job_id}_{datetime.now().strftime("%Y%m%d")}.log')
        logger.info('[Merge:%s] FFmpeg encoding started, log: %s', job_id, stderr_path)
        with open(stderr_path, 'w') as err_f:
            enc_proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=err_f,
                creationflags=creationflags,
                cwd=str(PROJECT_ROOT),
            )
        JOB_PROCESSES[job_id] = enc_proc
        # Probe total duration for real progress calculation
        total_duration = _probe_total_duration(sorted_files)
        # Poll with real FFmpeg progress
        enc_deadline = time.time() + 1800  # 30 min max
        while time.time() < enc_deadline:
            try:
                enc_proc.wait(timeout=3)
                break  # process finished
            except subprocess.TimeoutExpired:
                # Progress 40→90%: parse real FFmpeg time= from stderr
                current_time = _parse_ffmpeg_time(stderr_path)
                if current_time and total_duration > 0:
                    pct = min(90, 40 + int((current_time / total_duration) * 50))
                else:
                    elapsed_since_start = 1800 - (enc_deadline - time.time())
                    pct = min(90, 40 + int(elapsed_since_start / 1800.0 * 50))
                # step label based on progress
                if pct < 53:
                    step = 'encoding_setup'
                elif pct < 66:
                    step = 'encoding_quarter'
                elif pct < 80:
                    step = 'encoding_half'
                else:
                    step = 'encoding_final'
                with JOBS_LOCK:
                    JOBS[job_id].update({'progress': pct, 'step': step})
                    if JOBS[job_id].get('status') == 'aborted':
                        _kill_tree(enc_proc)
                        break
        if enc_proc.returncode == 0:
            ff_result = {'ok': True, 'stdout': '', 'stderr': '', 'code': 0}
            logger.info('[Merge:%s] FFmpeg encoding completed successfully', job_id)
        else:
            _kill_tree(enc_proc)
            # Read actual FFmpeg stderr for diagnostics
            ff_stderr = ''
            try:
                with open(stderr_path, 'r', encoding='utf-8', errors='replace') as ef:
                    ff_stderr = '\n'.join(ef.readlines()[-20:])  # last 20 lines
            except: pass
            logger.error('[Merge:%s] FFmpeg failed (exit %d), log: %s', job_id, enc_proc.returncode, stderr_path)
            ff_result = {'ok': False, 'stdout': '', 'stderr': f'FFmpeg exit {enc_proc.returncode}:\n{ff_stderr}' if ff_stderr else f'FFmpeg exit code {enc_proc.returncode}', 'code': enc_proc.returncode}
        if not use_unify:
            try: os.remove(concat_path)
            except: pass
        # Keep stderr_path in logs/ for debugging — rotated daily
        JOB_PROCESSES.pop(job_id, None)

        # Check if job was aborted externally
        with JOBS_LOCK:
            current = JOBS.get(job_id, {})
        if current.get('status') == 'aborted':
            try: os.remove(output_path)
            except: pass
            return

        result = {
            'ok': ff_result['ok'],
            'stdout': ff_result['stdout'],
            'stderr': ff_result['stderr'],
            'output_path': output_path if ff_result['ok'] else None,
            'file_count': len(sorted_files),
        }

        if result['ok'] and os.path.isfile(output_path):
            result['output_size_bytes'] = os.path.getsize(output_path)
            result['output_size_mb'] = round(os.path.getsize(output_path) / (1024 * 1024), 2)
            # Probe output file for resolution / fps
            probe = _run_cmd(['ffprobe', '-v', 'quiet', '-print_format', 'json', '-show_streams', output_path], timeout=15)
            if probe['ok']:
                try:
                    probe_data = json.loads(probe['stdout'])
                    for stream in probe_data.get('streams', []):
                        if stream.get('codec_type') == 'video':
                            result['output_resolution'] = f"{stream.get('width','?')}×{stream.get('height','?')}"
                            fps_str = stream.get('r_frame_rate', '')
                            try:
                                num, den = fps_str.split('/')
                                result['output_fps'] = round(int(num)/int(den), 2) if int(den) else 0
                            except: pass
                            break
                except: pass

        if result['ok']:
            # P0-1: compute MD5 for output video and save merge-source links
            output_md5 = ''
            try:
                from lib.hash_store import compute_and_store
                out_hashes = compute_and_store(output_path)
                output_md5 = out_hashes.get('md5', '') if out_hashes else ''
            except Exception:
                pass

            # P0-3: save merge_sources table — which files produced this output
            try:
                from lib.db import transaction as _txn, execute as _db_exec
                from lib.hash_store import get_hashes
                with _txn():
                    for sf in sorted_files:
                        src_md5 = ''
                        try:
                            h = get_hashes(sf)
                            src_md5 = h.get('md5', '') if h else ''
                        except Exception:
                            pass
                        _db_exec(
                            'INSERT OR REPLACE INTO merge_sources (job_id, source_path, source_md5, output_path, output_md5) VALUES (?,?,?,?,?)',
                            (job_id, sf, src_md5, output_path, output_md5))
                        # Also write general file_relations: output → each source
                        if src_md5 and output_md5:
                            _db_exec(
                                'INSERT OR REPLACE INTO file_relations (source_md5, related_md5, relation_type) VALUES (?,?,?)',
                                (output_md5, src_md5, 'source'))
            except Exception:
                pass

            _load_records()
            sources = []
            for sf in sorted_files:
                try:
                    sources.append({'name': os.path.basename(sf), 'path': sf, 'folder': os.path.dirname(sf)})
                except:
                    sources.append({'name': sf, 'path': sf, 'folder': ''})
            rec = {
                'id': job_id,
                'created': datetime.now().isoformat(),
                'task_type': 'merge',
                'description': f'合并 {len(sorted_files)} 个视频 \u2192 {output_name}.mp4',
                'input_count': len(sorted_files),
                'sources': sources,
                'outputs': [{
                    'name': f'{output_name}.mp4',
                    'path': output_path,
                    'type': 'video',
                    'size': os.path.getsize(output_path) if os.path.isfile(output_path) else 0,
                    'exists': True,
                }],
                'status': 'completed',
            }
            RECORDS.insert(0, rec)
            _save_records()

        with JOBS_LOCK:
            JOBS[job_id] = {
                'status': 'completed' if result['ok'] else 'failed',
                'progress': 100,
                **result,
                'created': JOBS[job_id]['created'],
            }
        if result['ok']:
            logger.info('[Merge:%s] Completed: %d files -> %s (%.1f MB)', job_id, len(sorted_files), output_path, result.get('output_size_mb', 0))
        else:
            logger.error('[Merge:%s] Failed: %s', job_id, result.get('stderr', 'unknown'))

    except Exception as e:
        logger.error('[Merge:%s] Exception: %s', job_id, e, exc_info=True)
        traceback.print_exc()
        JOB_PROCESSES.pop(job_id, None)
        with JOBS_LOCK:
            JOBS[job_id] = {
                'status': 'failed', 'ok': False,
                'stderr': str(e), 'progress': 0,
                'created': JOBS[job_id]['created'],
            }

# ====================================================================
#  Module-level app creation
# ====================================================================
app = create_app()

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Video Batch Toolkit API Server')
    parser.add_argument('--host', default='127.0.0.1', help='Bind host')
    parser.add_argument('--port', type=int, default=5000, help='Bind port')
    parser.add_argument('--debug', action='store_true', help='Debug mode')
    args = parser.parse_args()

    # CLI port overrides config.yaml value
    app.config['PORT'] = args.port

    logger.info('Video Batch Toolkit API Server starting')
    logger.info('Project: %s', PROJECT_ROOT)
    logger.info('Listening on http://%s:%s', args.host, args.port)
    init_cache()
    # P1-6: clean stale dedup cache entries on startup
    try:
        from lib.dedup import flush_stale, get_stats
        stats = get_stats()
        if stats['total'] > 0:
            removed = flush_stale()
            if removed:
                logger.info('Dedup cleanup: removed %d stale entries', removed)
            else:
                logger.info('Dedup cache OK (%d entries, no stale)', stats['total'])
    except Exception as e:
        logger.warning('Dedup cleanup skipped: %s', e)
    # P1-8: warn about stale text_content references on startup
    try:
        from lib.hash_store import validate_text_content
        tc = validate_text_content()
        if tc['stale'] > 0:
            logger.info('Text content: %d stale references found (out of %d)', tc['stale'], tc['total'])
        elif tc['total'] > 0:
            logger.info('Text content: all %d references valid', tc['total'])
    except Exception as e:
        logger.warning('Text content validation skipped: %s', e)
    # P1-11: clean stale file_relations and metadata on startup
    try:
        from lib.hash_store import flush_stale_relations
        rel_removed = flush_stale_relations()
        if rel_removed:
            logger.info('File relations cleanup: removed %d stale entries', rel_removed)
    except Exception as e:
        logger.warning('File relations cleanup skipped: %s', e)
    try:
        from lib.meta_bindings import flush_stale_metadata
        meta_removed = flush_stale_metadata()
        if meta_removed:
            logger.info('Metadata cleanup: removed %d stale entries', meta_removed)
    except Exception as e:
        logger.warning('Metadata cleanup skipped: %s', e)
    # P2-PortLock: pre-flight port check
    _port_checker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform == 'win32':
            _port_checker.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        _port_checker.bind((args.host, args.port))
        _port_checker.close()
    except OSError:
        _port_checker.close()
        logger.critical('Port %d is already in use. Is another instance running?', args.port)
        logger.critical('If this is a stale process, kill it first with:')
        logger.critical('  Stop-Process -Name python -Force  (or killall python3)')
        sys.exit(1)

    app.run(host=args.host, port=args.port, debug=False, threaded=True)
