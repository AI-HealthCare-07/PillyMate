/**
 * 개인정보 담당 연락처 — 열람·정정·삭제·처리정지 요청을 받는 팀 공용 이메일(개인정보 보호법 제35~38조, 안내서 5-1·5-3).
 * frontend/.env 의 VITE_PRIVACY_CONTACT_EMAIL로 넣어요. 서버 메일에는 PRIVACY_CONTACT_EMAIL을 같은 값으로 넣어요.
 * 비어 있으면 이메일 없이 '개인정보 담당자에게 요청'으로만 안내해요.
 */
export const PRIVACY_CONTACT_EMAIL = (import.meta.env.VITE_PRIVACY_CONTACT_EMAIL ?? '').trim();

/** 동의·안내 화면 맨 아래에 작게 붙이는 안내 — 회원가입, 아이 등록 전 동의, 아이 본인 동의 세 곳에서 같은 문장을 써요. */
export const LEGAL_REVIEW_NOTICE = '이 문구는 프로젝트용으로 작성했고, 법적 검토를 받지 않았어요.';

/** 지운 정보가 백업에 남는 기간 안내 — 동의·탈퇴·삭제 화면에서 같은 문장을 써요. 운영 DB 백업의 S3 보관 기간(4일, 올림 때문에 최대 5일)과 같아야 해요. */
export const BACKUP_RETENTION_NOTICE = '장애에 대비한 백업에는 최대 5일 남았다가 자동으로 지워져요.';

/** 동의 문구·안내 화면에 쓰는 권리 행사 안내 한 문장 */
export const privacyContactText = () =>
  PRIVACY_CONTACT_EMAIL
    ? `열람·처리정지 같은 다른 요청은 개인정보 담당 이메일(${PRIVACY_CONTACT_EMAIL})로 보내 주시면 10일 안에 처리해요.`
    : '열람·처리정지 같은 다른 요청은 개인정보 담당자에게 할 수 있고 10일 안에 처리해요.';

/** 가입 요청에 보내는 약관·개인정보 동의 문구 버전 — 가입 동의 문구를 바꾸면 같이 올려요.
 * 서버 설정(app/core/config.py의 SIGNUP_TERMS_VERSION·SIGNUP_PRIVACY_VERSION)도 같이 올려야 해요. 다르면 가입이 422로 막혀요. */
export const SIGNUP_TERMS_VERSION = 'draft-2026-12';
// 12/16: 수집 항목에 카카오 회원번호(카카오 로그인 이용 시) 추가 (draft-2026-12b)
// 12/23: 저장 위치(호주 시드니) 추가 (draft-2026-12c)
// 12/23: 챗봇 대화(30일 보관) 추가 — 아이를 등록하지 않는 부보호자도 챗봇을 써서 가입 동의에도 적어요 (draft-2026-12d, #268)
// 12/25: 보유 기간에 백업 보관(최대 5일) 추가 (draft-2026-12e)
export const SIGNUP_PRIVACY_VERSION = 'draft-2026-12e';
