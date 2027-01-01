import io
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from sqlalchemy import event

from app.db import engine
from app.models import ChatMember, User
from app.routers.chats import mark_chat_read
from app.schemas import ChatMarkRead
from conftest import register_user

JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 32


def _send(client, thread_id, user, body):
    sent = client.post(f"/api/chats/{thread_id}/messages", headers=user.headers, json={"body": body})
    assert sent.status_code == 200, sent.text
    return sent.json()["id"]


def _unread_response(client, user):
    result = client.get("/api/chats/unread", headers=user.headers)
    assert result.status_code == 200, result.text
    return result.json()


def _unread(client, user):
    data = _unread_response(client, user)
    return {key: data[key] for key in ("personal", "event", "threads")}


def test_personal_chat_is_reused_and_private(client):
    alice = register_user(client, display_name="Алиса")
    bob = register_user(client, display_name="Борис")
    stranger = register_user(client, display_name="Чужой")

    created = client.post("/api/chats/personal", headers=alice.headers, json={"user_id": bob.id})
    assert created.status_code == 200, created.text
    thread_id = created.json()["id"]
    assert created.json()["title"] == "Борис"
    assert created.json()["last_sender_name"] == ""
    assert created.json()["last_message_mine"] is False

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
    assert bob_list.json()[0]["last_sender_name"] == "Алиса"
    assert bob_list.json()[0]["last_message_mine"] is False
    assert bob_list.json()[0]["last_message_id"] == sent.json()["id"]

    alice_list = client.get("/api/chats", headers=alice.headers, params={"kind": "personal"})
    assert alice_list.json()[0]["last_sender_name"] == "Алиса"
    assert alice_list.json()[0]["last_message_mine"] is True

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
    assert preview.json()[0]["last_sender_name"] == "Алиса"
    assert preview.json()[0]["last_message_mine"] is False
    assert _unread_response(client, bob)["latest"]["text"] == "Фото"


def test_unread_counts_incoming_messages_by_thread_and_kind(client):
    alice = register_user(client, display_name="Алиса")
    bob = register_user(client)
    carol = register_user(client)
    dave = register_user(client)
    dms = [
        client.post("/api/chats/personal", headers=sender.headers, json={"user_id": recipient.id}).json()["id"]
        for sender, recipient in [(alice, bob), (carol, bob), (carol, dave)]
    ]
    event = client.post("/api/chats/event", headers=alice.headers, json={"title": "Событие"}).json()["id"]
    invited = client.post(f"/api/chats/{event}/members", headers=alice.headers, json={"user_id": bob.id})
    assert invited.status_code == 200, invited.text
    assert _unread(client, bob) == {"personal": 0, "event": 0, "threads": {}}
    assert client.get("/api/chats/unread").status_code == 401

    _send(client, dms[0], alice, "Первое")
    _send(client, dms[0], bob, "Ответ")
    _send(client, dms[0], alice, "Второе")
    _send(client, dms[1], carol, "Из другого личного чата")
    incoming_id = _send(client, event, alice, "Событие")
    _send(client, event, bob, "Свой ответ не считается")
    _send(client, dms[2], carol, "Личное сообщение без Бориса")

    assert _unread(client, bob) == {
        "personal": 3, "event": 1, "threads": {dms[0]: 2, dms[1]: 1, event: 1},
    }
    assert _unread(client, alice) == {"personal": 1, "event": 1, "threads": {dms[0]: 1, event: 1}}
    assert _unread(client, dave) == {"personal": 1, "event": 0, "threads": {dms[2]: 1}}
    assert _unread_response(client, bob)["latest"] == {
        "message_id": incoming_id, "thread_id": event, "sender_name": "Алиса", "text": "Событие",
    }


