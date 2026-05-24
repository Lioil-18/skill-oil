# -*- coding: utf-8 -*-
"""
ffprobe_reader.py — 视频参数读取与对比

单文件模式:
    python ffprobe_reader.py input.mp4                     → JSON dict
    python ffprobe_reader.py input.mp4 --output params.json → 写入文件

批量模式:
    python ffprobe_reader.py --batch files.txt              → 对比矩阵 JSON

Python path 要求: Python 3.10-3.12, 标准库 only (无额外依赖)
"""

import json
import subprocess
import sys
import os
import argparse
from datetime import datetime
from fractions import Fraction


def run_ffprobe(filepath: str) -> dict:
    """调用 ffprobe 获取原始 JSON 数据。读取失败时抛 RuntimeError。"""
    if not os.path.isfile(filepath):
        raise FileNotFoundError(f"文件不存在: {filepath}")

    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_streams",
        "-show_format",
        filepath,
    ]
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", timeout=30
        )
    except FileNotFoundError:
        raise RuntimeError("[ERROR] ffprobe 未找到。请安装 FFmpeg Full Build: https://www.gyan.dev/ffmpeg/builds/")
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"[ERROR] ffprobe 超时 (30s): {filepath}")

    if result.returncode != 0:
        raise RuntimeError(f"[ERROR] ffprobe 执行失败:\n{result.stderr.strip()}")

    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"[ERROR] ffprobe 输出 JSON 解析失败: {e}")


def parse_frame_rate(rate_str: str) -> float:
    """将 '30000/1001' → 29.97，纯数字保持不变。解析失败返回 0.0。"""
    if not rate_str:
        return 0.0
    try:
        return float(Fraction(rate_str))
    except (ValueError, ZeroDivisionError):
        try:
            return float(rate_str)
        except ValueError:
            return 0.0


def extract_params(raw: dict) -> dict:
    """
    从 ffprobe JSON 提取标准化视频参数。

    返回 dict:
      path, codec_name, width, height, fps, pix_fmt, duration,
      bit_rate, sample_rate, channels, nb_streams, has_audio,
      audio_codec, format_name, file_size
    """
    streams = raw.get("streams", [])
    fmt = raw.get("format", {})

    video_stream = None
    audio_stream = None
    for s in streams:
        if s.get("codec_type") == "video" and video_stream is None:
            video_stream = s
        elif s.get("codec_type") == "audio" and audio_stream is None:
            audio_stream = s

    params = {
        "path": None,
        "codec_name": None,
        "width": None,
        "height": None,
        "fps": 0.0,
        "pix_fmt": None,
        "duration": 0.0,
        "bit_rate": 0,
        "sample_rate": 0,
        "channels": 0,
        "nb_streams": len(streams),
        "has_audio": False,
        "audio_codec": None,
        "format_name": None,
        "file_size": 0,
        "created_time": None,
    }

    if video_stream:
        params["codec_name"] = video_stream.get("codec_name")
        params["width"] = video_stream.get("width")
        params["height"] = video_stream.get("height")
        params["pix_fmt"] = video_stream.get("pix_fmt")
        params["fps"] = round(
            parse_frame_rate(video_stream.get("r_frame_rate", "")), 2
        )

    if audio_stream:
        params["has_audio"] = True
        params["audio_codec"] = audio_stream.get("codec_name")
        params["sample_rate"] = int(audio_stream.get("sample_rate", 0))
        params["channels"] = int(audio_stream.get("channels", 0))

    if fmt:
        d = fmt.get("duration")
        params["duration"] = float(d) if d else 0.0
        b = fmt.get("bit_rate")
        params["bit_rate"] = int(b) if b else 0
        params["format_name"] = fmt.get("format_name")
        params["file_size"] = int(fmt.get("size", 0))

    return params


def _extract_creation_time(raw: dict) -> str | None:
    """Extract internal creation/encoding time from ffprobe JSON tags.
    
    Priority: video stream creation_time > format creation_time > format date
              > format com.apple.quicktime.creationdate > format encoded_date
    Returns ISO-format string or None.
    """
    def _try_tags(*tag_names):
        for tag in tag_names:
            for container in candidates:
                t = container.get('tags', {})
                val = t.get(tag)
                if val:
                    return val
        return None

    streams = raw.get('streams', [])
    fmt = raw.get('format', {})
    # Priority: video stream first, then format
    candidates = [s for s in streams if s.get('codec_type') == 'video'] + [fmt]

    val = _try_tags('creation_time', 'date', 'com.apple.quicktime.creationdate', 'encoded_date')
    if val:
        # Normalize to ISO format
        try:
            # Handle "2024-01-15T10:30:00.000000Z" and "2024-01-15 10:30:00"
            val = val.replace('Z', '+00:00')
            from datetime import datetime as dt
            # Try parsing common formats
            for fmt_str in (
                '%Y-%m-%dT%H:%M:%S.%f%z',
                '%Y-%m-%dT%H:%M:%S%z',
                '%Y-%m-%dT%H:%M:%S.%f',
                '%Y-%m-%dT%H:%M:%S',
                '%Y-%m-%d %H:%M:%S',
            ):
                try:
                    parsed = dt.strptime(val, fmt_str)
                    return parsed.isoformat()
                except ValueError:
                    continue
        except Exception:
            pass
        return val  # Return as-is if parsing fails
