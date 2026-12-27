/**
 * 필요시 약(필요할 때 먹는 약) 복용 기록 API — 먹일 때마다 한 줄씩 쌓여요.
 * GET /children/{id}/as-needed-doses?from&to: [{ log_id, prescription_id, medication_id, medication_name, taken_at, checked_by_label }]
 * POST /prescriptions/{id}/as-needed-doses: { medication_id, check_limits, confirmed_last_log_id?, confirm_overlap? } — 서버가 받은 시각으로 남겨요.
 *   횟수나 간격, 같은 해열 성분을 확인하면 409 { code, message, overlaps, confirm_overlap, last_log_id?, last_taken_at?, last_checked_by_label? }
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

/** 필요시 약을 지금 먹였다고 남기기. confirmedLastLogId: 경고를 보고 '그래도 기록하기'를 누를 때 본 마지막 기록 번호 */
export const recordAsNeededDose = (prescriptionId, medicationId, { confirmedLastLogId, confirmOverlap } = {}) =>
  request(`/prescriptions/${encodeURIComponent(prescriptionId)}/as-needed-doses`, {
    method: 'POST',
    body: { medication_id: medicationId, check_limits: true, confirmed_last_log_id: confirmedLastLogId ?? null, confirm_overlap: confirmOverlap ?? null },
    fallback: '기록을 저장하지 못했어요.',
  });

/** 잘못 남긴 기록 지우기 */
export const deleteAsNeededDose = (logId) =>
  request(`/as-needed-doses/${encodeURIComponent(logId)}`, { method: 'DELETE', fallback: '기록을 지우지 못했어요.' });
