/**
 * 필요시 약(필요할 때 먹는 약) 복용 기록 API — 먹일 때마다 한 줄씩 쌓여요.
 * GET /children/{id}/as-needed-doses?from&to: [{ log_id, prescription_id, medication_id, medication_name, taken_at, checked_by_label }]
 * POST /prescriptions/{id}/as-needed-doses: { medication_id } — 서버가 받은 시각으로 남겨요.
 * DELETE /as-needed-doses/{log_id}: 잘못 남긴 기록 지우기
 */
import { request } from './medicationAlarms.js';

/** 아이의 필요시 약 기록 — from·to는 'YYYY-MM-DD'(한국 날짜, 양 끝 포함) */
export const fetchAsNeededDoses = (childId, { from, to } = {}) => {
  const query = new URLSearchParams(Object.entries({ from, to }).filter(([, v]) => v)).toString();
  return request(`/children/${encodeURIComponent(childId)}/as-needed-doses${query ? `?${query}` : ''}`, {
    fallback: '필요시 약 기록을 불러오지 못했어요.',
  });
};

/** 필요시 약을 지금 먹였다고 남기기 */
export const recordAsNeededDose = (prescriptionId, medicationId) =>
  request(`/prescriptions/${encodeURIComponent(prescriptionId)}/as-needed-doses`, {
    method: 'POST',
    body: { medication_id: medicationId },
    fallback: '기록을 저장하지 못했어요.',
  });

/** 잘못 남긴 기록 지우기 */
export const deleteAsNeededDose = (logId) =>
  request(`/as-needed-doses/${encodeURIComponent(logId)}`, { method: 'DELETE', fallback: '기록을 지우지 못했어요.' });
