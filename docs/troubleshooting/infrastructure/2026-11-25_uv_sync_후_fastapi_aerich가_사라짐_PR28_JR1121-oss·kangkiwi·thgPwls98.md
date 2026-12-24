# `uv sync` 후 fastapi·aerich가 사라짐

[트러블슈팅 목차](../../troubleshooting.md)

**`uv sync` 후 fastapi·aerich가 사라짐**
- 원인: 그룹 없이 `uv sync`를 하면 app 그룹 패키지가 지워진다.
- 해결: `uv sync --group app --group dev`를 쓰도록 PR마다 안내했다.
- JR1121-oss · #28, kangkiwi · #43, thgPwls98 · #45
