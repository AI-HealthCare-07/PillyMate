/**
 * 비밀번호 다시 정하기 API — 인증번호 받기, 새 비밀번호 저장. 로그인 전이라 인증 헤더가 없어요.
 * 서버 규칙은 app/services/password_reset.py에 있어요.
 */
import { request } from './signupVerification.js';

/** 인증번호 메일 보내기 → { resend_after_seconds }. 가입하지 않은 이메일도 응답이 같아요. */
export const requestResetCode = (email) =>
  request('/auth/password-reset/email-code', { email }, '인증번호를 보내지 못했어요. 이메일을 확인하고 다시 시도해 주세요.');

/** 번호 확인 → { reset_token }. 토큰은 새 비밀번호를 저장할 때만 써요. */
export const verifyResetCode = (email, code) =>
  request('/auth/password-reset/email-code/verify', { email, code }, '인증번호를 확인하지 못했어요. 다시 시도해 주세요.');

/** 새 비밀번호 저장 (성공하면 204라 돌려주는 값이 없어요) */
export const resetPassword = (email, resetToken, newPassword) =>
  request('/auth/password-reset', { email, reset_token: resetToken, new_password: newPassword }, '비밀번호를 바꾸지 못했어요. 다시 시도해 주세요.');
