"""Render final Shorts from approved source assets and editable captions."""
from __future__ import annotations
import argparse
from pathlib import Path
from ytsc.video.convert import to_vertical
from ytsc.subtitles.render import burn_subtitles
from ytsc.audio.mixer import mix_music
from ytsc.video.probe import probe

def render_short(source: str, output: str, *, start=0.0, end=None, captions: str | None=None, narration: str | None=None, music: str | None=None, music_license_confirmed=False, layout="blur", width=1080, height=1920, fps=30) -> str:
    info=probe(source); end=float(end if end is not None else info.duration)
    if start<0 or end<=start or end>info.duration+0.2: raise ValueError("Invalid clip range")
    if music and not music_license_confirmed: raise PermissionError("Music must be user-provided/licensed and explicitly confirmed")
    out=Path(output); out.parent.mkdir(parents=True,exist_ok=True); work=out.parent/ (out.stem+"_work"); work.mkdir(exist_ok=True)
    from ytsc.video.cut import cut_segment
    cut=cut_segment(source,str(work/"cut.mp4"),start,end,reencode=True)
    vertical=to_vertical(str(cut),str(work/"vertical.mp4"),width=width,height=height,fps=fps,layout=layout,fade=True)
    current=vertical
    if captions:
        current=burn_subtitles(str(current),captions,str(work/"captioned.mp4"))
    if narration or music:
        from scripts.media_processor import mix_assets
        mix_assets(str(current), narration, music, str(out), music_license_confirmed=music_license_confirmed)
    else:
        import shutil
        shutil.copy2(current,out)
    return str(out)

def main(argv=None):
    p=argparse.ArgumentParser(); p.add_argument("source"); p.add_argument("--output",required=True); p.add_argument("--start",type=float,default=0); p.add_argument("--end",type=float); p.add_argument("--captions"); p.add_argument("--narration"); p.add_argument("--music"); p.add_argument("--confirm-music-rights",action="store_true"); p.add_argument("--layout",choices=["blur","center","pad","fill"],default="blur"); a=p.parse_args(argv); print(render_short(a.source,a.output,start=a.start,end=a.end,captions=a.captions,narration=a.narration,music=a.music,music_license_confirmed=a.confirm_music_rights,layout=a.layout)); return 0
if __name__=="__main__": raise SystemExit(main())
