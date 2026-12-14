import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class SignupIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=150)
    password: str = Field(min_length=8, max_length=128)
    centre_id: int
    department_id: int

    @field_validator("full_name", mode="before")
    @classmethod
    def tidy(cls, v):
        return " ".join(v.split()) if isinstance(v, str) else v

    @field_validator("email", mode="before")
    @classmethod
    def clean_email(cls, v):
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("email")
    @classmethod
    def check_email(cls, v):
        if not EMAIL.match(v):
            raise ValueError("email is not valid")
        return v

    @model_validator(mode="after")
    def check_password(self):
        has_letter = any(c.isalpha() for c in self.password)
        has_digit = any(c.isdigit() for c in self.password)
        if not (has_letter and has_digit):
            raise ValueError("password must contain letters and numbers")
        if self.password.lower() == self.email:
            raise ValueError("password cannot be the same as the email")
        return self


class PendingOut(BaseModel):
    id: int
    full_name: str
    email: str
    signup_note: str | None
    centre_id: int | None
    created_at: str


class ApproveIn(BaseModel):
    role: Literal["bme_engineer", "technician", "department_user"]
    centre_id: int