def check_concat_compatible(params_list: list) -> dict:
    """
    判断多个视频是否满足 concat demuxer 无损拼接的六项条件：
      codec_name, width, height, fps, pix_fmt, sample_rate, channels

    返回:
      compatible (bool), issues (list of differing fields)
    """
    if len(params_list) < 2:
        return {"compatible": True, "issues": []}

    keys = ["codec_name", "width", "height", "fps", "pix_fmt", "sample_rate", "channels"]
    ref = params_list[0]
    issues = []

    for key in keys:
        ref_val = ref.get(key)
        for i, p in enumerate(params_list[1:], start=2):
            if p.get(key) != ref_val:
                if key not in issues:
                    issues.append(key)
                break

    return {"compatible": len(issues) == 0, "issues": issues}


def read_file_list(filepath: str) -> list:
    """读取文件列表（每行一个路径），跳过空行和 # 注释行。"""
    paths = []
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                paths.append(stripped)
    return paths


def scan_mp4_files(directory: str) -> list:
    """扫描目录下所有 .mp4 文件，按文件名排序返回绝对路径列表。"""
    mp4_files = []
    for f in sorted(os.listdir(directory)):
        if f.lower().endswith(".mp4"):
            mp4_files.append(os.path.abspath(os.path.join(directory, f)))
    return mp4_files


def main():
    parser = argparse.ArgumentParser(
        description="ffprobe_reader — 视频参数读取与批量对比",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python ffprobe_reader.py video.mp4
  python ffprobe_reader.py video.mp4 --output params.json
  python ffprobe_reader.py --batch files.txt
  python ffprobe_reader.py --scan ./videos/
  python ffprobe_reader.py --batch files.txt --check-concat
        """,
    )
    parser.add_argument("input", nargs="?", help="单个视频文件路径")
    parser.add_argument("--output", "-o", help="JSON 输出文件路径 (默认输出到 stdout)")
    parser.add_argument("--batch", help="批量模式：每行一个文件路径的列表文件")
    parser.add_argument("--scan", help="扫描目录下所有 .mp4 文件")
    parser.add_argument("--check-concat", action="store_true", help="额外输出 concat 兼容性判定")
    args = parser.parse_args()

    paths = []
    if args.input:
        paths = [os.path.abspath(args.input)]
    elif args.batch:
        paths = [os.path.abspath(p) for p in read_file_list(args.batch)]
    elif args.scan:
        paths = scan_mp4_files(args.scan)

    if not paths:
        parser.print_help()
        sys.exit(2)

    # 逐个读取参数
    results = []
    for p in paths:
        try:
            raw = run_ffprobe(p)
            params = extract_params(raw)
            params["path"] = os.path.abspath(p)
            # 优先使用视频内部元数据中的创建时间
            internal_ct = _extract_creation_time(raw)
            if internal_ct:
                params["created_time"] = internal_ct
            else:
                # 回退到文件系统时间戳
                try:
                    st = os.stat(p)
                    params["created_time"] = datetime.fromtimestamp(st.st_ctime).isoformat()
                except Exception:
                    pass
            results.append(params)
        except Exception as e:
            print(f"[WARN]  跳过 {p}: {e}", file=sys.stderr)
            # 错误也不中断，继续处理下一个
            continue

    if not results:
        print("[ERROR] 没有成功读取任何视频的参数", file=sys.stderr)
        sys.exit(1)

    # 构建输出
    if len(results) == 1:
        output = results[0]
    else:
        concat = check_concat_compatible(results) if args.check_concat else None
        output = {
            "total": len(results),
            "files": results,
        }
        if concat:
            output["concat"] = concat

    json_str = json.dumps(output, ensure_ascii=False, indent=2)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(json_str + "\n")
        print(f"[OK]  参数已写入: {args.output}")
    else:
        print(json_str)

    # 检查是否全部兼容
    if args.check_concat and not concat.get("compatible"):
        print(
            f"[WARN]  concat 不兼容 — 差异项: {', '.join(concat.get('issues', []))}",
            file=sys.stderr,
        )


if __name__ == "__main__":
    main()