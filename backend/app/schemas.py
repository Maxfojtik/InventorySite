from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, computed_field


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
class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    attribute_schema: dict[str, Any] = Field(default_factory=dict)


class CategoryOut(ORM):
    id: int
    name: str
    attribute_schema: dict[str, Any]


# --- items ---
class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    quantity: int = Field(default=1, ge=0)
    category_id: int | None = None
    location_id: int | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class ItemPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    quantity: int | None = Field(default=None, ge=0)
    category_id: int | None = None
    location_id: int | None = None
    attributes: dict[str, Any] | None = None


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
    created_at: datetime
    updated_at: datetime
