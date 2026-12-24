#!/usr/bin/env python3
"""Generate Sim28 audio master: 《AI模拟10万次未来10年：180种活法谁最先返贫？》
Voice: zh-CN-YunxiNeural +18% (with 3x retry), warm 94 BPM piano/cello BGM (normalize=0, alimiter level=disabled).
Target duration: 115–140s."""
import asyncio
import json
import math
import os
import random
import shutil
import struct
import subprocess
import wave
import edge_tts

OUT_DIR = "/Users/zzz/Downloads/loka-world-x-ops/videos/sim28"
SEG_DIR = os.path.join(OUT_DIR, "tts_segments_v1_cn")
VOICE = "zh-CN-YunxiNeural"
RATE = "+18%"
SR = 44100

# 11 句高密度真数据口播（前 10 秒严格逐字沿用审核通过脚本，100% 源自 sim28_real_data.json）
SEGMENTS = [
    (1, "我们用 AI 模拟了十万次未来十年，把普通人拆成一百八十种活法，跑出了三个反直觉的结果。", 0.16),
    (1, "不用 AI 的白领暴跌三十三名；手里八十万开局踩错两个习惯，十年后居然被负债三万的穷人甩开两百一十五万。", 0.24),
    (2, "规则全透明：职业底盘、AI应对、负债杠杆、结余习惯，四个开关乘出一百八十种人。", 0.18),
    (2, "三轮对照共跑十万八千次，另配三万六千次城际配对，买房首付等额抵消，确保第零个月严格同一起跑线。", 0.22),
    (3, "先看 AI 冲击大洗牌。同样是普通白领，观望不用直接从五十七名跌到九十名，十年少留二十六万；深度用 AI 的反而升二十三名，差出五十六个身位。", 0.20),
    (3, "更扎心的是，盲目追风口烧钱试错，中位数只有七十七万，比观望不动的还少二十三万，焦虑乱买课比不动更亏。", 0.24),
    (4, "再看方差拆解：决定十年财富的，职业底盘占四成六，随机黑天鹅占四成四，结余习惯和 AI 单因子加起来不到一成。", 0.20),
    (4, "但稳赢前五名全部同时锁定了深度用 AI 和技能复投，第一名主业加 AI 副业中位数两百七十六万，零返贫。", 0.22),
    (4, "而全职创业中位数是负两万二，近六成返贫，叠满死穴甚至九成二崩盘；但全社会前百分之一爆发的富豪，百分百都来自创业者。体制内零返贫，但进前百分之十只有零点五。", 0.24),
    (5, "最后看家底和城市双反转。八十万起步进前百分之十概率是寒门的四倍；可一旦踩中高杠杆加月光，超过一半返贫败到负两万五，被用对算法的负债寒门甩开两百一十五万。", 0.20),
    (5, "换城市也一样：一线中位数近二三线两倍，但观望不用 AI 的普通白领撤回二三线，排名反而飙升三十七名。", 0.22),
    (6, "三条保命公式：稳住底盘别裸辞，避开月光、高杠杆、追风口三死穴，把结余砸回技能复投。四个开关对一遍，你现在装的是哪一套？", 0.55),
]


def probe_duration(path: str) -> float:
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
        text=True,
    ).strip())


