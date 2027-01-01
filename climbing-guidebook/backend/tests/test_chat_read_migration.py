from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import db
from app.models import ChatMember, ChatMessage, ChatThread, User
from app.routers.chats import get_unread


def test_chat_read_migration_keeps_legacy_history_read(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    monkeypatch.setattr(db, "engine", engine)
    try:
        db.Base.metadata.create_all(
            bind=engine, tables=[table for table in db.Base.metadata.sorted_tables if table.name != "chat_members"],
        )
        with engine.begin() as conn:
            conn.exec_driver_sql(
                """
                CREATE TABLE chat_members (
                    thread_id VARCHAR(36) NOT NULL REFERENCES chat_threads (id),
                    user_id VARCHAR(36) NOT NULL REFERENCES users (id),
                    joined_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (thread_id, user_id)
                )
                """
            )
            conn.execute(User.__table__.insert(), [
                {"id": "alice", "email": "alice@test.local", "password_hash": "unused"},
                {"id": "bob", "email": "bob@test.local", "password_hash": "unused"},
            ])
            conn.execute(ChatThread.__table__.insert(), [
                {"id": "personal", "kind": "personal", "created_by": "alice"},
                {"id": "event", "kind": "event", "created_by": "bob"},
                {"id": "empty", "kind": "event", "created_by": "bob"},
            ])
            conn.exec_driver_sql(
                "INSERT INTO chat_members (thread_id, user_id) VALUES "
                "('personal', 'alice'), ('personal', 'bob'), ('event', 'bob'), ('empty', 'bob')"
            )
            conn.execute(ChatMessage.__table__.insert(), [
                {"id": 11, "thread_id": "personal", "user_id": "alice", "body": "Архив"},
                {"id": 14, "thread_id": "event", "user_id": "bob", "body": "Другой архив"},
            ])

        db.ensure_optional_columns()
        with Session(engine) as session:
            markers = select(ChatMember.thread_id, ChatMember.last_read_message_id).where(ChatMember.user_id == "bob")
            assert dict(session.execute(markers).tuples().all()) == {"personal": 11, "event": 14, "empty": 0}
            bob = session.get(User, "bob")
            assert get_unread(bob, session).model_dump(include={"personal", "event", "threads"}) == {
                "personal": 0, "event": 0, "threads": {},
            }
            session.add(ChatMessage(id=15, thread_id="personal", user_id="alice", body="После обновления"))
            session.commit()

        # A restart must not move existing cursors or mark the new message read.
        db.ensure_optional_columns()
        with Session(engine) as session:
            assert dict(session.execute(markers).tuples().all()) == {"personal": 11, "event": 14, "empty": 0}
            bob = session.get(User, "bob")
            assert get_unread(bob, session).model_dump(include={"personal", "event", "threads"}) == {
                "personal": 1, "event": 0, "threads": {"personal": 1},
            }
    finally:
        engine.dispose()
