"""Generate editable SRT with word timestamps from local Faster-Whisper."""
from __future__ import annotations
import argparse
from pathlib import Path
from ytsc.transcription.whisper import WhisperTranscriber
from ytsc.subtitles.srt import transcript_to_srt,write_srt

def generate_captions(media_path: str, output_srt: str, model_size="base", language=None) -> dict:
    transcript=WhisperTranscriber(model_size=model_size).transcribe(media_path,language=language)
    cues=transcript_to_srt(transcript)
    out=Path(output_srt); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(write_srt(cues),encoding="utf-8")
    return {"srt_path":str(out),"engine":transcript.engine,"language":transcript.language,"word_count":len(transcript.words),"cue_count":len(cues),"transcript":transcript.as_dict()}

def main(argv=None):
    p=argparse.ArgumentParser(); p.add_argument("media"); p.add_argument("--output",default="captions.srt"); p.add_argument("--model",default="base"); p.add_argument("--language",default=None); a=p.parse_args(argv); print(generate_captions(a.media,a.output,a.model,a.language)); return 0
if __name__=="__main__": raise SystemExit(main())
