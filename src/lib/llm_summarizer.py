# -*- coding: utf-8 -*-
"""
llm_summarizer.py — Video summary, chapter titles, and entity extraction via LLM

Input: transcript JSON (from subtitle_aligner.py)
Output: {
    "summary": "Abstract",
    "chapters": [{"title": "...", "start_sec": 0, "end_sec": 120, "summary": "..."}],
    "entities": [{"name": "...", "type": "person/org/location/event", "mentions": 3}],
    "tags": ["tag1", "tag2"],
    "title_suggestions": ["Title 1", "Title 2", "Title 3"]
}

Usage:
    python llm_summarizer.py transcript.json [--output analysis.json]
    python llm_summarizer.py transcript.json --topic "Game Review"
"""

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from llm_client import load_config, get_client, call_llm


SUMMARY_PROMPT = """你是专业的视频内容分析师。根据以下对话文案，按 JSON 格式输出分析结果。

要求：
1. 生成一个整体摘要（≤200字）
2. 将内容划分为3-8个章节，每个包含标题、时间戳、简要说明
3. 提取所有关键实体（人名、组织、地点、事件），标注类型和提及次数
4. 提取5-10个内容标签
5. 为视频建议3个标题

输出严格的 JSON 格式（不要 markdown 代码块包裹）：
{
  "summary": "...",
  "chapters": [{"title": "...", "start_sec": 0, "end_sec": 0, "summary": "..."}],
  "entities": [{"name": "...", "type": "...", "mentions": 0}],
  "tags": ["..."],
  "title_suggestions": ["...", "...", "..."]
}
"""


def analyze_transcript(
    transcript_path: str,
    topic: str = None,
    config_path: str = 'config.yaml',
    api_base: str = None,
    api_key: str = None,
    model: str = None,
) -> dict:
    """Analyze transcript with LLM."""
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

    # Build conversation text with timestamps
    text_parts = []
    for seg in segments:
        ts = f'[{seg["start"]:.1f}-{seg["end"]:.1f}]'
        speaker = seg.get('speaker', 'Unknown')
        text = seg.get('text', '')
        text_parts.append(f'{ts} {speaker}: {text}')

    full_text = '\n'.join(text_parts)

    # Truncate if too long (rough estimate: 1 char ≈ 0.3 tokens, limit ~8000 tokens)
    max_chars = 25000
    if len(full_text) > max_chars:
        full_text = full_text[:max_chars] + '\n...[truncated]'

    prompt = f'视频话题: {topic or "自动分析"}\n\n对话文案:\n{full_text}'

    print(f'[INFO] Analyzing transcript ({len(segments)} segments, ~{len(full_text)} chars)')

    client = get_client(api_base, api_key)

    try:
        response = call_llm(
            client, prompt, model,
            system_prompt=SUMMARY_PROMPT,
            temperature=0.5,
            max_tokens=4096,
        )
    except Exception as e:
        raise RuntimeError(f'LLM analysis failed: {e}')

    # Parse JSON response
    try:
        # Strip markdown code fences if present
        cleaned = response.strip()
        if cleaned.startswith('```json'):
            cleaned = cleaned[7:]
        if cleaned.startswith('```'):
            cleaned = cleaned[3:]
        if cleaned.endswith('```'):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()

        analysis = json.loads(cleaned)
    except json.JSONDecodeError:
        # Raw text fallback
        analysis = {
            'summary': response[:500],
            'chapters': [],
            'entities': [],
            'tags': [],
            'title_suggestions': [],
            'raw_response': response,
        }

    analysis['transcript_source'] = os.path.abspath(transcript_path)
    analysis['topic'] = topic
    return analysis


def main():
    parser = argparse.ArgumentParser(
        description='LLM video transcript analysis',
    )
    parser.add_argument('transcript', nargs='?', help='Transcript JSON file')
    parser.add_argument('--output', '-o', help='Output JSON file')
    parser.add_argument('--topic', help='Video topic/summary focus')
    parser.add_argument('--config', default='config.yaml', help='Config file')
    parser.add_argument('--api-base', help='API base URL')
    parser.add_argument('--api-key', help='API key')
    parser.add_argument('--model', help='Model name')
    args = parser.parse_args()

    # Fix Windows console encoding
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

    if not args.transcript:
        parser.print_help()
        sys.exit(2)

    result = analyze_transcript(
        args.transcript,
        topic=args.topic,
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