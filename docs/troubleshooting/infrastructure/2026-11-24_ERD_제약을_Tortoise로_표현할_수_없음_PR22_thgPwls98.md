# ERD 제약을 Tortoise로 표현할 수 없음

[트러블슈팅 목차](../../troubleshooting.md)

**ERD 제약을 Tortoise로 표현할 수 없음**
- 원인: CHECK 제약 9개, DESC 인덱스, 대소문자 구분 컬럼은 Tortoise로 만들 수 없다.
- 해결: 마이그레이션에 SQL로 직접 넣었다. aerich가 이 제약들을 추적하지 않는다는 점은 문서에 남겼다.
- thgPwls98 · #22
