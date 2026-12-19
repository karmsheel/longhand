"""Add bold, mobile-readable subtitles and light ambient background music to docs/demo-walkthrough.mp4.

Zero external dependencies beyond Pillow (PIL) and ffmpeg on PATH.
Synthesizes a warm, subtle Rhodes/ambient pad progression (Cmaj9 -> Am9 -> Fmaj9 -> G6)
with gentle stereo width, lowpass filtering, and fade-in/out, plus crisp bold rounded
subtitle cards timed to every scene in demo-walkthrough.mp4.
"""
from __future__ import annotations

import math
import os
import shutil
import struct
import subprocess
import tempfile
import wave

from PIL import Image, ImageDraw, ImageFont

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIDEO_PATH = os.path.join(REPO, "docs", "demo-walkthrough.mp4")
CHECK_DIR = os.path.join(REPO, "runs", "video_check")

W, H = 1920, 1080
DURATION = 41.40
SR = 44100

# (start_s, end_s, accent_hex, text)
SUBTITLES = [
    (0.25, 3.85, "#34D399", "Feed 8 months of coding-agent logs into ONE SubQ Savant call."),
    (4.10, 8.10, "#3B82F6", "Longhand reads 1.2M tokens across 4 agents — 34/34 quotes verified."),
    (8.15, 12.00, "#3B82F6", "Same prompt, same model: Full 1.2M context vs. BM25 retrieval."),
    (12.05, 15.95, "#F59E0B", "BM25 RAG (10K tokens) misses 3 of 5 recurring friction loops."),
    (16.00, 20.10, "#34D399", "Full Context (1.2M tokens) catches all 5 loops — only 16s slower."),
    (20.15, 24.30, "#3B82F6", "Every pattern links back to real mistakes repeated across months."),
    (24.35, 30.15, "#34D399", "Click any receipt to inspect the exact verbatim lines on disk."),
    (30.20, 37.30, "#3B82F6", "Copy a drop-in AGENTS.md patch backed by verified session IDs."),
    (37.45, 41.20, "#34D399", "Explore the live report at karmsheel.github.io/longhand"),
]


