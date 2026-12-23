# Refresh 토큰이 사실상 만료되지 않음

[트러블슈팅 목차](../../troubleshooting.md)

**Refresh 토큰이 사실상 만료되지 않음**
- 원인: 분 단위 값을 일(day)로 써서 유효기간이 약 55년이었다. 쿠키 `expires`에는 정수를 넣었는데, Starlette는 이 값을 "N초 뒤"로 해석했다.
- 해결: 유효기간을 14일로 바로잡고, `expires`에 UTC datetime을 넘겼다. 회귀 테스트 3개를 추가했다.
- thgPwls98 · #1
