/**
 * 지금 함께 먹는 처방끼리 확인 — GET /children/{id}/medication-interactions
 * { interactions: [{ kind, a, b, reason, condition, ingredients, effect_name }], unchecked: [약], dur_checked, checked_count }
 * kind: dur_taboo(식약처 DUR 병용금기) · same_ingredient(같은 성분) · efficacy_duplicate(DUR 효능군 중복)
 * 약: { prescription_id, medication_id, name, hospital_name, title }
 */
import { request } from './medicationAlarms.js';

export const fetchMedicationInteractions = (childId) =>
  request(`/children/${encodeURIComponent(childId)}/medication-interactions`, {
    fallback: '함께 먹는 약 확인을 불러오지 못했어요.',
  });
