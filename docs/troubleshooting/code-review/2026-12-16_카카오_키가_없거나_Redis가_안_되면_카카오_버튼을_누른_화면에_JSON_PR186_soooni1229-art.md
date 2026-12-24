# 카카오 키가 없거나 Redis가 안 되면 카카오 버튼을 누른 화면에 JSON 글자만 보임

[트러블슈팅 목차](../../troubleshooting.md)

**카카오 키가 없거나 Redis가 안 되면 카카오 버튼을 누른 화면에 JSON 글자만 보임**
- 원인: 카카오 버튼은 `/kakao/start`로 화면을 통째로 옮기는데, 여기서 오류가 나면 `{"detail": …}`이 그대로 보였다. 콜백은 `HTTPException`만 잡아 Redis 오류도 같았다.
- 해결: 시작·콜백 모두 오류가 나면 `/login?kakao=failed`로 돌려보내 로그인 화면의 안내 문구를 쓴다. 실패 뒤 티켓 지우기가 실패해도 넘어간다(티켓은 만료되면 사라짐).
- thgPwls98 → soooni1229-art · #186
