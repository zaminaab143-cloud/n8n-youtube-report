"""Video quality checks and transparent JSON/SRT audit artifacts."""
from __future__ import annotations
import argparse,json,re
from pathlib import Path
from ytsc.ffmpeg import find_ffmpeg,run
from ytsc.video.probe import probe
from ytsc.transcription.factory import get_transcriber
from ytsc.subtitles.srt import write_srt,transcript_to_srt


def _measure_audio(path: str, target_lufs: float = -14.0, true_peak_dbtp: float = -1.0) -> dict:
    from ytsc.audio.mixer import measure_loudness
    measurement = measure_loudness(path, target_lufs=target_lufs, true_peak_dbtp=true_peak_dbtp)
    measurement.update({
        "normalization_applied": False,
        "method": "FFmpeg EBU R128 measurement-only pass",
        "target_integrated_lufs": target_lufs,
        "target_true_peak_dbtp": true_peak_dbtp,
    })
    lufs = measurement.get("integrated_lufs")
    peak = measurement.get("true_peak_dbtp")
    measurement["meets_target"] = bool(measurement.get("available") and lufs is not None
        and peak is not None and abs(lufs - target_lufs) <= 1.0 and peak <= true_peak_dbtp + 0.2)
    return measurement

def _detect(path: str, filter_name: str, pattern: re.Pattern) -> list[dict]:
    proc=run(["-i",path,"-vf",filter_name,"-an","-f","null","-"],ffmpeg=find_ffmpeg(),check=False,timeout=600)
    matches=[]
    for m in pattern.finditer(proc.stderr): matches.append(m.groupdict())
    return matches

def run_qa(video_path: str, report_path: str, srt_path: str | None=None, transcriber: str="whisper", synthetic_media_disclosure_reviewed: bool=False) -> dict:
    info=probe(video_path)
    ratio=info.width/info.height if info.height else 0
    audio=_measure_audio(video_path) if info.has_audio else {"available":False,"error":"No audio stream"}
    exe=find_ffmpeg()
    sil=run(["-i",video_path,"-af","silencedetect=noise=-45dB:d=1.5","-f","null","-"],ffmpeg=exe,check=False,timeout=600)
    silence_starts=[float(x) for x in re.findall(r"silence_start:\s*([\d.]+)",sil.stderr)]
    silence_ends=[float(x) for x in re.findall(r"silence_end:\s*([\d.]+)",sil.stderr)]
    silences=[]
    for i,start in enumerate(silence_starts):
        end=silence_ends[i] if i<len(silence_ends) else info.duration
        silences.append({"start":start,"end":end,"duration":max(0,end-start)})
    black=run(["-i",video_path,"-vf","blackdetect=d=0.5:pix_th=0.10","-an","-f","null","-"],ffmpeg=exe,check=False,timeout=600)
    black_frames=[{"start":float(a),"end":float(b),"duration":float(c)} for a,b,c in re.findall(r"black_start:([\d.]+) black_end:([\d.]+) black_duration:([\d.]+)",black.stderr)]
    transcript_data={"status":"not_requested","srt_path":None,"timestamp_valid":None}
    if transcriber and transcriber!="none":
        try:
            transcript=get_transcriber(transcriber).transcribe(video_path)
            cues=transcript_to_srt(transcript)
            if srt_path:
                out=Path(srt_path); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(write_srt(cues),encoding="utf-8"); transcript_data["srt_path"]=str(out)
            words=transcript.words
            valid=all(w.start>=0 and w.end>=w.start and w.end<=info.duration+0.5 for w in words)
            transcript_data.update({"status":"ok","engine":transcript.engine,"word_count":len(words),"cue_count":len(cues),"timestamp_valid":valid})
        except Exception as exc: transcript_data={"status":"failed","error":str(exc),"srt_path":None,"timestamp_valid":False}
    checks={"duration_positive":info.duration>0,"vertical_9_16":(0.52<=ratio<=0.60),"resolution_1080x1920":(info.width==1080 and info.height==1920),"audio_present":info.has_audio,"audio_loudness_target":audio.get("meets_target"),"silence_longer_than_1_5s":silences,"black_frames_over_0_5s":black_frames,"caption_generation":transcript_data,"synthetic_media_disclosure_reviewed":bool(synthetic_media_disclosure_reviewed)}
    report={"video":info.as_dict(),"checks":checks,"audio_loudness":audio,"limitations":["Loudness is measured only; normalization must be applied by the production pipeline or another render step.","Black-frame/silence detectors can produce false positives; inspect flagged regions.","Synthetic-media disclosure is a human review checkbox, not automated detection."],"overall":"review_required" if (not checks["vertical_9_16"] or not checks["audio_present"] or checks["audio_loudness_target"] is not True or transcript_data["status"]=="failed" or not synthetic_media_disclosure_reviewed) else "checks_completed_with_flags"}
    out=Path(report_path); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report

def main(argv=None):
    p=argparse.ArgumentParser(); p.add_argument("video"); p.add_argument("--report",default="qa_report.json"); p.add_argument("--srt",default="captions.srt"); p.add_argument("--transcriber",default="whisper",choices=["whisper","mock","none"]); p.add_argument("--disclosure-reviewed",action="store_true"); a=p.parse_args(argv); r=run_qa(a.video,a.report,a.srt,a.transcriber,a.disclosure_reviewed); print(json.dumps({"report":a.report,"overall":r["overall"]})); return 0 if r["video"]["duration"]>0 else 1
if __name__=="__main__": raise SystemExit(main())
