#!/usr/bin/env python3
"""AGY 공용 영상 물리 검문소 v3 (Exit 0 통과본만 업로드 허용)."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

FRAME_W = 17
FRAME_H = 16
FRAME_BYTES = FRAME_W * FRAME_H
SCAN_FPS = 2
MIN_REPEAT_GAP_FRAMES = 16  # 8초 (2fps 기준)
REPEAT_WIN_FRAMES = 6       # 연속 3초 (2fps 기준)
MAX_BUCKET_ITEMS = 6
MAX_HAMMING_DIST = 5

DEFAULT_MAX_STATIC = {"longform": 9.5, "shorts": 9.5, "lecture": 120.0}
DEFAULT_MAX_STATIC_PCT = {"longform": 20.0, "shorts": 20.0, "lecture": 95.0}
DEFAULT_MIN_BITRATE = {"longform": 2500.0, "shorts": 4000.0, "lecture": 800.0}
SYSTEM_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\malgunbd.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)


def run_cmd(cmd: list[str], timeout_s: int = 180) -> subprocess.CompletedProcess[str]:
    """외부 명령(ffmpeg/ffprobe)을 UTF-8 텍스트로 실행한다."""
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
    )


def find_system_font() -> str | None:
    """Windows·macOS·Linux 공용 타임스탬프 폰트 경로를 찾아 ffmpeg용으로 이스케이프한다."""
    for raw in SYSTEM_FONT_CANDIDATES:
        if Path(raw).exists():
            return raw.replace("\\", "/").replace(":", "\\:")
    return None


def parse_ffprobe_meta(video_path: Path) -> dict[str, Any]:
    """ffprobe로 해상도·비트레이트·길이·A/V 싱크 차이를 실측한다."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(video_path),
    ]
    proc = run_cmd(cmd, timeout_s=45)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe 실패: {proc.stderr.strip()}")
    data = json.loads(proc.stdout or "{}")
    fmt = data.get("format") or {}
    streams = data.get("streams") or []

    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    fmt_dur = float(fmt.get("duration") or 0.0)
    v_dur = float((v_stream or {}).get("duration") or fmt_dur or 0.0)
    a_dur = float((a_stream or {}).get("duration") or fmt_dur or 0.0) if a_stream else 0.0

    v_bit_raw = (v_stream or {}).get("bit_rate") or fmt.get("bit_rate") or 0
    v_kbps = round(float(v_bit_raw) / 1000.0, 1)

    return {
        "duration_sec": round(v_dur or fmt_dur, 3),
        "audio_duration_sec": round(a_dur, 3),
        "av_diff_sec": round(abs(v_dur - a_dur), 4) if a_stream else None,
        "width": int((v_stream or {}).get("width") or 0),
        "height": int((v_stream or {}).get("height") or 0),
        "video_codec": str((v_stream or {}).get("codec_name") or ""),
        "audio_codec": str((a_stream or {}).get("codec_name") or ""),
        "video_bitrate_kbps": v_kbps,
        "file_size_bytes": int(fmt.get("size") or video_path.stat().st_size),
        "has_video": v_stream is not None,
        "has_audio": a_stream is not None,
    }


def measure_lufs_and_black(video_path: Path) -> tuple[float | None, list[dict[str, float]]]:
    """한 번의 ffmpeg 디코드로 통합 음량(LUFS)과 블랙프레임(0.5s+)을 동시 실측한다."""
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-nostats",
        "-i",
        str(video_path),
        "-vf",
        "blackdetect=d=0.5:pix_th=0.10",
        "-af",
        "ebur128",
        "-f",
        "null",
        "-",
    ]
    proc = run_cmd(cmd, timeout_s=240)
    stderr = proc.stderr or ""

    blacks: list[dict[str, float]] = []
    for m in re.finditer(
        r"black_start:([\d.]+)\s+black_end:([\d.]+)\s+black_duration:([\d.]+)",
        stderr,
    ):
        blacks.append(
            {
                "start": round(float(m.group(1)), 2),
                "end": round(float(m.group(2)), 2),
                "duration": round(float(m.group(3)), 2),
            }
        )

    lufs: float | None = None
    lufs_matches = re.findall(r"\bI:\s*([+-]?\d+(?:\.\d+)?)\s*LUFS", stderr)
    if lufs_matches:
        lufs = round(float(lufs_matches[-1]), 2)

    return lufs, blacks


