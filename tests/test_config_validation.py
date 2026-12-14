import json
import pytest
from pathlib import Path
from scripts.common import load_profile
from ytsc.pipeline import ShortConfig
from ytsc.video.convert import to_vertical
from ytsc.errors import MediaError

def test_invalid_profile_values_rejected(tmp_path):
    p=tmp_path/'bad.json'; p.write_text(json.dumps({'niche':'test','target_wpm':900}))
    with pytest.raises(ValueError): load_profile(p)

def test_video_pipeline_config_rejects_odd_dimensions(sample_video,tmp_path):
    from ytsc.pipeline import produce_short
    with pytest.raises(Exception,match='even integers'):
        produce_short(str(sample_video),0,2,ShortConfig(width=359,height=640),workdir=str(tmp_path/'bad'))

def test_devcontainer_json_valid():
    config=json.loads(Path('.devcontainer/devcontainer.json').read_text())
    assert config['forwardPorts']==[8000,5678]
