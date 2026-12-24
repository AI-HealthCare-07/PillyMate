/**
 * 복약 알림 설정 API — 처방마다 알림 켜기/끄기와 먹는 때(아침·점심·저녁)별 알림 시각.
 * GET /children/{id}/alarms: 아이의 확정된 처방마다 { prescription_id, enabled, times: { 아침: '08:00' }, start_date, end_date }
 * PATCH /prescriptions/{id}/alarms: { enabled?, times? } — 보낸 항목만 바꿔요.
 */
import { handleUnauthorized } from './authSession.js';

export class AlarmApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'AlarmApiError';
    this.status = status;
  }
}

export async function request(path, { method = 'GET', body, timeoutMs, fallback = '알림 설정을 불러오지 못했어요.' } = {}) {
  const token = sessionStorage.getItem('access_token');
  // 시간 제한은 직접 끊어요. AbortSignal.timeout은 오래된 브라우저(iOS 15 등)에 없어서 요청을 보내지도 못해요.
  const controller = timeoutMs ? new AbortController() : null;
  const timer = controller && setTimeout(() => controller.abort(), timeoutMs);
  let response;
  let data;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: body ? JSON.stringify(body) : undefined,
      signal: controller?.signal,
    });
    // 로그인 만료·잘못된 토큰이면 로그인 화면으로 보내요(화면 메모리도 비워요).
    if (response.status === 401) handleUnauthorized();
    // 204(지우기 등)는 본문이 없어서 읽지 않아요.
    data = response.status === 204 ? null : await response.json().catch((error) => {
      // 성공 응답을 받다가 끊기거나 시간이 다 됐으면 응답을 못 받은 것과 같아요. JSON이 아닌 본문은 비어 있는 것으로 봐요.
      // Safari는 이 오류가 DOMException일 수 있어서 instanceof가 아니라 이름으로 비교해요.
      // 시간 제한이 있는 요청(복약 체크)은 본문이 꼭 있어요. Safari는 받다가 끊겨도 SyntaxError일 수 있어서 이름을 보지 않아요.
      if (response.ok && (timeoutMs || error?.name !== 'SyntaxError')) throw error;
      return null;
    });
  } catch {
    throw new AlarmApiError('서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.');
  } finally {
    clearTimeout(timer);
  }
  if (response.ok) return data;
  // detail은 보통 글자예요. 더 알려 줄 것이 있는 오류(필요시 약 한도)는 { code, message, ... }로 와요.
  const detail = data?.detail;
  const message = typeof detail === 'string' ? detail : detail?.message ?? fallback;
  const error = new AlarmApiError(message, response.status);
  if (detail?.code) Object.assign(error, { code: detail.code, detail });
  throw error;
}

/** 아이의 확정된 처방마다 알림 설정 */
export const fetchChildAlarms = (childId) => request(`/children/${encodeURIComponent(childId)}/alarms`);

/** 처방의 알림 켜기/끄기·시각 저장. 저장된 설정을 돌려받아요. */
export const updatePrescriptionAlarms = (prescriptionId, body) =>
  request(`/prescriptions/${encodeURIComponent(prescriptionId)}/alarms`, { method: 'PATCH', body, fallback: '알림 설정을 저장하지 못했어요.' });
