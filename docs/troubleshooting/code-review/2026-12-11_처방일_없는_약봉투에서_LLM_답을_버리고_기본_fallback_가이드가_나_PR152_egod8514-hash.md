# 처방일 없는 약봉투에서 LLM 답을 버리고 기본(fallback) 가이드가 나옴

[트러블슈팅 목차](../../troubleshooting.md)

**처방일 없는 약봉투에서 LLM 답을 버리고 기본(fallback) 가이드가 나옴**
- 원인: LLM 답 안전 보정(`llm_answer_fixes.fix_llm_answer`)이 나이를 `age_months(birth, None)`으로 계산하다 ValueError를 냈고, `generate()`가 이를 LLM 실패로 보고 LLM을 다시 부른 뒤 fallback을 만들었다.
- 해결: 운영과 같은 `prepare_child`로 나이를 계산한다(처방일이 없으면 오늘 기준, 기존 운영 정책과 같음). 보정 실패는 `GuideFixError`로 따로 남기고, 보정 안 된 답 대신 fallback을 쓰며 LLM은 다시 부르지 않는다.
- 결과: 저장된 LLM 답 재생에서 처방일 없는 약봉투 10건 fallback 10 → 0. 처방전 140건은 그대로.
- thgPwls98 → egod8514-hash · #152
