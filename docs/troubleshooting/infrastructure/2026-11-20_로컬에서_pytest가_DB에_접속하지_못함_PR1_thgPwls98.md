# 로컬에서 pytest가 DB에 접속하지 못함

[트러블슈팅 목차](../../troubleshooting.md)

**로컬에서 pytest가 DB에 접속하지 못함**
- 원인: Homebrew MySQL이 `127.0.0.1:3306`을 먼저 차지했다.
- 해결: 개발 가이드에 포트 충돌 안내를 추가했다. 이후 `DB_HOST=127.0.0.1`로 실행하는 방법을 정했다.
- thgPwls98 · #1
