/**
 * 개인정보 담당 연락처 — 열람·정정·삭제·처리정지 요청을 받는 팀 공용 이메일(개인정보 보호법 제35~38조, 안내서 5-1·5-3).
 * frontend/.env 의 VITE_PRIVACY_CONTACT_EMAIL로 넣어요. 서버 메일에는 PRIVACY_CONTACT_EMAIL을 같은 값으로 넣어요.
 * 비어 있으면 동의 문구에 '미정'으로 보여요.
 */
export const PRIVACY_CONTACT_EMAIL = (import.meta.env.VITE_PRIVACY_CONTACT_EMAIL ?? '').trim();

/** 동의 문구·안내 화면에 쓰는 권리 행사 안내 한 문장 */
export const privacyContactText = () =>
  PRIVACY_CONTACT_EMAIL
    ? `열람·처리정지 같은 다른 요청은 개인정보 담당 이메일(${PRIVACY_CONTACT_EMAIL})로 보내 주시면 10일 안에 처리해요.`
    : '열람·처리정지 같은 다른 요청은 개인정보 담당자에게 할 수 있고 10일 안에 처리해요. 담당자 연락처는 정해지지 않았어요.';
