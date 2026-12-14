"""Narration length and visual-pacing map derived from niche profile."""
from __future__ import annotations
import re


def build_pacing_map(script: str, profile: dict, visual_assets: list[str] | None = None) -> list[dict]:
    words=re.findall(r"\S+", script)
    if not words: return []
    wpm=float(profile["target_wpm"]); interval=float(profile["visual_cut_interval_seconds"])
    # Sentence-first chunks, then enforce a visual cut no later than configured pace.
    sentences=re.split(r"(?<=[.!?])\s+", script.strip())
    chunks=[]; cur=[]
    for sentence in sentences:
        sw=sentence.split()
        max_words=max(1, round(wpm*interval/60))
        while sw:
            room=max_words-len(cur)
            if room<=0: chunks.append(" ".join(cur)); cur=[]; room=max_words
            cur.extend(sw[:room]); sw=sw[room:]
            if len(cur)>=max_words: chunks.append(" ".join(cur)); cur=[]
        if cur and sentence.endswith((".","!","?")): chunks.append(" ".join(cur)); cur=[]
    if cur: chunks.append(" ".join(cur))
    out=[]; cursor=0.0
    for i,text in enumerate(chunks):
        n=len(text.split()); dur=60*n/wpm
        asset=(visual_assets or [])[i] if visual_assets and i<len(visual_assets) else "Use owned/licensed Roblox gameplay or original graphics"
        out.append({"scene":i+1,"start":round(cursor,2),"end":round(cursor+dur,2),"duration":round(dur,2),"narration":text,"visual":"B-roll / scene change: "+asset,"flat_zone_alert":dur>float(profile["max_flat_zone_seconds"])+0.6})
        cursor+=dur
    return out


def estimate_duration(script: str, profile: dict) -> float:
    return round(len(re.findall(r"\S+", script))*60/float(profile["target_wpm"]), 2)
