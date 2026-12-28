/** 내 정보 조회·수정, 회원 탈퇴 API (/api/v1/me) */
import { handleUnauthorized, readToken } from './authSession.js';

export class AccountApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'AccountApiError';
    this.status = status;
  }
}

/** MY에 보여 줄 보호자 정보를 받아요. */
export async function fetchMe() {
  const token = readToken();
  let response;
  try {
    response = await fetch('/api/v1/me', {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
  } catch {
    throw new AccountApiError('서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.');
  }
  if (response.status === 401) handleUnauthorized();
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) throw new AccountApiError('내 정보를 불러오지 못했어요', response.status);
  return data;
}

/** 바꾼 항목(name, phone_number)만 보내고, 저장된 내 정보를 돌려받아요. */
export async function updateMe(changes) {
  const token = readToken();
  let response;
  try {
    response = await fetch('/api/v1/me', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: JSON.stringify(changes),
    });
  } catch {
    throw new AccountApiError('서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.');
  }
  if (response.status === 401) handleUnauthorized();
  const data = await response.json().catch(() => null);
  if (response.ok && data) return data;
  const message = typeof data?.detail === 'string' ? data.detail : '내 정보를 저장하지 못했어요. 잠시 후 다시 시도해 주세요.';
  throw new AccountApiError(message, response.status);
}

/**
 * 탈퇴 성공(204)이면 아무것도 돌려주지 않아요.
 * 비밀번호가 틀리면 서버가 400을 줘요(401이 아니라서 로그아웃되지 않고 그 화면에 남아요).
 */
export async function withdrawAccount(password) {
  const token = readToken();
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