def compute_dhash64(frame: bytes) -> int:
    """17x16 그레이스케일 프레임에서 8x8 가로 차분 64비트 dHash를 계산한다."""
    bits = 0
    for r_idx in range(8):
        row_off = (r_idx * 2) * FRAME_W
        for c_idx in range(8):
            left = frame[row_off + c_idx * 2]
            right = frame[row_off + (c_idx + 1) * 2]
            bits = (bits << 1) | (1 if left > right else 0)
    return bits


def window_similar(hashes: list[int], active_flags: list[bool], idx: int, cand: int) -> bool:
    """두 시점의 연속 3초(6프레임) 활성 본화면 dHash 해밍 거리가 모두 허용치 이하인지 확인한다."""
    if cand < REPEAT_WIN_FRAMES - 1 or idx - cand < MIN_REPEAT_GAP_FRAMES:
        return False
    for k in range(REPEAT_WIN_FRAMES):
        if not active_flags[idx - k] or not active_flags[cand - k]:
            return False
        if (hashes[idx - k] ^ hashes[cand - k]).bit_count() > MAX_HAMMING_DIST:
            return False
    return True


def is_clip_repeat(
    idx: int,
    hashes: list[int],
    active_flags: list[bool],
    band_buckets: list[dict[int, list[int]]],
) -> bool:
    """4개 16비트 LSH 밴드에서 후보를 O(1) 조회해 비연속 클립 재탕 여부를 판별한다."""
    cur_hash = hashes[idx]
    checked: set[int] = set()
    matched = False

    for band in range(4):
        key = (cur_hash >> (band * 16)) & 0xFFFF
        bucket = band_buckets[band].setdefault(key, [])
        for cand in bucket:
            if cand in checked:
                continue
            checked.add(cand)
            if window_similar(hashes, active_flags, idx, cand):
                matched = True
                break
        if len(bucket) < MAX_BUCKET_ITEMS:
            bucket.append(idx)
        if matched:
            break
    return matched


def analyze_motion_and_loops(video_path: Path, duration_sec: float) -> dict[str, Any]:
    """하단 25% 자막 영역을 제외한 본화면 75%를 2fps 스캔해 정지화면과 클립 재탕 비율을 측정한다."""
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video_path),
        "-vf",
        f"fps={SCAN_FPS},crop=iw:ih*0.75:0:0,scale={FRAME_W}:{FRAME_H}:flags=area,format=gray",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdout is not None

    max_frames = max(120, int(duration_sec * SCAN_FPS) + 60)
    hashes: list[int] = []
    active_flags: list[bool] = []
    prev_frame: bytes | None = None
    cur_static_frames = 0
    max_static_frames = 0
    static_frames = 0

    for _ in range(max_frames):
        chunk = proc.stdout.read(FRAME_BYTES)
        if len(chunk) < FRAME_BYTES:
            break
        cur_hash = compute_dhash64(chunk)
        hashes.append(cur_hash)

        if prev_frame is None:
            active_flags.append(True)
        else:
            diff_sum = sum(abs(a - b) for a, b in zip(chunk, prev_frame))
            mad = diff_sum / float(FRAME_BYTES)
            is_static = mad < 1.2
            if is_static:
                static_frames += 1
                cur_static_frames += 1
                if cur_static_frames > max_static_frames:
                    max_static_frames = cur_static_frames
            else:
                cur_static_frames = 0
            active_flags.append(not is_static)
        prev_frame = chunk

    proc.stdout.close()
    stderr_bytes = proc.stderr.read() if proc.stderr else b""
    ret = proc.wait(timeout=30)
    if ret != 0 and not hashes:
        raise RuntimeError(f"프레임 스캔 실패: {stderr_bytes.decode('utf-8', errors='replace')}")

    total_frames = len(hashes)
    band_buckets: list[dict[int, list[int]]] = [{}, {}, {}, {}]
    repeated_frames = 0

    for idx in range(REPEAT_WIN_FRAMES - 1, total_frames):
        if is_clip_repeat(idx, hashes, active_flags, band_buckets):
            repeated_frames += 1

    loop_pct = round((repeated_frames / float(total_frames)) * 100.0, 2) if total_frames else 0.0
    static_pct = round((static_frames / float(total_frames)) * 100.0, 2) if total_frames else 0.0
    return {
        "scan_fps": SCAN_FPS,
        "sampled_frames": total_frames,
        "max_static_sec": round(max_static_frames / float(SCAN_FPS), 1),
        "static_pct": static_pct,
        "repeated_sec": round(repeated_frames / float(SCAN_FPS), 1),
        "loop_pct": loop_pct,
    }


