from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RegisterRequest(BaseModel):
    """Строгая валидация полей — в роутере, чтобы detail ошибок был строкой на русском."""

    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)
    display_name: str = Field(max_length=1024)


class LoginRequest(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)


class PasswordResetRequest(BaseModel):
    email: str = Field(max_length=320)


class PasswordChangeRequest(BaseModel):
    current_password: Optional[str] = Field(default=None, max_length=1024)
    new_password: str = Field(max_length=1024)


class OkResponse(BaseModel):
    ok: bool = True


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    display_name: str
    is_active: bool
    must_change_password: bool = False
    created_at: datetime
    telegram_id: Optional[int] = None
    telegram_username: Optional[str] = None
    telegram_photo_url: Optional[str] = None


class UserPublicRead(BaseModel):
    """Публичный профиль без email."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    display_name: str
    telegram_username: Optional[str] = None
    telegram_photo_url: Optional[str] = None
    created_at: datetime


class UserProfileRead(UserPublicRead):
    sends_count: int = 0
    styles_count: int = 0
    ratings_count: int = 0
    created_routes_count: int = 0
    created_boulders_count: int = 0
    # Обратная совместимость (styles_count)
    attempts_count: int = 0


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: Optional[UserRead] = None


class AreaCreate(BaseModel):
    name: str = Field(max_length=255)
    description: Optional[str] = None
    access: Optional[str] = None
    season: Optional[str] = None
    parking: Optional[str] = None
    approach: Optional[str] = None
    warnings: Optional[str] = None
    image_url: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    created_by: Optional[str] = None


class AreaUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    access: Optional[str] = None
    season: Optional[str] = None
    parking: Optional[str] = None
    approach: Optional[str] = None
    warnings: Optional[str] = None
    image_url: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class AreaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: Optional[str]
    access: Optional[str]
    season: Optional[str]
    parking: Optional[str]
    approach: Optional[str]
    warnings: Optional[str]
    image_url: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None


class SectorCreate(BaseModel):
    name: str = Field(max_length=255)
    description: Optional[str] = None
    access: Optional[str] = None
    season: Optional[str] = None
    parking: Optional[str] = None
    approach: Optional[str] = None
    warnings: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    created_by: Optional[str] = None


class SectorUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    access: Optional[str] = None
    season: Optional[str] = None
    parking: Optional[str] = None
    approach: Optional[str] = None
    warnings: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class SectorRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    area_id: int
    name: str
    description: Optional[str]
    access: Optional[str]
    season: Optional[str]
    parking: Optional[str]
    approach: Optional[str]
    warnings: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None


class RouteCreate(BaseModel):
    sector_id: int
    area_id: int
    name: str = Field(max_length=255)
    author_name: Optional[str] = Field(None, max_length=120)
    description: Optional[str] = None
    grade: str = Field(max_length=32)
    length_m: Optional[float] = None
    bolts: Optional[int] = None
    sector_label: Optional[str] = Field(None, max_length=255)
    category: Optional[str] = Field(None, max_length=64)
    rating: Optional[float] = Field(None, ge=0, le=3)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    sort_order: Optional[int] = None
    created_by: Optional[str] = None


class RouteUpdate(BaseModel):
    sector_id: Optional[int] = None
    area_id: Optional[int] = None
    name: Optional[str] = Field(None, max_length=255)
    author_name: Optional[str] = Field(None, max_length=120)
    description: Optional[str] = None
    grade: Optional[str] = Field(None, max_length=32)
    length_m: Optional[float] = None
    bolts: Optional[int] = None
    sector_label: Optional[str] = Field(None, max_length=255)
    category: Optional[str] = Field(None, max_length=64)
    rating: Optional[float] = Field(None, ge=0, le=3)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    sort_order: Optional[int] = None


class RouteReorderRequest(BaseModel):
    ordered_ids: list[int] = Field(min_length=1)


class RouteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sector_id: int
    area_id: int
    created_by: Optional[str]
    name: str
    author_name: Optional[str] = None
    description: Optional[str]
    grade: str
    length_m: Optional[float]
    bolts: Optional[int]
    sector_label: Optional[str]
    category: Optional[str]
    rating: Optional[float]
    latitude: Optional[float]
    longitude: Optional[float]
    sort_order: int = 0
    send_count: int = 0
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime]


class BoulderCreate(BaseModel):
    sector_id: int
    area_id: int
    name: str = Field(max_length=255)
    author_name: Optional[str] = Field(None, max_length=120)
    description: Optional[str] = None
    grade: str = Field(max_length=32)
    category: Optional[str] = Field(None, max_length=64)
    rating: Optional[float] = Field(None, ge=0, le=3)
    height_m: Optional[float] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    created_by: Optional[str] = None


class BoulderUpdate(BaseModel):
    sector_id: Optional[int] = None
    area_id: Optional[int] = None
    name: Optional[str] = Field(None, max_length=255)
    author_name: Optional[str] = Field(None, max_length=120)
    description: Optional[str] = None
    grade: Optional[str] = Field(None, max_length=32)
    category: Optional[str] = Field(None, max_length=64)
    rating: Optional[float] = Field(None, ge=0, le=3)
    height_m: Optional[float] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class BoulderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sector_id: int
    area_id: int
    created_by: Optional[str]
    name: str
    author_name: Optional[str] = None
    description: Optional[str]
    grade: str
    category: Optional[str]
    rating: Optional[float]
    height_m: Optional[float]
    latitude: Optional[float]
    longitude: Optional[float]
    send_count: int = 0
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime]


class PhotoCreate(BaseModel):
    climb_type: Literal["route", "boulder"]
    route_id: Optional[int] = None
    boulder_id: Optional[int] = None
    image_url: str
    description: Optional[str] = None
    file_name: Optional[str] = Field(None, max_length=255)
    mime_type: Optional[str] = Field(None, max_length=128)
    file_size_bytes: Optional[int] = None
    markup: Optional[dict[str, Any]] = None
    photo_role: Optional[Literal["start_holds"]] = None


class PhotoUpdate(BaseModel):
    image_url: Optional[str] = None
    description: Optional[str] = None
    file_name: Optional[str] = Field(None, max_length=255)
    mime_type: Optional[str] = Field(None, max_length=128)
    file_size_bytes: Optional[int] = None
    markup: Optional[dict[str, Any]] = None
    photo_role: Optional[Literal["start_holds"]] = None


class PhotoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    climb_type: str
    route_id: Optional[int]
    boulder_id: Optional[int]
    uploaded_by: Optional[str]
    image_url: str
    description: Optional[str]
    climb_name: Optional[str]
    climb_category: Optional[str]
    file_name: Optional[str]
    mime_type: Optional[str]
    file_size_bytes: Optional[int]
    markup: Optional[dict[str, Any]]
    photo_role: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class VideoCreate(BaseModel):
    climb_type: Literal["route", "boulder"]
    route_id: Optional[int] = None
    boulder_id: Optional[int] = None
    file_url: str
    description: Optional[str] = None
    file_name: Optional[str] = Field(None, max_length=255)
    mime_type: Optional[str] = Field(None, max_length=128)
    file_size_bytes: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None
    duration_sec: Optional[float] = None


class VideoUpdate(BaseModel):
    file_url: Optional[str] = None
    description: Optional[str] = None
    file_name: Optional[str] = Field(None, max_length=255)
    mime_type: Optional[str] = Field(None, max_length=128)
    file_size_bytes: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None
    duration_sec: Optional[float] = None


class VideoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    climb_type: str
    route_id: Optional[int]
    boulder_id: Optional[int]
    uploaded_by: Optional[str]
    file_url: str
    description: Optional[str]
    file_name: Optional[str]
    mime_type: Optional[str]
    file_size_bytes: Optional[int]
    width: Optional[int]
    height: Optional[int]
    duration_sec: Optional[float]
    created_at: datetime
    updated_at: datetime


MediaKind = Literal["image", "video"]


class CommentAttachmentIn(BaseModel):
    media_kind: MediaKind
    file_url: str
    file_name: Optional[str] = Field(None, max_length=255)
    mime_type: Optional[str] = Field(None, max_length=128)
    file_size_bytes: Optional[int] = None


class CommentAttachmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    comment_id: int
    media_kind: str
    file_url: str
    file_name: Optional[str]
    mime_type: Optional[str]
    file_size_bytes: Optional[int]
    created_at: datetime


class MediaUploadResponse(BaseModel):
    url: str
    file_name: Optional[str] = None
    mime_type: Optional[str] = None
    file_size_bytes: int
    media_kind: MediaKind


class CommentCreate(BaseModel):
    climb_type: Literal["route", "boulder"]
    route_id: Optional[int] = None
    boulder_id: Optional[int] = None
    body: str
    parent_id: Optional[int] = None
    attachments: list[CommentAttachmentIn] = Field(default_factory=list)


class CommentUpdate(BaseModel):
    body: str


class CommentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: str
    climb_type: str
    route_id: Optional[int]
    boulder_id: Optional[int]
    parent_id: Optional[int]
    body: str
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime]
    attachments: list[CommentAttachmentRead] = Field(default_factory=list)
    author_name: Optional[str] = None
    author_photo_url: Optional[str] = None


AscentStyle = Literal["onsight", "flash", "redpoint"]


class AscentCreate(BaseModel):
    climb_type: Literal["route", "boulder"]
    route_id: Optional[int] = None
    boulder_id: Optional[int] = None
    status: Literal["send", "attempt"] = "send"
    ascent_style: Optional[AscentStyle] = None
    tries: int = Field(default=1, ge=1, le=999)
    notes: Optional[str] = Field(None, max_length=2000)
    stars: Optional[int] = Field(None, ge=1, le=3, description="Оценка качества (трассы)")
    felt_grade: Optional[str] = Field(None, max_length=32, description="Кажущаяся категория")

    @field_validator("ascent_style", mode="before")
    @classmethod
    def normalize_style(cls, v: object) -> object:
        if v is None or v == "":
            return None
        return str(v).strip().lower()


class AscentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: str
    climb_type: str
    route_id: Optional[int]
    boulder_id: Optional[int]
    status: str
    ascent_style: Optional[str] = None
    tries: int
    notes: Optional[str]
    logged_at: datetime
    created_at: datetime


class AscentReadEnriched(AscentRead):
    climb_name: str = ""
    climb_grade: str = ""
    structure_label: Optional[str] = None
    climb_deleted: bool = False


class ClimbRatingUpsert(BaseModel):
    climb_type: Literal["route", "boulder"]
    route_id: Optional[int] = None
    boulder_id: Optional[int] = None
    stars: int = Field(ge=1, le=3)
    felt_grade: Optional[str] = Field(None, max_length=32)


class ClimbRatingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: str
    climb_type: str
    route_id: Optional[int]
    boulder_id: Optional[int]
    stars: int
    felt_grade: Optional[str]
    created_at: datetime
    updated_at: datetime


class ClimbSendEntry(BaseModel):
    user_display_name: str
    ascent_style: Optional[str] = None
    tries: int = 1
    logged_at: datetime


class ClimbCommunityStats(BaseModel):
    climb_type: str
    route_id: Optional[int] = None
    boulder_id: Optional[int] = None
    send_count: int = 0
    attempt_count: int = 0
    ratings_count: int = 0
    avg_stars: Optional[float] = None
    display_stars: Optional[float] = None
    admin_stars: Optional[float] = None
    felt_grades: list[str] = Field(default_factory=list)
    recent_sends: list[ClimbSendEntry] = Field(default_factory=list)
    my_status: Optional[str] = None
    my_tries: Optional[int] = None
    my_stars: Optional[int] = None
    my_felt_grade: Optional[str] = None
    liked: bool = False
    like_count: int = 0


class ClimbLikeToggle(BaseModel):
    climb_type: Literal["route", "boulder"]
    route_id: Optional[int] = None
    boulder_id: Optional[int] = None


class ClimbLikeState(BaseModel):
    liked: bool


class ClimbLikeItem(BaseModel):
    climb_type: Literal["route", "boulder"]
    route_id: Optional[int] = None
    boulder_id: Optional[int] = None


class MyAscentSummary(BaseModel):
    sent_route_ids: list[int] = Field(default_factory=list)
    sent_boulder_ids: list[int] = Field(default_factory=list)
    attempted_route_ids: list[int] = Field(default_factory=list)
    attempted_boulder_ids: list[int] = Field(default_factory=list)


class LeaderboardRow(BaseModel):
    rank: int
    user_id: str
    display_name: str
    telegram_username: Optional[str] = None
    route_points: int = 0
    boulder_points: int = 0
    total_points: int = 0
    route_top_count: int = 0
    boulder_top_count: int = 0
    route_rank: Optional[int] = None
    boulder_rank: Optional[int] = None


class LeaderboardRead(BaseModel):
    top_performances: int = 10
    months: int = 12
    rows: list[LeaderboardRow] = Field(default_factory=list)
    my_rank: Optional[int] = None
    my_row: Optional[LeaderboardRow] = None
    my_route_rank: Optional[int] = None
    my_boulder_rank: Optional[int] = None


MapFeatureType = Literal["trail", "parking", "camping", "area_sign", "sector_sign"]


class MapFeatureCreate(BaseModel):
    area_id: Optional[int] = None
    sector_id: Optional[int] = None
    feature_type: MapFeatureType
    label: Optional[str] = Field(None, max_length=255)
    geometry: dict[str, Any]
    properties: Optional[dict[str, Any]] = None
    created_by: Optional[str] = None


class MapFeatureUpdate(BaseModel):
    area_id: Optional[int] = None
    sector_id: Optional[int] = None
    feature_type: Optional[MapFeatureType] = None
    label: Optional[str] = Field(None, max_length=255)
    geometry: Optional[dict[str, Any]] = None
    properties: Optional[dict[str, Any]] = None


class MapFeatureRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    area_id: Optional[int]
    sector_id: Optional[int]
    feature_type: str
    label: Optional[str]
    geometry: dict[str, Any]
    properties: Optional[dict[str, Any]]
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime


AssistantKind = Literal["area", "sector", "route", "boulder"]


class AssistantDraft(BaseModel):
    kind: AssistantKind
    name: str = ""
    description: str = ""
    grade: Optional[str] = None
    area_name: Optional[str] = None
    sector_name: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    source: str = "heuristic"
    note: Optional[str] = None


class ChatPersonRead(BaseModel):
    id: str
    display_name: str


class ChatThreadRead(BaseModel):
    id: str
    kind: Literal["personal", "event"]
    title: str
    last_message: str = ""
    last_sender_name: str = ""
    last_message_mine: bool = False
    last_message_id: int = 0
    last_at: Optional[datetime] = None
    member_count: int = 0


class ChatUnreadPreview(BaseModel):
    message_id: int
    thread_id: str
    sender_name: str
    text: str


class ChatUnreadRead(BaseModel):
    personal: int
    event: int
    threads: dict[str, int]
    latest: ChatUnreadPreview | None = None


class ChatMarkRead(BaseModel):
    message_id: int = Field(strict=True, gt=0, le=2**63 - 1)


class ChatPersonalCreate(BaseModel):
    user_id: str = Field(min_length=1, max_length=36)


class ChatEventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=80)


class ChatMemberAdd(BaseModel):
    user_id: str = Field(min_length=1, max_length=36)


class ChatMessageAttachmentIn(BaseModel):
    media_kind: MediaKind
    file_url: str
    file_name: Optional[str] = Field(None, max_length=255)
    mime_type: Optional[str] = Field(None, max_length=128)
    file_size_bytes: Optional[int] = None


class ChatMessageAttachmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    message_id: int
    media_kind: str
    file_url: str
    file_name: Optional[str]
    mime_type: Optional[str]
    file_size_bytes: Optional[int]
    created_at: datetime


class ChatMessageCreate(BaseModel):
    body: str = Field(default="", max_length=2000)
    attachments: list[ChatMessageAttachmentIn] = Field(default_factory=list)


class ChatMessageRead(BaseModel):
    id: int
    thread_id: str
    user_id: str
    display_name: str
    body: str
    created_at: datetime
    mine: bool = False
    attachments: list[ChatMessageAttachmentRead] = Field(default_factory=list)


class AssistantSearchQuery(BaseModel):
    query: str = ""
    kind_hint: Optional[AssistantKind] = None
    source: str = "heuristic"
    note: Optional[str] = None
