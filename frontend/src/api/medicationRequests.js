/**
 * 투약의뢰서·투약확인서 API.
 * 칸 채우기(로그인): GET /prescriptions/{id}/medication-request (저장하지 않음)
 * 보호자(로그인): POST·GET /children/{id}/medication-requests, GET /medication-requests/{id}, POST /medication-requests/{id}/share
 * 교사(공유 링크, 로그인 없음): GET /shared/medication-requests/{token}, POST /shared/medication-requests/{token}/result
 * 약 이름·종류·1회 용량·투약 방법·보관 방법은 서버가 처방에서 찾아 남겨요(화면이 보낸 값을 쓰지 않아요).
 */
import { request } from './medicationAlarms.js';

/** 투약의뢰서 칸 채우기 — 확정한 처방(가이드를 만든 처방 포함)의 약 종류·1회 용량·보관 방법, 아이 반 이름, 보호자 정보 */
export const fetchMedicationRequestForm = (prescriptionId, requestDate) =>
  request(`/prescriptions/${encodeURIComponent(prescriptionId)}/medication-request?${new URLSearchParams({ request_date: requestDate })}`, { fallback: '투약의뢰서 칸을 채우지 못했어요.' });

/** 투약의뢰서 보내기 — 응답에만 공유 토큰(share_token)이 한 번 들어 있어요. */
export const createMedicationRequest = (childId, body) =>
  request(`/children/${encodeURIComponent(childId)}/medication-requests`, { method: 'POST', body, fallback: '투약의뢰서를 보내지 못했어요. 다시 시도해 주세요.' });

/** 아이의 투약의뢰서 목록 (최근 20개) */
export const fetchMedicationRequests = (childId) =>
  request(`/children/${encodeURIComponent(childId)}/medication-requests`, { fallback: '투약의뢰서를 불러오지 못했어요.' });

/** 투약의뢰서·확인서 하나 */
export const fetchMedicationRequest = (requestId) =>
  request(`/medication-requests/${encodeURIComponent(requestId)}`, { fallback: '투약의뢰서를 불러오지 못했어요.' });

/** 공유 링크를 새로 만들어요 (이전 링크는 바로 막혀요). */
export const renewMedicationRequestShare = (requestId) =>
  request(`/medication-requests/${encodeURIComponent(requestId)}/share`, { method: 'POST', fallback: '공유 링크를 만들지 못했어요.' });

export class SharedRequestError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

/** 교사용 — 로그인 토큰을 보내지 않아요(공유 링크 토큰만으로 그 의뢰서 하나만 봐요). */
async function shared(path, { method = 'GET', body } = {}) {
  let response;
  try {
    response = await fetch(`/api/v1/shared/medication-requests/${path}`, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new SharedRequestError('서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.');
  }
  const data = await response.json().catch(() => null);
  if (response.ok) return data;
  throw new SharedRequestError(typeof data?.detail === 'string' ? data.detail : '투약의뢰서를 불러오지 못했어요.', response.status);
}

export const fetchSharedRequest = (token) => shared(encodeURIComponent(token));
export const submitSharedResult = (token, body) => shared(`${encodeURIComponent(token)}/result`, { method: 'POST', body });

/** 공유 링크 주소 — 이 앱의 교사용 화면 */
export const shareUrlOf = (token) => `${window.location.origin}/share/medication-request/${encodeURIComponent(token)}`;
