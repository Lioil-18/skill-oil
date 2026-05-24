# -*- coding: utf-8 -*-
"""
config_manager.py — Unified Configuration Manager

Replaces config.yaml + localStorage + whisper_config.json
with single user_config.json stored in platform AppData.

Config structure:
  llm:      { provider, api_key, api_base, model, temperature, max_tokens, timeout }
  whisper:  { model, device }
  subtitle: { hf_token }
  api:      { host, port }
  paths:    { ffmpeg, ffprobe }
  _meta:    { first_run_completed, migrated_from }
"""

import copy
import json
import os
import sys
from pathlib import Path
from typing import Any, Optional


# ── User Data Directory ──────────────────────────────────────────

def _get_user_data_dir() -> Path:
    """Platform-appropriate user data directory (mirrors db.py logic)."""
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


USER_DATA_DIR = _get_user_data_dir()
CONFIG_PATH = USER_DATA_DIR / 'user_config.json'

# ── Defaults ─────────────────────────────────────────────────────

DEFAULTS = {
    'llm': {
        'provider': 'deepseek',
        'api_key': '',
        'api_base': 'https://api.deepseek.com/v1',
        'model': 'deepseek-chat',
        'temperature': 0.7,
        'max_tokens': 4096,
        'timeout': 120,
    },
    'whisper': {
        'model': 'base',
        'device': 'cpu',
    },
    'subtitle': {
        'hf_token': '',
        'pyannote_model_dir': '',
        'whisper_model_dir': '',
        'offline_mode': 'auto',  # 'auto' / 'offline' / 'online'
    },
    'gpu': {
        'acceleration_enabled': False,
        'last_detection': None,
        'device_info': {
            'gpu_name': '',
            'vram_gb': 0,
            'cuda_version': '',
            'supported': False,
        },
    },
    'api': {
        'host': '127.0.0.1',
        'port': 5000,
        'port_range_start': 5000,
        'port_range_end': 5100,
    },
    'paths': {
        'ffmpeg': '',
        'ffprobe': '',
    },
    'merge': {
        'unify_enabled': False,
        'spec_mode': 'A',           # 'A'=沿用原有参数  'B'=统一参数  'C'=自定义
        'spec_selected_key': '',     # 选项A选中的 combo key
        'spec_custom': {            # 选项B/C用户自定义参数
            'width': 1920,
            'height': 1080,
            'fps': 30,
            'aspect': '16:9',
            'preset': '1080p30',
        },
    },
    '_meta': {
        'first_run_completed': False,
        'migrated_from': None,
    },
}


# ── Core API ─────────────────────────────────────────────────────

def load_config() -> dict:
    """Load full config, merging with defaults for any missing keys."""
    cfg = copy.deepcopy(DEFAULTS)
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                saved = json.load(f)
            _deep_merge(cfg, saved)
        except (json.JSONDecodeError, OSError):
            pass
    return cfg


def _deep_merge(base: dict, overlay: dict):
    """Merge overlay into base (mutates base)."""
    for key, val in overlay.items():
        if key in base and isinstance(base[key], dict) and isinstance(val, dict):
            _deep_merge(base[key], val)
        else:
            base[key] = val


def save_config(config: dict):
    """Persist config to user_config.json."""
    config['_meta'] = config.get('_meta', {})
    config['_meta']['last_saved'] = _now_iso()
    with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=2, ensure_ascii=False)


def get_all(mask_sensitive: bool = True) -> dict:
    """Return full config. If mask_sensitive, api_key shown as '***...xyz'."""
    cfg = load_config()
    if mask_sensitive:
        cfg = _mask_sensitive(cfg)
    return cfg


def get(key_path: str, default: Any = None) -> Any:
    """Get a config value by dotted path (e.g. 'llm.api_key')."""
    cfg = load_config()
    parts = key_path.split('.')
    for p in parts:
        if isinstance(cfg, dict) and p in cfg:
            cfg = cfg[p]
        else:
            return default
    return cfg


