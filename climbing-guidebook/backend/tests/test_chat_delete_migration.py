from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import db
from app.models import ChatMember, ChatMessage, ChatThread, User
from app.routers.chats import delete_chat, get_unread, list_chats, list_messages


def test_delete_marker_migration_preserves_existing_history_and_cursors(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    monkeypatch.setattr(db, "engine", engine)
    try:
        db.Base.metadata.create_all(
            bind=engine, tables=[table for table in db.Base.metadata.sorted_tables if table.name != "chat_members"],
        )
        archived_id = 2**31 + 1
        with engine.begin() as conn:
            conn.exec_driver_sql(
                """
                CREATE TABLE chat_members (
                    thread_id VARCHAR(36) NOT NULL REFERENCES chat_threads (id),
                    user_id VARCHAR(36) NOT NULL REFERENCES users (id),
                    joined_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    last_read_message_id BIGINT NOT NULL DEFAULT 0,
                    PRIMARY KEY (thread_id, user_id)
                )
                """
            )
            conn.execute(User.__table__.insert(), [
                {"id": "alice", "email": "alice@test.local", "password_hash": "unused"},
                {"id": "bob", "email": "bob@test.local", "password_hash": "unused"},
            ])
            conn.execute(ChatThread.__table__.insert(), {"id": "thread", "kind": "personal", "created_by": "alice"})
            conn.exec_driver_sql(
                "INSERT INTO chat_members (thread_id, user_id, last_read_message_id) "
                "VALUES ('thread', 'alice', 0), ('thread', 'bob', 3)"
            )
            conn.execute(ChatMessage.__table__.insert(), [
                {"id": 3, "thread_id": "thread", "user_id": "alice", "body": "Прочитанное"},
                {"id": archived_id, "thread_id": "thread", "user_id": "alice", "body": "Непрочитанное"},
            ])

        db.ensure_optional_columns()
        with Session(engine) as session:
            bob = session.get(User, "bob")
            member = session.get(ChatMember, ("thread", "bob"))
            assert member.deleted_through_message_id is None
            assert member.last_read_message_id == 3
            assert [row.id for row in list_messages("thread", 0, bob, session)] == [3, archived_id]
            assert [row.id for row in list_chats("personal", "", bob, session)] == ["thread"]
            assert get_unread(bob, session).threads == {"thread": 1}
            assert delete_chat("thread", bob, session).status_code == 204

        db.ensure_optional_columns()
        with Session(engine) as session:
            alice, bob = (session.get(User, user_id) for user_id in ("alice", "bob"))
            member = session.get(ChatMember, ("thread", "bob"))
            assert member.deleted_through_message_id == archived_id
            assert member.last_read_message_id == 3
            assert list_messages("thread", 0, bob, session) == []
            assert list_chats("personal", "", bob, session) == []
            assert get_unread(bob, session).threads == {}
            assert [row.id for row in list_messages("thread", 0, alice, session)] == [3, archived_id]
    finally:
        engine.dispose()
