from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

SubjectKind = Literal["post", "arrival", "story"]
MarkKind = Literal["saved", "helpful"]
TargetKind = Literal["question", "answer", "story"]
ReportReason = Literal["spam", "scam", "offensive", "not_true", "personal_data", "other"]
StoryStatus = Literal["awaiting_consent", "published", "declined", "withdrawn", "hidden", "removed"]
Lang = Literal["rw", "en", "fr"]


def _strip(value: str) -> str:
    return value.strip()


class ShopRefOut(BaseModel):
    id: UUID
    name: str
    slug: str
    verification_tier: str


class StoryPhotoOut(BaseModel):
    url: str
    width: int
    height: int


class ViewCounts(BaseModel):
    """Post id to readers."""

    counts: dict[UUID, int]


class StoryOut(BaseModel):
    id: UUID
    shop: ShopRefOut
    title: str
    body: str
    lang: str
    category_name: str
    before: StoryPhotoOut
    after: StoryPhotoOut
    published_at: datetime
    helpful: int


class StoryPage(BaseModel):
    items: list[StoryOut]
    next_cursor: str | None = None


class StoryCategoryOut(BaseModel):
    id: UUID
    name: str


class StoryCategoryList(BaseModel):
    items: list[StoryCategoryOut]


class ShopCommunitySummaryOut(BaseModel):
    unanswered: int
    awaiting_consent: int
    published_stories: int
    story_views: int
    helpful: int


class OwnStoryOut(BaseModel):
    """What the shop or the customer sees. Photos of a story nobody has consented to are
    private, so these links expire."""

    id: UUID
    shop_name: str
    title: str
    body: str
    lang: str
    status: StoryStatus
    before: StoryPhotoOut | None
    after: StoryPhotoOut | None
    created_at: datetime
    published_at: datetime | None
    hidden_reason: str | None
    views: int
    helpful: int
    content_hash: str
    consent_version: str
    consent_text: str


class OwnStoryList(BaseModel):
    items: list[OwnStoryOut]


class CandidatePhotoOut(BaseModel):
    id: UUID
    stage: str
    photo: StoryPhotoOut


class CandidateOut(BaseModel):
    ticket_id: UUID
    code: str
    category_name: str
    photos: list[CandidatePhotoOut]


class CandidateList(BaseModel):
    items: list[CandidateOut]
    can_publish: bool


class StoryIn(BaseModel):
    ticket_id: UUID
    before_photo_id: UUID
    after_photo_id: UUID
    title: str = Field(min_length=3, max_length=100)
    body: str = Field(default="", max_length=600)
    lang: Lang

    _title = field_validator("title", "body")(_strip)


class ConsentIn(BaseModel):
    approve: bool
    version: str = Field(max_length=20)
    content_hash: str = Field(min_length=64, max_length=64)
    lang: Lang


class AnswerOut(BaseModel):
    body: str
    answered_at: datetime


class PublicQuestionOut(BaseModel):
    id: UUID
    body: str
    created_at: datetime
    mine: bool
    answer: AnswerOut | None


class SubjectCommunityOut(BaseModel):
    helpful: int
    helpful_by_me: bool
    saved_by_me: bool
    questions: list[PublicQuestionOut]


class QuestionIn(BaseModel):
    body: str = Field(min_length=3, max_length=400)

    _body = field_validator("body")(_strip)


class ShopAnswerIn(BaseModel):
    body: str = Field(min_length=2, max_length=600)

    _body = field_validator("body")(_strip)


class ThreadOut(BaseModel):
    id: UUID
    subject_kind: SubjectKind
    subject_id: UUID
    subject_title: str
    body: str
    created_at: datetime
    status: str
    answer: AnswerOut | None


class ThreadList(BaseModel):
    items: list[ThreadOut]
    next_cursor: str | None = None


class SavedOut(BaseModel):
    subject_kind: SubjectKind
    subject_id: UUID
    title: str
    shop_name: str
    shop_slug: str


class SavedList(BaseModel):
    items: list[SavedOut]


class BlockOut(BaseModel):
    id: UUID
    note: str
    created_at: datetime


class BlockList(BaseModel):
    items: list[BlockOut]


class CommunityReportIn(BaseModel):
    target_kind: TargetKind
    target_id: UUID
    reason: ReportReason


class CommunityReportOut(BaseModel):
    acknowledged_at: datetime


class ModerationItemOut(BaseModel):
    target_kind: TargetKind
    target_id: UUID
    text: str
    reasons: list[str]
    first_reported_at: datetime
    overdue: bool
    hidden: bool


class ModerationList(BaseModel):
    items: list[ModerationItemOut]


class CommunityModerationIn(BaseModel):
    action: Literal["hide", "restore", "dismiss"]
    reason: str = Field(default="", max_length=200)