def test_read_marker_is_explicit_scoped_and_monotonic(client):
    alice = register_user(client)
    bob = register_user(client)
    stranger = register_user(client)
    thread = client.post("/api/chats/personal", headers=alice.headers, json={"user_id": bob.id}).json()["id"]
    other_thread = client.post("/api/chats/event", headers=bob.headers, json={"title": "Событие"}).json()["id"]
    first = _send(client, thread, alice, "Первое")
    own = _send(client, thread, bob, "Ответ")
    second = _send(client, thread, alice, "Второе")
    foreign_id = _send(client, other_thread, bob, "Из другого чата")
    read_url = f"/api/chats/{thread}/read"

    messages = client.get(f"/api/chats/{thread}/messages", headers=bob.headers)
    assert [message["id"] for message in messages.json()] == [first, own, second]
    assert _unread(client, bob) == {"personal": 2, "event": 0, "threads": {thread: 2}}

    assert client.post(read_url, headers=stranger.headers, json={"message_id": second}).status_code == 404
    for wrong_id in (foreign_id, foreign_id + 1):
        assert client.post(read_url, headers=bob.headers, json={"message_id": wrong_id}).status_code == 404
    assert _unread(client, bob)["threads"] == {thread: 2}

    marked = client.post(read_url, headers=bob.headers, json={"message_id": own})
    assert marked.status_code == 204, marked.text
    assert marked.content == b""
    assert _unread(client, bob) == {"personal": 1, "event": 0, "threads": {thread: 1}}

    assert client.post(read_url, headers=bob.headers, json={"message_id": second}).status_code == 204
    assert _unread(client, bob) == {"personal": 0, "event": 0, "threads": {}}
    assert _unread(client, alice) == {"personal": 1, "event": 0, "threads": {thread: 1}}

    _send(client, thread, alice, "После отметки")
    for previously_read in (first, second):
        assert client.post(read_url, headers=bob.headers, json={"message_id": previously_read}).status_code == 204
    assert _unread(client, bob) == {"personal": 1, "event": 0, "threads": {thread: 1}}


def test_stale_session_cannot_overwrite_newer_read_marker(client, user, other_user, db_session):
    chat = client.post("/api/chats/personal", headers=user.headers, json={"user_id": other_user.id})
    assert chat.status_code == 200, chat.text
    thread = chat.json()["id"]
    first = _send(client, thread, user, "Первое")
    second = _send(client, thread, user, "Второе")

    viewer = db_session.get(User, other_user.id)
    membership = db_session.get(ChatMember, (thread, other_user.id))
    assert membership.last_read_message_id == 0

    newer = client.post(f"/api/chats/{thread}/read", headers=other_user.headers, json={"message_id": second})
    assert newer.status_code == 204
    assert membership.last_read_message_id == 0
    assert mark_chat_read(thread, ChatMarkRead(message_id=first), viewer, db_session).status_code == 204
    assert _unread(client, other_user) == {"personal": 0, "event": 0, "threads": {}}


@pytest.mark.parametrize(
    "payload",
    [{}, *[{"message_id": value} for value in (0, -1, 1.5, True, "1", None, 2**63)]],
)
def test_read_marker_validates_message_id(client, user, payload):
    assert client.post("/api/chats/chat/read", headers=user.headers, json=payload).status_code == 422


def test_event_membership_starts_after_archive_without_reset_on_reinvite(client):
    owner = register_user(client, display_name="Организатор")
    guest = register_user(client, display_name="Гость")
    thread = client.post("/api/chats/event", headers=owner.headers, json={"title": "Событие"}).json()["id"]
    old = _send(client, thread, owner, "Архив")
    members_url = f"/api/chats/{thread}/members"
    invited = client.post(members_url, headers=owner.headers, json={"user_id": guest.id})
    assert invited.status_code == 200, invited.text
    assert invited.json()["last_sender_name"] == "Организатор"
    assert invited.json()["last_message_mine"] is True
    assert _unread(client, guest) == {"personal": 0, "event": 0, "threads": {}}

    new = _send(client, thread, owner, "Новое")
    reinvited = client.post(members_url, headers=owner.headers, json={"user_id": guest.id})
    assert reinvited.status_code == 200, reinvited.text
    assert reinvited.json()["member_count"] == 2
    assert _unread(client, guest) == {"personal": 0, "event": 1, "threads": {thread: 1}}

    messages = client.get(f"/api/chats/{thread}/messages", headers=guest.headers)
    assert [message["id"] for message in messages.json()] == [old, new]
    read_url = f"/api/chats/{thread}/read"
    assert client.post(read_url, headers=guest.headers, json={"message_id": old}).status_code == 204
    assert _unread(client, guest)["threads"] == {thread: 1}
    assert client.post(read_url, headers=guest.headers, json={"message_id": new}).status_code == 204
    assert _unread(client, guest) == {"personal": 0, "event": 0, "threads": {}}


