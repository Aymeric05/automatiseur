from twitch_auto_clipper import facebook


def test_a_reel_is_started_uploaded_then_published_with_the_page_token(tmp_path, monkeypatch):
    video = tmp_path / "short.mp4"
    video.write_bytes(b"abcd")
    calls = []

    def fake_request(url, token, data=None, headers=None, method="GET"):
        calls.append((method, url.split("?")[0], token, data, headers))
        if "fields=access_token" in url:
            return {"access_token": "page-tok"}
        if "upload_phase=start" in url:
            return {"video_id": "v1"}
        if "upload_phase=finish" in url:
            assert "description=Jynxzi+loses+it" in url and "video_state=PUBLISHED" in url
            return {"success": True}
        return {"success": True}

    monkeypatch.setattr(facebook, "_request", fake_request)
    assert facebook.publish_reel(video, "user-tok", "p1", "Jynxzi loses it") == "v1"
    assert calls[0][2] == "user-tok" and all(c[2] == "page-tok" for c in calls[1:])
    assert calls[2][1:] == ("https://rupload.facebook.com/video-upload/v23.0/v1", "page-tok", b"abcd",
                            {"offset": "0", "file_size": "4"})
