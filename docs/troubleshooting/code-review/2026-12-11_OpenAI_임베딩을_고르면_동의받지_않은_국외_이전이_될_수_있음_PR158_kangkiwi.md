# OpenAI 임베딩을 고르면 동의받지 않은 국외 이전이 될 수 있음

[트러블슈팅 목차](../../troubleshooting.md)

**OpenAI 임베딩을 고르면 동의받지 않은 국외 이전이 될 수 있음**
- 원인: `CHAT_EMBEDDING_MODEL`을 `text-embedding-…`으로 바꾸면 `rag.retrieve` → `store.search` → `embed_query`에서 보호자 질문 글이 OpenAI로 나간다. 동의 화면의 국외 이전 안내(`AddChildConsent.jsx`, `childConsent.jsx`)에는 Anthropic만 있다. 설정 한 줄만 바꾸면 이런 이전이 일어날 수 있었다.
- 해결: `CHAT_OPENAI_QUESTIONS_CONSENTED`(기본 false)를 두고, false면 OpenAI 모델을 골라도 `get_store`가 벡터 DB를 열지 않고 BM25로 답한다(오류 로그). 동의 문구·버전에 OpenAI를 넣은 뒤에만 true로 바꾼다. 미리 채우기 스크립트는 공공 원문만 보내므로 막지 않는다.
- egod8514-hash → kangkiwi · #158
