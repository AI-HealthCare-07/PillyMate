/**
 * 처방전 질병분류기호별 병명(서버 처방 상세의 diagnosis_codes) → 확인 화면 병명 미리 채우기·기호 확인 질문.
 *
 * 쉬운 병명은 서버가 정해서 줘요(app/data/kcd_easy_names.json). 확인 화면은 이 병명(없으면 심평원 공식 병명)으로 칸을 미리 채우되,
 * 보호자가 기호가 맞는지 '맞아요/달라요'를 골라야 등록할 수 있어요(NFR-SAFE-002).
 */

/**
 * codeNames: [{ code, easy_name, official_name, ... }]
 * 결과:
 * - codes: 서버 순서의 기호
 * - names: 병명 칸을 미리 채울 병명. 쉬운 병명, 없으면 심평원 공식 병명 (같은 이름은 한 번만)
 * - labels: 기호 확인 문구에 쓸 '기호 병명' (쉬운 병명, 없으면 심평원 공식 병명, 둘 다 없으면 기호만)
 */
export function suggestDiseaseName(codeNames = []) {
  const codes = [];
  const names = [];
  const labels = [];
  for (const item of codeNames) {
    codes.push(item.code);
    const name = item.easy_name || item.official_name;
    if (name && !names.includes(name)) names.push(name);
    labels.push(name ? `${item.code} ${name}` : item.code);
  }
  return { codes, names, labels };
}
