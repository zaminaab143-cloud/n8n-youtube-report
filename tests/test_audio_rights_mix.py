import pytest
from scripts.media_processor import mix_assets
from ytsc.video.probe import probe

def test_music_mixer_requires_rights_and_produces_audio(sample_video,sample_music,tmp_path):
    with pytest.raises(PermissionError):
        mix_assets(str(sample_video),None,str(sample_music),str(tmp_path/'blocked.mp4'))
    out=tmp_path/'mixed.mp4'
    result=mix_assets(str(sample_video),None,str(sample_music),str(out),music_license_confirmed=True)
    assert out.exists() and result==str(out)
    info=probe(str(out)); assert info.has_audio and info.duration>0
