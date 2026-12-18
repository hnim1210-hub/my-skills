#!/usr/bin/env python3
"""Fallback voiceover when edge-tts is blocked (e.g. cloud proxies that refuse WebSockets).

Uses Google TTS (gTTS, free, no key, many languages incl. Vietnamese) one line at a time,
speeds it up slightly, trims silences, joins lines with short gaps and writes:
  <out>/voice.wav  (48 kHz mono, feed to core/audio/mix_master.py --voice)
  <out>/cues.json  ({"duration": s, "cues": [{text,start,end}]}) -> use as scene/caption timings

Usage: python3 voice_lines.py lines.txt out_dir [--lang vi] [--tempo 1.18] [--gap 0.55] [--lead 0.4]
Needs: pip install gTTS ; ffmpeg. Behind a TLS-inspecting proxy set REQUESTS_CA_BUNDLE.
"""
import argparse, json, os, subprocess
from gtts import gTTS

def dur(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]))

def silence(path, secs):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", str(secs), path], check=True)

ap = argparse.ArgumentParser()
ap.add_argument("lines"); ap.add_argument("out")
ap.add_argument("--lang", default="vi"); ap.add_argument("--tempo", type=float, default=1.18)
ap.add_argument("--gap", type=float, default=0.55); ap.add_argument("--lead", type=float, default=0.4)
a = ap.parse_args()
lines = [l.strip() for l in open(a.lines, encoding="utf-8") if l.strip()]
os.makedirs(a.out, exist_ok=True)
gap, lead = os.path.join(a.out, "gap.wav"), os.path.join(a.out, "lead.wav")
silence(gap, a.gap); silence(lead, a.lead)
t, cues, parts = a.lead, [], [lead]
trim = "silenceremove=start_periods=1:start_threshold=-50dB"
for i, line in enumerate(lines, 1):
    mp3, wav = os.path.join(a.out, f"l{i}.mp3"), os.path.join(a.out, f"l{i}.wav")
    gTTS(line, lang=a.lang).save(mp3)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-af", f"atempo={a.tempo},{trim},areverse,{trim},areverse",
                    "-ar", "48000", "-ac", "1", wav], check=True)
    d = dur(wav)
    cues.append({"text": line, "start": round(t, 2), "end": round(t + d, 2)})
    parts += [wav, gap]; t += d + a.gap
lst = os.path.join(a.out, "list.txt")
with open(lst, "w") as f:
    f.writelines(f"file '{os.path.abspath(p)}'\n" for p in parts)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-ar", "48000", "-ac", "1",
                os.path.join(a.out, "voice.wav")], check=True)
json.dump({"duration": round(t, 2), "cues": cues}, open(os.path.join(a.out, "cues.json"), "w"), ensure_ascii=False, indent=1)
print(json.dumps({"ok": True, "duration": round(t, 2), "lines": len(cues)}))
