"""Small-screen thumbnail legibility preview and image metrics."""
from __future__ import annotations
import argparse,json
from pathlib import Path

def analyze_thumbnail(image_path: str, preview_path: str | None=None) -> dict:
    try:
        import cv2
        import numpy as np
        from PIL import Image,ImageFilter
    except ImportError as exc: raise RuntimeError("Install OpenCV and Pillow: pip install -e '.[media']") from exc
    src=Image.open(image_path).convert("RGB")
    small=src.resize((168,94),Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(radius=0.35))
    gray=np.asarray(small.convert("L"),dtype=np.float32)
    contrast=float(gray.std())
    edges=cv2.Laplacian(gray,cv2.CV_32F).var()
    if preview_path:
        Path(preview_path).parent.mkdir(parents=True,exist_ok=True); small.save(preview_path)
    return {"source":str(image_path),"simulated_size":[168,94],"preview_path":preview_path,"rms_contrast":round(contrast,2),"edge_sharpness_laplacian_variance":round(float(edges),2),"readability":"good" if contrast>=45 and edges>=35 else ("review" if contrast>=25 else "low contrast; simplify text and increase separation"),"disclaimer":"Image metrics are heuristics; visual human review is required."}

def main(argv=None):
    p=argparse.ArgumentParser(); p.add_argument("image"); p.add_argument("--preview",default="thumbnail_preview.png"); p.add_argument("--report",default="thumbnail_report.json"); a=p.parse_args(argv); r=analyze_thumbnail(a.image,a.preview); Path(a.report).write_text(json.dumps(r,indent=2),encoding="utf-8"); print(json.dumps(r,indent=2)); return 0
if __name__=="__main__": raise SystemExit(main())
