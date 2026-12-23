"""집에서 함께 먹이는 약 (GET·POST /children/{child_id}/home-medications, PATCH·DELETE …/{home_medication_id})."""

from datetime import date

from pydantic import BaseModel, Field, field_validator


def _clean(value: str | None) -> str | None:
    text = " ".join((value or "").split())
    return text or None


class HomeMedicationCreateRequest(BaseModel):
    name: str = Field(max_length=200, examples=["어린이타이레놀현탁액"])
    item_seq: str | None = Field(default=None, max_length=20, description="약 검색에서 고른 품목기준코드")
    started_on: date | None = Field(default=None, description="먹이기 시작한 날. 없으면 오늘(한국 날짜)")

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        if not (text := _clean(value)):
            raise ValueError("약 이름을 적어 주세요.")
        return text

    @field_validator("item_seq")
    @classmethod
    def _item_seq(cls, value: str | None) -> str | None:
        text = _clean(value)
        if text and not text.isdigit():
            raise ValueError("품목기준코드는 숫자만 보내 주세요.")
        return text


class HomeMedicationUpdateRequest(BaseModel):
    """그만 먹인 날 적기·지우기. null이면 다시 먹이는 중으로 본다."""

    ended_on: date | None


class HomeMedicationResponse(BaseModel):
    home_medication_id: int
    name: str
    item_seq: str | None
    started_on: date
    ended_on: date | None
    active: bool  # 오늘(한국 날짜) 먹이는 중인지


class HomeMedicationTip(BaseModel):
    text: str
    source_title: str
    source_url: str | None


class HomeMedicationTipsResponse(BaseModel):
    """오늘 쓰는 중인 집 약 하나의 주의점. 횟수·간격은 넣지 않는다."""

    home_medication_id: int
    name: str
    tips: list[HomeMedicationTip]
    has_ingredient_tips: bool  # false면 이 약 성분의 안내가 없어 제품 설명서를 보라고 안내한다
