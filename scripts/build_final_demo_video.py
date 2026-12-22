"""
FormPilot Demo Video Production Engine (Phase 16).
Synthesizes SAPI voiceover narration, builds SRT subtitles, stitches full audio timeline,
and transcodes raw Playwright recording to final hackathon submission MP4 video.
Strict Anti-Slop: Zero em dashes across all text, subtitles, and metadata.
"""

import os
import sys
import wave
import struct
import subprocess
from pathlib import Path
import imageio_ffmpeg

try:
    import win32com.client
except ImportError:
    win32com = None

BASE_DIR = Path(__file__).resolve().parent.parent
DEMO_DIR = BASE_DIR / "artifacts" / "demo"
DEMO_DIR.mkdir(parents=True, exist_ok=True)
RAW_DIR = BASE_DIR / "artifacts" / "video_raw"

# Canonical 13 Shot Narration and Timestamps
SHOTS = [
    {
        "num": 1,
        "start": 0.0,
        "end": 10.0,
        "title": "The Problem of Dynamic Forms: Hidden Conditional Inputs",
        "narration": "Standard web agents fail on modern web forms because inputs are frequently conditional. In this scholarship application, the required grant code input does not exist in the initial DOM.",
    },
    {
        "num": 2,
        "start": 10.0,
        "end": 24.0,
        "title": "URL and Natural Task Entry (Zero Template Dependency)",
        "narration": "FormPilot requires only a target URL and a natural language instruction. No templates or presets are used. The execution context is derived entirely from the prompt and the live page.",
    },
    {
        "num": 3,
        "start": 24.0,
        "end": 36.0,
        "title": "MCP Tool: inspect_form (Initial DOM Structure Extraction)",
        "narration": "FormPilot begins by inspecting the live DOM. It catalogs visible interactive elements: Applicant Name, Institution, and Academic Track, mapping semantic attributes directly from the page.",
    },
    {
        "num": 4,
        "start": 36.0,
        "end": 48.0,
        "title": "Unfulfilled Goal: grant_code Target Missing in Initial DOM",
        "narration": "The task interpreter extracts the entity LAB-992, but field mapping detects that no grant code input is visible. Direct autofill cannot proceed safely without guessing or failing.",
    },
    {
        "num": 5,
        "start": 48.0,
        "end": 62.0,
        "title": "Active State-Effect Discovery: Safe Probe Generation",
        "narration": "Instead of hallucinating or halting, FormPilot activates Active State-Effect Discovery. It identifies the Academic Track selector as a candidate trigger and dispatches an atomic, non-destructive probe.",
    },
    {
        "num": 6,
        "start": 62.0,
        "end": 76.0,
        "title": "Observed State Delta: Dynamic Field #grant_code Revealed",
        "narration": "Selecting Postdoctoral Research mutates the DOM. FormPilot captures the state delta: a new required input for Grant Code has appeared on the page.",
    },
    {
        "num": 7,
        "start": 76.0,
        "end": 88.0,
        "title": "Causal Graph Update: Verified State Effect Confirmed",
        "narration": "The agent verifies the state effect and records the causal edge in its behavioral graph. The dependency was discovered empirically through interaction, not hardcoded rules.",
    },
    {
        "num": 8,
        "start": 88.0,
        "end": 102.0,
        "title": "Execution Phase: Dynamic Re-plan and Native DOM Dispatch",
        "narration": "With the schema expanded, FormPilot replans execution. It populates all four inputs using native element dispatches, verifying the value of each field directly in the browser DOM.",
    },
    {
        "num": 9,
        "start": 102.0,
        "end": 114.0,
        "title": "MCP Tool: validate_form (Zero Validation Errors)",
        "narration": "Before touching submission controls, FormPilot executes comprehensive client-side validation. All constraints are verified: zero missing fields, zero syntax rejections.",
    },
    {
        "num": 10,
        "start": 114.0,
        "end": 126.0,
        "title": "Safety Governance: Pre-Submission Human Confirmation Gate",
        "narration": "FormPilot enforces human-in-the-loop governance. It halts at a pre-submission review gate, presenting the discovered dependency and filled values for user confirmation.",
    },
    {
        "num": 11,
        "start": 126.0,
        "end": 138.0,
        "title": "Form Submitted: Affirmative Success Banner Observed",
        "narration": "Upon user confirmation, FormPilot submits the form. The live viewport displays the affirmative success banner, and the completion modal summarizes the full workflow.",
    },
    {
        "num": 12,
        "start": 138.0,
        "end": 150.0,
        "title": "Alexa+ Simulated Conversational Integration",
        "narration": "FormPilot integrates with conversational assistants like Alexa+. A single voice request triggers the autonomous discovery loop, executing complex dynamic web interactions behind the scenes.",
    },
    {
        "num": 13,
        "start": 150.0,
        "end": 160.0,
        "title": "Production Architecture: MCP 2025-11-25 and 100% Benchmark Completion",
        "narration": "FormPilot provides twelve canonical tools over Streamable HTTP MCP, achieving 100% completion across 150 dynamic benchmark trials. Turning unpredictable web forms into deterministic automation.",
    },
]


