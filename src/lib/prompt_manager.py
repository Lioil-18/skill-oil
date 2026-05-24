# -*- coding: utf-8 -*-
"""
prompt_manager.py — Prompt template manager with customization support

YAML templates are stored in prompts/ directory as .yaml files.
Users can override any template by placing a file with the same name
in prompts/user_overrides/.

YAML template format:
    name: "template_name"
    description: "Short description"
    system: "System prompt text (supports {placeholders})"
    user: "User prompt text (supports {placeholders})"
    temperature: 0.7   # optional
    max_tokens: 4096    # optional

Usage:
    python prompt_manager.py list
    python prompt_manager.py show TEMPLATE_NAME
    python prompt_manager.py render TEMPLATE_NAME [--vars key=val ...]
    python prompt_manager.py create TEMPLATE_NAME [--edit]
"""

import argparse
import json
import os
import sys
from pathlib import Path


BASE_DIR = Path(__file__).parent.parent  # project root
PROMPTS_DIR = BASE_DIR / 'prompts'
USER_OVERRIDES_DIR = PROMPTS_DIR / 'user_overrides'


def ensure_prompts_dir():
    """Create prompts/ and prompts/user_overrides/ if not exist."""
    PROMPTS_DIR.mkdir(parents=True, exist_ok=True)
    USER_OVERRIDES_DIR.mkdir(parents=True, exist_ok=True)


def get_template_path(name: str) -> Path:
    """Return the effective template path (user override > built-in)."""
    override = USER_OVERRIDES_DIR / f'{name}.yaml'
    if override.is_file():
        return override
    builtin = PROMPTS_DIR / f'{name}.yaml'
    if builtin.is_file():
        return builtin
    raise FileNotFoundError(f'Template not found: {name}')


def load_template(name: str) -> dict:
    """Load and parse a prompt template YAML."""
    try:
        import yaml
    except ImportError:
        raise ImportError('PyYAML not installed. Run: pip install pyyaml')

    path = get_template_path(name)
    with open(path, 'r', encoding='utf-8') as f:
        tmpl = yaml.safe_load(f)

    if not isinstance(tmpl, dict):
        raise ValueError(f'Invalid template format: {path}')

    return {
        'name': tmpl.get('name', name),
        'description': tmpl.get('description', ''),
        'system': tmpl.get('system', ''),
        'user': tmpl.get('user', ''),
        'temperature': tmpl.get('temperature', 0.7),
        'max_tokens': tmpl.get('max_tokens', 4096),
        'source': str(path),
    }


def list_templates() -> list:
    """List all available templates (built-in + user overrides)."""
    templates = {}
    if PROMPTS_DIR.is_dir():
        for f in PROMPTS_DIR.glob('*.yaml'):
            if f.parent == USER_OVERRIDES_DIR:
                continue
            name = f.stem
            if name not in templates:
                templates[name] = {'builtin': True, 'override': False}
        for f in USER_OVERRIDES_DIR.glob('*.yaml'):
            name = f.stem
            if name in templates:
                templates[name]['override'] = True
            else:
                templates[name] = {'builtin': False, 'override': True}
    return templates


def render_template(name: str, variables: dict = None) -> dict:
    """Render a template with variables, returns {system, user, temperature, max_tokens}."""
    tmpl = load_template(name)
    variables = variables or {}

    def _render(text: str) -> str:
        try:
            return text.format(**variables)
        except KeyError as e:
            raise KeyError(f'Missing variable {e} in template {name}')

    return {
        'system': _render(tmpl['system']) if tmpl['system'] else None,
        'user': _render(tmpl['user']),
        'temperature': tmpl['temperature'],
        'max_tokens': tmpl['max_tokens'],
        'name': tmpl['name'],
    }


def create_template(name: str, edit: bool = False):
    """Create a new template file in user_overrides/."""
    ensure_prompts_dir()
    out_path = USER_OVERRIDES_DIR / f'{name}.yaml'

    content = f"""\
name: "{name}"
description: "TODO: add description"
system: "You are a helpful assistant."
user: "TODO: write user prompt here. Use {{variable_name}} for placeholders."
temperature: 0.7
max_tokens: 4096
"""
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f'[OK] Created: {out_path}')
    if edit:
        os.system(f'notepad "{out_path}"')


def main():
    parser = argparse.ArgumentParser(
        description='Prompt template manager',
    )
    subparsers = parser.add_subparsers(dest='command')

    # list
    subparsers.add_parser('list', help='List all templates')

    # show
    p_show = subparsers.add_parser('show', help='Show a template')
    p_show.add_argument('template', help='Template name')

    # render
    p_render = subparsers.add_parser('render', help='Render a template with variables')
    p_render.add_argument('template', help='Template name')
    p_render.add_argument('--vars', nargs='*', help='Variables key=val')
    p_render.add_argument('--output', '-o', help='Output JSON file')

    # create
    p_create = subparsers.add_parser('create', help='Create a new template')
    p_create.add_argument('template', help='Template name')
    p_create.add_argument('--edit', action='store_true', help='Open in notepad after creation')

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(2)

    if args.command == 'list':
        templates = list_templates()
        print(f'{"Name":<30} {"Built-in":<10} {"User override":<15}')
        print('-' * 60)
        for name, info in sorted(templates.items()):
            bi = '✓' if info['builtin'] else ''
            ov = '✓' if info['override'] else ''
            print(f'{name:<30} {bi:<10} {ov:<15}')
        print(f'\nTotal: {len(templates)} templates')

    elif args.command == 'show':
        tmpl = load_template(args.template)
        print(json.dumps(tmpl, ensure_ascii=False, indent=2))

    elif args.command == 'render':
        variables = {}
        if args.vars:
            for v in args.vars:
                if '=' in v:
                    k, val = v.split('=', 1)
                    variables[k] = val
        result = render_template(args.template, variables)
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            print(f'[OK] Written: {args.output}')
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))

    elif args.command == 'create':
        create_template(args.template, edit=args.edit)


if __name__ == '__main__':
    main()