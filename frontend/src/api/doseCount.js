/*
 * 약 카드 1회 양의 횟수 글자 (확인 화면·홈·기록이 같이 써요). 다른 모듈을 불러오지 않아요.
 *
 * 흡입기·코 스프레이의 1회 양은 횟수예요. 서버 단위 목록(mL·포·정·캡슐·g·방울·개)에 '회'가 없어서 단위는 비워 두고,
 * 화면 글자만 '2번 흡입'·'콧구멍마다 1번 뿌리기'로 보여요. 확정할 때 parseDose가 앞 숫자(2·1)만 읽어서 서버 값은 그대로예요.
 * 가이드(app/services/guide/generator.dose_text)와 같은 규칙이에요. 네뷸라이저용 흡입액·레스퓰은 숫자가 앰플일 수 있어 빼요.
 */
const INHALER_NAME = /할러|헬러|디스커스|엘립타|흡입기/;
const NASAL_SPRAY_NAME = /나잘|스프레이|비강|점비/;
/*
 * 용법의 콧구멍마다 횟수. '콧구멍'(또는 '코')과 '각'이 붙어 있을 때만 봐요(app/services/guide/generator._EACH_NOSTRIL과 같아요).
 * '양쪽 콧구멍에 각 1회 분무'·'1일 1회 각 콧구멍에 2회 분무' → 콧구멍마다, '아침·저녁 각 1회 분무' → 아님(하루 두 번)
 */
const EACH_NOSTRIL = /(?:콧구멍|코)에?\s*각\s*(\d+)\s*(?:회|번)|각\s*(?:콧구멍|코)에?\s*(\d+)\s*(?:회|번)/;

/** 용법의 콧구멍마다 뿌리는 횟수('1'). 없으면 null */
export function eachNostrilCount(usage) {
  const found = String(usage ?? '').match(EACH_NOSTRIL);
  return found ? found[1] ?? found[2] : null;
}

/** 숫자만 적힌 흡입기·코 스프레이 1회 양 → 횟수 글자. '2' → '2번 흡입', 용법 '양쪽 콧구멍에 각 1회' + '1' → '콧구멍마다 1번 뿌리기' */
export function countDoseText(name, doseText, usage = '') {
  const value = String(doseText ?? '').trim();
  if (!/^\d+$/.test(value)) return value;
  const text = name ?? '';
  if (INHALER_NAME.test(text)) return `${value}번 흡입`;
  if (!NASAL_SPRAY_NAME.test(text)) return value;
  // 용법의 콧구멍마다 횟수가 처방 숫자와 같을 때만 '콧구멍마다'를 붙여요. 확인 화면은 이 글자의 앞 숫자를 저장하므로,
  // 다르면 처방 숫자를 바꾸지 않게 그대로 두고 용법 칸에서 콧구멍마다 횟수를 보여요(가이드는 용법 숫자를 써요).
  const each = eachNostrilCount(usage);
  return each === value ? `콧구멍마다 ${value}번 뿌리기` : `${value}번 뿌리기`;
}
