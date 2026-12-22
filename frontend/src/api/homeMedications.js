/**
 * 집에서 함께 먹이는 약 API — 처방전 없이 먹이는 약(영양제·상비약·다른 병원 약)을 적어 두면 함께 먹는 약 확인에 들어가요.
 * GET    /children/{id}/home-medications: [{ home_medication_id, name, item_seq, started_on, ended_on, active }]
 * POST   /children/{id}/home-medications: { name, item_seq?, started_on? }
 * PATCH  /children/{id}/home-medications/{hid}: { ended_on } — 그만 먹인 날 (null이면 다시 먹이는 중)
 * DELETE /children/{id}/home-medications/{hid}
 */
import { request } from './medicationAlarms.js';

const base = (childId) => `/children/${encodeURIComponent(childId)}/home-medications`;

export const fetchHomeMedications = (childId) =>
  request(base(childId), { fallback: '집에서 먹이는 약을 불러오지 못했어요.' });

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
