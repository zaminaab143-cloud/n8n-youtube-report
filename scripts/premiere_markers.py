"""Export Premiere-compatible marker CSV from a pacing map or JSON file."""
from __future__ import annotations
import argparse,csv,json
from pathlib import Path

def markers_from_scenes(scenes: list[dict], flat_limit: float=3.0) -> list[dict]:
    rows=[]
    for s in scenes:
        start=float(s.get("start",0)); end=float(s.get("end",start)); narration=s.get("narration",""); duration=max(0,end-start)
        rows.append({"Marker Name":f"Scene {s.get('scene',len(rows)+1)}","Description":narration,"In":f"{start:.3f}","Out":f"{end:.3f}","Duration":f"{duration:.3f}","Marker Type":"B-roll"})
        if s.get("flat_zone_alert") or duration>flat_limit:
            rows.append({"Marker Name":"Flat zone alert","Description":f"Visual interval is {duration:.2f}s; consider a new visual or motion.","In":f"{start:.3f}","Out":f"{end:.3f}","Duration":f"{duration:.3f}","Marker Type":"Pacing"})
        if any(x in narration.lower() for x in ("door", "message", "footsteps", "warning", "clue")):
            rows.append({"Marker Name":"SFX cue","Description":"Review for a subtle licensed/user-created sound effect.","In":f"{start:.3f}","Out":f"{min(end,start+0.7):.3f}","Duration":f"{min(0.7,duration):.3f}","Marker Type":"SFX"})
    return rows

def write_markers(scenes: list[dict], output: str, flat_limit=3.0) -> str:
    rows=markers_from_scenes(scenes,flat_limit); p=Path(output); p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=["Marker Name","Description","In","Out","Duration","Marker Type"]); w.writeheader(); w.writerows(rows)
    return str(p)

def main(argv=None):
    p=argparse.ArgumentParser(); p.add_argument("pacing_json"); p.add_argument("--output",default="premiere_markers.csv"); a=p.parse_args(argv); data=json.loads(Path(a.pacing_json).read_text(encoding="utf-8")); scenes=data.get("pacing_map",data.get("shot_list",data)); print(write_markers(scenes,a.output)); return 0
if __name__=="__main__": raise SystemExit(main())
