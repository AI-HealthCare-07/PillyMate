# PIN을 5번 틀려 잠긴 초대가 '대기 중'으로 남음

[트러블슈팅 목차](../../troubleshooting.md)

**PIN을 5번 틀려 잠긴 초대가 '대기 중'으로 남음**
- 원인: `_pending()`이 수락·취소·만료만 빼고 `pin_failed_count`는 보지 않았다. 잠긴 초대가 `GET /caregivers/invites`에 그대로 나오고, 대기 초대 수(5개)를 차지해 새 링크가 409로 막힐 수 있었다.
- 해결: `_pending()`에 `pin_failed_count < 5`를 더했다. 잠긴 초대는 목록·대기 초대 수에서 빠지고, '링크 바꾸기'로는 새로 발급할 수 있다.
- JR1121-oss → kangkiwi · #125
