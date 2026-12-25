import { handleUnauthorized } from './authSession.js';

export const TEMPORARY_SHARE_PAGE_PATH = '/share/temporary';
export const MAX_TEMPORARY_SHARES = 5;

const BASE = '/api/v1';
const PUBLIC = '/shared/temporary-shares';

export class TemporaryShareApiError extends Error {
  constructor(message, status = 0, detail = null) {
    super(message);
    this.name = 'TemporaryShareApiError';
    this.status = status;
    this.detail = detail; // 같은 성분 경고(409)는 { message, code, confirm_overlap }
  }
}

async function request(
  path,
  { method = 'GET', body, publicAccess = false } = {},
) {
  const token = publicAccess
    ? null
    : sessionStorage.getItem('access_token');

  let response;

  try {
    response = await fetch(`${BASE}${path}`, {
      method,
      credentials: 'same-origin',
      cache: 'no-store',
      referrerPolicy: 'no-referrer',
      headers: {
        ...(body ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new TemporaryShareApiError(
      '서버에 연결하지 못했어요. 다시 시도해 주세요.',
    );
  }

  if (response.status === 401 && !publicAccess) {
    handleUnauthorized();
  }

  if (response.status === 204) return null;

  const data = await response.json().catch(() => null);

  if (response.ok) return data;

  throw new TemporaryShareApiError(
    typeof data?.detail === 'string'
      ? data.detail
      : data?.detail?.message || '요청을 처리하지 못했어요.',
    response.status,
    data?.detail ?? null,
  );
}

const childPath = (childId) =>
  `/children/${encodeURIComponent(childId)}/temporary-shares`;

export const createTemporaryShare = (childId, body) =>
  request(childPath(childId), {
    method: 'POST',
    body,
  });

export const fetchTemporaryShares = (childId) =>
  request(childPath(childId));

export const revokeTemporaryShare = (childId, shareId) =>
  request(
    `${childPath(childId)}/${encodeURIComponent(shareId)}`,
    { method: 'DELETE' },
  );

export const resumeTemporaryShare = (token) =>
  request(`${PUBLIC}/resume`, {
    method: 'POST',
    body: { token },
    publicAccess: true,
  });

export const authenticateTemporaryShare = (token, pin) =>
  request(`${PUBLIC}/pin`, {
    method: 'POST',
    body: { token, pin },
    publicAccess: true,
  });

export const fetchTemporaryShareDetail = (shareId) =>
  request(`${PUBLIC}/detail?share_id=${encodeURIComponent(shareId)}`, {
    publicAccess: true,
  });

export const updateTemporaryShareDose = (body) =>
  request(`${PUBLIC}/doses`, {
    method: 'PUT',
    body,
    publicAccess: true,
  });
