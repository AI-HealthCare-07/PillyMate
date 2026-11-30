from pydantic import Field

from app.dtos.base import BaseSerializerModel


class DrugCandidateResponse(BaseSerializerModel):
    """S-04 약 검색 결과 1개. 보호자가 고르면 item_seq·ingredient를 확정 API로 보낸다."""

    item_seq: str = Field(description="품목기준코드 (확정 API의 item_seq로 보낸다)", examples=["197500272"])
    name: str = Field(description="화면에 보여 줄 짧은 이름", examples=["에이씰린캡슐250밀리그램"])
    official_name: str = Field(description="허가 품목명 그대로", examples=["에이씰린캡슐250밀리그램(아목시실린수화물)"])
    ingredient: str = Field(description="성분. 여러 성분이면 '+'로 잇는다", examples=["아목시실린"])