def set_value(key_path: str, value: Any):
    """Set a config value by dotted path."""
    cfg = load_config()
    parts = key_path.split('.')
    target = cfg
    for p in parts[:-1]:
        if p not in target:
            target[p] = {}
        target = target[p]
    target[parts[-1]] = value
    save_config(cfg)


def update_section(section: str, values: dict):
    """Merge values into a top-level config section."""
    cfg = load_config()
    if section not in cfg:
        cfg[section] = {}
    cfg[section].update(values)
    save_config(cfg)


# ── Migration ────────────────────────────────────────────────────

def migrate_from_yaml(project_root: Optional[Path] = None):
    """Import settings from old config.yaml into user_config.json.

    One-shot: only runs if _meta.migrated_from is None.
    API keys are NOT migrated — user must re-enter.
    """
    cfg = load_config()
    if cfg['_meta'].get('migrated_from'):
        return False  # already migrated

    if project_root is None:
        project_root = Path(__file__).parent.parent.parent
    yaml_path = project_root / 'config.yaml'

    if not yaml_path.exists():
        cfg['_meta']['migrated_from'] = 'no-config-yaml'
        save_config(cfg)
        return False

    try:
        import yaml
        with open(yaml_path, 'r', encoding='utf-8') as f:
            old = yaml.safe_load(f) or {}
    except Exception:
        cfg['_meta']['migrated_from'] = 'yaml-parse-error'
        save_config(cfg)
        return False

    # Migrate known sections (skip api_key — security)
    if 'llm' in old:
        llm = old['llm']
        cfg['llm']['provider'] = llm.get('provider', cfg['llm']['provider'])
        cfg['llm']['api_base'] = llm.get('api_base', cfg['llm']['api_base'])
        cfg['llm']['model'] = llm.get('model', cfg['llm']['model'])
        cfg['llm']['temperature'] = llm.get('temperature', cfg['llm']['temperature'])
        cfg['llm']['max_tokens'] = llm.get('max_tokens', cfg['llm']['max_tokens'])
        cfg['llm']['timeout'] = llm.get('timeout', cfg['llm']['timeout'])
        # api_key intentionally NOT migrated

    if 'subtitle' in old:
        sub = old['subtitle']
        cfg['whisper']['model'] = sub.get('model', cfg['whisper']['model'])
        cfg['whisper']['device'] = sub.get('device', cfg['whisper']['device'])
        # hf_token intentionally NOT migrated

    if 'api' in old:
        api = old['api']
        cfg['api']['host'] = api.get('host', cfg['api']['host'])
        cfg['api']['port'] = api.get('port', cfg['api']['port'])

    if 'paths' in old:
        p = old['paths']
        cfg['paths']['ffmpeg'] = p.get('ffmpeg', '')
        cfg['paths']['ffprobe'] = p.get('ffprobe', '')

    cfg['_meta']['migrated_from'] = str(yaml_path)
    cfg['_meta']['migrated_at'] = _now_iso()
    save_config(cfg)
    return True


def init_config():
    """Ensure user_config.json exists (call on app startup)."""
    if not CONFIG_PATH.exists():
        save_config(DEFAULTS)
        return True
    return False


# ── Helpers ───────────────────────────────────────────────────────

def _mask_sensitive(cfg: dict) -> dict:
    """Mask sensitive fields for safe display."""
    import copy
    c = copy.deepcopy(cfg)
    api_key = c.get('llm', {}).get('api_key', '')
    if api_key and len(api_key) > 4:
        c['llm']['api_key'] = api_key[:3] + '***' + api_key[-4:]
    hf_token = c.get('subtitle', {}).get('hf_token', '')
    if hf_token and len(hf_token) > 4:
        c['subtitle']['hf_token'] = hf_token[:3] + '***' + hf_token[-4:]
    return c


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()