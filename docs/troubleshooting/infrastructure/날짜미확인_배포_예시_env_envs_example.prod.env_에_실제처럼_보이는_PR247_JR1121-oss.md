# 배포 예시 env(`envs/example.prod.env`)에 실제처럼 보이는 SECRET_KEY·DB 비밀번호가 들어 있음

[트러블슈팅 목차](../../troubleshooting.md)

**배포 예시 env(`envs/example.prod.env`)에 실제처럼 보이는 SECRET_KEY·DB 비밀번호가 들어 있음**
- 원인: 예시 파일에 `SECRET_KEY`와 DB 비밀번호 예시 값이 채워져 있었다. 복사한 그대로 배포해도 서버가 켜져서, 바꾸지 않은 것을 알 수 없었다.
- 해결: 예시 파일의 `SECRET_KEY`·`DB_PASSWORD`·`DB_ROOT_PASSWORD`를 비웠다. `ENV=prod`에서는 `SECRET_KEY`가 비었거나, 32자보다 짧거나, 예전 예시 값이거나, 기본값(프로세스마다 바뀌는 무작위 값)이면 서버가 켜지지 않게 했다. 로컬·개발은 검사하지 않는다.
- JR1121-oss · #247
