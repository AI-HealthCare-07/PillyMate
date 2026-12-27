# 부보호자 초대 미리보기에서 PIN 없이 아이 이름이 보임

[트러블슈팅 목차](../../troubleshooting.md)

**부보호자 초대 미리보기에서 PIN 없이 아이 이름이 보임**
- 원인: 수락에는 PIN이 필요하지만, `POST /invites/preview`는 토큰만 있으면 보낸 사람 이름과 아이 이름(`children[].name`)을 돌려줬다. 링크만 손에 넣은 사람도 로그인하면 아이 이름을 볼 수 있었다.
- 해결: 미리보기는 `{inviter_name, child_count, expires_at}`만 돌려주고, 아이 이름은 PIN이 맞아 수락한 응답에서만 준다. 초대 화면(#130)도 PIN 전에는 보낸 사람만 보여 준다.
- JR1121-oss → kangkiwi · #125
