/**
 * 자녀 동의 API — 동의 기록 보기, 건강정보 동의 철회·다시 동의, 만 14세 이상 아이 본인 동의 링크.
 * 서버 규칙은 app/services/child_consents.py에 있어요.
 *
 * 아이 본인 동의 링크는 /child-consent#토큰 — 토큰은 '#' 뒤에 있어 서버 접속 기록에 남지 않아요.
 * 링크 화면은 로그인 없이 열고, 토큰은 요청 본문으로 보내요.
 */
import { handleUnauthorized } from './authSession.js';

export const CHILD_CONSENT_PAGE_PATH = '/child-consent';

export class ChildConsentApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'ChildConsentApiError';
    this.status = status;
  }
}

async function request(path, { method = 'GET', body, auth = true, fallback = '요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.' } = {}) {
  const token = auth ? sessionStorage.getItem('access_token') : null;
  let response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
  } catch {
    throw new ChildConsentApiError('서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.');
  }
  if (auth && response.status === 401) handleUnauthorized();
  const data = await response.json().catch(() => null);
  if (response.ok) return data;
  throw new ChildConsentApiError(typeof data?.detail === 'string' ? data.detail : fallback, response.status);
}

const childPath = (childId) => `/children/${encodeURIComponent(childId)}`;

/** 동의 상태와 기록 { state, records } — 주보호자만 */
export const fetchChildConsents = (childId) => request(`${childPath(childId)}/consents`, { fallback: '동의 기록을 불러오지 못했어요.' });

/** 건강정보 동의 철회 — 처방·가이드·복약 기록·직접 남긴 건강기록·집에서 먹이는 약·투약의뢰서·알레르기·특이사항이 바로 지워져요. 새 동의 상태를 돌려받아요. */
export const withdrawHealthConsent = (childId) =>
  request(`${childPath(childId)}/consents/health/withdraw`, { method: 'POST', fallback: '동의를 철회하지 못했어요. 다시 시도해 주세요.' });

/** 철회한 건강정보 동의를 다시 해요. version은 동의 문구 버전(AddChildConsent.jsx의 CONSENT_VERSION). */
export const agreeHealthConsent = (childId, version) =>
  request(`${childPath(childId)}/consents/health`, { method: 'POST', body: { version }, fallback: '동의를 저장하지 못했어요. 다시 시도해 주세요.' });

/** 만 14세 이상 아이 본인 동의 링크 만들기 { token, consent_url, expires_at }. 새로 만들면 예전 링크는 바로 만료돼요. */
export const createChildConsentLink = (childId) =>
  request(`${childPath(childId)}/consent-links`, { method: 'POST', fallback: '동의 링크를 만들지 못했어요. 다시 시도해 주세요.' });

/** 링크 화면 — 로그인 없이. { child_name, guardian_name, expires_at } */
export const previewChildConsent = (token) =>
  request('/child-consents/preview', { method: 'POST', body: { token }, auth: false, fallback: '동의 링크를 열지 못했어요.' });

/** 링크 화면 — 아이 본인이 개인정보·건강정보 두 항목에 동의해요. */
export const acceptChildConsent = (token, version, { personal, health }) =>
  request('/child-consents/accept', { method: 'POST', body: { token, version, personal, health }, auth: false, fallback: '동의를 저장하지 못했어요. 다시 시도해 주세요.' });

export const childConsentPathOf = (token) => `${CHILD_CONSENT_PAGE_PATH}#${encodeURIComponent(token)}`;

/**
 * 만 14세 미만 아이 법정대리인 확인 — 가입 이메일로 받은 6자리 인증번호(OTP, 10분, 5번 틀리면 무효).
 * 아이를 등록하면 서버가 번호를 한 번 보내요. 로그인한 주보호자가 앱에서 번호를 넣어요.
 */

/** 인증번호 (다시) 받기 { sent_to: 'ab***@naver.com', expires_at } — 예전 번호는 무효, 1분에 한 번(429). */
export const sendGuardianCode = (childId) =>
  request(`${childPath(childId)}/guardian-code`, { method: 'POST', fallback: '인증번호를 보내지 못했어요. 잠시 후 다시 시도해 주세요.' });

/** 인증번호 확인 — 맞으면 새 동의 상태를 돌려받아요. 틀리면 남은 횟수를 담은 문구가 와요. */
export const confirmGuardianCode = (childId, code) =>
  request(`${childPath(childId)}/guardian-code/confirm`, { method: 'POST', body: { code }, fallback: '인증번호를 확인하지 못했어요. 다시 시도해 주세요.' });
