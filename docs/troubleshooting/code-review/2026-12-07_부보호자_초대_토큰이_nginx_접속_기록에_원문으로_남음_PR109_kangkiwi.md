# 부보호자 초대 토큰이 nginx 접속 기록에 원문으로 남음

[트러블슈팅 목차](../../troubleshooting.md)

**부보호자 초대 토큰이 nginx 접속 기록에 원문으로 남음**
- 원인: DB에는 토큰 해시만 저장했지만, 미리보기·수락 API가 `GET /invites/{token}`, `POST /invites/{token}/accept`처럼 토큰을 URL 경로로 받았다. 초대 링크(`/invite/{token}`)도 같은 nginx가 프론트 화면으로 내보내 기본 접속 기록에 남았다.
- 해결: 미리보기·수락을 `POST /invites/preview`, `POST /invites/accept`로 바꾸고 토큰을 본문(`{"token": ...}`)으로 받는다. 초대 링크는 `/invite#{token}`으로 만들어, 브라우저가 서버로 보내지 않는 `#` 뒤에 토큰을 둔다.
- JR1121-oss → kangkiwi · #109
