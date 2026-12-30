from datetime import datetime, timezone

from pydantic import AliasPath, BaseModel, ConfigDict, Field
from strenum import StrEnum

from kfinance.client.models.type_aliases import Source


class EarningsTimeframe(StrEnum):
    all = "all"
    latest = "latest"
    next = "next"


class EarningsCall(BaseModel):
    name: str
    key_dev_id: int
    datetime: datetime


class EarningsCallResp(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    earnings_calls: list[EarningsCall] = Field(validation_alias=AliasPath("earnings"))

    @property
    def most_recent_earnings(self) -> EarningsCall | None:
        """Returns the most recent earnings call if available."""

        past_earnings = [e for e in self.earnings_calls if e.datetime < datetime.now(timezone.utc)]
        if past_earnings:
            return max(past_earnings, key=lambda x: x.datetime)
        return None

    @property
    def next_earnings(self) -> EarningsCall | None:
        """Returns the next earnings call if available."""

        future_earnings = [
            e for e in self.earnings_calls if e.datetime > datetime.now(timezone.utc)
        ]
        if future_earnings:
            return min(future_earnings, key=lambda x: x.datetime)
        return None


class TranscriptComponent(BaseModel):
    """A transcript component with person name, text, and component type."""

    person_name: str
    text: str
    component_type: str


class TranscriptResp(BaseModel):
    """Response from the transcript endpoint."""

    transcript: list[TranscriptComponent] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
