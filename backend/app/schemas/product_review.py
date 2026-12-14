from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StrictBool, field_validator

class ProductPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    reference: str | None = None
    family: str | None = None
    section: str | None = None
    name: str | None = None
    specs: dict[str, JsonValue] = Field(default_factory=dict)
    unit: str | None = None
    mrp: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    gst_rate: Decimal | None = Field(default=None, ge=0, le=100, decimal_places=2)
    verified: StrictBool = False

    @field_validator("mrp", "gst_rate", mode="before")
    @classmethod
    def exact_numbers(cls, value):
        if isinstance(value, (float, bool)):
            raise ValueError("Use a decimal string or a whole number")
        return value

    @field_validator("reference", "family", "section", "name", "unit")
    @classmethod
    def valid_text(cls, value):
        if value is not None and "\x00" in value:
            raise ValueError("Text contains a NUL character")
        return value

    @field_validator("specs")
    @classmethod
    def valid_json_text(cls, value):
        def check(node):
            if isinstance(node, str):
                cls.valid_text(node)
            elif isinstance(node, dict):
                for key, item in node.items():
                    cls.valid_text(key)
                    check(item)
            elif isinstance(node, list):
                for item in node:
                    check(item)
        check(value)
        return value