"""few-shot 예시 (평가용 이름). 예시 파일과 코드는 app/services/guide/few_shot.py로 옮겼다.

로컬 전용 비교 API(POST /prescriptions/{id}/guide-compare/few-shot)도 같은 예시를 써야 하는데,
도커 이미지에는 app/만 들어가서 예시를 app/resources/guide/few_shot/에 둔다. 평가 코드는 이 이름으로 그대로 불러 쓴다.
"""

from app.services.guide.few_shot import (
    EXAMPLES_DIR,
    HEADER,
    copied_sentences,
    example_drug_words,
    example_files,
    example_sentences,
    examples_block,
    load_examples,
    render,
    with_examples,
)

__all__ = [
    "EXAMPLES_DIR",
    "HEADER",
    "copied_sentences",
    "example_drug_words",
    "example_files",
    "example_sentences",
    "examples_block",
    "load_examples",
    "render",
    "with_examples",
]
