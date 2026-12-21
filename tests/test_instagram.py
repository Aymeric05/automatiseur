from twitch_auto_clipper import instagram


def test_publish_reel_creates_uploads_waits_then_publishes(tmp_path, monkeypatch):
    video = tmp_path / "short.mp4"
    video.write_bytes(b"abc")
    calls = []
    statuses = iter([{"status_code": "IN_PROGRESS"}, {"status_code": "FINISHED"}])

    def fake_request(url, token, data=None, headers=None, method="GET"):
        calls.append((method, url.split("?")[0], data, headers))
        if url.endswith("/media_publish?creation_id=c1"):
            return {"id": "m1"}
        if "/me1/media?" in url:
            return {"id": "c1", "uri": "https://rupload.facebook.com/ig-api-upload/c1"}
        if "fields=status_code" in url:
            return next(statuses)
        return {"success": True}

    monkeypatch.setattr(instagram, "_request", fake_request)
    monkeypatch.setattr(instagram, "transcode", lambda path, height=1280: b"abc")
    assert instagram.publish_reel(video, "tok", "me1", "Kai Cenat loses it #gaming", sleep=lambda s: None) == "m1"
    assert calls[1] == ("POST", "https://rupload.facebook.com/ig-api-upload/c1", b"abc",
                        {"offset": "0", "file_size": "3"})
    assert [c[1].rsplit("/", 1)[-1] for c in calls[2:]] == ["c1", "c1", "media_publish"]


def test_refused_uploads_are_tried_again_then_in_540p_in_fresh_containers(tmp_path, monkeypatch):
    video = tmp_path / "short.mp4"
    video.write_bytes(b"original")
    uploads, sent = [], []

    def fake_request(url, token, data=None, headers=None, method="GET"):
        if "/me1/media?" in url:
            return {"id": f"c{len(uploads)}", "uri": f"https://rupload/c{len(uploads)}"}
        if url.startswith("https://rupload/"):
            uploads.append(url)
            sent.append(data)
            if len(uploads) < 3:
                raise instagram.InstagramError("HTTP 400: ProcessingFailedError")
            return {"success": True}
        if "fields=status_code" in url:
            return {"status_code": "FINISHED"}
        return {"id": "m1"}

    monkeypatch.setattr(instagram, "_request", fake_request)
    monkeypatch.setattr(instagram, "transcode", lambda path, height=1280: f"{height}p".encode())
    assert instagram.publish_reel(video, "tok", "me1", "t", sleep=lambda s: None) == "m1"
    assert sent == [b"1280p", b"1280p", b"960p"]
    assert uploads == ["https://rupload/c0", "https://rupload/c1", "https://rupload/c2"]
