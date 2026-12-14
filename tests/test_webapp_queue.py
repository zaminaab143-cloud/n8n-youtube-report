import json
from pathlib import Path
from dataclasses import dataclass
from ytsc.webapp import create_app
from ytsc.automation import queue as queue_module
from ytsc.pipeline import ShortConfig
from ytsc.automation import batch as batch_module
from ytsc.video.detect import Segment

@dataclass
class FakeResult:
    final_path: Path
    duration: float=12.0
    metadata_json: str='{"titles":["A draft"],"description":"Review me","tags":[],"pinned_comment":""}'
    def as_dict(self): return {"final":str(self.final_path),"duration":self.duration}

def test_api_health_story_and_human_approval(storage,settings,tmp_path,monkeypatch):
    app=create_app(storage,settings); client=app.test_client()
    assert client.get('/api/health').status_code==200
    page=client.get('/')
    assert page.status_code==200 and b'Production Queue' in page.data
    css=client.get('/css/styles.css')
    assert css.status_code==200 and b'@media (max-width: 720px)' in css.data
    story=client.post('/api/story',json={'topic':'lost Roblox pet'})
    assert story.status_code==200 and len(story.json['hook_options'])==5
    # Metadata can be drafted/approved locally, but no credential is fabricated.
    video_path=tmp_path/'source.mp4'; video_path.write_bytes(b'local source')
    v=storage.add_video('v',str(video_path))
    queued=client.post('/api/jobs/short',json={'video_id':v.id,'start':1,'end':6})
    assert queued.status_code==201 and queued.json['status']=='queued'
    monkeypatch.setattr(batch_module,'detect_segments',lambda *a,**k:[Segment(1,21)])
    batch=client.post('/api/batch/multiple',json={'video_ids':[v.id]})
    assert batch.status_code==201 and len(batch.json['jobs_by_video'][str(video_path)])==1
    exid=storage.add_export('/tmp/out.mp4',metadata_json=json.dumps({'titles':['Title'],'description':'desc','tags':[],'made_for_kids':False}))
    response=client.post(f'/api/exports/{exid}/metadata',json={})
    assert response.status_code==201
    mid=response.json['id']
    assert client.post('/api/youtube/upload',json={'metadata_id':mid}).status_code==403
    client.post(f'/api/metadata/drafts/{mid}/approve',json={})
    # OAuth not connected, approved call cannot silently claim upload success.
    assert client.post('/api/youtube/upload',json={'metadata_id':mid}).status_code in (400,500)

def test_queue_records_success_and_metadata(storage,settings,tmp_path,monkeypatch):
    source=tmp_path/'src.mp4'; source.write_bytes(b'original stays')
    final=tmp_path/'final.mp4'; final.write_bytes(b'produced')
    def fake_produce(*args,**kwargs): return FakeResult(final)
    monkeypatch.setattr(queue_module,'produce_short',fake_produce)
    q=queue_module.ProductionQueue(storage,workdir=str(tmp_path/'exports'))
    jid=q.add_short_job(str(source),0,12,ShortConfig())
    result=q.process_job(jid)
    assert result['final']==str(final)
    assert storage.get_job(jid).status=='done'
    assert storage.list_exports()[0]['path']==str(final)
    assert storage.get_latest_metadata('export',1)['approved'] is False
    assert storage.list_artifacts(jid)[0]['kind'] == 'video'
    assert source.read_bytes()==b'original stays'
