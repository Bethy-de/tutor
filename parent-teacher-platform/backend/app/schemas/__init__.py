from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RegisterIn(Strict):
    full_name: str = Field(min_length=3, max_length=120)
    phone: str = Field(max_length=20)
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(pattern="^(PARENT|TEACHER)$")


class LoginIn(Strict):
    phone: str = Field(max_length=20)
    password: str = Field(max_length=128)


class TokenIn(Strict):
    token: str = Field(max_length=100)


class PasswordIn(Strict):
    current_password: str = Field(default="", max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class RequestIn(Strict):
    full_name: str = Field(max_length=120)
    phone: str = Field(max_length=20)
    children: int
    days_per_week: int
    hours_per_day: Decimal
    hourly_rate: Decimal
    neighborhood_id: int
    latitude: float
    longitude: float
    idempotency_key: str = Field(min_length=8, max_length=64)


class ApplyIn(Strict):
    cover_note: str = Field(default="", max_length=1000)


class TextIn(Strict):
    text: str = Field(default="", max_length=2000)


class VerifyIn(Strict):
    transaction_ref: str = Field(max_length=80)
    confirmed_in_bank_record: bool


class BankIn(Strict):
    bank_name: str = Field(min_length=2, max_length=100)
    holder_name: str = Field(min_length=2, max_length=120)
    account_number: str = Field(min_length=5, max_length=40, pattern=r"^[0-9A-Za-z \-]+$")
    instructions: str = Field(default="", max_length=1000)
    is_active: bool = False


class NameIn(Strict):
    name: str = Field(min_length=2, max_length=100)
    is_active: bool = True


class BulkNamesIn(Strict):
    names: str = Field(max_length=10000)


class SettingsIn(Strict):
    support_phone: str = Field(default="", max_length=40)
    platform_name: str = Field(default="", max_length=80)
