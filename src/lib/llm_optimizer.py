# -*- coding: utf-8 -*-
"""
llm_optimizer.py — Batch transcript/text rewrite for multi-platform publishing

Input: transcript.json (from subtitle_aligner.py)
Output: optimized.json (original + optimized pairs)

Supports customizable rewrite styles:
    - polish: smooth flow, fix grammar, keep meaning
    - shorten: concise version
    - expand: add detail and context
    - platform: target specific platform (douyin, bilibili, xiaohongshu, etc.)

Usage:
    python llm_optimizer.py transcript.json [--style polish] [--output result.json]
    python llm_optimizer.py transcript.json --style shorten --platform xiaohongshu
"""

import argparse
import json
import os
import sys
from pathlib import Path

# Parent directory for imports
sys.path.insert(0, str(Path(__file__).parent))
from llm_client import load_config, get_client, call_llm


STYLE_PROMPTS = {
    'polish': '润色以下对话文案：修正错别字和语法错误，使表达更流畅自然，但保持原意不变。',
    'shorten': '精简以下对话文案：去除冗余表达和语气词，每句话压缩到50字以内，保留核心信息。',
    'expand': '扩写以下对话文案：为每段对话添加适当的情境描述和情绪标注，使内容更丰富。',
    'platform_douyin': '将以下对话文案改写成抖音短视频口播风格：节奏快、口语化、配合画面感，前3秒要有钩子吸引停留。',
    'platform_bilibili': '将以下对话文案改写成B站中视频风格：可加入弹幕感吐槽、分段标题，语气自然不做作。',
    'platform_xiaohongshu': '将以下对话文案改写成小红书图文风格：emoji点缀、短句分行、突出亮点和情绪共鸣。',
    'platform_weibo': '将以下对话文案改写成微博文案风格：140字左右精炼，适合话题标签传播。',
}


def optimize_transcript(
    transcript_path: str,
    style: str = 'polish',
    config_path: str = 'config.yaml',
    api_base: str = None,
    api_key: str = None,
    model: str = None,
) -> dict:
    """Run batch optimization on transcript segments."""
    # Load config
    if os.path.isfile(config_path):
        cfg = load_config(config_path)
    else:
        cfg = {}

    api_base = api_base or cfg.get('api_base', 'https://api.openai.com/v1')
    api_key = api_key or cfg.get('api_key') or os.environ.get('LLM_API_KEY', '')
    model = model or cfg.get('model', 'gpt-4o')

    if not api_key:
        raise ValueError('No API key. Set in config.yaml or LLM_API_KEY env var')

    # Load transcript
    with open(transcript_path, 'r', encoding='utf-8') as f:
        transcript = json.load(f)

    segments = transcript.get('segments', [])
    if not segments:
        raise ValueError('No segments in transcript')

    # Build system prompt
    style_desc = STYLE_PROMPTS.get(style, STYLE_PROMPTS['polish'])

    # Determine if platform-specific
    platform = None
    if style.startswith('platform_'):
        platform = style.replace('platform_', '')

    client = get_client(api_base, api_key)
    print(f'[INFO] Optimizing {len(segments)} segments (style: {style})')

    results = []
    for i, seg in enumerate(segments):
        speaker = seg.get('speaker', 'Unknown')
        text = seg.get('text', '')

        if not text.strip():
            results.append({**seg, 'optimized': text, 'original': text})
            continue

        prompt = (
            f'{style_desc}\n\n'
            f'原始内容（{speaker}）:\n{text}\n\n'
            '只输出优化后的内容，不要添加解释或前缀。直接给出改写结果：'
        )

        try:
            optimized = call_llm(
                client, prompt, model,
                system_prompt='你是一个专业的文案编辑。只输出改写结果，不加解释。',
                temperature=0.7,
                max_tokens=1024,
            )
            results.append({
                **seg,
                'original': text,
                'optimized': optimized.strip(),
                'style': style,
            })
            if (i + 1) % 5 == 0:
                print(f'  [{i+1}/{len(segments)}]')
        except Exception as e:
            print(f'[WARN] Segment {i+1}: {e}', file=sys.stderr)
            results.append({
                **seg,
                'original': text,
                'optimized': text,
                'style': style,
                'error': str(e),
            })

    return {
        'segments': results,
        'style': style,
        'platform': platform,
        'total_segments': len(segments),
    }


def main():
    parser = argparse.ArgumentParser(
        description='LLM batch transcript optimization',
    )
    parser.add_argument('transcript', nargs='?', help='Transcript JSON file')
    parser.add_argument('--output', '-o', help='Output JSON file')
    parser.add_argument('--style', choices=list(STYLE_PROMPTS.keys()),
                        default='polish', help='Rewrite style')
    parser.add_argument('--config', default='config.yaml', help='Config file')
    parser.add_argument('--api-base', help='API base URL (overrides config)')
    parser.add_argument('--api-key', help='API key (overrides config)')
    parser.add_argument('--model', help='Model name (overrides config)')
    args = parser.parse_args()

    # Fix Windows console encoding for emoji/special chars
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

    if not args.transcript:
        parser.print_help()
        sys.exit(2)

    result = optimize_transcript(
        args.transcript,
        style=args.style,
        config_path=args.config,
        api_base=args.api_base,
        api_key=args.api_key,
        model=args.model,
    )

    json_str = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(json_str + '\n')
        print(f'[OK] Written: {args.output}')
    else:
        print(json_str)


if __name__ == '__main__':
    main()