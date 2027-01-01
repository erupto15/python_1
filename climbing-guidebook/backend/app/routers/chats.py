from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, insert, literal, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app import schemas
from app.config import settings
from app.db import get_db
from app.deps import get_current_user
from app.models import ChatMember, ChatMessage, ChatMessageAttachment, ChatThread, User

router = APIRouter(prefix="/chats", tags=["chats"])


def _member(db: Session, thread_id: str, user_id: str) -> ChatMember | None:
    return db.get(ChatMember, {"thread_id": thread_id, "user_id": user_id})


def _require_member(db: Session, thread_id: str, user: User, *, lock_thread: bool = False) -> ChatThread:
    if not _member(db, thread_id, user.id):
        raise HTTPException(status_code=404, detail="Чат не найден")
    thread = db.get(ChatThread, thread_id, with_for_update=lock_thread)
    if not thread:
        raise HTTPException(status_code=404, detail="Чат не найден")
    return thread


def _thread_title(db: Session, thread: ChatThread, viewer_id: str) -> str:
    if thread.kind == "event":
        return thread.title
    other = (
        db.query(User)
        .join(ChatMember, ChatMember.user_id == User.id)
        .filter(ChatMember.thread_id == thread.id, ChatMember.user_id != viewer_id)
        .first()
    )
    return other.display_name if other else "Чат"


def _visible_message():
    return ChatMessage.id > func.coalesce(ChatMember.deleted_through_message_id, 0)


def _thread_previews(viewer_id: str):
    last_visible_id = (
        select(ChatMessage.id)
        .where(ChatMessage.thread_id == ChatMember.thread_id, _visible_message())
        .order_by(ChatMessage.id.desc())
        .limit(1)
        .correlate(ChatMember)
        .scalar_subquery()
    )
    return (
        select(ChatThread, ChatMessage, User.display_name)
        .join(ChatMember, ChatMember.thread_id == ChatThread.id)
        .outerjoin(ChatMessage, ChatMessage.id == last_visible_id)
        .outerjoin(User, User.id == ChatMessage.user_id)
        .options(selectinload(ChatMessage.attachments))
        .where(ChatMember.user_id == viewer_id)
    )


def _serialize_thread(
    db: Session,
    viewer_id: str,
    thread: ChatThread,
    last: ChatMessage | None,
    last_sender_name: str | None,
) -> schemas.ChatThreadRead:
    members = db.query(func.count(ChatMember.user_id)).filter(ChatMember.thread_id == thread.id).scalar() or 0
    return schemas.ChatThreadRead(
        id=thread.id,
        kind=thread.kind,  # type: ignore[arg-type]
        title=_thread_title(db, thread, viewer_id),
        last_message=_last_message_preview(last),
        last_sender_name=last_sender_name or "",
        last_message_mine=last is not None and last.user_id == viewer_id,
        last_message_id=last.id if last else 0,
        last_at=last.created_at if last else thread.created_at,
        member_count=int(members),
    )


def _preview_thread(db: Session, thread_id: str, viewer_id: str) -> schemas.ChatThreadRead:
    row = db.execute(_thread_previews(viewer_id).where(ChatThread.id == thread_id)).one()
    return _serialize_thread(db, viewer_id, *row)


def _last_message_preview(message: ChatMessage | None) -> str:
    if not message:
        return ""
    body = (message.body or "").strip()
    if body:
        return body
    kinds = {item.media_kind for item in message.attachments}
    if kinds == {"video"}:
        return "Видео"
    if kinds == {"image"}:
        return "Фото"
    if kinds:
        return "Вложение"
    return ""


def _serialize_message(message: ChatMessage, user: User, viewer_id: str) -> schemas.ChatMessageRead:
    return schemas.ChatMessageRead(
        id=message.id,
        thread_id=message.thread_id,
        user_id=message.user_id,
        display_name=user.display_name,
        body=message.body,
        created_at=message.created_at,
        mine=message.user_id == viewer_id,
        attachments=[schemas.ChatMessageAttachmentRead.model_validate(item) for item in message.attachments],
    )


def _validate_attachments(attachments: list[schemas.ChatMessageAttachmentIn]) -> None:
    if len(attachments) > 8:
        raise HTTPException(status_code=422, detail="Можно прикрепить не больше 8 файлов")
    prefix = settings.media_url_prefix.rstrip("/") + "/"
    for item in attachments:
        url = (item.file_url or "").strip()
        if not url.startswith(prefix):
            raise HTTPException(status_code=422, detail="Некорректная ссылка на файл")