def _hex_rgba(h: str, a: int = 255) -> tuple[int, int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def make_subtitle_png(text: str, accent: str, out_path: str) -> None:
    """Render a crisp 1920x1080 transparent overlay with a bold bottom subtitle bar."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    font_path = r"C:\Windows\Fonts\segoeuib.ttf"
    if not os.path.exists(font_path):
        font_path = r"C:\Windows\Fonts\arialbd.ttf"
    font = ImageFont.truetype(font_path, 38)

    # Full-width clean footer scrim covering the original 50px bar (92px tall) so text never collides
    bar_h = 96
    bar_y0 = H - bar_h
    draw.rectangle([0, bar_y0, W, H], fill=(15, 23, 42, 244))
    draw.line([(0, bar_y0), (W, bar_y0)], fill=(148, 163, 184, 70), width=2)

    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]

    # Centered pill highlight inside the clean dark bar
    pad_x = 34
    pill_w = tw + pad_x * 2 + 18
    pill_h = 68
    px0 = (W - pill_w) // 2
    py0 = bar_y0 + (bar_h - pill_h) // 2
    draw.rounded_rectangle(
        [px0, py0, px0 + pill_w, py0 + pill_h],
        radius=14,
        fill=(26, 37, 62, 255),
        outline=(148, 163, 184, 65),
        width=2,
    )
    # Crisp accent indicator dot/bar on left of pill
    draw.rounded_rectangle(
        [px0 + 14, py0 + 16, px0 + 22, py0 + pill_h - 16],
        radius=4,
        fill=_hex_rgba(accent, 255),
    )

    tx = px0 + 36
    ty = py0 + (pill_h - th) // 2 - bbox[1]
    draw.text((tx, ty + 2), text, font=font, fill=(0, 0, 0, 140))
    draw.text((tx, ty), text, font=font, fill=(248, 250, 252, 255))

    img.save(out_path, "PNG")


def synthesize_ambient_music(wav_path: str, duration: float = DURATION) -> None:
    """Synthesize a calm, warm Rhodes-pad + soft chime ambient bed in stereo WAV."""
    n_samples = int(duration * SR)
    # Progression in C major / A minor pentatonic: Cmaj9 -> Am9 -> Fmaj9 -> G6sus4
    chords = [
        [130.81, 196.00, 246.94, 293.66, 329.63],  # Cmaj9 (C3 G3 B3 D4 E4)
        [110.00, 164.81, 220.00, 246.94, 329.63],  # Am9   (A2 E3 A3 B3 E4)
        [174.61, 220.00, 261.63, 329.63, 392.00],  # Fmaj9 (F3 A3 C4 E4 G4)
        [196.00, 246.94, 293.66, 329.63, 392.00],  # G6    (G3 B3 D4 E4 G4)
    ]
    # Gentle soft bell-pluck motif notes (Hz) triggered every 1.0s
    melody = [
        523.25, 0, 659.25, 587.33,
        493.88, 0, 523.25, 440.00,
        523.25, 0, 659.25, 783.99,
        659.25, 0, 587.33, 523.25,
    ]
    chord_len = 4.0  # seconds per chord
    note_len = 1.0

    buf = bytearray(n_samples * 4)  # 16-bit stereo
    two_pi = 2.0 * math.pi

    for i in range(n_samples):
        t = i / SR
        c_idx = int(t / chord_len) % len(chords)
        ct = t % chord_len
        # Smooth attack and gentle sustain envelope per chord
        env = min(1.0, ct / 0.45) * (0.68 + 0.32 * math.exp(-ct * 0.42))
        if ct > chord_len - 0.35:
            env *= max(0.0, (chord_len - ct) / 0.35)

        l_val = 0.0
        r_val = 0.0
        freqs = chords[c_idx]
        for k, f in enumerate(freqs):
            # Subtle stereo detune & warm fundamental + soft 2nd harmonic
            det = 0.35 if (k % 2 == 0) else -0.35
            amp = 0.16 if k == 0 else 0.095
            ph_l = two_pi * (f + det) * t
            ph_r = two_pi * (f - det) * t
            l_val += amp * (math.sin(ph_l) + 0.18 * math.sin(2.0 * ph_l))
            r_val += amp * (math.sin(ph_r) + 0.18 * math.sin(2.0 * ph_r))

        l_val *= env
        r_val *= env

        # Soft Rhodes-style plucked note on gentle 1s grid
        m_idx = int(t / note_len) % len(melody)
        mf = melody[m_idx]
        if mf > 0:
            mt = t % note_len
            menv = min(1.0, mt / 0.025) * math.exp(-mt * 2.8)
            pan = 0.55 if (m_idx % 2 == 0) else 0.45
            tone = 0.12 * menv * (math.sin(two_pi * mf * t) + 0.12 * math.sin(two_pi * 2.0 * mf * t))
            l_val += tone * pan
            r_val += tone * (1.0 - pan)

        # Gentle breathing low-frequency modulation
        lfo = 0.92 + 0.08 * math.sin(two_pi * 0.18 * t)
        l_s = max(-0.95, min(0.95, l_val * lfo))
        r_s = max(-0.95, min(0.95, r_val * lfo))
        struct.pack_into("<hh", buf, i * 4, int(l_s * 28000), int(r_s * 28000))

    with wave.open(wav_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(buf)


def main() -> int:
    if not os.path.exists(VIDEO_PATH):
        raise FileNotFoundError(VIDEO_PATH)

    with tempfile.TemporaryDirectory(prefix="lh_polish_") as td:
        wav_path = os.path.join(td, "bg.wav")
        print("[polish] synthesizing warm ambient audio...")
        synthesize_ambient_music(wav_path, DURATION)

        pngs: list[tuple[float, float, str]] = []
        for idx, (st, en, accent, text) in enumerate(SUBTITLES):
            p = os.path.join(td, f"sub_{idx:02d}.png")
            make_subtitle_png(text, accent, p)
            pngs.append((st, en, p))

        # Copy source video to temp so we can overwrite VIDEO_PATH cleanly
        src_copy = os.path.join(td, "src.mp4")
        shutil.copy2(VIDEO_PATH, src_copy)
        out_tmp = os.path.join(td, "out.mp4")

        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", src_copy, "-i", wav_path]
        for _, _, p in pngs:
            cmd.extend(["-i", p])

        # Chain timed overlays cleanly on [0:v]
        fc_parts = []
        prev = "0:v"
        for idx, (st, en, _) in enumerate(pngs):
            inp = f"{idx + 2}:v"
            nxt = f"v{idx}"
            fc_parts.append(f"[{prev}][{inp}]overlay=0:0:enable='between(t,{st:.2f},{en:.2f})'[{nxt}]")
            prev = nxt

        # Warm ambient audio chain: smooth lowpass, gentle echo, fade in/out, quiet background level
        fc_parts.append(
            "[1:a]lowpass=f=2200,aecho=0.8:0.86:55|85:0.26|0.18,"
            "afade=t=in:st=0:d=1.6,afade=t=out:st=38.2:d=3.2,volume=0.34[aout]"
        )

        cmd.extend([
            "-filter_complex", ";".join(fc_parts),
            "-map", f"[{prev}]",
            "-map", "[aout]",
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "20",
            "-pix_fmt", "yuv420p",
            "-r", "30",
            "-g", "60",
            "-profile:v", "high",
            "-level", "4.1",
            "-c:a", "aac",
            "-b:a", "128k",
            "-ar", "44100",
            "-shortest",
            "-movflags", "+faststart",
            out_tmp,
        ])

        print("[polish] compositing bold subtitles + ambient audio via ffmpeg...")
        subprocess.run(cmd, check=True)
        shutil.move(out_tmp, VIDEO_PATH)

        # Verify with ffprobe and extract 3 check frames
        probe = subprocess.check_output(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "stream=codec_type,codec_name,width,height,sample_rate,channels:format=duration,size",
                "-of", "json", VIDEO_PATH,
            ],
            text=True,
        )
        print("[polish] ffprobe:", probe.strip())

        os.makedirs(CHECK_DIR, exist_ok=True)
        for name, sec in [("sub_06s.png", 6), ("sub_14s.png", 14), ("sub_27s.png", 27), ("sub_34s.png", 34)]:
            out_png = os.path.join(CHECK_DIR, name)
            subprocess.run(
                ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", str(sec), "-i", VIDEO_PATH, "-frames:v", "1", "-q:v", "1", out_png],
                check=True,
            )
            print(f"[polish] wrote {out_png}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
