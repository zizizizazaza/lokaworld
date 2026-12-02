"""
video_audio.py — BGM sourcing, procedural micro-SFX synthesis, and FFmpeg audio
mastering for LokaWorld explainer videos.

Inspired by huashu-motion's music-v1 + sound.js & arthurkatcher/explainer-video's
NumPy synth:
  1. Downloads & caches MIT-licensed BGM tracks from alchaincyf/huashu-motion
     `music-v1` release (auto-matched to theme/tone), with a clean procedural
     NumPy ambient chord fallback if offline.
  2. Synthesizes subtle scene-transition micro-SFX (soft whoosh, stat ping,
     highlighter sweep, chart pop) aligned to exact scene `start_s` timestamps.
  3. Mixes narration + ducked BGM + micro-SFX into a clean 48kHz stereo master
     WAV via FFmpeg.
"""

from __future__ import annotations

import logging
import math
import subprocess
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

logger = logging.getLogger(__name__)

_BGM_BASE_URL = "https://github.com/alchaincyf/huashu-motion/releases/download/music-v1"
_BGM_CACHE_DIR = Path(__file__).resolve().parent / "_video_bgm_cache"

THEME_BGM_MAP: Dict[str, str] = {
    "editorial_paper": "gentle-story.mp3",
    "obsidian_gold": "warm-luminance.mp3",
    "slate_teal": "calm-tech.mp3",
    "forest_ledger": "focus-minimal.mp3",
    "cobalt_brief": "forward-drive.mp3",
}


def get_bgm_track(theme: str, work_dir: Path) -> Path:
    """Return a local BGM file (cached MIT MP3 from huashu-motion or procedural WAV)."""
    fname = THEME_BGM_MAP.get(str(theme or "").strip().lower(), "focus-minimal.mp3")
    try:
        _BGM_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cached = _BGM_CACHE_DIR / fname
        if cached.exists() and cached.stat().st_size > 20_000:
            return cached
        r = requests.get(
            f"{_BGM_BASE_URL}/{fname}",
            headers={"User-Agent": "LokaWorldVideoBot/2.0"},
            timeout=15,
        )
        if r.status_code == 200 and len(r.content) > 20_000:
            cached.write_bytes(r.content)
            return cached
    except Exception as e:
        logger.debug(f"video_audio: BGM download skipped ({fname}): {e}")

    # Offline / fallback: clean procedural warm ambient pad WAV
    fallback = work_dir / "procedural_bgm.wav"
    _synthesize_ambient_bgm(fallback, duration_s=40.0)
    return fallback


def _write_wav_mono_or_stereo(path: Path, samples, sr: int = 48000) -> None:
    import numpy as np

    arr = np.asarray(samples, dtype=np.float32)
    arr = np.clip(arr, -0.98, 0.98)
    pcm = (arr * 32767.0).astype(np.int16)
    nch = 2 if pcm.ndim == 2 and pcm.shape[1] == 2 else 1
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(nch)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def _synthesize_ambient_bgm(out_wav: Path, duration_s: float = 40.0, sr: int = 48000) -> None:
    """Warm, unobtrusive documentary ambient chord progression (pure NumPy)."""
    import numpy as np

    n = int(duration_s * sr)
    t = np.linspace(0.0, duration_s, n, endpoint=False, dtype=np.float32)
    # 4-bar calm minor9 / major7 documentary progression (8s per chord)
    chords = [
        (130.81, 196.00, 246.94, 293.66),  # Cmaj9
        (110.00, 164.81, 220.00, 261.63),  # Am7
        (174.61, 220.00, 261.63, 329.63),  # Fmaj7
        (146.83, 220.00, 261.63, 329.63),  # Dm9
    ]
    sig = np.zeros(n, dtype=np.float32)
    bar_s = 8.0
    for idx in range(int(math.ceil(duration_s / bar_s))):
        s0 = int(idx * bar_s * sr)
        s1 = min(n, int((idx + 1) * bar_s * sr))
        if s0 >= s1:
            break
        lt = t[s0:s1] - idx * bar_s
        bar_len = (s1 - s0) / sr
        env = np.minimum(1.0, lt / 1.2) * np.minimum(1.0, np.maximum(0.0, (bar_len - lt) / 1.4))
        pad = np.zeros(s1 - s0, dtype=np.float32)
        for fi, freq in enumerate(chords[idx % len(chords)]):
            amp = 0.22 / (1.0 + 0.3 * fi)
            pad += amp * np.sin(2.0 * np.pi * freq * lt + fi * 0.4)
            pad += (amp * 0.25) * np.sin(2.0 * np.pi * (freq * 2.0) * lt)
        # Subtle 108 BPM rhythmic pulse
        pulse = 0.88 + 0.12 * np.sin(2.0 * np.pi * (108.0 / 60.0) * lt)
        sig[s0:s1] += pad * env * pulse

    # Stereo subtle width
    left = sig * 0.45
    right = np.roll(sig, 180) * 0.45
    stereo = np.stack([left, right], axis=1)
    _write_wav_mono_or_stereo(out_wav, stereo, sr=sr)


