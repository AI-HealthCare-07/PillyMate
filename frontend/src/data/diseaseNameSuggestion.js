/**
 * 처방전 질병분류기호별 병명(서버 처방 상세의 diagnosis_codes) → 확인 화면 병명 미리 채우기·기호 확인 질문.
 *
 * 쉬운 병명은 서버가 정해서 줘요(app/data/kcd_easy_names.json). 확인 화면은 이 병명(없으면 심평원 공식 병명)으로 칸을 미리 채우되,
 * 보호자가 기호가 맞는지 '맞아요/달라요'를 골라야 등록할 수 있어요(NFR-SAFE-002).
 */

/**
 * codeNames: [{ code, easy_name, official_name, official_name_code, ... }]
 * 결과:
 * - codes: 서버 순서의 기호
 * - names: 병명 칸을 미리 채울 병명. 쉬운 병명, 없으면 심평원 공식 병명 (같은 이름은 한 번만)
 * - labels: 기호 확인 문구에 쓸 '기호 병명' (쉬운 병명, 없으면 심평원 공식 병명, 둘 다 없으면 기호만).
 *   공식 병명을 위 분류 기호에서 가져왔으면(official_name_code ≠ code) 그 기호와 '(위 분류)'를 밝혀요:
 *   S8000 → 'S800(위 분류) 무릎의 타박상' (API 명세서 6번, #207 리뷰)
 * - officialSource: labels에 심평원 공식 병명을 하나라도 썼는지 (화면이 출처 한 줄을 함께 보여요)
 */
export function suggestDiseaseName(codeNames = []) {
  const codes = [];
  const names = [];
  const labels = [];
  let officialSource = false;
  for (const item of codeNames) {
    codes.push(item.code);
    const official = !item.easy_name && Boolean(item.official_name);
    const name = item.easy_name || item.official_name;
    if (name && !names.includes(name)) names.push(name);
    const parent = official && item.official_name_code && item.official_name_code !== item.code;
    if (official) officialSource = true;
    labels.push(!name ? item.code : parent ? `${item.official_name_code}(위 분류) ${name}` : `${item.code} ${name}`);
  }
  return { codes, names, labels, officialSource };
}

export const OFFICIAL_NAME_SOURCE = '공식 병명 출처: 건강보험심사평가원 상병마스터';
