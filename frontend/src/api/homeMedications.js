/**
 * 집에서 함께 먹이는 약 API — 처방전 없이 먹이는 약(영양제·상비약·다른 병원 약)을 적어 두면 함께 먹는 약 확인에 들어가요.
 * GET    /children/{id}/home-medications: [{ home_medication_id, name, item_seq, started_on, ended_on, active, ingredient_known, external }]
 * GET    /children/{id}/home-medications/tips: 쓰는 중인 약의 주의점 [{ home_medication_id, name, tips: [{ text, source_title, source_url }], has_ingredient_tips }]
 * POST   /children/{id}/home-medications: { name, item_seq?, started_on? }
 * PATCH  /children/{id}/home-medications/{hid}: { started_on?, ended_on?, name?, item_seq? } — 사용 기간 또는 다시 고른 약
 * DELETE /children/{id}/home-medications/{hid}
 * GET    /children/{id}/home-medication-doses?from&to: [{ log_id, home_medication_id, medication_name, taken_at, checked_by_label }]
 * POST   /children/{id}/home-medications/{hid}/doses: { check_limits, confirm_overlap? }
 * DELETE /children/{id}/home-medication-doses/{log_id}
 * GET    /children/{id}/unchecked-home-doses?medication_id|home_medication_id: { names }
 */
import { request } from './medicationAlarms.js';

const base = (childId) => `/children/${encodeURIComponent(childId)}/home-medications`;

export const fetchHomeMedications = (childId) =>
  request(base(childId), { fallback: '집에서 쓰는 약을 불러오지 못했어요.' });

export const fetchHomeMedicationTips = (childId) =>
  request(`${base(childId)}/tips`, { fallback: '집에서 쓰는 약의 주의점을 불러오지 못했어요.' });

export const addHomeMedication = (childId, { name, itemSeq, startedOn }) =>
  request(base(childId), {
    method: 'POST',
    body: { name, item_seq: itemSeq ?? null, ...(startedOn ? { started_on: startedOn } : {}) },
    fallback: '약을 저장하지 못했어요.',
  });

export const endHomeMedication = (childId, id, endedOn) =>
  request(`${base(childId)}/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: { ended_on: endedOn },
    fallback: '저장하지 못했어요.',
  });

export const deleteHomeMedication = (childId, id) =>
  request(`${base(childId)}/${encodeURIComponent(id)}`, { method: 'DELETE', fallback: '지우지 못했어요.' });

export const updateHomeMedication = (childId, id, { name, itemSeq, startedOn, endedOn }) =>
  request(`${base(childId)}/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: {
      ...(name !== undefined ? { name } : {}),
      ...(name !== undefined && itemSeq !== undefined ? { item_seq: itemSeq } : {}),
      ...(startedOn !== undefined ? { started_on: startedOn } : {}),
      ...(endedOn !== undefined ? { ended_on: endedOn } : {}), // null이면 계속 쓰는 약
    },
    fallback: '약을 저장하지 못했어요.',
  });

const doses = (childId) => `/children/${encodeURIComponent(childId)}/home-medication-doses`;

export const fetchHomeMedicationDoses = (childId, { from, to } = {}) => {
  const query = new URLSearchParams(Object.entries({ from, to }).filter(([, v]) => v)).toString();
  return request(`${doses(childId)}${query ? `?${query}` : ''}`, { fallback: '집 약 기록을 불러오지 못했어요.' });
};

/** 해열제를 기록하기 전에 알릴, 성분을 확인하지 못한 집 약 이름 */
export const fetchUncheckedHomeDoses = (childId, { medicationId, homeMedicationId }) =>
  request(
    `/children/${encodeURIComponent(childId)}/unchecked-home-doses?${new URLSearchParams(
      homeMedicationId ? { home_medication_id: homeMedicationId } : { medication_id: medicationId },
    )}`,
    { fallback: '먹인 약을 확인하지 못했어요.' },
  );

export const recordHomeMedicationDose = (childId, id, { confirmOverlap } = {}) =>
  request(`${base(childId)}/${encodeURIComponent(id)}/doses`, {
    method: 'POST',
    body: { check_limits: true, confirm_overlap: confirmOverlap ?? null },
    fallback: '기록을 저장하지 못했어요.',
  });

export const deleteHomeMedicationDose = (childId, logId) =>
  request(`${doses(childId)}/${encodeURIComponent(logId)}`, { method: 'DELETE', fallback: '기록을 지우지 못했어요.' });
