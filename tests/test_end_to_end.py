from ytsc.pipeline import ShortConfig,produce_short
from ytsc.video.probe import probe

def test_pipeline_cuts_verticalizes_captions_and_preserves_original(sample_video,tmp_path):
    original_bytes=sample_video.read_bytes()
    cfg=ShortConfig(width=360,height=640,fps=24,preset='ultrafast',caption_style='highlight',script='A player found a secret key. The server changed forever.',num_titles=2)
    result=produce_short(str(sample_video),1,7,cfg,workdir=str(tmp_path/'run'))
    assert result.final_path.exists() and result.srt_path.exists() and result.ass_path.exists()
    assert result.audio_report_path.exists()
    assert result.audio_report["normalization_applied"] is True
    assert result.audio_report["target_integrated_lufs"] == -14.0
    assert result.audio_report["output_measurement_available"] is True
    assert result.audio_report["meets_target"] is True
    assert result.clip_path is None and result.vertical_path is None
    info=probe(str(result.final_path))
    assert (info.width,info.height)==(360,640)
    assert 'secret' in result.transcript_json
    assert sample_video.read_bytes()==original_bytes
    assert not (tmp_path/'run'/'captioned.mp4').exists()
