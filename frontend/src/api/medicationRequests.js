/**
 * 투약의뢰서·투약확인서 API.
 * 칸 채우기(로그인): GET /prescriptions/{id}/medication-request (저장하지 않음)
 * 보호자(로그인): POST·GET /children/{id}/medication-requests, GET·DELETE /medication-requests/{id}, POST /medication-requests/{id}/share
 * 교사(공유 링크, 로그인 없음): POST /shared/medication-requests/view, POST /shared/medication-requests/result
 *   공유 링크는 /share/medication-request#토큰 이에요. '#' 뒤는 브라우저가 서버로 보내지 않고, 토큰은 요청 본문으로만 보내요
 *   (접속 기록에 원문 토큰이 남지 않게, 부보호자 초대 링크와 같은 방식).
 * 약 이름·종류·1회 용량·투약 방법·보관 방법은 서버가 처방에서 찾아 남겨요(화면이 보낸 값을 쓰지 않아요).
 */
import { request } from './medicationAlarms.js';

/** 투약의뢰서 칸 채우기 — 확정한 처방(가이드를 만든 처방 포함)의 약 종류·1회 용량·보관 방법, 아이 반 이름, 보호자 정보 */
export const fetchMedicationRequestForm = (prescriptionId, requestDate) =>
  request(`/prescriptions/${encodeURIComponent(prescriptionId)}/medication-request?${new URLSearchParams({ request_date: requestDate })}`, { fallback: '투약의뢰서 칸을 채우지 못했어요.' });

/** 투약의뢰서 보내기 — 응답에만 공유 토큰(share_token)이 한 번 들어 있어요. */
export const createMedicationRequest = (childId, body) =>
  request(`/children/${encodeURIComponent(childId)}/medication-requests`, { method: 'POST', body, fallback: '투약의뢰서를 보내지 못했어요. 다시 시도해 주세요.' });

/**
 * 아이의 투약의뢰서 목록 — 투약일 최신순(같은 날은 늦게 만든 것부터). 기본 20개.
 * offset·limit으로 이어 받고(limit 최대 50), date를 주면 그 투약일 것만 받아요.
 */
export const fetchMedicationRequests = (childId, { offset, limit, date } = {}) => {
  const query = new URLSearchParams();
  if (offset) query.set('offset', String(offset));
  if (limit) query.set('limit', String(limit));
  if (date) query.set('request_date', date);
  const qs = query.toString();
  return request(`/children/${encodeURIComponent(childId)}/medication-requests${qs ? `?${qs}` : ''}`, { fallback: '투약의뢰서를 불러오지 못했어요.' });
};

/** 투약의뢰서·확인서 하나 */
export const fetchMedicationRequest = (requestId) =>
  request(`/medication-requests/${encodeURIComponent(requestId)}`, { fallback: '투약의뢰서를 불러오지 못했어요.' });

/** 공유 링크를 새로 만들어요 (이전 링크는 바로 막혀요). */
export const renewMedicationRequestShare = (requestId) =>
  request(`/medication-requests/${encodeURIComponent(requestId)}/share`, { method: 'POST', fallback: '공유 링크를 만들지 못했어요.' });

/** 공유를 멈춰요 — 지금 링크만 바로 막히고, 의뢰서·받은 결과는 그대로예요. */
export const stopMedicationRequestShare = (requestId) =>
  request(`/medication-requests/${encodeURIComponent(requestId)}/share`, { method: 'DELETE', fallback: '공유를 멈추지 못했어요. 다시 시도해 주세요.' });

/** 의뢰서를 지워요 — 공유 링크도 함께 없어져요. 선생님 결과를 받은 의뢰서는 지울 수 없어요(409). */
export const deleteMedicationRequest = (requestId) =>
  request(`/medication-requests/${encodeURIComponent(requestId)}`, { method: 'DELETE', fallback: '투약의뢰서를 지우지 못했어요. 다시 시도해 주세요.' });

export class SharedRequestError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

/** 교사용 — 로그인 토큰을 보내지 않아요(공유 링크 토큰만으로 그 의뢰서 하나만 봐요). */
async function shared(path, body) {
  let response;
  try {
    response = await fetch(`/api/v1/shared/medication-requests/${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch {
    throw new SharedRequestError('서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.');
  }
  const data = await response.json().catch(() => null);
  if (response.ok) return data;
  throw new SharedRequestError(typeof data?.detail === 'string' ? data.detail : '투약의뢰서를 불러오지 못했어요.', response.status);
}

export const fetchSharedRequest = (token) => shared('view', { token });
export const submitSharedResult = (token, body) => shared('result', { ...body, token });

/** 교사용 화면 주소. 토큰은 '#' 뒤에 둬요(서버 접속 기록에 남지 않게). */
export const SHARE_PAGE_PATH = '/share/medication-request';
export const sharePathOf = (token) => `${SHARE_PAGE_PATH}#${encodeURIComponent(token)}`;
/** 공유 링크 주소 — 이 앱의 교사용 화면 */
export const shareUrlOf = (token) => `${window.location.origin}${sharePathOf(token)}`;
/** 주소의 '#토큰'을 읽어요. 없으면 ''. */
export const shareTokenOf = (hash) => decodeURIComponent((hash ?? '').replace(/^#/, ''));
