# -*- coding: utf-8 -*-
"""
whisper_manager.py — Centralized Whisper model and device manager

Features:
- Model registry with size, VRAM, download info
- Download with progress tracking (faster-whisper handles download internally)
- Device-aware model loading (cuda/cpu)
- CUDA environment detection
- Singleton-like pattern for global model state
"""

import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Optional

# ── CUDA DLL path auto-detection ────────────────────────────────
def _register_cuda_paths():
    """Auto-detect and register nvidia CUDA runtime DLL directories.

    PyTorch cu121 wheels ship CUDA libs inside torch/lib, but the
    nvidia-cuda-* pip packages place them under site-packages/nvidia/.
    We must add those to DLL search paths so torch can find nvrtc etc.
    """
    import importlib.util
    added = []
    for pkg_name in ('nvidia.cuda_runtime', 'nvidia.cuda_nvrtc', 'nvidia.cublas.cu12',
                     'nvidia.cufft.cu12', 'nvidia.curand.cu12', 'nvidia.cusparse.cu12',
                     'nvidia.cudnn'):
        try:
            spec = importlib.util.find_spec(pkg_name)
            if spec and spec.origin:
                bin_dir = Path(spec.origin).parent / 'bin'
                if bin_dir.is_dir():
                    os.add_dll_directory(str(bin_dir))
                    added.append(str(bin_dir))
        except Exception:
            pass
    # Also add torch/lib as fallback
    try:
        import torch
        torch_lib = Path(torch.__file__).parent / 'lib'
        if torch_lib.is_dir():
            os.add_dll_directory(str(torch_lib))
            added.append(str(torch_lib))
    except Exception:
        pass
    if added:
        import logging
        logging.getLogger('whisper_manager').debug(f'CUDA DLL paths registered: {len(added)} dirs')

_register_cuda_paths()

# --- Model Registry ---
WHISPER_MODELS = {
    'tiny': {
        'name': 'tiny',
        'label': 'Tiny',
        'size_mb': 39,
        'vram_gb': 1,
        'accuracy_cn': 70,
        'download_gb': 0.08,
        'description': '最小模型，适合快速测试',
    },
    'base': {
        'name': 'base',
        'label': 'Base',
        'size_mb': 74,
        'vram_gb': 1,
        'accuracy_cn': 80,
        'download_gb': 0.14,
        'description': '基础模型，适合简单场景',
    },
    'small': {
        'name': 'small',
        'label': 'Small',
        'size_mb': 244,
        'vram_gb': 2,
        'accuracy_cn': 88,
        'download_gb': 0.47,
        'description': '小模型，平衡速度与精度',
    },
    'medium': {
        'name': 'medium',
        'label': 'Medium',
        'size_mb': 769,
        'vram_gb': 5,
        'accuracy_cn': 93,
        'download_gb': 1.50,
        'description': '中等模型，精度好（旧默认）',
    },
    'turbo': {
        'name': 'turbo',
        'label': 'Turbo',
        'size_mb': 809,
        'vram_gb': 6,
        'accuracy_cn': 95,
        'download_gb': 1.60,
        'description': '推荐的默认模型，速度精度最优平衡',
    },
    'large-v3': {
        'name': 'large-v3',
        'label': 'Large V3',
        'size_mb': 1550,
        'vram_gb': 10,
        'accuracy_cn': 96,
        'download_gb': 3.10,
        'description': '最大模型，精度最高',
    },
}

DEFAULT_MODEL = 'turbo'

# ── User data dir (mirrors db.py) ────────────────────────────────
def _get_user_data_dir() -> Path:
    """Platform-appropriate user data directory."""
    env = os.environ.get('VBT_DATA_DIR')
    if env:
        return Path(env)
    if sys.platform == 'win32':
        base = Path(os.environ.get('APPDATA', str(Path.home() / 'AppData' / 'Roaming')))
    elif sys.platform == 'darwin':
        base = Path.home() / 'Library' / 'Application Support'
    else:
        base = Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local' / 'share')))
    data_dir = base / 'VideoBatchToolkit'
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir

LEGACY_CONFIG_FILE = Path(__file__).parent.parent / 'whisper_config.json'
CONFIG_FILE = _get_user_data_dir() / 'whisper_config.json'

# ── Built-in model path (PyInstaller _MEIPASS / project-relative) ─
def _get_builtin_model_dir() -> Optional[Path]:
    """Return path to bundled whisper models, or None if not bundled."""
    # PyInstaller one-file: sys._MEIPASS
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass:
        p = Path(meipass) / 'resources' / 'models'
        if p.exists():
            return p
    # Project-relative fallback (dev mode)
    p = Path(__file__).parent.parent.parent / 'resources' / 'models'
    if p.exists():
        return p
    return None

BUILTIN_MODEL_DIR = _get_builtin_model_dir()


class WhisperManager:
    """Singleton-like manager for Whisper models and device configuration."""

    def __init__(self):
        self._model = None
        self._current_model_name = None
        self._current_device = 'cpu'
        self._lock = threading.Lock()
        self._download_state = {
            'active': False,
            'model': None,
            'progress': 0.0,
            'mb_downloaded': 0.0,
            'mb_total': 0.0,
            'speed_mbps': 0.0,
            'stage': 'idle',
            'error': None,
            'last_update': time.time(),
        }
        self._load_config()

    # --- Config ---

    def _load_config(self):
        config = _read_config()
        self._current_model_name = config.get('model', DEFAULT_MODEL)
        raw_device = config.get('device', _detect_device())
        # Auto-correct: if config says cuda but cuda not available, switch to cpu
        detected = _detect_device()
        if raw_device == 'cuda' and detected == 'cpu':
            print(f'[WHISPER] Config has device=cuda but no CUDA GPU detected, switching to cpu', flush=True)
            self._current_device = 'cpu'
            _save_config({'device': 'cpu'})
        else:
            self._current_device = raw_device
        return config

    # --- Model Info ---

    def get_models(self):
        """Return all model definitions with current status."""
        config = _read_config()
        current = config.get('model', DEFAULT_MODEL)
        models = []
        for key, info in WHISPER_MODELS.items():
            m = dict(info)
            m['id'] = key
            m['is_current'] = (key == current)
            m['is_downloaded'] = _model_downloaded(key)
            m['is_builtin'] = _model_is_builtin(key)
            models.append(m)
        return models

    def get_current_model(self):
        return self._current_model_name or DEFAULT_MODEL

    def download_model(self, model_name, progress_callback=None):
        """Download model without switching to it."""
        info = WHISPER_MODELS.get(model_name)
        if not info:
            return {'ok': False, 'error': f'Unknown model: {model_name}'}

        job_id = f'download_{int(time.time())}'

        with self._lock:
            self._download_state.update({
                'active': True,
                'model': model_name,
                'progress': 0.0,
                'mb_downloaded': 0.0,
                'mb_total': info['download_gb'] * 1024,
                'speed_mbps': 0.0,
                'stage': 'downloading',
                'error': None,
                'job_id': job_id,
                'last_update': time.time(),
            })

        thread = threading.Thread(
            target=self._do_download_model,
            args=(model_name, job_id, progress_callback),
            daemon=True,
        )
        thread.start()
        return {'ok': True, 'job_id': job_id, 'message': f'Started downloading {model_name}'}

    def _do_download_model(self, model_name, job_id, progress_callback=None):
        try:
            self._update_progress(5.0, 'downloading')
            from faster_whisper import WhisperModel
            # This downloads the model to cache without fully loading it
            model = WhisperModel(
                model_name,
                device='cpu',
                compute_type='int8',
            )
            self._update_progress(100.0, 'done')
            print(f'[WHISPER] Model downloaded: {model_name}')
        except Exception as e:
            import traceback
            traceback.print_exc()
            self._update_progress(0, 'error', error=str(e))

    def delete_model(self, model_name):
        """Delete model files from cache."""
        if model_name == self._current_model_name:
            return {'ok': False, 'error': 'Cannot delete the currently active model'}

        import shutil, platform

        # Build all possible cache paths
        base_paths = [Path.home() / '.cache']
        if platform.system() == 'Windows':
            local_app = os.environ.get('LOCALAPPDATA')
            if local_app:
                base_paths.append(Path(local_app))
        if platform.system() == 'Darwin':
            base_paths.append(Path.home() / 'Library' / 'Caches')

        hf_caches = [bp / 'huggingface' / 'hub' for bp in base_paths]
        fw_caches = [bp / 'faster_whisper' for bp in base_paths]

        model_dir_name = f'models--Systran--faster-whisper-{model_name}'

        deleted = []
        errors = []

        for cache_root in hf_caches + fw_caches:
            model_dir = cache_root / model_dir_name
            if model_dir.exists():
                try:
                    shutil.rmtree(model_dir)
                    deleted.append(str(model_dir))
                except Exception as e:
                    errors.append(f'{model_dir}: {e}')
            # Also check direct model folder
            direct = cache_root / model_name
            if direct.exists():
                try:
                    shutil.rmtree(direct)
                    deleted.append(str(direct))
                except Exception as e:
                    errors.append(f'{direct}: {e}')

        if errors:
            return {'ok': False, 'error': '; '.join(errors), 'deleted': deleted}
        if not deleted:
            return {'ok': False, 'error': 'Model files not found (may not be downloaded yet)'}
        return {'ok': True, 'deleted': deleted}

    def get_model_info(self, model_name):
        """Get detailed info for a single model."""
        info = WHISPER_MODELS.get(model_name)
        if not info:
            return None
        m = dict(info)
        m['id'] = model_name
        m['is_current'] = (model_name == self._current_model_name)
        m['is_downloaded'] = _model_downloaded(model_name)
        return m

    # --- Model Switching ---

    def switch_model(self, model_name, progress_callback=None):
        """Switch to a new model. Downloads if needed. Returns job id for progress polling."""
        info = WHISPER_MODELS.get(model_name)
        if not info:
            return {'ok': False, 'error': f'Unknown model: {model_name}'}

        # P2-19: Warn if switching to large model on CPU
        cpu_warning = None
        if self._current_device == 'cpu' and info.get('vram_gb', 0) > 4:
            cpu_warning = (
                f'{info["label"]} 模型较大 ({info["download_gb"]:.1f}GB)，'
                f'CPU 模式下加载可能占用大量内存且速度极慢。'
                f'建议切换到 CUDA 或使用较小的模型。'
            )

        job_id = f'model_{int(time.time())}'

        with self._lock:
            self._download_state.update({
                'active': True,
                'model': model_name,
                'progress': 0.0,
                'mb_downloaded': 0.0,
                'mb_total': info['download_gb'] * 1024,
                'speed_mbps': 0.0,
                'stage': 'downloading',
                'error': None,
                'job_id': job_id,
                'last_update': time.time(),
            })

        thread = threading.Thread(
            target=self._do_switch_model,
            args=(model_name, job_id, progress_callback),
            daemon=True,
        )
        thread.start()
        result = {'ok': True, 'job_id': job_id, 'message': f'Started switching to {model_name}'}
        if cpu_warning:
            result['warning'] = cpu_warning
        return result

    def _get_model_kwargs(self):
        """Build download_root / local_files_only kwargs from config."""
        kwargs = {}
        try:
            from config_manager import get
            offline_mode = get('subtitle.offline_mode', 'auto')
            whisper_dir = get('subtitle.whisper_model_dir', '')

            # Use configured dir, fallback to built-in, then to appdata
            if whisper_dir:
                kwargs['download_root'] = whisper_dir
            elif BUILTIN_MODEL_DIR:
                kwargs['download_root'] = str(BUILTIN_MODEL_DIR / 'whisper')
            else:
                base = Path(os.environ.get('APPDATA', str(Path.home())))
                kwargs['download_root'] = str(base / 'VideoBatchToolkit' / 'whisper_models')

            if offline_mode == 'offline':
                kwargs['local_files_only'] = True
        except Exception:
            pass
        return kwargs

    def _do_switch_model(self, model_name, job_id, progress_callback=None):
        try:
            self._update_progress(5.0, 'downloading')

            # faster-whisper downloads automatically on first load
            from faster_whisper import WhisperModel

            self._update_progress(20.0, 'downloading')

            device = self._current_device
            compute_type = 'float16' if device == 'cuda' else 'int8'
            model_kwargs = self._get_model_kwargs()

            new_model = WhisperModel(
                model_name,
                device=device,
                compute_type=compute_type,
                **model_kwargs,
            )

            self._update_progress(90.0, 'loading')

            with self._lock:
                self._model = new_model
                self._current_model_name = model_name

            _save_config({'model': model_name})
            self._update_progress(100.0, 'done')
            print(f'[WHISPER] Model switched to: {model_name} on {device}')

        except Exception as e:
            import traceback
            traceback.print_exc()
            self._update_progress(0, 'error', error=str(e))
            # Keep existing model if load fails
            print(f'[WHISPER] Model switch failed: {e}')

    def reset_model(self):
        """Reset to default model (turbo)."""
        return self.switch_model(DEFAULT_MODEL)

    def get_model_instance(self):
        """Get or create the WhisperModel singleton."""
        with self._lock:
            if self._model is not None:
                return self._model

        model_name = self.get_current_model()
        device = self._current_device
        compute_type = 'float16' if device == 'cuda' else 'int8'
        model_kwargs = self._get_model_kwargs()

        try:
            from faster_whisper import WhisperModel
            model = WhisperModel(
                model_name,
                device=device,
                compute_type=compute_type,
                **model_kwargs,
            )
            with self._lock:
                self._model = model
                self._current_model_name = model_name
            print(f'[WHISPER] Model loaded: {model_name} on {device}')
            return model
        except Exception as e:
            # Fallback 1: try turbo on current device
            if model_name != DEFAULT_MODEL:
                print(f'[WHISPER] Failed to load {model_name}, trying {DEFAULT_MODEL}: {e}')
                try:
                    from faster_whisper import WhisperModel
                    model = WhisperModel(
                        DEFAULT_MODEL,
                        device=device,
                        compute_type=compute_type,
                    )
                    with self._lock:
                        self._model = model
                        self._current_model_name = DEFAULT_MODEL
                    _save_config({'model': DEFAULT_MODEL})
                    return model
                except Exception as e2:
                    # Fallback 2: try turbo on CPU (if CUDA failed)
                    if device == 'cuda':
                        print(f'[WHISPER] Turbo on cuda also failed, trying cpu: {e2}')
                        try:
                            model = WhisperModel(
                                DEFAULT_MODEL,
                                device='cpu',
                                compute_type='int8',
                            )
                            with self._lock:
                                self._model = model
                                self._current_model_name = DEFAULT_MODEL
                                self._current_device = 'cpu'
                            _save_config({'model': DEFAULT_MODEL, 'device': 'cpu'})
                            print(f'[WHISPER] Model loaded: {DEFAULT_MODEL} on cpu (fallback)')
                            return model
                        except Exception as e3:
                            raise RuntimeError(f'Failed to load fallback model on cpu: {e3}')
                    raise RuntimeError(f'Failed to load fallback model: {e2}')
            # Fallback 3: if model IS turbo but CUDA fails, try CPU
            if device == 'cuda':
                print(f'[WHISPER] {model_name} on cuda failed, trying cpu: {e}')
                try:
                    from faster_whisper import WhisperModel
                    model = WhisperModel(
                        model_name,
                        device='cpu',
                        compute_type='int8',
                    )
                    with self._lock:
                        self._model = model
                        self._current_device = 'cpu'
                    _save_config({'device': 'cpu'})
                    print(f'[WHISPER] Model loaded: {model_name} on cpu (fallback)')
                    return model
                except Exception as e2:
                    raise RuntimeError(f'Failed to load model on cpu: {e2}')
            raise RuntimeError(f'Failed to load model {model_name}: {e}')

    def transcribe(self, audio_path, language=None, beam_size=5, vad_filter=True):
        """Convenience: get model and transcribe."""
        model = self.get_model_instance()
        kwargs = {'beam_size': beam_size, 'vad_filter': vad_filter}
        if language:
            kwargs['language'] = language
        segments, info = model.transcribe(audio_path, **kwargs)
        results = []
        for seg in segments:
            results.append({
                'start': round(seg.start, 2),
                'end': round(seg.end, 2),
                'text': seg.text.strip(),
            })
        duration = round(info.duration, 2) if hasattr(info, 'duration') else 0
        return {
            'segments': results,
            'duration': duration,
            'language': info.language if hasattr(info, 'language') else 'unknown',
        }

    # --- CUDA / Device ---

    def get_cuda_status(self):
        """Full CUDA environment check."""
        result = {
            'available': False,
            'cuda_version': None,
            'device_name': None,
            'vram_total_gb': 0,
            'vram_free_gb': 0,
            'cudnn_available': False,
            'devices': [],
            'check_details': [],
        }

        try:
            import torch
            result['check_details'].append({
                'step': 'torch import', 'ok': True, 'msg': f'torch {torch.__version__}'
            })
        except ImportError:
            result['check_details'].append({
                'step': 'torch import', 'ok': False, 'msg': 'torch not installed'
            })
            return result

        cuda_available = torch.cuda.is_available()
        result['available'] = cuda_available

        if cuda_available:
            result['cuda_version'] = torch.version.cuda
            result['check_details'].append({
                'step': 'CUDA available', 'ok': True,
                'msg': f'CUDA {torch.version.cuda}'
            })

            device_count = torch.cuda.device_count()
            for i in range(device_count):
                props = torch.cuda.get_device_properties(i)
                total_gb = round(props.total_memory / (1024**3), 1)
                try:
                    free_mem = torch.cuda.mem_get_info(i)
                    free_gb = round(free_mem[0] / (1024**3), 1)
                except Exception:
                    free_gb = 0

                device_info = {
                    'index': i,
                    'name': props.name,
                    'vram_total_gb': total_gb,
                    'vram_free_gb': free_gb,
                    'compute_capability': f'{props.major}.{props.minor}',
                }
                result['devices'].append(device_info)

            if result['devices']:
                result['device_name'] = result['devices'][0]['name']
                result['vram_total_gb'] = result['devices'][0]['vram_total_gb']
                result['vram_free_gb'] = result['devices'][0]['vram_free_gb']

            try:
                if hasattr(torch.backends, 'cudnn'):
                    result['cudnn_available'] = torch.backends.cudnn.is_available()
                    result['check_details'].append({
                        'step': 'cuDNN', 'ok': result['cudnn_available'],
                        'msg': f'cuDNN {"available" if result["cudnn_available"] else "not available"}'
                    })
            except Exception:
                pass

            result['check_details'].append({
                'step': 'CUDA compatibility', 'ok': True,
                'msg': f'supports faster-whisper + torch {torch.__version__}'
            })
        else:
            result['check_details'].append({
                'step': 'CUDA available', 'ok': False,
                'msg': 'CUDA not available — using CPU mode'
            })

        return result

    def switch_device(self, device):
        """Switch device: 'cuda' or 'cpu'."""
        if device not in ('cuda', 'cpu'):
            return {'ok': False, 'error': f'Invalid device: {device}'}

        if device == 'cuda':
            status = self.get_cuda_status()
            if not status['available']:
                return {
                    'ok': False,
                    'error': 'CUDA not available',
                    'details': status,
                }

        with self._lock:
            self._current_device = device
            self._model = None  # force reload

        _save_config({'device': device})

        # Reload model on new device
        model_name = self.get_current_model()
        try:
            self.get_model_instance()
            info = self.get_cuda_status() if device == 'cuda' else {}
            return {
                'ok': True,
                'device': device,
                'model': model_name,
                'gpu_name': info.get('device_name', 'CPU'),
            }
        except Exception as e:
            return {'ok': False, 'error': f'Model reload failed: {e}'}

    def get_current_device(self):
        return self._current_device or _detect_device()

    # --- Progress ---

    def get_download_progress(self):
        with self._lock:
            return dict(self._download_state)

    def _update_progress(self, progress, stage, **kwargs):
        with self._lock:
            self._download_state['progress'] = progress
            self._download_state['stage'] = stage
            self._download_state['last_update'] = time.time()
            for k, v in kwargs.items():
                if k in self._download_state:
                    self._download_state[k] = v
            if stage in ('done', 'error'):
                self._download_state['active'] = False


