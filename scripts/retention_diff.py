"""Compare supplied YouTube Analytics retention rows with transcript segments.

Never synthesizes analytics: input must be an actual Analytics API export. The
output describes temporal overlap and cautious hypotheses, not causality.
"""
from __future__ import annotations
import argparse,csv,json,os
from pathlib import Path


def align_retention(rows: list[dict], transcript: dict | list, threshold: float=0.6) -> list[dict]:
    segments=transcript if isinstance(transcript,list) else transcript.get("segments",[])
    aligned=[]
    for row in rows:
        try: t=float(row.get("elapsedVideoTimeRatio",row.get("time_seconds",row.get("timestamp",0))))
        except (ValueError,TypeError): continue
        # Analytics elapsed ratio values are often 0..1. Convert if source declares ratio.
        if "elapsedVideoTimeRatio" in row:
            duration = float(transcript.get("duration", 0)) if isinstance(transcript, dict) else 0
            if not duration and segments:
                duration = max(float(s.get("end", 0)) for s in segments)
            if duration:
                t *= duration
        seg=next((s for s in segments if float(s.get("start",0))<=t<=float(s.get("end",0))),None)
        try: retention=float(row.get("audienceWatchRatio",row.get("retention",0)))
        except (ValueError,TypeError): retention=0
        if retention>1: retention/=100
        aligned.append({"time_seconds":round(t,2),"retention":retention,"transcript_excerpt":seg.get("text","") if seg else "","possible_drop":retention<threshold,"interpretation":"temporal overlap only; correlation does not establish cause"})
    return aligned


def recommendations(aligned: list[dict]) -> list[str]:
    out=[]
    for x in aligned:
        if x["possible_drop"]:
            excerpt=x["transcript_excerpt"] or "no aligned transcript text"
            out.append(f"At {x['time_seconds']:.1f}s (retention {x['retention']:.0%}), review pacing, clarity, and visual change near: {excerpt[:120]!r}. Hypothesis only; inspect the edit and audience context.")
    return out


def save_reviewed_rules(recommendations_list: list[str], path="memory/style_rules.md", approved=False):
    if not approved: return False
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    current=p.read_text(encoding="utf-8") if p.exists() else "# Style rules (human-reviewed)\n"
    current += "\n## Reviewed recommendations\n"+"\n".join(f"- {x}" for x in recommendations_list)+"\n"
    p.write_text(current,encoding="utf-8"); return True


def read_rows(path: str) -> list[dict]:
    p=Path(path)
    if p.suffix.lower()==".csv":
        with p.open(encoding="utf-8-sig",newline="") as f: return list(csv.DictReader(f))
    data=json.loads(p.read_text(encoding="utf-8")); return data.get("rows",data) if isinstance(data,dict) else data

def main(argv=None):
    p=argparse.ArgumentParser(); p.add_argument("retention_data"); p.add_argument("transcript_json"); p.add_argument("--output",default="retention_report.json"); p.add_argument("--approve-rules",action="store_true"); a=p.parse_args(argv); tr=json.loads(Path(a.transcript_json).read_text(encoding="utf-8")); aligned=align_retention(read_rows(a.retention_data),tr); rec=recommendations(aligned); result={"source":"user-provided YouTube Analytics data","aligned":aligned,"hypotheses":rec,"causality_claimed":False}; Path(a.output).write_text(json.dumps(result,indent=2),encoding="utf-8"); save_reviewed_rules(rec,approved=a.approve_rules); print(json.dumps({"report":a.output,"observations":len(aligned),"hypotheses":len(rec),"style_rules_updated":a.approve_rules})); return 0
if __name__=="__main__": raise SystemExit(main())
