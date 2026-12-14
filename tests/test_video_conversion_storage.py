from ytsc.video.convert import to_vertical
from ytsc.video.probe import probe
from ytsc.errors import MediaError
import pytest

def test_vertical_conversion_9_16(sample_video,tmp_path):
    out=tmp_path/'vertical.mp4'
    to_vertical(str(sample_video),str(out),width=360,height=640,fps=24,layout='pad',preset='ultrafast')
    info=probe(str(out))
    assert info.width==360 and info.height==640
    assert abs(info.aspect_ratio-9/16)<0.01

def test_invalid_layout_rejected(sample_video,tmp_path):
    with pytest.raises(MediaError):
        to_vertical(str(sample_video),str(tmp_path/'x.mp4'),layout='fake')

def test_storage_queue_roundtrip(storage):
    v=storage.add_video('sample','/tmp/source.mp4',duration=30)
    seg=storage.add_segment(v.id,2,12,label='manual')
    job=storage.add_job('Short','short',{'segment_id':seg.id})
    assert storage.get_job(job.id).payload['segment_id']==seg.id
    storage.update_job(job.id,status='running',progress=.25,message='rendering')
    assert storage.get_job(job.id).progress==.25
