/**
 * 복약 체크 API — 그날 그 먹는 때에 약을 먹였는지.
 * GET /children/{id}/doses: [{ prescription_id, medication_id, medication_name, dose_date, slot, is_taken }]
 *   기록이 없는 먹는 때는 목록에 없어요('기록 없음'). is_taken=false는 '안 먹였어요'.
 * PUT /prescriptions/{id}/doses: { dose_date, items: [{ medication_id, slot, is_taken }] } — 덮어써요.
 *   check_overlap: true면 오늘 먹인 해열 성분이 최근 24시간 기록과 겹칠 때 저장하지 않고 409(code: SAME_INGREDIENT)로 되물어요.
 *   confirm_overlap: 경고를 보고 '그래도 체크하기'를 눌렀을 때, 경고에 있던 값.
 */
import { request } from './medicationAlarms.js';

/** 응답을 기다리는 최대 시간. 끝없이 기다리면 5초 조회가 멈추고, 저장 중 잠금이 풀리지 않아 취소도 못 눌러요. */
const TIMEOUT_MS = 10_000;

/** 아이의 복약 체크 기록 전체 */
export const fetchChildDoses = (childId) =>
  request(`/children/${encodeURIComponent(childId)}/doses`, { timeoutMs: TIMEOUT_MS, fallback: '복약 기록을 불러오지 못했어요.' });

/** 그날 먹인 약 체크·취소 저장 */
export const saveDoses = (prescriptionId, body) =>
  request(`/prescriptions/${encodeURIComponent(prescriptionId)}/doses`, { method: 'PUT', body, timeoutMs: TIMEOUT_MS, fallback: '복약 체크를 저장하지 못했어요.' });
