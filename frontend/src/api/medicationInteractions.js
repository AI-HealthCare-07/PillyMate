/**
 * 지금 함께 먹는 처방끼리 확인 — GET /children/{id}/medication-interactions
 * { interactions: [{ kind, a, b, reason, condition, ingredients, effect_name }], unchecked: [약], dur_checked, checked_count }
 * kind: dur_taboo(식약처 DUR 병용금기) · same_ingredient(같은 성분) · efficacy_duplicate(DUR 효능군 중복)
 * 약: { prescription_id, medication_id, name, hospital_name, title }
 */
import { request } from './medicationAlarms.js';

/** cachedOnly: 식약처 DUR을 기다리지 않고 바로 받아요. DUR 결과가 아직 없으면 dur_checked가 false예요(같은 성분만 확인). */
export const fetchMedicationInteractions = (childId, { cachedOnly = false } = {}) =>
  request(`/children/${encodeURIComponent(childId)}/medication-interactions${cachedOnly ? '?dur=cached' : ''}`, {
    fallback: '함께 먹는 약 확인을 불러오지 못했어요.',
  });