# --- Helpers ---

def _detect_device():
    """Auto-detect best available device."""
    try:
        import torch
        return 'cuda' if torch.cuda.is_available() else 'cpu'
    except ImportError:
        return 'cpu'


def _read_config():
    # Migrate from legacy project-dir config on first access
    if not CONFIG_FILE.exists() and LEGACY_CONFIG_FILE.exists():
        try:
            import shutil
            CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(LEGACY_CONFIG_FILE), str(CONFIG_FILE))
        except Exception:
            pass
    try:
        if CONFIG_FILE.exists():
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception:
        pass
    return {}


def _save_config(data):
    config = _read_config()
    config.update(data)
    try:
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f'[WHISPER] Config save failed: {e}')


def _model_is_builtin(model_name):
    """Check if model is available in built-in bundle."""
    if BUILTIN_MODEL_DIR:
        builtin = BUILTIN_MODEL_DIR / f'faster-whisper-{model_name}'
        return builtin.exists() and any(builtin.glob('*.bin'))
    return False


def _model_downloaded(model_name):
    """Check if model files exist in faster-whisper / HuggingFace cache."""
    # Check built-in model directory first
    if BUILTIN_MODEL_DIR:
        builtin = BUILTIN_MODEL_DIR / f'faster-whisper-{model_name}'
        if builtin.exists() and any(builtin.glob('*.bin')):
            return True
    # Primary: use huggingface_hub's official cache API (authoritative)
    try:
        from huggingface_hub import try_to_load_from_cache
        repo_id = f'Systran/faster-whisper-{model_name}'
        path = try_to_load_from_cache(repo_id=repo_id, filename='config.json')
        if path and Path(path).exists():
            return True
    except Exception:
        pass

    # Secondary: scan cache directory via huggingface_hub
    try:
        from huggingface_hub import scan_cache_dir
        hf_cache = scan_cache_dir()
        repo_id = f'Systran/faster-whisper-{model_name}'
        for repo in hf_cache.repos:
            if repo.repo_id == repo_id:
                for rev in repo.revisions:
                    if rev.files and len(rev.files) > 0:
                        return True
    except Exception:
        pass

    # Tertiary: manual filesystem scan (legacy fallback)
    candidates = []
    base_paths = [Path.home() / '.cache']
    import platform
    if platform.system() == 'Windows':
        local_app = os.environ.get('LOCALAPPDATA')
        if local_app:
            base_paths.append(Path(local_app))
    if platform.system() == 'Darwin':
        base_paths.append(Path.home() / 'Library' / 'Caches')

    hf_caches = [bp / 'huggingface' / 'hub' for bp in base_paths]
    fw_caches = [bp / 'faster_whisper' for bp in base_paths]

    model_dir_name = f'models--Systran--faster-whisper-{model_name}'

    for cache_root in hf_caches + fw_caches:
        d = cache_root / model_dir_name
        if d.exists():
            snapshots = d / 'snapshots'
            if snapshots.exists():
                for snap_dir in snapshots.iterdir():
                    if snap_dir.is_dir():
                        for f in snap_dir.iterdir():
                            if f.suffix in ('.bin', '.pt', '.safetensors', '.json') and f.stat().st_size > 1024:
                                return True
        direct = cache_root / model_name
        if direct.exists():
            if any(direct.glob('model.*')) or any(direct.glob('*.bin')):
                return True

    return False


# --- Global singleton ---
_manager = None
_manager_lock = threading.Lock()


def get_manager():
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = WhisperManager()
        return _manager
