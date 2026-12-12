import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

PHONE = re.compile(r"^[0-9+()\-\s]{6,30}$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def tidy(v):
    """Trim, collapse repeated spaces, and turn an empty string into None."""
    if isinstance(v, str):
        v = " ".join(v.split())
        return v or None
    return v


class VendorCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    contact_person: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=150)

    @field_validator("name", "contact_person", "phone", "email", mode="before")
    @classmethod
    def clean(cls, v):
        return tidy(v)

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v):
        if v is not None and not PHONE.match(v):
            raise ValueError("phone can contain only digits, spaces, + - ( )")
        return v

    @field_validator("email")
    @classmethod
    def check_email(cls, v):
        if v is not None:
            if not EMAIL.match(v):
                raise ValueError("email is not valid")
            v = v.lower()
        return v


class VendorUpdate(VendorCreate):
    name: str | None = Field(default=None, min_length=2, max_length=200)


class VendorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    contact_person: str | None
    phone: str | None
    email: str | None