@pytest.mark.parametrize("kind", ["personal", "event"])
def test_delete_chat_hides_history_and_unread_for_one_member(client, kind, user, other_user):
    sender, viewer = user, other_user
    outsider = register_user(client)
    if kind == "personal":
        created = client.post("/api/chats/personal", headers=sender.headers, json={"user_id": viewer.id})
    else:
        created = client.post("/api/chats/event", headers=sender.headers, json={"title": "Событие"})
    assert created.status_code == 200, created.text
    thread_id = created.json()["id"]
    url = f"/api/chats/{thread_id}"
    if kind == "event":
        invited = client.post(f"{url}/members", headers=sender.headers, json={"user_id": viewer.id})
        assert invited.status_code == 200, invited.text
    first = _send(client, thread_id, sender, "Первое")
    reply = _send(client, thread_id, viewer, "Ответ")
    archived = _send(client, thread_id, sender, "Старый секрет")
    assert client.post(f"{url}/read", headers=viewer.headers, json={"message_id": first}).status_code == 204
    assert _unread_response(client, viewer)["latest"]["message_id"] == archived
    sender_unread = _unread_response(client, sender)
    sender_list = client.get("/api/chats", headers=sender.headers, params={"kind": kind}).json()

    assert client.delete(url, headers=outsider.headers).status_code == 404
    assert client.delete("/api/chats/not-a-thread", headers=viewer.headers).status_code == 404
    for _ in range(2):
        deleted = client.delete(url, headers=viewer.headers)
        assert deleted.status_code == 204, deleted.text
        assert deleted.content == b""
    assert client.get("/api/chats", headers=viewer.headers, params={"kind": kind}).json() == []
    assert _unread_response(client, viewer) == {"personal": 0, "event": 0, "threads": {}, "latest": None}
    for after_id in (0, first, archived):
        hidden = client.get(f"{url}/messages", headers=viewer.headers, params={"after_id": after_id})
        assert hidden.status_code == 200, hidden.text
        assert hidden.json() == []
    assert client.get("/api/chats", headers=sender.headers, params={"kind": kind}).json() == sender_list
    assert _unread_response(client, sender) == sender_unread

    if kind == "personal":
        reopened = client.post("/api/chats/personal", headers=viewer.headers, json={"user_id": sender.id})
        assert reopened.status_code == 200, reopened.text
        assert reopened.json()["id"] == thread_id
        assert reopened.json()["title"] == sender.data["display_name"]
        assert reopened.json()["member_count"] == 2
        assert reopened.json()["last_message"] == ""
        assert reopened.json()["last_sender_name"] == ""
        assert reopened.json()["last_message_mine"] is False
    else:
        reinvited = client.post(f"{url}/members", headers=sender.headers, json={"user_id": viewer.id})
        assert reinvited.status_code == 200, reinvited.text
        assert reinvited.json()["member_count"] == 2
    assert client.get("/api/chats", headers=viewer.headers, params={"kind": kind}).json() == []

    newest = _send(client, thread_id, sender, "Новая история")
    assert client.post(f"{url}/read", headers=viewer.headers, json={"message_id": archived}).status_code == 204
    for after_id in (0, first, archived):
        messages = client.get(f"{url}/messages", headers=viewer.headers, params={"after_id": after_id})
        assert [message["id"] for message in messages.json()] == [newest]
    for after_id in (newest, 2**63 - 1):
        assert client.get(f"{url}/messages", headers=viewer.headers, params={"after_id": after_id}).json() == []
    assert client.get(f"{url}/messages", headers=viewer.headers, params={"after_id": 2**63}).status_code == 422
    listed = client.get("/api/chats", headers=viewer.headers, params={"kind": kind}).json()
    assert [(row["id"], row["last_message"]) for row in listed] == [(thread_id, "Новая история")]
    assert client.get("/api/chats", headers=viewer.headers, params={"kind": kind, "q": "секрет"}).json() == []
    unread = _unread_response(client, viewer)
    assert (unread[kind], unread["threads"]) == (1, {thread_id: 1})
    assert unread["latest"]["message_id"] == newest
    history = client.get(f"{url}/messages", headers=sender.headers)
    assert [message["id"] for message in history.json()] == [first, reply, archived, newest]

    assert client.delete(url, headers=viewer.headers).status_code == 204
    assert client.get(f"{url}/messages", headers=viewer.headers).json() == []
    assert client.get("/api/chats", headers=viewer.headers, params={"kind": kind}).json() == []
    assert _unread_response(client, viewer) == {"personal": 0, "event": 0, "threads": {}, "latest": None}


