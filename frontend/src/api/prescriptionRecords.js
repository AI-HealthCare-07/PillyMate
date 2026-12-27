/**
 * 처방 기록 API — 명세 10번 GET /children/{id}/prescriptions 목록, 6번 GET /prescriptions/{id} 상세,
 * 9절 DELETE /prescriptions/{id} 삭제.
 */
import { handleUnauthorized } from './authSession.js';

export class PrescriptionRecordsError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'PrescriptionRecordsError';
    this.status = status;
  }
}

const GET_TIMEOUT_MS = 20_000;

async function request(path, { method = 'GET', fallback = '처방 기록을 불러오지 못했어요.' } = {}) {
  const token = sessionStorage.getItem('access_token');
  // 조회만 제한해요. 삭제는 서버에서 처리됐는지 모르는 상태로 재시도하지 않아요.
  const controller = method === 'GET' ? new AbortController() : null;
  const timer = controller ? setTimeout(() => controller.abort(), GET_TIMEOUT_MS) : null;
  const timeoutError = () => new PrescriptionRecordsError('처방 기록을 불러오는 시간이 길어졌어요. 다시 시도해 주세요.');
  try {
    let response;
    try {
      response = await fetch(`/api/v1${path}`, {
        method,
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        ...(controller ? { signal: controller.signal } : {}),
      });
    } catch {
      if (controller?.signal.aborted) throw timeoutError();
      throw new PrescriptionRecordsError('서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.');
    }
    // 로그인 만료·잘못된 토큰이면 로그인 화면으로 보내요(화면 메모리도 비워요).
    if (response.status === 401) handleUnauthorized();
    if (response.status === 204) return null;
    let data;
    try {
      data = await response.json();
    } catch {
      // 응답 헤더만 오고 본문이 멈춘 경우도 실패로 처리해 다시 조회할 수 있어요.
      if (controller?.signal.aborted) throw timeoutError();
      if (controller && response.ok) throw new PrescriptionRecordsError(fallback);
      data = null;
    }
    if (response.ok) return data;
    const message = typeof data?.detail === 'string' ? data.detail : fallback;
    throw new PrescriptionRecordsError(message, response.status);
  } finally {
    if (timer !== null) clearTimeout(timer);
  }
}

const getJson = (path) => request(path);

/** 아이의 처방 목록 (최신 등록순). 약 내용은 없고 medication_count만 있어요. */
export const fetchChildPrescriptions = (childId) => getJson(`/children/${encodeURIComponent(childId)}/prescriptions`);

/** 처방 하나의 상세 — 약 목록 포함. 5번 등록 응답과 같은 형식이에요(ocr_confidence만 없음). */
export const fetchPrescriptionDetail = (prescriptionId) => getJson(`/prescriptions/${encodeURIComponent(prescriptionId)}`);

/** 처방 하나를 지워요. 서버가 약·가이드·복약 알림과 남은 원본 사진까지 함께 지워요(204, 본문 없음). */
export const deletePrescription = (prescriptionId) =>
  request(`/prescriptions/${encodeURIComponent(prescriptionId)}`, { method: 'DELETE', fallback: '처방 기록을 지우지 못했어요.' });
