from ytsc.automation import batch as batch_module
from ytsc.automation.batch import batch_process_many
from ytsc.video.detect import Segment

def test_batch_enqueues_candidate_segments(storage,tmp_path,monkeypatch):
    source=tmp_path/'long.mp4'; source.write_bytes(b'mock authorized media')
    monkeypatch.setattr(batch_module,'detect_segments',lambda *a,**k:[Segment(1,21),Segment(30,55)])
    ids=batch_module.batch_process(str(source),storage,min_duration=20,max_duration=60)
    assert len(ids)==2
    jobs=storage.list_jobs('queued')
    assert [j.id for j in jobs]==ids
    assert all(j.payload['source_path']==str(source) for j in jobs)

def test_batch_multiple_sources(storage,tmp_path,monkeypatch):
    sources=[]
    for name in ('a.mp4','b.mp4'):
        p=tmp_path/name; p.write_bytes(b'media'); sources.append(str(p))
    monkeypatch.setattr(batch_module,'detect_segments',lambda *a,**k:[Segment(0,20)])
    result=batch_process_many(sources,storage)
    assert set(result)==set(sources)
    assert all(len(ids)==1 for ids in result.values())
    assert len(storage.list_jobs('queued'))==2
