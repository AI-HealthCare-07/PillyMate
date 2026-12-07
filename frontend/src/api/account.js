/** 회원 탈퇴 API (DELETE /api/v1/me). 지금 비밀번호로 본인을 다시 확인해요. */
import { handleUnauthorized } from './authSession.js';

export class AccountApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'AccountApiError';
    this.status = status;
  }
}

/**
 * 탈퇴 성공(204)이면 아무것도 돌려주지 않아요.
 * 비밀번호가 틀리면 서버가 400을 줘요(401이 아니라서 로그아웃되지 않고 그 화면에 남아요).
 */
export async function withdrawAccount(password) {
  const token = sessionStorage.getItem('access_token');
  let response;
  try {
    response = await fetch('/api/v1/me', {
      method: 'DELETE',
      headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: JSON.stringify({ password }),
    });
  } catch {
    throw new AccountApiError('서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.');
  }
  if (response.status === 401) handleUnauthorized();
  if (response.ok) return;
  const data = await response.json().catch(() => null);
  const message = typeof data?.detail === 'string' ? data.detail : '탈퇴하지 못했어요. 잠시 후 다시 시도해 주세요.';
  throw new AccountApiError(message, response.status);
}