def test_delete_empty_personal_chat_and_restore_with_own_message(client, user, other_user):
    created = client.post("/api/chats/personal", headers=user.headers, json={"user_id": other_user.id})
    assert created.status_code == 200, created.text
    thread_id = created.json()["id"]
    url = f"/api/chats/{thread_id}"
    assert client.delete(url, headers=user.headers).status_code == 204
    assert client.get("/api/chats", headers=user.headers).json() == []
    assert [row["id"] for row in client.get("/api/chats", headers=other_user.headers).json()] == [thread_id]
    reopened = client.post("/api/chats/personal", headers=user.headers, json={"user_id": other_user.id})
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["id"] == thread_id
    assert client.get("/api/chats", headers=user.headers).json() == []
    first = _send(client, thread_id, user, "Первое после удаления")
    assert [row["id"] for row in client.get(f"{url}/messages", headers=user.headers).json()] == [first]
    assert [row["id"] for row in client.get("/api/chats", headers=user.headers).json()] == [thread_id]
    assert _unread(client, user)["threads"] == {}
    assert _unread(client, other_user)["threads"] == {thread_id: 1}


def test_delete_chat_keeps_other_unread_threads_and_falls_back_to_their_preview(client, user, other_user):
    dm = client.post("/api/chats/personal", headers=user.headers, json={"user_id": other_user.id})
    group = client.post("/api/chats/event", headers=user.headers, json={"title": "Событие"})
    assert dm.status_code == group.status_code == 200
    personal_id, event_id = dm.json()["id"], group.json()["id"]
    invited = client.post(f"/api/chats/{event_id}/members", headers=user.headers, json={"user_id": other_user.id})
    assert invited.status_code == 200, invited.text
    remains = _send(client, event_id, user, "Останется в превью")
    archived = _send(client, personal_id, user, "Исчезнет из превью")
    assert _unread_response(client, other_user)["latest"]["message_id"] == archived
    assert client.delete(f"/api/chats/{personal_id}", headers=other_user.headers).status_code == 204
    assert _unread_response(client, other_user) == {
        "personal": 0, "event": 1, "threads": {event_id: 1},
        "latest": {
            "message_id": remains, "thread_id": event_id,
            "sender_name": user.data["display_name"], "text": "Останется в превью",
        },
    }


@pytest.mark.parametrize("send_first", [False, True])
def test_delete_and_send_serialize_cutoff_in_sqlite(client, user, other_user, send_first):
    created = client.post("/api/chats/personal", headers=user.headers, json={"user_id": other_user.id})
    assert created.status_code == 200, created.text
    thread_id = created.json()["id"]
    url = f"/api/chats/{thread_id}"
    _send(client, thread_id, user, "Старое")

    send_sql = "INSERT INTO chat_messages "
    delete_sql = "UPDATE chat_members SET deleted_through_message_id="
    first_sql, second_sql = (send_sql, delete_sql) if send_first else (delete_sql, send_sql)
    first_wrote, second_entered_write, release_first = Event(), Event(), Event()

    def hold_first(_conn, _cursor, statement, _parameters, _context, _executemany):
        if statement.startswith(first_sql):
            first_wrote.set()
            assert release_first.wait(10), "Первый запрос не получил разрешение на commit"

    def observe_second(_conn, _cursor, statement, _parameters, _context, _executemany):
        if statement.startswith(second_sql):
            second_entered_write.set()

    def send():
        return _send(client, thread_id, user, "Параллельное сообщение")

    def delete():
        response = client.delete(url, headers=other_user.headers)
        assert response.status_code == 204, response.text

    event.listen(engine, "before_cursor_execute", observe_second)
    event.listen(engine, "after_cursor_execute", hold_first)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first_action, second_action = (send, delete) if send_first else (delete, send)
            first_result = pool.submit(first_action)
            try:
                assert first_wrote.wait(10), "Первый запрос не начал запись"
                second_result = pool.submit(second_action)
                assert second_entered_write.wait(10), "Второй запрос не начал запись"
            finally:
                release_first.set()
            first_value, second_value = first_result.result(), second_result.result()
            sent = first_value if send_first else second_value
    finally:
        event.remove(engine, "after_cursor_execute", hold_first)
        event.remove(engine, "before_cursor_execute", observe_second)

    messages = client.get(f"{url}/messages", headers=other_user.headers)
    assert [row["id"] for row in messages.json()] == ([] if send_first else [sent])
    assert _unread(client, other_user)["threads"] == ({} if send_first else {thread_id: 1})
