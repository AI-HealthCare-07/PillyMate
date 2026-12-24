# 여러 질환군을 합칠 때 보호자의 '아니요' 답과 overrides가 무시됨

[트러블슈팅 목차](../../troubleshooting.md)

**여러 질환군을 합칠 때 보호자의 '아니요' 답과 overrides가 무시됨**
- 원인: 합칠 질환군을 `decide_group` 결과가 아니라 보호자 병명(`disease_groups_of`)으로 다시 구했다. '감기, 이 뽑았어요'에 '오늘 이를 뽑았나요?' 아니요라고 해도 발치 후 안내가 섞이고, '신경치료, 발치'는 치과 치료 후도 합쳐졌다. 기호로만 잡힌 'J00, H660'은 중이염이 합쳐지지 않았다.
- 해결: `decide_group`이 답과 overrides를 반영한 `decision.groups`를 그대로 넘긴다.
- thgPwls98 → JR1121-oss · #171
