"""The device and Passport API contract."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

AcquiredFrom = Literal["shop_new", "shop_used", "private", "gift", "other"]
Scope = Literal["identity", "health", "history"]
BatteryState = Literal["good", "drains_fast", "swollen", "replaced", "unknown"]
ScreenState = Literal["intact", "scratched", "cracked"]
Component = Literal[
    "screen",
    "battery",
    "charging_port",
    "camera",
    "speaker",
    "microphone",
    "board",
    "software",
    "storage",
    "memory",
    "casing",
    "compressor",
    "panel",
    "other",
]
PartGrade = Literal[
    "genuine", "oem", "aftermarket_good", "aftermarket_basic", "refurbished", "used"
]
Outcome = Literal["pass", "attention", "fail"]
EventType = Literal[
    "registered",
    "assessed",
    "inspected",
    "repaired",
    "part_replaced",
    "upgraded",
    "transferred",
    "warranty_added",
    "correction",
    "disposed",
]
TruthLabel = Literal["measured", "inspected", "reported", "manufacturer", "estimated"]


class HealthIn(BaseModel):
    """The owner's answers. Every one is optional and is labelled Reported."""

    powers_on: bool | None = None
    screen_state: ScreenState | None = None
    battery_state: BatteryState | None = None
    battery_health_pct: int | None = Field(default=None, ge=0, le=100)
    storage_total_gb: int | None = Field(default=None, ge=1, le=100_000)
    storage_free_gb: int | None = Field(default=None, ge=0, le=100_000)


class RegisterDeviceIn(BaseModel):
    category_id: UUID
    model_id: UUID | None = None
    brand: str | None = Field(default=None, max_length=40)
    model_name: str | None = Field(default=None, max_length=60)
    imei: str | None = Field(default=None, max_length=24)
    serial: str | None = Field(default=None, max_length=40)
    nickname: str | None = Field(default=None, max_length=40)
    acquired_on: date | None = None
    acquired_from: AcquiredFrom | None = None
    price_amount: int | None = Field(default=None, ge=0, le=1_000_000_000)
    receipt_media_id: UUID | None = None
    health: HealthIn | None = None


class UpdateDeviceIn(BaseModel):
    """Only the fields present are changed. IMEI and serial can be added once, never replaced."""

    model_id: UUID | None = None
    brand: str | None = Field(default=None, max_length=40)
    model_name: str | None = Field(default=None, max_length=60)
    imei: str | None = Field(default=None, max_length=24)
    serial: str | None = Field(default=None, max_length=40)
    nickname: str | None = Field(default=None, max_length=40)
    acquired_on: date | None = None
    acquired_from: AcquiredFrom | None = None
    price_amount: int | None = Field(default=None, ge=0, le=1_000_000_000)
    receipt_media_id: UUID | None = None
    public_history: bool | None = None


class DeviceModelOut(BaseModel):
    id: UUID
    category_id: UUID
    brand: str
    name: str


class ShopMention(BaseModel):
    name: str
    slug: str
    verified: bool


class EventDetails(BaseModel):
    component: Component | None = None
    part_grade: PartGrade | None = None
    outcome: Outcome | None = None
    warranty_days: int | None = None
    evidence_photos: int | None = None
    customer_confirmed: bool | None = None
    powers_on: bool | None = None
    screen_state: ScreenState | None = None
    battery_state: BatteryState | None = None
    battery_health_pct: int | None = None
    storage_total_gb: int | None = None
    storage_free_gb: int | None = None
    reason: str | None = None


class PassportEventOut(BaseModel):
    id: UUID
    seq: int
    type: EventType
    truth_label: TruthLabel
    occurred_at: datetime
    recorded_by: Literal["business", "user", "system"]
    shop: ShopMention | None = None
    details: EventDetails
    corrected: bool = False
    hash: str
    signature: str
    key_id: str
    own: bool = False  # recorded by the shop asking


class ChainOut(BaseModel):
    verified: bool
    events: int
    problem: str | None = None


class DeviceSummaryOut(BaseModel):
    id: UUID
    public_code: str
    category_id: UUID
    category: str
    brand: str | None
    model_name: str | None
    nickname: str | None
    status: Literal["active", "retired", "disposed"]
    provisional: bool
    imei_last4: str | None
    serial_last4: str | None