def _find_personal(db: Session, user_a: str, user_b: str) -> ChatThread | None:
    mine = db.query(ChatMember.thread_id).filter(ChatMember.user_id == user_a)
    theirs = db.query(ChatMember.thread_id).filter(ChatMember.user_id == user_b)
    return (
        db.query(ChatThread)
        .filter(ChatThread.kind == "personal", ChatThread.id.in_(mine), ChatThread.id.in_(theirs))
        .first()
    )


@router.get("/people", response_model=list[schemas.ChatPersonRead])
def search_people(
    q: str = Query(default="", max_length=80),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[schemas.ChatPersonRead]:
    term = q.strip()
    query = db.query(User).filter(User.is_active.is_(True), User.id != current.id)
    if term:
        query = query.filter(User.display_name.ilike(f"%{term}%"))
    rows = query.order_by(User.display_name.asc()).limit(20).all()
    return [schemas.ChatPersonRead(id=row.id, display_name=row.display_name) for row in rows]


@router.get("/unread", response_model=schemas.ChatUnreadRead)
def get_unread(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> schemas.ChatUnreadRead:
    rows = db.execute(
        select(ChatMember.thread_id, ChatThread.kind, func.count(ChatMessage.id), func.max(ChatMessage.id))
        .join(ChatThread, ChatThread.id == ChatMember.thread_id)
        .join(ChatMessage, ChatMessage.thread_id == ChatMember.thread_id)
        .where(
            ChatMember.user_id == current.id,
            _visible_message(),
            ChatMessage.id > ChatMember.last_read_message_id,
            ChatMessage.user_id != current.id,
        )
        .group_by(ChatMember.thread_id, ChatThread.kind)
    )
    totals = {"personal": 0, "event": 0}
    threads = {}
    latest_id = 0
    for thread_id, kind, count, max_id in rows:
        totals[kind] += count
        threads[thread_id] = count
        latest_id = max(latest_id, max_id)
    latest = None
    if latest_id:
        row = db.execute(
            select(ChatMessage, User.display_name)
            .join(User, User.id == ChatMessage.user_id)
            .options(selectinload(ChatMessage.attachments))
            .where(ChatMessage.id == latest_id)
        ).one_or_none()
        if row is not None:
            message, sender_name = row
            latest = schemas.ChatUnreadPreview(
                message_id=message.id,
                thread_id=message.thread_id,
                sender_name=sender_name,
                text=_last_message_preview(message)[:240],
            )
    return schemas.ChatUnreadRead(personal=totals["personal"], event=totals["event"], threads=threads, latest=latest)


@router.get("", response_model=list[schemas.ChatThreadRead])
def list_chats(
    kind: str = Query(default="personal"),
    q: str = Query(default="", max_length=80),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[schemas.ChatThreadRead]:
    if kind not in ("personal", "event"):
        raise HTTPException(status_code=422, detail="Неизвестный тип чата")
    threads = db.execute(
        _thread_previews(current.id)
        .where(
            ChatThread.kind == kind,
            or_(ChatMember.deleted_through_message_id.is_(None), ChatMessage.id.is_not(None)),
        )
        .order_by(ChatThread.updated_at.desc())
    )
    items = [_serialize_thread(db, current.id, *row) for row in threads]
    term = q.strip().lower()
    if term:
        items = [
            item
            for item in items
            if term in item.title.lower() or term in (item.last_message or "").lower()
        ]
    return items


@router.post("/personal", response_model=schemas.ChatThreadRead)
def open_personal_chat(
    payload: schemas.ChatPersonalCreate,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> schemas.ChatThreadRead:
    if payload.user_id == current.id:
        raise HTTPException(status_code=422, detail="Нельзя открыть чат с собой")
    other = db.get(User, payload.user_id)
    if not other or not other.is_active:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    existing = _find_personal(db, current.id, other.id)
    if existing:
        return _preview_thread(db, existing.id, current.id)
    thread = ChatThread(kind="personal", title="", created_by=current.id)
    db.add(thread)
    db.flush()
    thread_id = thread.id
    db.add(ChatMember(thread_id=thread_id, user_id=current.id))
    db.add(ChatMember(thread_id=thread_id, user_id=other.id))
    db.commit()
    return _preview_thread(db, thread_id, current.id)


@router.post("/event", response_model=schemas.ChatThreadRead)
def create_event_chat(
    payload: schemas.ChatEventCreate,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> schemas.ChatThreadRead:
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="Укажите название")
    thread = ChatThread(kind="event", title=title, created_by=current.id)
    db.add(thread)
    db.flush()
    thread_id = thread.id
    db.add(ChatMember(thread_id=thread_id, user_id=current.id))
    db.commit()
    return _preview_thread(db, thread_id, current.id)


@router.post("/{thread_id}/members", response_model=schemas.ChatThreadRead)
def add_event_member(
    thread_id: str,
    payload: schemas.ChatMemberAdd,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> schemas.ChatThreadRead:
    thread = _require_member(db, thread_id, current, lock_thread=True)
    if thread.kind != "event":
        raise HTTPException(status_code=422, detail="В личный чат нельзя добавить третьего")
    other = db.get(User, payload.user_id)
    if not other or not other.is_active:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    # Take the archive cutoff in the same statement as the insert. An existing
    # membership must keep its cursor, even when the invitation is repeated.
    archive_end = (
        select(func.coalesce(func.max(ChatMessage.id), 0))
        .where(ChatMessage.thread_id == thread_id)
        .scalar_subquery()
    )
    membership_exists = (
        select(ChatMember.user_id)
        .where(ChatMember.thread_id == thread_id, ChatMember.user_id == other.id)
        .exists()
    )
    db.execute(
        insert(ChatMember).from_select(
            ["thread_id", "user_id", "last_read_message_id"],
            select(literal(thread_id), literal(other.id), archive_end).where(~membership_exists),
        )
    )
    db.commit()
    return _preview_thread(db, thread_id, current.id)


@router.delete("/{thread_id}", status_code=204)
def delete_chat(
    thread_id: str,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    # Share the sender's thread lock in PostgreSQL. In SQLite the UPDATE itself
    # takes the writer lock, so the cutoff must be read within that statement.
    _require_member(db, thread_id, current, lock_thread=True)
    cutoff = (
        select(func.coalesce(func.max(ChatMessage.id), 0))
        .where(ChatMessage.thread_id == thread_id)
        .scalar_subquery()
    )
    db.execute(
        update(ChatMember)
        .where(
            ChatMember.thread_id == thread_id,
            ChatMember.user_id == current.id,
            or_(ChatMember.deleted_through_message_id.is_(None), ChatMember.deleted_through_message_id < cutoff),
        )
        .values(deleted_through_message_id=cutoff)
    )
    db.commit()
    return Response(status_code=204)


@router.post("/{thread_id}/read", status_code=204)
def mark_chat_read(
    thread_id: str,
    payload: schemas.ChatMarkRead,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    _require_member(db, thread_id, current)
    message_id = db.scalar(
        select(ChatMessage.id).where(ChatMessage.id == payload.message_id, ChatMessage.thread_id == thread_id)
    )
    if message_id is None:
        raise HTTPException(status_code=404, detail="Сообщение не найдено")
    db.execute(
        update(ChatMember)
        .where(
            ChatMember.thread_id == thread_id,
            ChatMember.user_id == current.id,
            ChatMember.last_read_message_id < message_id,
        )
        .values(last_read_message_id=message_id)
    )
    db.commit()
    return Response(status_code=204)


@router.get("/{thread_id}/messages", response_model=list[schemas.ChatMessageRead])
def list_messages(
    thread_id: str,
    after_id: int = Query(default=0, ge=0, le=2**63 - 1),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[schemas.ChatMessageRead]:
    _require_member(db, thread_id, current)
    query = (
        db.query(ChatMessage, User)
        .join(User, User.id == ChatMessage.user_id)
        .join(ChatMember, ChatMember.thread_id == ChatMessage.thread_id)
        .options(selectinload(ChatMessage.attachments))
        .filter(ChatMessage.thread_id == thread_id, ChatMember.user_id == current.id, _visible_message())
    )
    if after_id:
        query = query.filter(ChatMessage.id > after_id)
    rows = query.order_by(ChatMessage.id.asc()).limit(200).all()
    return [_serialize_message(message, user, current.id) for message, user in rows]


@router.post("/{thread_id}/messages", response_model=schemas.ChatMessageRead)
def send_message(
    thread_id: str,
    payload: schemas.ChatMessageCreate,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> schemas.ChatMessageRead:
    # PostgreSQL sequences are assigned before commit. Serialize sends within a
    # thread (and with member additions) so a lower ID cannot appear after a higher one.
    thread = _require_member(db, thread_id, current, lock_thread=True)
    body = payload.body.strip()
    _validate_attachments(payload.attachments)
    if not body and not payload.attachments:
        raise HTTPException(status_code=422, detail="Пустое сообщение")
    message = ChatMessage(thread_id=thread.id, user_id=current.id, body=body)
    for attachment in payload.attachments:
        message.attachments.append(ChatMessageAttachment(**attachment.model_dump()))
    db.add(message)
    thread.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(message)
    return _serialize_message(message, current, current.id)
