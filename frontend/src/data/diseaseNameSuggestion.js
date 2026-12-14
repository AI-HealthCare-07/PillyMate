/**
 * 처방전 질병분류기호별 병명(서버 처방 상세의 diagnosis_codes) → 확인 화면 병명 칸 제안.
 *
 * 쉬운 병명은 서버가 정해서 줘요(app/data/kcd_easy_names.json). 병명은 짐작으로 채우지 않아요.
 * 공식 병명·known 같은 나머지 값은 보호자에게 보여 주지 않아요. 보호자는 진료받을 때 들은 병명만 확인하면 돼요.
 */

/**
 * codeNames: [{ code, easy_name, ... }]
 * 결과:
 * - codes: 서버 순서의 기호 (칸 아래 안내에 '처방전 질병분류기호(J00, H66)'로 보여요)
 * - name: 쉬운 병명을 같은 이름은 한 번만 ', '로 이은 값 (병명 칸 기본값). 없으면 ''
 */
export function suggestDiseaseName(codeNames = []) {
  const codes = [];
  const names = [];
  for (const item of codeNames) {
    codes.push(item.code);
    if (item.easy_name && !names.includes(item.easy_name)) names.push(item.easy_name);
  }
  return { codes, name: names.join(', ') };
}
