from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- auth ---
class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=1024)


class UserOut(ORM):
    id: int
    username: str


# --- locations ---
class LocationIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = None
    parent_id: int | None = None


class LocationOut(ORM):
    id: int
    name: str
    description: str | None
    parent_id: int | None


# --- categories ---
class AttributeField(BaseModel):
    """One field in Category.attribute_schema, keyed by the attribute name."""

    type: Literal["text", "number", "choice"] = "text"
    unit: str | None = Field(default=None, max_length=16)
    options: list[str] | None = Field(default=None, max_length=100)  # choice only
    order: int = 0  # JSONB doesn't keep key order


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    attribute_schema: dict[str, AttributeField] = Field(default_factory=dict)


class CategoryPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    attribute_schema: dict[str, AttributeField] | None = Field(default=None, max_length=50)
    # {old field name: new field name}; also renames the attribute on existing items.
    renames: dict[str, str] = Field(default_factory=dict)

    @field_validator("attribute_schema")
    @classmethod
    def _field_names(cls, v: dict[str, AttributeField] | None) -> dict[str, AttributeField] | None:
        if v and any(not k.strip() or k != k.strip() or len(k) > 64 for k in v):
            raise ValueError("Field names must be 1-64 characters with no spaces around them")
        return v


class CategoryOut(ORM):
    id: int
    name: str
    attribute_schema: dict[str, Any]


class LocationPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None
    parent_id: int | None = None


# --- tags ---
TagColor = Literal["gray", "red", "orange", "yellow", "green", "teal", "blue", "purple", "pink"]


class TagIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    color: TagColor = "gray"
    checkoutable: bool = False


class TagPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    color: TagColor | None = None
    checkoutable: bool | None = None


class TagOut(ORM):
    id: int
    name: str
    color: str
    checkoutable: bool


# --- check-outs ---
class CheckoutIn(BaseModel):
    quantity: int = Field(default=1, ge=1)
    destination: str | None = Field(default=None, max_length=255)
    note: str | None = Field(default=None, max_length=2000)
    due_at: datetime | None = None


class CheckinIn(BaseModel):
    # Set to put the item somewhere other than its current home; becomes its new home.
    location_id: int | None = None


class CheckoutOut(ORM):
    id: int
    item_id: int
    quantity: int
    destination: str | None
    note: str | None
    checked_out_at: datetime
    due_at: datetime | None
    checked_in_at: datetime | None
    user: UserOut
    checked_in_by: UserOut | None


# --- items ---
class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    quantity: int = Field(default=1, ge=0)
    category_id: int | None = None
    location_id: int | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    tag_ids: list[int] = Field(default_factory=list, max_length=50)


class ItemPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    quantity: int | None = Field(default=None, ge=0)
    category_id: int | None = None
    location_id: int | None = None
    attributes: dict[str, Any] | None = None
    tag_ids: list[int] | None = Field(default=None, max_length=50)


class QuantityAdjust(BaseModel):
    delta: int = Field(ge=-1_000_000, le=1_000_000)


class SimilarIn(BaseModel):
    name: str = Field(max_length=255)
    category_id: int | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class ImageOut(ORM):
    id: int
    width: int
    height: int

    @computed_field
    @property
    def url(self) -> str:
        return f"/api/images/{self.id}"

    @computed_field
    @property
    def thumb_url(self) -> str:
        return f"/api/images/{self.id}/thumb"


class ItemOut(ORM):
    id: int
    name: str
    description: str | None
    quantity: int
    category: CategoryOut | None
    location: LocationOut | None
    attributes: dict[str, Any]
    images: list[ImageOut]
    tags: list[TagOut]
    open_checkouts: list[CheckoutOut]
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def checkoutable(self) -> bool:
        return any(t.checkoutable for t in self.tags)

    @computed_field
    @property
    def available(self) -> int:
        return max(0, self.quantity - sum(c.quantity for c in self.open_checkouts))


class CheckoutWithItemOut(CheckoutOut):
    item: ItemOut
