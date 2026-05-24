# -*- coding: utf-8 -*-
"""
llm_client.py — Unified OpenAI-compatible LLM client

Supports: OpenAI, DeepSeek, Qwen, Claude (via OpenRouter),
           any OpenAI-compatible endpoint.

Usage:
    python llm_client.py --config config.yaml --prompt "your prompt"
    python llm_client.py --api-base URL --api-key KEY --model MODEL --prompt "..."

Environment variables (fallback):
    LLM_API_KEY, LLM_API_BASE, LLM_MODEL
"""

import argparse
import json
import os
import sys
from typing import Optional, List, Dict


def load_config(config_path: str) -> dict:
    """Load LLM config from config.yaml section [llm]."""
    try:
        import yaml
    except ImportError:
        raise ImportError('PyYAML not installed. Run: pip install pyyaml')

    if not os.path.isfile(config_path):
        raise FileNotFoundError(f'Config file not found: {config_path}')

    with open(config_path, 'r', encoding='utf-8') as f:
        cfg = yaml.safe_load(f)

    llm_section = cfg.get('llm', {})
    return {
        'api_base': llm_section.get('api_base', 'https://api.openai.com/v1'),
        'api_key': llm_section.get('api_key', ''),
        'model': llm_section.get('model', 'gpt-4o'),
        'temperature': llm_section.get('temperature', 0.7),
        'max_tokens': llm_section.get('max_tokens', 4096),
        'timeout': llm_section.get('timeout', 60),
    }


def get_client(api_base: str, api_key: str):
    """Return an OpenAI-compatible client (v1.x API)."""
    try:
        from openai import OpenAI
    except ImportError:
        raise ImportError('openai package not installed. Run: pip install openai')

    return OpenAI(
        base_url=api_base,
        api_key=api_key,
        timeout=60.0,
        max_retries=2,
    )


def call_llm(
    client,
    prompt: str,
    model: str,
    system_prompt: Optional[str] = None,
    temperature: float = 0.7,
    max_tokens: int = 4096,
    history: Optional[List[Dict]] = None,
) -> str:
    """Call LLM and return response text.

    Args:
        client: OpenAI-compatible client
        prompt: user message
        model: model name
        system_prompt: optional system message
        temperature: sampling temperature
        max_tokens: max response tokens
        history: optional previous messages list

    Returns:
        str: response text
    """
    messages = []

    if system_prompt:
        messages.append({'role': 'system', 'content': system_prompt})

    if history:
        messages.extend(history)

    messages.append({'role': 'user', 'content': prompt})

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content
    except Exception as e:
        raise RuntimeError(f'LLM call failed: {e}')


def main():
    parser = argparse.ArgumentParser(
        description='Unified LLM client (OpenAI-compatible)',
    )
    parser.add_argument('--config', '-c', default='config.yaml',
                        help='Config file path (default: config.yaml)')
    parser.add_argument('--api-base', help='API base URL (overrides config)')
    parser.add_argument('--api-key', help='API key (overrides config)')
    parser.add_argument('--model', help='Model name (overrides config)')
    parser.add_argument('--prompt', '-p', help='Prompt text')
    parser.add_argument('--system', '-s', help='System prompt')
    parser.add_argument('--temperature', type=float, default=0.7,
                        help='Temperature (default: 0.7)')
    parser.add_argument('--max-tokens', type=int, default=4096,
                        help='Max tokens (default: 4096)')
    parser.add_argument('--output', '-o', help='Output file path')
    parser.add_argument('--input-file', help='Read prompt from file')
    parser.add_argument('--batch', help='Batch mode: JSON file with prompts array')
    args = parser.parse_args()

    # Load config
    config = {}
    if os.path.isfile(args.config):
        config = load_config(args.config)
        print(f'[INFO] Loaded config: {args.config}')
    else:
        print(f'[WARN] Config not found: {args.config}', file=sys.stderr)

    # Override from CLI
    api_base = args.api_base or config.get('api_base') or os.environ.get('LLM_API_BASE', 'https://api.openai.com/v1')
    api_key  = args.api_key  or config.get('api_key')  or os.environ.get('LLM_API_KEY', '')
    model    = args.model    or config.get('model')    or os.environ.get('LLM_MODEL', 'gpt-4o')
    temperature = args.temperature
    max_tokens  = args.max_tokens

    if not api_key:
        print('[ERROR] No API key found. Set via --api-key, config.yaml, or LLM_API_KEY', file=sys.stderr)
        sys.exit(1)

    # Get prompt
    prompt = args.prompt
    if args.input_file:
        with open(args.input_file, 'r', encoding='utf-8') as f:
            prompt = f.read()

    if not args.batch and not prompt:
        parser.print_help()
        sys.exit(2)

    # Create client
    client = get_client(api_base, api_key)
    print(f'[INFO] Calling: {model} via {api_base}')

    # Single prompt
    if not args.batch:
        response = call_llm(
            client, prompt, model,
            system_prompt=args.system,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(response)
            print(f'[OK] Written: {args.output}')
        else:
            print(response)

    # Batch mode
    else:
        with open(args.batch, 'r', encoding='utf-8') as f:
            batch = json.load(f)

        prompts = batch.get('prompts', [])
        results = []
        for i, p in enumerate(prompts):
            print(f'[BATCH] {i+1}/{len(prompts)}')
            try:
                resp = call_llm(client, p, model, temperature=temperature, max_tokens=max_tokens)
                results.append({'prompt': p[:80], 'response': resp, 'status': 'ok'})
            except Exception as e:
                results.append({'prompt': p[:80], 'error': str(e), 'status': 'error'})

        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                json.dump({'results': results}, f, ensure_ascii=False, indent=2)
            print(f'[OK] Batch results: {args.output}')
        else:
            print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()