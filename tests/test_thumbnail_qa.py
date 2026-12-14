import json
import pytest
from scripts.thumbnail_sim import analyze_thumbnail
from scripts.video_qa import run_qa

def test_thumbnail_simulation_metrics(tmp_path):
    cv2=pytest.importorskip('cv2'); np=pytest.importorskip('numpy'); Image=pytest.importorskip('PIL.Image')
    img=Image.new('RGB',(640,360),'white')
    from PIL import ImageDraw
    ImageDraw.Draw(img).rectangle((80,50,500,300),fill='black')
    path=tmp_path/'thumb.png'; img.save(path)
    result=analyze_thumbnail(str(path),str(tmp_path/'preview.png'))
    assert result['simulated_size']==[168,94]
    assert result['edge_sharpness_laplacian_variance']>0
    assert (tmp_path/'preview.png').exists()

def test_video_qa_generates_json_and_srt(sample_video,tmp_path):
    report=run_qa(str(sample_video),str(tmp_path/'qa.json'),str(tmp_path/'caps.srt'),transcriber='mock')
    assert report['video']['duration']>0
    assert 'integrated_lufs' in report['audio_loudness'] or 'error' in report['audio_loudness']
    assert report['audio_loudness'].get('normalization_applied') is False
    assert report['checks']['caption_generation']['status']=='ok'
    assert (tmp_path/'qa.json').exists() and (tmp_path/'caps.srt').exists()
