/**
 * 가입 이메일 인증 API — 인증번호 받기, 번호 확인. 로그인 전이라 인증 헤더가 없어요.
 * 서버 규칙은 app/services/signup_verification.py에 있어요.
 */
export class SignupVerificationError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'SignupVerificationError';
    this.status = status;
  }
}

/** 로그인 전 요청을 보내고, 실패하면 서버 문구(없으면 fallback)로 오류를 던져요. passwordReset.js도 써요. */
export async function request(path, body, fallback) {
  let response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch {
    throw new SignupVerificationError('서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.');
  }
  const data = await response.json().catch(() => null);
  if (response.ok) return data;
  throw new SignupVerificationError(typeof data?.detail === 'string' ? data.detail : fallback, response.status);
}

/** 인증번호 메일 보내기 → { expires_at, resend_after_seconds } */
export const requestSignupCode = (email) =>
  request('/auth/signup/email-code', { email }, '인증번호를 보내지 못했어요. 잠시 후 다시 시도해 주세요.');

/** 번호 확인 → { verification_token, expires_at }. 토큰은 가입 요청에만 써요. */
export const verifySignupCode = (email, code) =>
  request('/auth/signup/email-code/verify', { email, code }, '인증번호를 확인하지 못했어요. 다시 시도해 주세요.');
