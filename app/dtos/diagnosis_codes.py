"""처방 응답의 질병분류기호별 병명 (5번 등록·6번 상세·7번 확정 응답의 diagnosis_codes).

pydantic과 app.dtos.base만 import한다. app.services.diagnosis_code_names가 이 모듈을 쓰는데, 그 모듈은
설정(config)이나 DB 없이 import돼야 해서다 (병명 후보 스크립트, DB 없는 테스트).
"""

from app.dtos.base import BaseSerializerModel


class DiagnosisCodeResponse(BaseSerializerModel):
    code: str  # 다듬은 코드 (대문자, 영문·숫자만)
    # 우리가 붙인 쉬운 병명. 확인 화면 병명 칸에 미리 채우는 이름. 없으면 null
    easy_name: str | None
    # 건강보험심사평가원 상병마스터 대표 병명. 병명 칸에 미리 채우지 않고 안내 글자로만 쓴다. 없으면 null
    official_name: str | None
    # true 코드표에 있음 / false 없음 (위 코드로 찾은 공식 병명은 줄 수 있음) / null 코드표를 못 읽음
    known: bool | None