def format_srt_time(seconds: float) -> str:
    """Formats float seconds into SRT timestamp string HH:MM:SS,mmm."""
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int(round((seconds - int(seconds)) * 1000))
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def generate_subtitles_srt(output_path: Path):
    """Generates the official .srt subtitle file for all 13 shots."""
    lines = []
    for i, shot in enumerate(SHOTS, 1):
        start_str = format_srt_time(shot["start"])
        end_str = format_srt_time(shot["end"] - 0.2)
        lines.append(str(i))
        lines.append(f"{start_str} --> {end_str}")
        lines.append(f"[{shot['title']}]")
        lines.append(shot["narration"])
        lines.append("")

    content = "\n".join(lines)
    # Strict anti-slop verification: ensure no em dash exists
    assert "\u2014" not in content, "Em dash detected in subtitles!"
    output_path.write_text(content, encoding="utf-8")
    print(f"[SUBTITLES] Generated: {output_path} ({len(SHOTS)} cues)")


def synthesize_shot_audio_sapi(text: str, out_wav: Path):
    """Synthesizes text to WAV using Windows SAPI SpVoice."""
    speaker = win32com.client.Dispatch("SAPI.SpVoice")
    stream = win32com.client.Dispatch("SAPI.SpFileStream")
    # 3 = SSFMCreateForWrite
    stream.Open(str(out_wav), 3)
    speaker.AudioOutputStream = stream
    speaker.Speak(text)
    stream.Close()


def build_full_audio_track(total_duration_sec: float = 160.0) -> Path:
    """Synthesizes per-shot audio and stitches into a single 160-second WAV file."""
    temp_dir = DEMO_DIR / "temp_audio"
    temp_dir.mkdir(parents=True, exist_ok=True)

    shot_wavs = []
    sample_rate = 22050
    channels = 1
    sample_width = 2

    for shot in SHOTS:
        shot_wav = temp_dir / f"shot_{shot['num']:02d}.wav"
        print(f"Synthesizing shot {shot['num']} narration audio...")
        synthesize_shot_audio_sapi(shot["narration"], shot_wav)
        shot_wavs.append((shot["start"], shot_wav))

    # Read reference format from first generated clip
    with wave.open(str(shot_wavs[0][1]), "rb") as ref:
        sample_rate = ref.getframerate()
        channels = ref.getnchannels()
        sample_width = ref.getsampwidth()

    total_frames = int(total_duration_sec * sample_rate)
    combined_audio = bytearray(total_frames * channels * sample_width)

    for start_sec, wav_path in shot_wavs:
        with wave.open(str(wav_path), "rb") as w:
            data = w.readframes(w.getnframes())
            start_frame = int(start_sec * sample_rate)
            start_byte = start_frame * channels * sample_width
            end_byte = min(start_byte + len(data), len(combined_audio))
            combined_audio[start_byte:end_byte] = data[:end_byte - start_byte]

    full_wav_path = DEMO_DIR / "narration_full_160s.wav"
    with wave.open(str(full_wav_path), "wb") as out_w:
        out_w.setnchannels(channels)
        out_w.setsampwidth(sample_width)
        out_w.setframerate(sample_rate)
        out_w.writeframes(combined_audio)

    print(f"[AUDIO] Built full timeline audio track: {full_wav_path} ({total_duration_sec}s)")
    return full_wav_path


def transcode_final_video(raw_video_path: Path, audio_path: Path, srt_path: Path):
    """Transcodes the raw Playwright recording to final H.264 MP4 with narration."""
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    out_mp4 = DEMO_DIR / "formpilot_final_demo.mp4"
    out_voice_mp4 = DEMO_DIR / "formpilot_final_demo_with_voice.mp4"

    cmd = [
        ffmpeg_exe,
        "-y",
        "-i", str(raw_video_path),
        "-i", str(audio_path),
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "20",
        "-c:a", "aac",
        "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        "-t", "160.0",
        "-movflags", "+faststart",
        str(out_mp4),
    ]

    print(f"[FFMPEG] Encoding final production video...")
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"FFmpeg error:\n{res.stderr}")
        sys.exit(1)

    # Create companion alias
    import shutil
    shutil.copyfile(str(out_mp4), str(out_voice_mp4))

    print(f"\n[SUCCESS] Final Hackathon Demo Video Created:")
    print(f"  Primary Video: {out_mp4.resolve()} ({out_mp4.stat().st_size / (1024*1024):.2f} MB)")
    print(f"  Voice Companion: {out_voice_mp4.resolve()}")
    print(f"  Subtitles: {srt_path.resolve()}")


def main():
    srt_path = DEMO_DIR / "formpilot_final_demo_subtitles.srt"
    generate_subtitles_srt(srt_path)

    # Locate newest raw webm recording
    raw_recordings = sorted(RAW_DIR.glob("*.webm"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not raw_recordings:
        print(f"Error: No raw recordings found in {RAW_DIR}. Run record_final_demo.py first.")
        sys.exit(1)

    newest_raw = raw_recordings[0]
    print(f"Using raw recording: {newest_raw}")

    audio_path = build_full_audio_track(160.0)
    transcode_final_video(newest_raw, audio_path, srt_path)


if __name__ == "__main__":
    main()