class NoteOut(BaseModel):
    id: UUID
    body: str
    created_at: datetime


class ReceiptOut(BaseModel):
    url: str


class DeviceOut(DeviceSummaryOut):
    model_id: UUID | None
    public_history: bool
    public_url: str
    acquired_on: date | None
    acquired_from: AcquiredFrom | None
    price_amount: int | None
    currency: str
    receipt: ReceiptOut | None
    events: list[PassportEventOut]
    notes: list[NoteOut]
    chain: ChainOut
    transfer_expires_at: datetime | None


class DevicePage(BaseModel):
    items: list[DeviceSummaryOut]
    next_cursor: str | None


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=500)


class LinkRepairIn(BaseModel):
    device_id: UUID


class LinkedDeviceOut(BaseModel):
    device: DeviceSummaryOut | None
    recorded: bool


class ShareIn(BaseModel):
    scope: list[Scope] = Field(min_length=1, max_length=3)
    # Also show the estimated resale value (ADR-0039). Kept out of `scope`, whose values
    # clients already in people's hands treat as a closed set.
    include_value: bool = False
    days: int = Field(default=7, ge=1, le=365)
    business_slug: str | None = Field(default=None, max_length=32)


class ShareOut(BaseModel):
    id: UUID
    grantee_type: Literal["link", "business"]
    shop: ShopMention | None
    scope: list[Scope]
    value_included: bool = False
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    active: bool
    last_viewed_at: datetime | None


class ShareCreatedOut(ShareOut):
    url: str | None = None  # shown once, for link grants


class TransferOut(BaseModel):
    code: str
    expires_at: datetime


class AcceptTransferIn(BaseModel):
    code: str = Field(min_length=8, max_length=24)


class DisposeIn(BaseModel):
    reason: Literal["recycled", "lost", "broken", "other"]


class ShopEventIn(BaseModel):
    type: Literal["inspected", "part_replaced", "upgraded"]
    component: Component
    part_grade: PartGrade | None = None
    outcome: Outcome | None = None


class CorrectionIn(BaseModel):
    reason: Literal["wrong_device", "wrong_component", "entered_by_mistake"]


class PublicPassportOut(BaseModel):
    """What anyone scanning the QR code sees: no owner, no identifiers, no prices, no notes."""

    public_code: str
    category: str
    brand: str | None
    model_name: str | None
    status: Literal["active", "disposed"]
    registered_month: str
    history_hidden: bool
    events: list[PassportEventOut]
    chain: ChainOut


class SharedPassportOut(BaseModel):
    public_code: str
    category: str
    brand: str | None
    model_name: str | None
    status: Literal["active", "disposed"]
    scope: list[Scope]
    value_included: bool = False
    expires_at: datetime
    imei_last4: str | None
    serial_last4: str | None
    acquired_month: str | None
    events: list[PassportEventOut]
    chain: ChainOut


class BusinessSharedOut(BaseModel):
    device: DeviceSummaryOut
    scope: list[Scope]
    expires_at: datetime


class ShopDeviceOut(BaseModel):
    """What a shop sees of a device it is repairing or was given access to."""

    id: UUID
    public_code: str
    category: str
    brand: str | None
    model_name: str | None
    imei_last4: str | None
    events: list[PassportEventOut]
    chain: ChainOut
    can_record: bool


class TicketDeviceOut(BaseModel):
    device_id: UUID | None


class ReceiptUploadIn(BaseModel):
    content_type: Literal["image/jpeg", "image/png", "image/webp"]
    size_bytes: int = Field(gt=0, le=64 * 1024 * 1024)


class ReceiptTarget(BaseModel):
    method: Literal["PUT"]
    url: str
    headers: dict[str, str]


class ReceiptUploadOut(BaseModel):
    id: UUID
    upload: ReceiptTarget


class ReceiptStatusOut(BaseModel):
    id: UUID
    status: Literal["pending", "ready", "rejected"]


class PassportKeysOut(BaseModel):
    algorithm: Literal["Ed25519"] = "Ed25519"
    keys: dict[str, str]


class IntegrityOut(BaseModel):
    last_run_at: datetime | None
    subjects: int
    events: int
    failures: int
    failed: list[dict[str, str]]
    devices: int
    described: int
    with_identifier: int