def synthesize_sfx_track(
    scenes: List[Dict[str, Any]],
    total_duration_s: float,
    out_wav: Path,
    sr: int = 48000,
) -> Path:
    """Build a synchronized stereo SFX track with subtle editorial transition & cue hits."""
    import numpy as np

    n = max(sr, int(math.ceil(total_duration_s * sr)))
    buf = np.zeros((n, 2), dtype=np.float32)
    rng = np.random.default_rng(42)

    def _add(start_s: float, mono: np.ndarray, pan: float = 0.0, gain: float = 0.32):
        idx0 = int(max(0.0, start_s) * sr)
        idx1 = min(n, idx0 + len(mono))
        if idx0 >= idx1:
            return
        seg = mono[: idx1 - idx0] * gain
        l_g = math.sqrt(0.5 * (1.0 - pan))
        r_g = math.sqrt(0.5 * (1.0 + pan))
        buf[idx0:idx1, 0] += seg * l_g
        buf[idx0:idx1, 1] += seg * r_g

    def _whoosh(dur: float = 0.28) -> np.ndarray:
        m = int(dur * sr)
        tt = np.linspace(0.0, dur, m, endpoint=False, dtype=np.float32)
        noise = rng.normal(0.0, 1.0, m).astype(np.float32)
        # Simple low-pass moving average for airy whoosh
        k = 28
        smooth = np.convolve(noise, np.ones(k, dtype=np.float32) / k, mode="same")
        env = np.sin(np.pi * tt / dur) ** 2
        tone = 0.25 * np.sin(2.0 * np.pi * (140.0 + 220.0 * (tt / dur)) * tt)
        return (smooth * 0.9 + tone) * env

    def _soft_pop(freq: float = 520.0, dur: float = 0.14) -> np.ndarray:
        m = int(dur * sr)
        tt = np.linspace(0.0, dur, m, endpoint=False, dtype=np.float32)
        env = np.exp(-tt * 28.0) * np.minimum(1.0, tt / 0.008)
        f = freq * (1.0 + 0.35 * np.exp(-tt * 40.0))
        return np.sin(2.0 * np.pi * f * tt) * env

    def _marker_sweep(dur: float = 0.42) -> np.ndarray:
        m = int(dur * sr)
        tt = np.linspace(0.0, dur, m, endpoint=False, dtype=np.float32)
        noise = rng.normal(0.0, 1.0, m).astype(np.float32)
        k = 14
        smooth = np.convolve(noise, np.ones(k, dtype=np.float32) / k, mode="same")
        env = np.sin(np.pi * tt / dur) ** 1.4
        return smooth * env * 0.55

    for idx, sc in enumerate(scenes or []):
        t0 = float(sc.get("start_s") or 0.0)
        stype = str(sc.get("type") or "")
        if idx > 0:
            _add(max(0.0, t0 - 0.06), _whoosh(0.26), pan=-0.15 if idx % 2 else 0.15, gain=0.28)
        if stype == "hero_stat":
            _add(t0 + 0.18, _soft_pop(587.33, 0.18), gain=0.22)
        elif stype == "evidence":
            _add(t0 + 0.52, _marker_sweep(0.45), gain=0.22)
        elif stype in ("chart", "compare"):
            _add(t0 + 0.26, _soft_pop(440.0, 0.13), pan=-0.1, gain=0.18)
            _add(t0 + 0.44, _soft_pop(554.37, 0.13), pan=0.1, gain=0.16)
        elif stype == "prop_spotlight":
            _add(t0 + 0.20, _soft_pop(659.25, 0.16), gain=0.20)

    _write_wav_mono_or_stereo(out_wav, buf, sr=sr)
    return out_wav


def mix_master_audio(
    narration_wav: Path,
    scenes: List[Dict[str, Any]],
    total_duration_s: float,
    theme: str,
    work_dir: Path,
) -> Path:
    """
    Combine voiceover narration + subtle ducked BGM + editorial micro-SFX
    into a single 48kHz stereo master WAV. Falls back to narration_wav on any error.
    """
    try:
        bgm_path = get_bgm_track(theme, work_dir)
        sfx_wav = synthesize_sfx_track(scenes, total_duration_s, work_dir / "sfx.wav")
        master_out = work_dir / "master_mix.wav"
        fade_out_start = max(0.5, total_duration_s - 2.2)

        filter_complex = (
            f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{total_duration_s:.3f},"
            f"asetpts=PTS-STARTPTS,afade=t=in:st=0:d=1.2,"
            f"afade=t=out:st={fade_out_start:.3f}:d=2.2,volume=0.13[bgm];"
            f"[2:a]atrim=0:{total_duration_s:.3f},asetpts=PTS-STARTPTS,volume=0.30[sfx];"
            f"[0:a]volume=1.05[vo];"
            f"[vo][bgm][sfx]amix=inputs=3:duration=first:dropout_transition=0:normalize=0,"
            f"alimiter=limit=0.95[out]"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(narration_wav),
                "-i", str(bgm_path),
                "-i", str(sfx_wav),
                "-filter_complex", filter_complex,
                "-map", "[out]",
                "-ar", "48000", "-ac", "2",
                str(master_out),
            ],
            check=True,
        )
        if master_out.exists() and master_out.stat().st_size > 4000:
            return master_out
    except Exception as e:
        logger.warning(f"video_audio: master mix failed, falling back to voiceover only: {e}")
    return narration_wav
