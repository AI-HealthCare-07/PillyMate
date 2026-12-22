/**
 * 직접 남긴 건강기록 API — 처방전 없이 다녀온 진료(예방접종, 검진 등).
 * GET /children/{id}/health-records: [{ health_record_id, child_id, visit_date, hospital, title, medication_names, note, created_at }]
 * POST /children/{id}/health-records: { visit_date, hospital, title, medication_names, note } — 주보호자만
 * DELETE /health-records/{id} — 주보호자만
 */
import { request } from './medicationAlarms.js';

/** 아이의 직접 남긴 건강기록 (다녀온 날 최근 것부터) */
export const fetchHealthRecords = (childId) =>
  request(`/children/${encodeURIComponent(childId)}/health-records`, { fallback: '건강기록을 불러오지 못했어요.' });

/** 건강기록 남기기 — 화면 기록 모양({ date, hospital, title, note, meds: [{ name }] })을 그대로 받아요 */
export const createHealthRecord = (childId, { date, hospital, title, note, meds }) =>
  request(`/children/${encodeURIComponent(childId)}/health-records`, {
    method: 'POST',
    body: { visit_date: date, hospital, title, note: note || null, medication_names: meds.map((m) => m.name) },
    fallback: '건강기록을 저장하지 못했어요.',
  });

/** 직접 남긴 건강기록 지우기 */
export const deleteHealthRecord = (recordId) =>
  request(`/health-records/${encodeURIComponent(recordId)}`, { method: 'DELETE', fallback: '건강기록을 지우지 못했어요.' });

/** 서버 기록 하나 → 화면 건강기록 모양. id는 h{번호}라서 처방 기록(rx{번호})과 겹치지 않아요. */
export const visitFromHealthRecord = (r) => ({
  id: `h${r.health_record_id}`,
  healthRecordId: r.health_record_id,
  childId: String(r.child_id),
  date: r.visit_date,
  hospital: r.hospital,
  title: r.title,
  note: r.note ?? '',
  meds: (r.medication_names ?? []).map((name) => ({ name })),
  source: 'manual',
});
