/**
 * 지금 쓰는 약(처방 약·집 약) 중 아이 알레르기에 걸리는 약 — GET /children/{id}/allergy-warnings
 * { warnings: [{ source, medication_id, home_medication_id, name, level, reason }], unchecked_allergies: [글자], checked_count }
 * level: warning(알레르기에 걸림) · unchecked(앱이 확인하지 못함, '문제없음'이 아니에요)
 */
import { request } from './medicationAlarms.js';

export const fetchAllergyWarnings = (childId) =>
  request(`/children/${encodeURIComponent(childId)}/allergy-warnings`, {
    fallback: '알레르기 확인을 불러오지 못했어요.',
  });
