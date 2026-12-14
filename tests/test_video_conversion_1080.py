from ytsc.video.convert import to_vertical
from ytsc.video.probe import probe

def test_1080_by_1920_vertical_output(sample_video,tmp_path):
    out=tmp_path/'1080x1920.mp4'
    to_vertical(str(sample_video),str(out),width=1080,height=1920,fps=30,layout='pad',preset='ultrafast')
    info=probe(str(out))
    assert (info.width,info.height)==(1080,1920)
