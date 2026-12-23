import { isTopical } from '../../api/prescriptionConfirm.js';

/**
 * 복약 체크 말 — 약 종류에 맞춰요. 크림·연고에 '먹였어요'라고 쓰지 않게요.
 *   먹는 약만 → 먹였어요 / 바르는 약만 → 발랐어요 / 안약·귀약·흡입약·좌약·패치만 → 사용했어요 /
 *   여러 종류가 섞이면 → 챙겼어요 (알림 문구와 같은 말)
 * 약 한 개는 { name, dosageForm?, dosage_form?, route? } 모양이면 돼요(홈 약 줄, 돌보미 화면 약 줄 모두).
 */
const USED_FORMS = new Set(['EYE_DROP', 'SUPPOSITORY']);
const USED_NAME = /패치|파스|좌약|좌제|점안|안약|점이|귀약|흡입|스프레이|네뷸/;

export function careKind(med) {
  const name = med?.name ?? med?.medication_name ?? '';
  const form = med?.dosageForm ?? med?.dosage_form;
  if (isTopical({ name, dosageForm: form, route: med?.route })) return 'apply';
  if (USED_FORMS.has(form) || USED_NAME.test(name)) return 'use';
  // 크림·연고·로션·겔은 위에서 걸러져요. 남는 외용약은 흡입·분무·가글·패치 등이라 '발랐어요'라고 하지 않아요.
  if (med?.route === 'EXTERNAL') return 'use';
  return 'take';
}

const WORDS = {
  take: { done: '먹였어요', time: '먹일 시간이에요', ask: '먹였나요?', notYet: '아직 안 먹였어요', past: '먹인', said: '먹였다고', will: '먹일', not: '못 먹였어요' },
  apply: { done: '발랐어요', time: '바를 시간이에요', ask: '발랐나요?', notYet: '아직 안 발랐어요', past: '바른', said: '발랐다고', will: '바를', not: '못 발랐어요' },
  use: { done: '사용했어요', time: '사용할 시간이에요', ask: '사용했나요?', notYet: '아직 안 썼어요', past: '사용한', said: '사용했다고', will: '사용할', not: '못 썼어요' },
  mixed: { done: '챙겼어요', time: '챙길 시간이에요', ask: '챙겼나요?', notYet: '아직 안 챙겼어요', past: '챙긴', said: '챙겼다고', will: '챙길', not: '못 챙겼어요' },
};

/** 약 묶음에 맞는 말 { done, time, ask, notYet, past, said, will, not }. 약이 없으면 먹는 약 말. */
export function careVerb(meds) {
  const kinds = new Set((meds ?? []).map(careKind));
  if (kinds.size > 1) return WORDS.mixed;
  return WORDS[[...kinds][0] ?? 'take'];
}

/** 달력 날짜 상태 이름 (그 달·그날 약 종류에 맞춰요). */
export function dayStatusWords(meds) {
  const v = careVerb(meds);
  return {
    done: `다 ${v.done}`,
    partial: '일부 빼먹었어요',
    inprogress: `일부 ${v.done}`,
    missed: v.not,
    upcoming: `${v.will} 예정`,
    unknown: '기록 없음',
  };
}
