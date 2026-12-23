# `needs_review`의 새 뜻이 스키마와 템플릿 상태 글에 없음

[트러블슈팅 목차](../../troubleshooting.md)

**`needs_review`의 새 뜻이 스키마와 템플릿 상태 글에 없음**
- 원인: `needs_review: false`를 '공식 원문과 대조해 맞음'으로 쓰기로 했지만, 스키마 설명은 '의료진 검수가 필요한 것의 수', 수족구 템플릿 `review_status`는 '의료진 검수 전'으로 남아 있었다.
- 해결: 스키마 `needs_review_count`·`template_review` 설명과 수족구 템플릿 `review_status`에 기준을 적었다. false는 문장 내용과 권고가 원문에 있음, true는 원문에 없는 권고나 위험 신호 칸 배치를 우리가 정함.
- thgPwls98 → JR1121-oss · #159
