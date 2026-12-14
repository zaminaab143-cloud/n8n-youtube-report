"""Narration audio generation via optional Edge TTS or Kokoro; never uploads audio."""
from __future__ import annotations
import argparse
import asyncio
from pathlib import Path

async def _edge(text: str, output: Path, voice: str, rate: str):
    import edge_tts
    await edge_tts.Communicate(text, voice=voice, rate=rate).save(str(output))

def generate_voice(text: str, output_path: str, engine: str = "edge-tts", voice: str = "en-US-AriaNeural", rate: str = "+0%") -> str:
    if not text.strip(): raise ValueError("Narration text is empty")
    out=Path(output_path); out.parent.mkdir(parents=True,exist_ok=True)
    if engine == "edge-tts":
        try: asyncio.run(_edge(text,out,voice,rate))
        except RuntimeError: # already-running event loop
            loop=asyncio.new_event_loop(); loop.run_until_complete(_edge(text,out,voice,rate)); loop.close()
    elif engine == "kokoro":
        try:
            from kokoro import KPipeline
            import soundfile as sf
            import numpy as np
            pipe=KPipeline(lang_code="a")
            chunks=[audio for _,_,audio in pipe(text, voice=voice)]
            if not chunks: raise RuntimeError("Kokoro returned no audio")
            sf.write(str(out), np.concatenate(chunks), 24000)
        except ImportError as exc: raise RuntimeError("Install the optional voice dependencies for Kokoro") from exc
    else: raise ValueError("engine must be edge-tts or kokoro")
    if not out.exists() or out.stat().st_size == 0: raise RuntimeError("Voice synthesis produced no audio")
    return str(out)

def main(argv=None):
    p=argparse.ArgumentParser(); p.add_argument("text"); p.add_argument("--output",required=True); p.add_argument("--engine",default="edge-tts",choices=["edge-tts","kokoro"]); p.add_argument("--voice",default="en-US-AriaNeural"); a=p.parse_args(argv); print(generate_voice(a.text,a.output,a.engine,a.voice)); return 0
if __name__=="__main__": raise SystemExit(main())
