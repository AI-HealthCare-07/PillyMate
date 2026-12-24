# 서버에 Kiwi가 없어 `CHAT_BM25_TOKENIZER=kiwi`면 질문마다 챗봇이 오류로 끝남

[트러블슈팅 목차](../../troubleshooting.md)

**서버에 Kiwi가 없어 `CHAT_BM25_TOKENIZER=kiwi`면 질문마다 챗봇이 오류로 끝남**
- 원인: 서버 이미지(`app/Dockerfile`)는 `uv sync --group app`만 설치하는데 `kiwipiepy`는 `rag` 그룹에 있다. 벡터 검색은 실패하면 BM25로 대신 답하지만, BM25의 `tokenize`에는 이 오류(`ModuleNotFoundError`)를 잡는 곳이 없었다.
- 해결: `rag.kiwi_available()`가 Kiwi를 불러올 수 있는지 한 번만 확인한다. 없으면 경고 로그를 한 번 남기고 BM25를 바이그램으로 자른다(질문·문단 모두). 비교 스크립트는 Kiwi가 없으면 바이그램 결과에 Kiwi 이름이 붙지 않게 바로 멈춘다. 기본값을 Kiwi로 바꿀 때(2-4) `kiwipiepy`를 `app` 그룹으로 옮긴다.
- JR1121-oss → kangkiwi · #167