async def synth_all():
    if os.path.exists(SEG_DIR):
        shutil.rmtree(SEG_DIR)
    os.makedirs(SEG_DIR, exist_ok=True)
    results = []
    for idx, (scene, text, pad_after) in enumerate(SEGMENTS, start=1):
        mp3_path = os.path.join(SEG_DIR, f"seg_{idx:02d}.mp3")
        wav_path = os.path.join(SEG_DIR, f"seg_{idx:02d}.wav")
        for attempt in range(1, 4):
            try:
                await edge_tts.Communicate(text, VOICE, rate=RATE).save(mp3_path)
                break
            except Exception:
                if attempt == 3:
                    raise
                await asyncio.sleep(1.5 * attempt)
        subprocess.run(
            ["ffmpeg", "-y", "-i", mp3_path, "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", wav_path],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        results.append({
            "index": idx, "scene": scene, "text": text, "wav": wav_path,
            "speech_dur": probe_duration(wav_path), "pad_after": pad_after,
        })
    return results


def build_voice_track(segments):
    lead_in = 0.16
    cursor = lead_in
    timings = []
    chunks = [b"\x00\x00" * int(round(lead_in * SR))]
    for seg in segments:
        with wave.open(seg["wav"], "rb") as w:
            frames = w.readframes(w.getnframes())
        dur = len(frames) / 2.0 / SR
        start, end = round(cursor, 3), round(cursor + dur, 3)
        timings.append({
            "index": seg["index"], "scene": seg["scene"], "text": seg["text"],
            "start": start, "end": end, "duration": round(dur, 3),
        })
        chunks.append(frames)
        pad_s = int(round(seg["pad_after"] * SR))
        chunks.append(b"\x00\x00" * pad_s)
        cursor = end + (pad_s / SR)
    tail_pad = 0.70
    chunks.append(b"\x00\x00" * int(round(tail_pad * SR)))
    total_dur = round(cursor + tail_pad, 3)
    voice_wav = os.path.join(OUT_DIR, "sim28_voice_v1_cn.wav")
    with wave.open(voice_wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        for c in chunks:
            w.writeframes(c)
    return voice_wav, total_dur, round(cursor - segments[-1]["pad_after"], 3), timings


def generate_bgm(duration_s: float, out_wav: str):
    bpm = 94.0; beat = 60.0 / bpm; bar = beat * 4.0
    chords = [
        (130.81, [261.63, 329.63, 392.00, 523.25]),
        (110.00, [220.00, 261.63, 329.63, 440.00]),
        (87.31,  [174.61, 220.00, 261.63, 349.23]),
        (98.00,  [196.00, 246.94, 293.66, 392.00]),
    ]
    n_samples = int(math.ceil(duration_s * SR))
    buf = [0.0] * n_samples
    step_s = beat / 2.0; arp = [0, 2, 1, 3, 2, 1, 3, 0]
    rng = random.Random(20262036)
    t_bar = 0.0; bi = 0
    while t_bar < duration_s:
        bf, notes = chords[bi % len(chords)]
        for i in range(int(t_bar * SR), min(n_samples, int((t_bar + bar + 0.35) * SR))):
            lt = (i - int(t_bar * SR)) / SR
            buf[i] += (math.sin(2*math.pi*bf*lt)*0.54 + math.sin(2*math.pi*bf*2*lt)*0.14 + math.sin(2*math.pi*bf*0.5*lt)*0.32) * min(1.0, lt/0.28) * math.exp(-lt*0.42) * 0.125
        for k in range(8):
            nt = t_bar + k * step_s
            if nt >= duration_s: break
            f = notes[arp[k]] * (1.0 + rng.uniform(-0.0004, 0.0004))
            ns = int(nt * SR)
            for j in range(int(min(duration_s - nt, 1.35) * SR)):
                idx = ns + j
                if idx >= n_samples: break
                lt = j / SR
                buf[idx] += (math.sin(2*math.pi*f*lt)*0.72 + math.sin(2*math.pi*f*2*lt)*0.19*math.exp(-lt*5) + math.sin(2*math.pi*f*3*lt)*0.06*math.exp(-lt*8)) * min(1.0, lt/0.014) * math.exp(-lt*2.85) * 0.145
        t_bar += bar; bi += 1
    raw = bytearray()
    for i, s in enumerate(buf):
        t = i / SR; fade = 1.0
        if t < 0.8: fade *= t / 0.8
        if duration_s - t < 2.0: fade *= max(0.0, (duration_s - t) / 2.0)
        raw.extend(struct.pack("<h", int(max(-0.95, min(0.95, s * fade)) * 32767)))
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(raw)


def mix_audio(voice_wav, bgm_wav, total_dur, out_wav):
    subprocess.run([
        "ffmpeg", "-y", "-i", voice_wav, "-i", bgm_wav,
        "-filter_complex",
        f"[0:a]aresample={SR},highpass=f=85,acompressor=threshold=-22dB:ratio=3.2:attack=10:release=140,volume=2.95[v];"
        f"[1:a]aresample={SR},lowpass=f=6800,volume=0.38[b];"
        f"[v][b]amix=inputs=2:duration=longest:dropout_transition=2:normalize=0,atrim=0:{total_dur:.3f},alimiter=limit=0.84:level=disabled[aout]",
        "-map", "[aout]", "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", out_wav,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    segs = asyncio.run(synth_all())
    vw, td, se, timings = build_voice_track(segs)
    bw = os.path.join(OUT_DIR, "sim28_bgm_v1_cn.wav")
    generate_bgm(td, bw)
    mw = os.path.join(OUT_DIR, "sim28_audio_master_v1_cn.wav")
    mix_audio(vw, bw, td, mw)
    tp = os.path.join(OUT_DIR, "sim28_timings_v1_cn.json")
    with open(tp, "w", encoding="utf-8") as f:
        json.dump({"voice": VOICE, "rate": RATE, "total_duration": td, "speech_end": se, "segments": timings}, f, ensure_ascii=False, indent=2)
    print(f"SIM28 AUDIO DONE! segments={len(timings)}, speech_end={se:.2f}s, total_duration={td:.2f}s")


if __name__ == "__main__":
    main()
