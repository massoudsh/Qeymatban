from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    mode: Literal["buy", "rent", "price"]
    city: str = Field(min_length=1, max_length=80)
    neighborhood: str = Field(min_length=1, max_length=80)
    area: float = Field(ge=10, le=3000)
    age: float | None = Field(default=None, ge=0, le=150)
    parking: bool | None = None
    offer: float | None = Field(default=None, ge=0, le=1e15)
    deposit: float = Field(default=0, ge=0, le=1e15)

    @model_validator(mode="after")
    def check_offer(self):
        if self.mode != "rent" and (self.deposit or self.offer == 0):
            raise ValueError("sale requires a positive offer or no offer, and no deposit")
        if self.mode == "rent" and (self.offer is not None or self.deposit) and not (self.offer or self.deposit):
            raise ValueError("rental offer has no value")
        if self.mode == "rent" and self.deposit and self.offer is None:
            self.offer = 0
        return self
