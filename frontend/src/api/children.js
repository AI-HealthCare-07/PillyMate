/** 자녀 API (명세 3번 POST /children 등록, 4번 GET /children 내 자녀 목록, 9절 PATCH·DELETE /children/{id} 수정·삭제). */
import { handleUnauthorized, hasValidToken, readToken } from './authSession.js';

const ENDPOINT = '/api/v1/children';
const LIST_TIMEOUT_MS = 10_000; // 서버가 답하지 않으면 다시 불러올 수 있게 끝내요
const OFFLINE_MESSAGE = '서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.';

export class ChildApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'ChildApiError';
    this.status = status;
  }
}

/** 만료되지 않은 로그인 토큰이 있는지. 만료된 토큰은 로그인하지 않은 것으로 봐요. */
export const hasLoginToken = () => hasValidToken();

async function request(options = {}, path = '') {
  const token = readToken();
  let response;
  try {
    response = await fetch(`${ENDPOINT}${path}`, {
      ...options,
      headers: { ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    });
  } catch {
    throw new ChildApiError(OFFLINE_MESSAGE);
  }
  // 로그인 만료·잘못된 토큰이면 로그인 화면으로 보내요(화면 메모리도 비워요).
  if (response.status === 401) handleUnauthorized();
  // 삭제 성공(204)은 본문이 없어서 null이에요.
  const data = await response.json().catch(() => null);
  if (response.ok) return data;
  // 자동 검증 422는 detail이 목록이라 명세 8절대로 공통 문구로 바꿔요.
  const message = typeof data?.detail === 'string' ? data.detail : '입력 내용을 확인해 주세요.';
  throw new ChildApiError(message, response.status);
}

/** 로그인한 보호자의 자녀 목록 (등록 순서) */
export async function fetchChildren() {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), LIST_TIMEOUT_MS);
  try {
    const list = await request({ signal: controller.signal });
    // 받는 도중에 끊기면 본문이 없어요. 아이가 없는 것으로 보이지 않게 실패로 알려요.
    if (!Array.isArray(list)) throw new ChildApiError(OFFLINE_MESSAGE);
    return list;
  } finally {
    clearTimeout(timer);
  }
}

/** 자녀 등록. body는 AddChildConsent.jsx의 toChildCreateRequest() 결과 그대로예요. */
export const createChild = (body) => request({ method: 'POST', body: JSON.stringify(body) });

/** 자녀 정보 수정. body에는 바꿀 항목만 넣어요(toChildUpdateRequest). 수정된 자녀를 돌려받아요. */
export const updateChild = (childId, body) => request({ method: 'PATCH', body: JSON.stringify(body) }, `/${encodeURIComponent(childId)}`);

/** 자녀 삭제. 그 아이의 처방·약·가이드·알림과 원본 사진도 서버에서 함께 영구 삭제돼요. */
export const deleteChild = (childId) => request({ method: 'DELETE' }, `/${encodeURIComponent(childId)}`);
