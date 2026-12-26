import io

from conftest import register_user

JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 32


def test_personal_chat_is_reused_and_private(client):
    alice = register_user(client, display_name="Алиса")
    bob = register_user(client, display_name="Борис")
    stranger = register_user(client, display_name="Чужой")

    created = client.post("/api/chats/personal", headers=alice.headers, json={"user_id": bob.id})
    assert created.status_code == 200, created.text
    thread_id = created.json()["id"]
    assert created.json()["title"] == "Борис"

    again = client.post("/api/chats/personal", headers=bob.headers, json={"user_id": alice.id})
    assert again.status_code == 200
    assert again.json()["id"] == thread_id

    sent = client.post(
        f"/api/chats/{thread_id}/messages",
        headers=alice.headers,
        json={"body": "Пойдём на сектор?"},
    )
    assert sent.status_code == 200, sent.text

    bob_list = client.get("/api/chats", headers=bob.headers, params={"kind": "personal"})
    assert bob_list.status_code == 200
    assert bob_list.json()[0]["last_message"] == "Пойдём на сектор?"

    hidden = client.get(f"/api/chats/{thread_id}/messages", headers=stranger.headers)
    assert hidden.status_code == 404


def test_event_chat_member_can_be_added(client):
    owner = register_user(client, display_name="Организатор")
    guest = register_user(client, display_name="Гость")

    created = client.post("/api/chats/event", headers=owner.headers, json={"title": "Выезд в субботу"})
    assert created.status_code == 200, created.text
    thread_id = created.json()["id"]

    before = client.get("/api/chats", headers=guest.headers, params={"kind": "event"})
    assert before.json() == []

    added = client.post(
        f"/api/chats/{thread_id}/members",
        headers=owner.headers,
        json={"user_id": guest.id},
    )
    assert added.status_code == 200, added.text
    assert added.json()["member_count"] == 2

    after = client.get("/api/chats", headers=guest.headers, params={"kind": "event", "q": "субботу"})
    assert len(after.json()) == 1
    assert after.json()[0]["title"] == "Выезд в субботу"

    people = client.get("/api/chats/people", headers=owner.headers, params={"q": "Гос"})
    assert people.status_code == 200
    assert any(row["id"] == guest.id for row in people.json())


def test_chat_message_can_include_compressed_photo(client):
    alice = register_user(client, display_name="Алиса")
    bob = register_user(client, display_name="Борис")
    created = client.post("/api/chats/personal", headers=alice.headers, json={"user_id": bob.id})
    thread_id = created.json()["id"]

    uploaded = client.post(
        "/api/media/upload",
        headers=alice.headers,
        files={"file": ("photo.jpg", io.BytesIO(JPEG_BYTES), "image/jpeg")},
        data={"kind": "image"},
    )
    assert uploaded.status_code == 201, uploaded.text
    file_url = uploaded.json()["url"]

    sent = client.post(
        f"/api/chats/{thread_id}/messages",
        headers=alice.headers,
        json={
            "body": "",
            "attachments": [{
                "media_kind": "image",
                "file_url": file_url,
                "file_name": "photo.jpg",
                "mime_type": "image/jpeg",
                "file_size_bytes": len(JPEG_BYTES),
            }],
        },
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["attachments"][0]["file_url"] == file_url

    listed = client.get(f"/api/chats/{thread_id}/messages", headers=bob.headers)
    assert listed.status_code == 200
    assert listed.json()[0]["attachments"][0]["media_kind"] == "image"

    preview = client.get("/api/chats", headers=bob.headers, params={"kind": "personal"})
    assert preview.json()[0]["last_message"] == "Фото"