def format_ts(sec: float) -> str:
    """초를 MM:SS 문자열로 변환한다."""
    total = max(0, int(sec))
    mins, secs = divmod(total, 60)
    return f"{mins:02d}\\:{secs:02d}"


def build_contact_sheet(
    video_path: Path,
    duration_sec: float,
    width: int,
    height: int,
    grid_out: Path,
) -> Path:
    """빠른 키프레임 탐색(-ss)으로 16분할(4x4) 검수 연락시트 JPG를 생성한다."""
    grid_out.parent.mkdir(parents=True, exist_ok=True)
    dur = max(1.0, duration_sec)
    is_vertical = height > width
    tile_w = 270 if is_vertical else 480
    tile_h = 480 if is_vertical else 270
    font_escaped = find_system_font()

    cmd: list[str] = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    filter_parts: list[str] = []
    labels: list[str] = []

    for idx in range(16):
        ratio = 0.02 + (0.96 * idx / 15.0)
        ts = round(dur * ratio, 2)
        cmd.extend(["-ss", str(ts), "-i", str(video_path)])

        vf = (
            f"[{idx}:v]scale={tile_w}:{tile_h}:force_original_aspect_ratio=decrease,"
            f"pad={tile_w}:{tile_h}:(ow-iw)/2:(oh-ih)/2:black"
        )
        if font_escaped:
            vf += (
                f",drawtext=fontfile='{font_escaped}':text='{format_ts(ts)}'"
                f":x=10:y=10:fontsize=20:fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=4"
            )
        vf += f"[v{idx}]"
        filter_parts.append(vf)
        labels.append(f"[v{idx}]")

    layout = "|".join(f"{(i % 4) * tile_w}_{(i // 4) * tile_h}" for i in range(16))
    filter_parts.append(f"{''.join(labels)}xstack=inputs=16:layout={layout}[out]")

    cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[out]", "-frames:v", "1", "-q:v", "3", str(grid_out)])
    proc = run_cmd(cmd, timeout_s=90)
    if proc.returncode != 0 or not grid_out.exists():
        raise RuntimeError(f"16분할 시트 생성 실패: {proc.stderr.strip()}")
    return grid_out


