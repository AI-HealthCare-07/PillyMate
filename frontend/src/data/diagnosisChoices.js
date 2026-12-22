/**
 * 병명·증상 입력 버튼 값 (처방 올리기·확인 화면·가이드의 병명 고치기가 같이 써요).
 *
 * - 병명 버튼: 가이드 질환 템플릿(DATA-REF-006)이 있는 병만 둬요. 그 밖의 병은 직접 적어요.
 * - 증상 버튼: 서버 app/services/diagnosis_input.py SYMPTOM_CHOICES와 같은 값이에요(서버는 이 목록에 없는 값을 버려요).
 *   증상은 병명과 따로 저장하고, 증상으로 병을 짐작하지 않아요.
 * - '잘 모르겠어요'·'모름'·'없음'은 병명으로 저장하지 않아요(서버도 NULL로 바꿔요).
 */

export const DIAGNOSIS_CHOICES = [
  '감기', '기관지염', '독감', '중이염', '부비동염(축농증)', '장염', '피부염·아토피', '결막염', '천식', '비염', '수족구',
];

export const SYMPTOM_CHOICES = ['열', '기침', '콧물·코막힘', '설사', '구토', '발진', '귀 아픔', '변비'];

export const UNKNOWN_DIAGNOSIS_LABEL = '병명을 잘 모르겠어요';

// 서버 diagnosis_input.UNKNOWN_DIAGNOSIS_WORDS와 같은 말 (띄어쓰기·문장부호는 빼고 비교해요)
const UNKNOWN_WORDS = new Set([
  '모름', '모르겠음', '모르겠어요', '잘모르겠어요', '잘모름', '몰라요', '몰라', '없음', '없어요', '미상', '미확인',
  '병명모름', '병명없음', '확인안됨', '해당없음', '-', 'x', '?',
]);

/** 병명 칸 값 → 저장할 병명. 비었거나 '모름'·'없음' 같은 말이면 ''(병명 모름). */
export function cleanDiagnosis(text) {
  const trimmed = (text ?? '').trim();
  if (!trimmed) return '';
  const squashed = trimmed.replace(/[\s.,!~·?]+/g, '').toLowerCase();
  return !squashed || UNKNOWN_WORDS.has(squashed) || UNKNOWN_WORDS.has(trimmed) ? '' : trimmed;
}

/** 증상 버튼 값만, 버튼 순서로. */
export function cleanSymptoms(values) {
  const picked = new Set((values ?? []).filter((v) => typeof v === 'string').map((v) => v.trim()));
  return SYMPTOM_CHOICES.filter((s) => picked.has(s));
}
