import json
import sys
import types

from ytsc.webapp import create_app


def test_publish_requires_approval_persists_and_blocks_duplicate(storage, settings, tmp_path, monkeypatch):
    app = create_app(storage, settings)
    client = app.test_client()
    video = tmp_path / "short.mp4"
    video.write_bytes(b"approved content")
    export_id = storage.add_export(str(video), metadata_json=json.dumps({"titles": ["Reviewed title"], "made_for_kids": False}))
    metadata_id = storage.save_metadata("export", export_id, json.dumps({"titles": ["Reviewed title"], "made_for_kids": False}), approved=False)

    # Refusal occurs before OAuth client construction or any publish call.
    assert client.post("/api/youtube/upload", json={"metadata_id": metadata_id}).status_code == 403
    client.post(f"/api/metadata/drafts/{metadata_id}/reject", json={})
    assert client.post("/api/youtube/upload", json={"metadata_id": metadata_id}).status_code == 403
    client.post(f"/api/metadata/drafts/{metadata_id}/approve", json={})

    class FakeYouTube:
        def __init__(self):
            pass
        def upload(self, draft):
            assert draft.approved is True
            assert draft.privacy == "private"
            assert draft.made_for_kids is False
            return {"video_id": "abcDEF12345", "url": "https://www.youtube.com/watch?v=abcDEF12345", "scheduled": False}

    monkeypatch.setattr("ytsc.youtube.client.YouTubeClient", FakeYouTube)
    response = client.post("/api/youtube/upload", json={"metadata_id": metadata_id})
    assert response.status_code == 200
    assert response.json["status"] == "uploaded"
    saved = storage.get_publish_for_metadata(metadata_id)
    assert saved["status"] == "uploaded"
    assert saved["video_id"] == "abcDEF12345"
    assert client.post("/api/youtube/upload", json={"metadata_id": metadata_id}).status_code == 409
    assert len(client.get("/api/youtube/publishes").json) == 1


def test_upload_refuses_approved_draft_without_explicit_audience_declaration(storage, settings, tmp_path, monkeypatch):
    app = create_app(storage, settings)
    client = app.test_client()
    video = tmp_path / "private.mp4"
    video.write_bytes(b"authorized clip")
    export_id = storage.add_export(str(video), metadata_json=json.dumps({"titles": ["Reviewed title"]}))
    metadata_id = storage.save_metadata("export", export_id, json.dumps({"titles": ["Reviewed title"]}), approved=True)
    response = client.post("/api/youtube/upload", json={"metadata_id": metadata_id})
    assert response.status_code == 400
    assert "audience designation" in response.json["error"]
    assert storage.get_publish_for_metadata(metadata_id) is None


def test_analytics_helper_uses_official_summary_and_retention_queries(monkeypatch):
    from ytsc.youtube.analytics import fetch_retention

    responses = [
        {"columnHeaders": [{"name": "views"}, {"name": "averageViewDuration"}], "rows": [[42, 17]]},
        {"columnHeaders": [{"name": "elapsedVideoTimeRatio"}, {"name": "audienceWatchRatio"}], "rows": [[0.5, 0.8]]},
    ]
    calls = []
    class Request:
        def __init__(self, response): self.response = response
        def execute(self): return self.response
    class Reports:
        def query(self, **kwargs):
            calls.append(kwargs)
            return Request(responses[len(calls) - 1])
    class Service:
        def reports(self): return Reports()
    discovery = types.ModuleType("googleapiclient.discovery")
    discovery.build = lambda *a, **kw: Service()
    package = types.ModuleType("googleapiclient")
    package.discovery = discovery
    monkeypatch.setitem(sys.modules, "googleapiclient", package)
    monkeypatch.setitem(sys.modules, "googleapiclient.discovery", discovery)
    class Credentials:
        valid = True
    report = fetch_retention("abcDEF12345", "2026-01-01", "2026-01-03", credentials=Credentials())
    assert report["available"] is True
    assert report["summary"] == [{"views": 42, "averageViewDuration": 17}]
    assert report["rows"] == [{"elapsedVideoTimeRatio": 0.5, "audienceWatchRatio": 0.8}]
    assert len(calls) == 2
    assert "views" in calls[0]["metrics"] and calls[1]["dimensions"] == "elapsedVideoTimeRatio"


def test_analytics_reports_are_persisted_without_fabricating_unavailable_rows(storage, settings, monkeypatch):
    app = create_app(storage, settings)
    client = app.test_client()
    unavailable = {"source": "YouTube Analytics API v2", "video_id": "abcDEF12345",
                   "rows": [], "available": False,
                   "note": "No data is fabricated."}
    monkeypatch.setattr("ytsc.youtube.analytics.fetch_retention", lambda *args: unavailable)
    response = client.get("/api/youtube/analytics/abcDEF12345?days=3")
    assert response.status_code == 200
    assert response.json["available"] is False
    history = client.get("/api/youtube/analytics-reports?video_id=abcDEF12345")
    assert len(history.json) == 1
    assert history.json[0]["report"]["rows"] == []
    assert client.get("/api/youtube/analytics/not valid").status_code == 400
