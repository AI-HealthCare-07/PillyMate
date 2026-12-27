# HTTPS 적용 단계에서 certbot 권장 설정 파일을 받지 못함

[트러블슈팅 목차](../../troubleshooting.md)

**HTTPS 적용 단계에서 certbot 권장 설정 파일을 받지 못함**
- 원인: `scripts/certbot.sh`가 받는 `options-ssl-nginx.conf`·`ssl-dhparams.pem` 주소가 certbot 저장소 구조 변경으로 둘 다 404였다. 스크립트가 `set -e`라 여기서 멈춰 https가 적용되지 않는다.
- 해결: 두 주소를 certbot 저장소의 현재 경로(`main/certbot/src/certbot/...`)로 바꿨다. 배포 준비 체크리스트를 팀 배포 가이드 순서에 맞춰 정리했다.
- 결과: 두 주소 응답 404 → 200
- JR1121-oss · #248
