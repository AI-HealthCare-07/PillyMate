/**
 * 부보호자 공유 API (REQ-UX-001). 주보호자가 초대 링크 + 1회용 PIN을 만들고, 부보호자가 로그인해서 PIN을 넣어 수락해요.
 *
 * - 초대 링크는 /invite#토큰. '#' 뒤는 브라우저가 서버로 보내지 않아 접속 기록에 남지 않아요.
 * - PIN은 링크·QR에 넣지 않아요. 주보호자 화면에만 보여 주고 말·문자로 따로 전달해요.
 * - 링크는 1시간, PIN은 10분이에요. PIN이 지나면 같은 링크에 PIN만 새로 받아요.
 * - 토큰·PIN은 요청 본문으로 보내요(주소에 넣지 않음).
 */
import { handleUnauthorized } from './authSession.js';

const ENDPOINT = '/api/v1';
export const INVITE_PAGE_PATH = '/invite';
export const MAX_CAREGIVERS = 5;
// authSession.js의 clearPendingInviteQuietly도 같은 키를 지워요 (로그아웃·탈퇴 때)
const PENDING_INVITE_KEY = 'pillymate.pendingInvite';

export class ShareApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'ShareApiError';
    this.status = status;
  }
}

async function request(path, options = {}, { redirectOn401 = true } = {}) {
  const token = sessionStorage.getItem('access_token');
  let response;
  try {
    response = await fetch(`${ENDPOINT}${path}`, {
      ...options,
      headers: { ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    });
  } catch {
    throw new ShareApiError('서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.');
  }
  if (response.status === 401 && redirectOn401) handleUnauthorized();
  const data = await response.json().catch(() => null);
  if (response.ok) return data;
  const message = typeof data?.detail === 'string' ? data.detail : '입력 내용을 확인해 주세요.';
  throw new ShareApiError(message, response.status);
}

const post = (path, body, opts) => request(path, { method: 'POST', body: JSON.stringify(body) }, opts);

// ---------------------------------------------------------------- 주보호자

/** 고른 아이들을 보여 줄 초대 만들기 → { invite_id, token, invite_url, pin, expires_at, pin_expires_at, children }. token·pin은 이때 한 번만 와요. */
export const createInvite = (childIds) => post('/caregivers/invites', { child_ids: childIds.map(Number) });

/** 링크 바꾸기 — 이전 링크·PIN은 바로 못 쓰고, 고른 아이들로 새 링크(1시간)·PIN(10분)을 받아요. 만료된 초대도 바꿀 수 있어요. */
export const reissueInvite = (inviteId, childIds) =>
  post(`/caregivers/invites/${encodeURIComponent(inviteId)}/reissue`, { child_ids: childIds.map(Number) });

/** PIN만 새로 받기 → { invite_id, pin, pin_expires_at, expires_at }. 링크는 그대로이고 이전 PIN은 바로 못 써요. 링크가 지났거나 잠겼으면 404(링크 바꾸기). */
export const renewInvitePin = (inviteId) => post(`/caregivers/invites/${encodeURIComponent(inviteId)}/pin`, {});

/** 아직 수락·취소·만료되지 않은 초대 목록 [{ invite_id, created_at, expires_at, pin_expires_at, children }] (PIN 원문은 없어요) */
export const fetchPendingInvites = () => request('/caregivers/invites');

/** 보낸 초대 취소 */
export const revokeInvite = (inviteId) => request(`/caregivers/invites/${encodeURIComponent(inviteId)}`, { method: 'DELETE' });

/** 내 부보호자들 — [{ guardian_id, name, linked_at, children: [{ child_id, name }] }] */
export const fetchCaregivers = () => request('/caregivers');

/** 이 부보호자에게 보여 줄 아이 바꾸기 (고른 아이들로 덮어쓰기) */
export const setCaregiverChildren = (guardianId, childIds) =>
  request(`/caregivers/${encodeURIComponent(guardianId)}/children`, { method: 'PUT', body: JSON.stringify({ child_ids: childIds.map(Number) }) });

/** 이 부보호자와 연결 모두 끊기 */
export const removeCaregiver = (guardianId) => request(`/caregivers/${encodeURIComponent(guardianId)}`, { method: 'DELETE' });

// ---------------------------------------------------------------- 링크를 받은 사람

/**
 * 링크의 토큰. 주소(#토큰)에 있으면 그걸 쓰고 저장해 둬요. 로그인 화면을 다녀오면 주소의 '#'가 사라지니
 * 저장해 둔 값을 써요(탭을 닫으면 사라지는 sessionStorage).
 */
export function readInviteToken() {
  const fromUrl = decodeURIComponent(window.location.hash.replace(/^#/, ''));
  if (fromUrl) {
    sessionStorage.setItem(PENDING_INVITE_KEY, fromUrl);
    // 주소창·방문 기록에 토큰이 남지 않게 '#' 뒤를 지워요.
    window.history.replaceState(window.history.state, '', INVITE_PAGE_PATH);
    return fromUrl;
  }
  return sessionStorage.getItem(PENDING_INVITE_KEY) || '';
}

export const hasPendingInvite = () => Boolean(sessionStorage.getItem(PENDING_INVITE_KEY));
export const clearPendingInvite = () => sessionStorage.removeItem(PENDING_INVITE_KEY);

/** 수락 전 확인 { inviter_name, child_count, expires_at } — 아이 이름은 수락한 뒤에만 와요. PIN은 필요 없어요. 401이어도 로그인 화면으로 보내지 않아요(화면이 직접 안내). */
export const previewInvite = (token) => post('/invites/preview', { token }, { redirectOn401: false });

/** 초대 수락. PIN이 틀리거나 PIN 시간이 지나면 400('PIN…'으로 시작, 다시 넣을 수 있어요), 5번 틀리면 410이에요. */
export const acceptInvite = (token, pin) => post('/invites/accept', { token, pin }, { redirectOn401: false });
