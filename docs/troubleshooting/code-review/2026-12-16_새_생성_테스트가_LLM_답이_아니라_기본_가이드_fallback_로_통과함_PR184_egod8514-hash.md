# 새 생성 테스트가 LLM 답이 아니라 기본 가이드(fallback)로 통과함

[트러블슈팅 목차](../../troubleshooting.md)

**새 생성 테스트가 LLM 답이 아니라 기본 가이드(fallback)로 통과함**
- 원인: `test_taboo_omission_gen1215.py`의 가짜 LLM 답에 필수 칸 `home_care_picks`가 없었다. 그래서 검증에 실패해 기본 가이드로 만들어졌고(`verification.generated_by`가 '기본 가이드 …'), 'LLM이 쓴 알레르기 문장은 빠진다' 확인이 늘 통과했다. LLM 알레르기 문장을 빼는 코드(`apply_allergy_cautions`, `fix_llm_answer`)를 꺼도 수정 전 테스트는 통과했다. `taboo_notice._MODIFIER_WORDS` 주석의 '코드가 넣지 않았다'도 실제 동작과 달랐다. 병용이 아닌 금기는 LLM이 말했는지와 상관없이 코드가 늘 목록에 넣고, 바뀐 것은 LLM 문장을 중복으로 보고 빼는지다.
- 해결: 가짜 답에 `home_care_picks`를 넣고, 생성 테스트마다 `generated_by == "LLM"`을 확인한다. 주석은 '중증'만 든 LLM 금기 문장('중증 천식이 있으면 먹지 않아요')을 간장애 금기 중복으로 보고 빼던 동작으로 고쳤다(dev에서 재현).
- 결과: 빼는 코드를 끄면 이제 생성 테스트가 실패한다. 이번 리뷰로 더한 테스트 22개는 수정 전 코드에서 19개 실패하고, 수정 후 모두 통과한다. 모두 중복인 문장을 빼는 3개는 수정 전에도 통과한다. guide·chat 테스트는 3,434 → 3,456개 통과다(Windows CSV 테스트 1개 실패는 dev와 같음).
- thgPwls98 → egod8514-hash · #184
