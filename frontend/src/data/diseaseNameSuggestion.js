/**
 * 처방전 질병분류기호별 병명(서버 처방 상세의 diagnosis_codes) → 확인 화면 병명 버튼·기호 확인 문구.
 *
 * 쉬운 병명은 서버가 정해서 줘요(app/data/kcd_easy_names.json). 병명 칸은 미리 채우지 않아요.
 * 보호자가 버튼을 누르거나 직접 적어야 병명이 들어가요. 미리 채우면 확인하지 않고 넘어가기 쉬워서예요(NFR-SAFE-002).
 */

/** 자주 쓰는 병명 버튼. 모두 생활 안내 템플릿의 병명 낱말(match_user_input)에 맞는 이름이에요. */
export const COMMON_DISEASE_NAMES = ['감기', '기관지염', '중이염', '부비동염', '장염', '피부염', '결막염', '천식', '비염', '수족구병'];

/**
 * codeNames: [{ code, easy_name, official_name, ... }]
 * 결과:
 * - codes: 서버 순서의 기호
 * - names: 쉬운 병명 (같은 이름은 한 번만). 병명 버튼으로 보여 줘요
 * - labels: 기호 확인 문구에 쓸 '기호 병명' (쉬운 병명, 없으면 심평원 공식 병명, 둘 다 없으면 기호만)
 */
export function suggestDiseaseName(codeNames = []) {
  const codes = [];
  const names = [];
  const labels = [];
  for (const item of codeNames) {
    codes.push(item.code);
    if (item.easy_name && !names.includes(item.easy_name)) names.push(item.easy_name);
    const name = item.easy_name || item.official_name;
    labels.push(name ? `${item.code} ${name}` : item.code);
  }
  return { codes, names, labels };
}

/** 병명 버튼을 누르면 칸에 더해요. 비었으면 그 이름, 이미 있으면 ', '로 이어요(같은 이름은 한 번만). */
export function addDiseaseName(current, name) {
  const parts = current.split(',').map((s) => s.trim()).filter(Boolean);
  if (parts.includes(name)) return parts.join(', ');
  return [...parts, name].join(', ');
}
