# Windows CSV 테스트 줄바꿈 오류

[트러블슈팅 목차](../../troubleshooting.md)

- 원인: Windows에서 테스트 파일의 LF가 CRLF로 변환됨.
- 해결: Path.write_text에 newline="\n"을 명시함.
- 기존 CSV 파서 및 서비스 로직은 유지함.
- soooni1229-art · #320 (#184 후속 과제 140)