def evaluate_gate(
    meta: dict[str, Any],
    lufs: float | None,
    blacks: list[dict[str, float]],
    motion: dict[str, Any],
    args: argparse.Namespace,
    max_static_limit: float,
    max_static_pct_limit: float,
    min_bitrate_limit: float,
) -> list[str]:
    """5중 물리 게이트 실패 사유 목록을 반환한다(빈 리스트면 PASS)."""
    failures: list[str] = []
    if not meta["has_video"] or meta["width"] <= 0 or meta["height"] <= 0:
        failures.append("비디오 스트림 없음 또는 해상도 0")
    if meta["video_bitrate_kbps"] < min_bitrate_limit:
        failures.append(
            f"비디오 비트레이트 미달({meta['video_bitrate_kbps']}kbps < {min_bitrate_limit}kbps)"
        )
    if not meta["has_audio"] or meta["audio_duration_sec"] <= 0:
        failures.append("오디오 스트림 없음")
    elif meta["av_diff_sec"] is not None and meta["av_diff_sec"] > 0.15:
        failures.append(f"A/V 싱크 오차 초과({meta['av_diff_sec']}s > 0.15s)")

    if lufs is None:
        failures.append("오디오 LUFS 측정 실패")
    elif not (args.lufs_min <= lufs <= args.lufs_max):
        failures.append(f"음량 범위 이탈({lufs} LUFS, 허용 {args.lufs_min}~{args.lufs_max})")

    if blacks:
        failures.append(f"0.5초 이상 블랙프레임 감지({len(blacks)}건)")

    if motion["max_static_sec"] > max_static_limit:
        failures.append(
            f"정지화면 방치 초과({motion['max_static_sec']}s > {max_static_limit}s)"
        )
    if motion["static_pct"] >= max_static_pct_limit:
        failures.append(
            f"전체 정지율 초과({motion['static_pct']}% >= {max_static_pct_limit}%)"
        )
    if motion["loop_pct"] > args.max_loop_pct:
        failures.append(
            f"동일 클립 루프 재탕 초과({motion['loop_pct']}% > {args.max_loop_pct}%)"
        )
    return failures


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AGY 공용 영상 5중 물리 검문소 v3")
    parser.add_argument("video_path", help="검수할 영상 파일 경로")
    parser.add_argument(
        "--mode",
        choices=["longform", "shorts", "lecture"],
        default="longform",
        help="영상 유형(lecture는 긴 정지화면 허용)",
    )
    parser.add_argument("--max-static-sec", type=float, default=None, help="연속 정지화면 허용 상한(초)")
    parser.add_argument("--max-static-pct", type=float, default=None, help="전체 정지 프레임 비율 상한(%%)")
    parser.add_argument("--max-loop-pct", type=float, default=1.0, help="동일 클립 재탕 비율 상한(%%)")
    parser.add_argument("--min-bitrate-kbps", type=float, default=None, help="최소 비디오 비트레이트(kbps)")
    parser.add_argument("--lufs-min", type=float, default=-24.0, help="허용 최소 음량(LUFS)")
    parser.add_argument("--lufs-max", type=float, default=-8.0, help="허용 최대 음량(LUFS)")
    parser.add_argument("--grid-out", default="", help="16분할 연락시트 JPG 저장 경로")
    parser.add_argument("--json-out", default="", help="JSON 리포트 저장 경로")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    video_path = Path(args.video_path).resolve()
    if not video_path.exists():
        print(f"[FAIL] 영상 파일 없음: {video_path}", file=sys.stderr)
        return 1

    max_static_limit = (
        args.max_static_sec if args.max_static_sec is not None else DEFAULT_MAX_STATIC[args.mode]
    )
    max_static_pct_limit = (
        args.max_static_pct if args.max_static_pct is not None else DEFAULT_MAX_STATIC_PCT[args.mode]
    )
    min_bitrate_limit = (
        args.min_bitrate_kbps if args.min_bitrate_kbps is not None else DEFAULT_MIN_BITRATE[args.mode]
    )
    grid_out = (
        Path(args.grid_out).resolve()
        if args.grid_out
        else video_path.with_name(f"{video_path.stem}_qa_16grid.jpg")
    )
    json_out = (
        Path(args.json_out).resolve()
        if args.json_out
        else video_path.with_name(f"{video_path.stem}_gate_report.json")
    )

    meta = parse_ffprobe_meta(video_path)
    lufs, blacks = measure_lufs_and_black(video_path)
    motion = analyze_motion_and_loops(video_path, meta["duration_sec"])
    grid_path = build_contact_sheet(
        video_path, meta["duration_sec"], meta["width"], meta["height"], grid_out
    )
    failures = evaluate_gate(
        meta, lufs, blacks, motion, args, max_static_limit, max_static_pct_limit, min_bitrate_limit
    )

    report = {
        "gate_version": "v3",
        "video_path": str(video_path),
        "mode": args.mode,
        "all_pass": len(failures) == 0,
        "failures": failures,
        "meta": meta,
        "audio_lufs": lufs,
        "black_segments": blacks,
        "motion_and_loop": motion,
        "thresholds": {
            "max_static_sec": max_static_limit,
            "max_static_pct": max_static_pct_limit,
            "max_loop_pct": args.max_loop_pct,
            "min_bitrate_kbps": min_bitrate_limit,
            "lufs_range": [args.lufs_min, args.lufs_max],
        },
        "contact_sheet": str(grid_path),
    }

    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    status_tag = "PASS" if report["all_pass"] else "FAIL"
    print(
        f"[{status_tag}] {video_path.name} | {meta['width']}x{meta['height']} "
        f"{meta['duration_sec']}s | {meta['video_bitrate_kbps']}kbps | "
        f"LUFS={lufs} | black={len(blacks)} | static={motion['max_static_sec']}s | "
        f"static_pct={motion['static_pct']}% | loop={motion['loop_pct']}% | grid={grid_path}"
    )
    if failures:
        for reason in failures:
            print(f"  - 사유: {reason}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
