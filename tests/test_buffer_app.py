import json

import pytest

from twitch_auto_clipper import buffer_app


def buffer(monkeypatch, statuses=("sending", "sent"), channels=("tiktok", "instagram"), sent=0, answer=None):
    calls, statuses = [], iter(statuses)

    def fake_send(url, key, data, headers):
        assert key == "k"
        if url == buffer_app.UPLOADS:
            calls.append(("upload", data, headers))
            return {"id": "asset1"}
        body = json.loads(data)
        query = body["query"]
        if "organizations" in query:
            return {"data": {"account": {"organizations": [{"id": "org1"}]}}}
        if "channels(" in query:
            return {"data": {"channels": [{"id": f"c{n}", "name": n, "service": s} for n, s in enumerate(channels)]}}
        if "dailyPostingLimits" in query:
            return {"data": {"dailyPostingLimits": [{"isAtLimit": False, "sent": sent, "scheduled": 0}]}}
        if "createPost" in query:
            calls.append(("post", body["variables"]["input"]))
            return {"data": {"createPost": answer or {"post": {"id": "p1", "status": "sending"}}}}
        return {"data": {"post": {"status": next(statuses), "error": {"message": "bad video"}}}}

    monkeypatch.setattr(buffer_app, "_send", fake_send)
    return calls


def publish(tmp_path):
    video = tmp_path / "short.mp4"
    video.write_bytes(b"abc")
    return buffer_app.publish(video, "k", "Title #fyp", sleep=lambda s: None)


def test_the_video_is_uploaded_then_published_now_on_the_tiktok_channel(tmp_path, monkeypatch):
    calls = buffer(monkeypatch)
    assert publish(tmp_path) == "p1"
    assert calls[0][1] == b"abc" and calls[0][2]["Upload-Length"] == "3"
    post = calls[1][1]
    assert (post["channelId"], post["mode"], post["schedulingType"]) == ("c0", "shareNow", "automatic")
    assert post["assets"] == [{"video": {"id": "asset1"}}] and post["text"] == "Title #fyp"


def test_a_video_tiktok_refuses_is_an_error(tmp_path, monkeypatch):
    buffer(monkeypatch, statuses=["sending", "error"])
    with pytest.raises(buffer_app.BufferError, match="bad video"):
        publish(tmp_path)


def test_a_refusal_by_buffer_is_an_error(tmp_path, monkeypatch):
    buffer(monkeypatch, answer={"message": "Limit reached"})
    with pytest.raises(buffer_app.BufferError, match="Limit reached"):
        publish(tmp_path)


def test_nothing_is_uploaded_past_the_daily_limit_or_without_one_tiktok_account(tmp_path, monkeypatch):
    for options in ({"sent": buffer_app.DAILY_POSTS}, {"channels": ["instagram"]}, {"channels": ["tiktok", "tiktok"]}):
        calls = buffer(monkeypatch, **options)
        with pytest.raises(buffer_app.BufferError):
            publish(tmp_path)
        assert calls == []
