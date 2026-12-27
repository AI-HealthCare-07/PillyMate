/**
 * 7번 PUT /prescriptions/{id}/confirm (처방 확정) 호출과 요청 변환.
 *
 * 확인 화면의 약 카드는 글자로 된 값(1회 양 '4.2mL', 하루 '3번', 기간 '5일')을 들고 있어요.
 * 서버는 숫자·단위·제형을 따로 받으므로 여기서 나눠요.
 * - 필요할 때 먹는 약: 하루 횟수 대신 하루 최대 횟수('최대 4번')를 보내요. 최대 횟수와 기간은 비워도 돼요.
 * - 제형·경로(route·dosage_form): OCR이 읽은 값을 쓰고, 없으면(보호자가 추가한 약 등) 약 이름·단위로 추정해요.
 *   이름·단위로도 먹는 약인지 모르면 보호자가 고른 값을 써요(needsRouteCheck).
 * - 1회 양 단위: 적힌 단위 → OCR 단위 → 약 이름·제형으로 짐작한 단위 순서로 써요.
 */

import { handleUnauthorized } from './authSession.js';
import { USAGE_MAX_LENGTH, usageMode } from '../data/usageOptions.js';
import { isAsNeeded } from '../state/records.jsx';

export class PrescriptionConfirmError extends Error {
  constructor(message, status = 0, detail = null) {
    super(message);
    this.name = 'PrescriptionConfirmError';
    this.status = status;
    this.detail = detail;
  }
}

// 붙이는 약은 '1매'·'1장'으로 적기도 해요. 서버 단위에는 없어서 '개'로 보내요.
const UNITS = { ml: 'mL', 포: '포', 정: '정', 캡슐: '캡슐', g: 'g', 방울: '방울', 개: '개', 매: '개', 장: '개' };
const UNIT_PATTERN = '(mL|ml|ML|포|정|캡슐|g|방울|개|매|장)';

/** '4.2mL' → { dose: 4.2, unit: 'mL' }, '1/2정' → { dose: 0.5, unit: '정' }. 단위가 없으면 fallbackUnit(OCR 단위)을 써요. */
export function parseDose(text, fallbackUnit = null) {
  const value = String(text ?? '').replace(/,/g, '');
  const fraction = value.match(new RegExp(`(\\d+)\\s*/\\s*(\\d+)\\s*${UNIT_PATTERN}?`));
  const decimal = value.match(new RegExp(`(\\d+(?:\\.\\d+)?)\\s*${UNIT_PATTERN}?`));
  const match = fraction ?? decimal;
  if (!match) return { dose: null, unit: fallbackUnit };
  const raw = fraction ? Number(fraction[1]) / Number(fraction[2]) : Number(decimal[1]);
  const unitText = fraction ? fraction[3] : decimal[2];
  // 서버는 1회 양을 소수 둘째 자리까지 받아요.
  const dose = Number.isFinite(raw) && raw > 0 ? Math.round(raw * 100) / 100 : null;
  return { dose, unit: unitText ? UNITS[unitText.toLowerCase()] ?? UNITS[unitText] ?? null : fallbackUnit };
}

/** '3번', '하루 3회' → 3. '번'·'회' 앞 숫자를 먼저 보고, 없으면 처음 나온 숫자. */
const countOf = (text) => {
  const value = String(text ?? '');
  const n = value.match(/(\d+)\s*(?:번|회)/)?.[1] ?? value.match(/\d+/)?.[0];
  return n ? Number(n) : null;
};

/** 용법만으로 이미 필요시 약인 경우에는 다시 묻지 않아요. */
export const needsAsNeededCheck = (card) => Boolean(card.asNeededCheck && !card.asNeededChoice && !isAsNeeded(card));

// 정기약으로 되돌릴 때 하루 횟수의 확인 표시도 함께 돌려놔요.
const regularValues = (card) => ({
  perDay: card.perDay,
  timing: card.timing.value,
  mode: card.timing.mode,
});

export function asNeededPerDay(card) {
  const count = card.maxDailyCount ?? countOf(card.perDay.value);
  const value = count ? `필요할 때, 최대 ${count}번` : '필요할 때';
  if (card.maxDailyCount == null) return { ...card.perDay, value };
  return card.maxDailyCountLow ? { value, low: true, reason: '횟수 확인' } : { value };
}

/**
 * 용법의 '열'·'아플' 같은 말만으로 필요시인 카드는 하루 칸의 '3번'이 최대 횟수로 저장돼요.
 * 처방에서 읽은 최대 횟수가 있으면 그 값을 보여 주고, 말을 지울 때를 위해 하루 횟수를 wordPerDay에 남겨요.
 */
export function showReadMaxCount(card) {
  if (card.perDayEdited || card.maxDailyCount == null || !isAsNeeded(card) || card.perDay.value.includes('필요할 때')) return card;
  return { ...card, wordPerDay: card.perDay, perDay: asNeededPerDay(card) };
}

/** 질문 때문에만 붙은 표시는 답하면 풀려요. 흐린 글자나 서로 다른 숫자는 답한 뒤에도 확인해야 해요. */
export const answered = (field) =>
  field.question && !field.mismatch && !field.resolved ? { ...field, resolved: 'checked' } : field;

/** 필요시로 골랐을 때의 용법. 약봉투 전체의 식사 표시는 빼고, 복용 간격처럼 따로 적힌 글은 남겨요. */
export function asNeededTiming(text) {
  const usage = text.trim();
  return !usage || usage === '식전 30분' || usage === '식후 30분'
    ? '필요시' : `필요시, ${usage}`.slice(0, USAGE_MAX_LENGTH);
}

export function chooseAsNeeded(card, choice) {
  if (choice === card.asNeededChoice) return card;
  const next = { ...card, asNeededChoice: choice, perDay: answered(card.perDay), timing: answered(card.timing) };
  if (choice === 'REGULAR') {
    const saved = card.regularValues;
    if (saved) {
      // 예전 임시 저장에는 하루 칸의 글자만 있어요.
      next.perDay = typeof saved.perDay === 'string' ? { ...next.perDay, value: saved.perDay } : saved.perDay;
      next.timing = { ...next.timing, value: saved.timing, mode: saved.mode };
    }
    // 필요시일 때 '값이 맞아요'로 확인한 숫자는 다시 묻지 않아요.
    if (card.asNeededChoice === 'PRN' && card.perDay.resolved === 'checked') {
      if (card.maxDailyCount != null) next.maxDailyCountLow = false;
      else if (next.perDay.low) next.perDay = { ...next.perDay, resolved: 'checked' };
    }
    return { ...next, regularValues: null };
  }
  const value = asNeededTiming(card.timing.value);
  return {
    ...next,
    regularValues: regularValues(next),
    perDay: asNeededPerDay(next),
    timing: { ...next.timing, value, mode: usageMode({ value }) },
  };
}

/** 연필로 횟수나 용법을 고쳤으면 이전에 고른 답도 고친 값에 맞춰요. */
export function withAsNeededEdit(before, after) {
  const perDayChanged = before.perDay.value !== after.perDay.value;
  // 보호자가 고친 횟수가 있으면 처방에서 읽은 최대 횟수 대신 그 값을 써요.
  if (perDayChanged) {
    after = { ...after, maxDailyCount: countOf(after.perDay.value), perDayEdited: true, maxDailyCountLow: false, wordPerDay: null };
  } else if (after.wordPerDay && !isAsNeeded({ ...after, perDay: after.wordPerDay })) {
    after = { ...after, perDay: after.wordPerDay, wordPerDay: null };
  }
  if (!before.asNeededChoice) return showReadMaxCount(after);
  if (!perDayChanged && before.timing.value === after.timing.value) return after;
  if (!isAsNeeded(after)) return { ...after, asNeededChoice: 'REGULAR', regularValues: null };
  if (before.asNeededChoice !== 'REGULAR') return { ...after, asNeededChoice: 'PRN', regularValues: before.regularValues };
  const prn = { ...after, asNeededChoice: 'PRN', regularValues: regularValues(before) };
  // '정해진 대로'였던 카드의 용법에 필요시 말을 적었으면 하루 칸도 읽어 둔 최대 횟수로 바꿔요.
  return !perDayChanged && after.maxDailyCount != null ? { ...prn, perDay: asNeededPerDay(after) } : prn;
}

/** '5일', '5일분' → 5 */
const daysOf = (text) => {
  const value = String(text ?? '');
  const n = value.match(/(\d+)\s*일/)?.[1] ?? value.match(/\d+/)?.[0];
  return n ? Number(n) : null;
};
/**
 * 확정 API(7번)가 받는 범위 — app/dtos/prescriptions.py MedicationConfirmItem과 같아요(백엔드 검증은 그대로 둬요).
 * - 1회 양 dose_per_time: 0보다 큰 숫자, 전체 7자리·소수 둘째 자리까지 → 최대 99999.99
 * - 단위 unit: mL·포·정·캡슐·g·방울·개 (화면에서는 매·장도 개로 받아요)
 * - 하루 횟수 daily_count·필요시 최대 횟수 max_daily_count: 정수 1~24
 * - 기간 total_days: 정수 1~365
 * 모두 비워도 돼요(확정 때 null).
 */
export const CONFIRM_LIMITS = {
  dose: { max: 99999.99, integerDigits: 5, decimals: 2 },
  count: { min: 1, max: 24 },
  days: { min: 1, max: 365 },
};

// 단위를 치는 중인 글자 — 한글은 조합 중(ㅍ→포, ㅂ→바→방→방ㅇ→방우→방울 등)인 글자도 받아요. 저장할 때 단위를 다시 확인해요.
const UNIT_TYPING = /^[mMlLgG포정캡슐방울개매장ㅍㅈㅋㅅㅂㅇㄱㅁ저캐스슈바우가마자]{0,3}$/;
// 분수(1/2)를 소수보다 먼저 봐요. 분모 0은 받지 않아요.
const DOSE_TYPING = /^(\d{1,3}\/(?:[1-9]\d{0,2})?|\d{1,5}(?:\.\d{0,2})?)?(\s?)(.*)$/;
const DOSE_FINAL = new RegExp(`^(\\d{1,3}\\/[1-9]\\d{0,2}|\\d{1,5}(?:\\.\\d{1,2})?)\\s?${UNIT_PATTERN}?$`);
// 흡입기·코 스프레이의 횟수 글자(doseCount.countDoseText: '2번 흡입', '콧구멍마다 1번 뿌리기'). 확정 때 parseDose가 앞 숫자만 읽어요.
// 숫자 칸만 고쳐 쓰는 중('번 흡입' → '3번 흡입')에도 받도록 숫자는 비어 있어도 돼요.
const COUNT_DOSE_TYPING = /^(?:콧구멍마다\s?)?(\d{0,5})번\s?(?:흡입|뿌리기)$/;
const COUNT_DOSE_FINAL = /^(?:콧구멍마다\s?)?([1-9]\d{0,4})번\s?(?:흡입|뿌리기)$/;

/** 숫자 글자가 범위 안인지 — 0으로 시작하는 수(0, 05)는 받지 않아요. 빈 글자는 입력 중이라 받아요. */
const withinRange = (digits, { min, max }) => digits === '' || (!/^0/.test(digits) && Number(digits) >= min && Number(digits) <= max);

/**
 * 입력 중 글자를 받을지 — 1회 양(바르는 약 제외). 음수 기호·허용하지 않는 글자, 정수 6자리·소수 셋째 자리는 막아요.
 * '5', '0.5', '1/2', '5mL', '2 포', '1/2정' 모양만. 붙여넣기도 같은 기준이에요.
 */
export function acceptDoseInput(text) {
  if (COUNT_DOSE_TYPING.test(String(text ?? ''))) return true;
  const match = String(text ?? '').match(DOSE_TYPING);
  if (!match) return false;
  const [, number = '', , unit] = match;
  if (unit && !number) return false; // 단위만 먼저 쓰지 않아요
  return UNIT_TYPING.test(unit);
}

/** 저장할 때 1회 양이 확정 API 범위 안인지. 비어 있으면 통과(선택 칸). */
export function doseInputError(text, fallbackUnit) {
  const value = String(text ?? '').trim();
  if (!value) return '';
  if (COUNT_DOSE_FINAL.test(value)) return '';
  const { dose } = parseDose(value, fallbackUnit);
  if (!DOSE_FINAL.test(value) || dose === null || dose > CONFIRM_LIMITS.dose.max) {
    return '0보다 큰 양으로 적어 주세요. 예: 5mL, 1/2정';
  }
  return '';
}

/** 입력 중 글자를 받을지 — 하루 횟수. 필요시 약이 아니면 '3', '3번', '3회'만, 1~24. */
export function acceptCountInput(text, asNeeded) {
  const value = String(text ?? '');
  if (asNeeded) {
    // '필요할 때, 최대 4번' — 글자는 받되 음수 기호는 막고, 숫자는 1~24만
    return !/-/.test(value) && /^[\d가-힣ㄱ-ㅎㅏ-ㅣ ,]*$/.test(value) && (value.match(/\d+/g) ?? []).every((n) => withinRange(n, CONFIRM_LIMITS.count));
  }
  const match = value.match(/^(\d{0,2})(\s?)(번|회|ㅂ|버|ㅎ|호)?$/);
  return Boolean(match) && !(match[3] && !match[1]) && withinRange(match[1], CONFIRM_LIMITS.count);
}

/** 저장할 때 하루 횟수가 범위 안인지 */
export function countInputError(text, asNeeded) {
  const value = String(text ?? '').trim();
  if (!value) return '';
  if (asNeeded) return (value.match(/\d+/g) ?? []).every((n) => withinRange(n, CONFIRM_LIMITS.count)) ? '' : '최대 횟수는 1~24번 사이로 적어 주세요.';
  return /^\d{1,2}\s?(번|회)?$/.test(value) && withinRange(value.match(/\d+/)[0], CONFIRM_LIMITS.count) ? '' : '하루 횟수는 1~24번 사이로 적어 주세요.';
}

/** 입력 중 글자를 받을지 — 기간. '5', '5일', '5일분', 1~365 */
export function acceptDaysInput(text) {
  const match = String(text ?? '').match(/^(\d{0,3})(\s?)(ㅇ|이|일|일ㅂ|일부|일분)?$/);
  return Boolean(match) && !(match[3] && !match[1]) && withinRange(match[1], CONFIRM_LIMITS.days);
}

/** 저장할 때 기간이 범위 안인지 */
export function daysInputError(text) {
  const value = String(text ?? '').trim();
  if (!value) return '';
  return /^\d{1,3}\s?(일|일분)?$/.test(value) && withinRange(value.match(/\d+/)[0], CONFIRM_LIMITS.days) ? '' : '기간은 1~365일 사이로 적어 주세요.';
}

/** 1회 양 글자에서 단위 부분('5mL' → 'mL', '1/2 정' → '정') — 자동 입력한 단위를 보호자가 바꿨는지 볼 때 써요. */
export const doseUnitText = (text) => String(text ?? '').replace(/^[\d./\s]+/, '').trim();

/** '필요할 때, 최대 4번' → 4 */
const maxCountOf = (text) => {
  const n = String(text ?? '').match(/최대\s*(\d+)/)?.[1];
  return n ? Number(n) : null;
};

/* 약 이름에 보이는 낱말 → [제형, 경로]. 위에서부터 먼저 맞는 것을 써요(건조시럽을 시럽보다 먼저). */
// '파스'는 붙이는 약이지만 상표 속에 든 먹는 정제가 있어요(데파스정·듀파스톤정·에파스틴정 등, 식약처 허가정보).
// 이름에 정·정제·캡슐이 있으면 '파스'로 보지 않아요. '액'이 든 바르는 파스(안티푸라민액티브롤파스)가 있어서 순서는 그대로 앞에 둬요.
const PATCH_NAME = /패취|패치|^(?!.*(?:정(?![가-힣])|정제|캡슐)).*파스/;
// 바르는 겔. 먹는 약 낱말(현탁·시럽·정 등)이 없을 때만 보도록 목록 맨 뒤에 둬요: 포타겔현탁액(설사약)·알마겔현탁액(위장약)은 먹는 약이에요.
const GEL_RULE = [/겔(?!포스)/, 'ETC', 'EXTERNAL'];
const FORM_BY_NAME = [
  // 붙이는 약(호쿠날린패취 등)은 서버 제형 목록에 따로 없어서 기타(ETC)로 보내요.
  [PATCH_NAME, 'ETC', 'EXTERNAL'],
  [/점안|안약|눈약/, 'EYE_DROP', 'EXTERNAL'],
  [/좌약|좌제|좌정/, 'SUPPOSITORY', 'EXTERNAL'],
  [/연고/, 'OINTMENT', 'EXTERNAL'],
  [/크림/, 'CREAM', 'EXTERNAL'],
  // 바르거나 뿌리거나 들이마시는 약 — 서버 제형 목록에 없어서 기타(ETC)예요. '외용액'이 아래 '액'(시럽)보다 먼저 와야 해요.
  // ocr/ocr_result_formatter.py의 EXTERNAL_ETC_PATTERN과 같은 낱말이에요. '겔'은 아래 먹는 약 낱말 뒤에서 봐요.
  [/로션|스프레이|분무(?!\s*건조)|흡입|흠입|네뷸|할러|레스[풀플]|점비|점이|이용액|귀약|외용|가글/, 'ETC', 'EXTERNAL'],
  // 이름이 '겔'로 끝나는 바르는 겔은 '액'(시럽)보다 먼저 봐요: 액티브피록시캄겔·터비뉴더블액션겔 (#216 리뷰)
  [/겔(?=\s*(?:$|[(\d]))/, 'ETC', 'EXTERNAL'],
  [/건조\s*시럽|건조\s*현탁/, 'DRY_SYRUP', 'ORAL'],
  // 가루약은 시럽보다 먼저 봐요 — '메이액트세립'의 '액'을 시럽으로 읽지 않게요.
  // '어린이타이레놀산', '비오플250산(…)/1포'처럼 주 이름이 '산'으로 끝나면 가루약이에요(OCR의 POWDER 규칙과 같아요).
  [/가루|과립|세립|산제|산(?=\s*(?:$|[(/（／]))/, 'POWDER', 'ORAL'],
  [/시럽|현탁|액/, 'SYRUP', 'ORAL'],
  [/캡슐/, 'CAPSULE', 'ORAL'],
  [/정제|정(?![가-힣])/, 'TABLET', 'ORAL'],
  GEL_RULE,
];
// 이름만 '포타겔'처럼 짧게 적힌 먹는 겔은 바르는 약으로 보지 않아요.
const OUTER_GEL_NAME = /겔(?=\s*(?:$|[(\d]))/;
// 먹는 겔 상표: 식약처 허가정보(app/data/drug_permit.csv)에서 이름에 '겔'이 들고 현탁액·정·액으로 허가된 먹는 약.
// 바르는 '유트리겔'(티로트리신)이 '트리겔'을 품고 있어서 따로 빼요 (뒤돌아보기 정규식은 옛 Safari가 못 읽어서 안 써요).
const ORAL_GEL_NAME =
  /갈마겔|겔포스|더브루겔|마로겔|사포겔|신일겔|알리겔|알마겔|알미탄겔|윌로겔|노이겔|크로피겔|트리겔|파티겔|포리겔|포타겔|프리겔|피도겔|헤파겔/;
const TOPICAL_LOOKALIKE_NAME = /유트리겔/;
const isOralGelName = (name) => ORAL_GEL_NAME.test(name) && !TOPICAL_LOOKALIKE_NAME.test(name);
const FORM_BY_UNIT = { mL: 'SYRUP', 포: 'POWDER', 정: 'TABLET', 캡슐: 'CAPSULE' };

/** OCR이 제형·경로를 못 읽었을 때 약 이름과 단위로 추정해요. 모르면 먹는 약(ORAL)·기타(ETC). */
export function inferForm(name, unit) {
  // '트리겔'처럼 짧게 적힌 먹는 겔: 먹는 약이지만 시럽인지 정제인지는 이름으로 몰라서 단위로 정해요
  if (OUTER_GEL_NAME.test(name ?? '') && isOralGelName(name)) return { dosageForm: FORM_BY_UNIT[unit] ?? 'ETC', route: 'ORAL' };
  const hit = FORM_BY_NAME.find(([pattern]) => pattern.test(name ?? ''));
  // '알마겔에프'처럼 뒤에 글자가 붙은 먹는 겔도 마지막 '겔' 규칙으로 바르는 약이 되지 않게 해요
  if (hit && !(hit === GEL_RULE && isOralGelName(name))) return { dosageForm: hit[1], route: hit[2] };
  return { dosageForm: FORM_BY_UNIT[unit] ?? 'ETC', route: 'ORAL' };
}

// 주사약일 수 있는 이름·용법: '…주', '…주12mg', '…주사액', 펜·주사기 이름, '피하주사'. 서버 가이드(injection_card.py)와 같은 낱말이에요.
// 이름만으로 주사약이라고 정하지 않고, 보호자에게 먹는 약인지 물어볼 때만 써요. '프리필드'만으로는 보지 않아요(로타릭스프리필드는 먹는 백신).
const MAYBE_INJECTION =
  /주사|주(?=[\d./]|$)|펜주|프리필드(?:펜|시린지|카트리지)|주프리필드|퀵펜|플렉스펜|플렉스터치|솔로스타/;
/**
 * 이름만으로는 질에 넣는 약(카네스텐질정)인지 먹는 약(세프프로질정)인지 알 수 없는 약이에요.
 * ocr/vaginal_medicine_names.py의 looks_vaginal과 같은 규칙이에요. 허가 자료는 서버에만 있어서 화면은 짐작하지 않고 물어봐요.
 */
export const looksVaginal = (name) =>
  /질\s*(?:서방)?정(?![가-힣])|질\s*캡슐/.test(
    String(name ?? '').split(/[([（［/／]/)[0].replace(/[연경]질\s*캡슐/g, '캡슐'),
  );
/** 괄호 속 성분이나 고른 제품의 성분에 '질'이 있으면(세프프로질·도네페질) 먹는 약이에요. */
const isOralByIngredient = (card) => {
  const inBrackets = [...String(card.name ?? '').matchAll(/[([（［]([^)\]）］]*)/g)].map((m) => m[1]).join(' ');
  return /질/.test(`${inBrackets} ${card.ingredient ?? ''}`.replace(/질산|질정|[연경]질/g, ''));
};

/**
 * 이름이 바뀐 카드의 경로·제형. 서버는 이전 이름을 보고 정했으므로, 이전이나 새 이름이 질정으로 보이면 지우고 다시 정해요.
 */
export const routeAfterRename = (before, after) =>
  before.name !== after.name && (looksVaginal(before.name) || looksVaginal(after.name)) ? { route: null, dosageForm: null } : {};

const SURE_ORAL_UNITS = new Set(['포', '정', '캡슐']);

/**
 * 먹는 약인지 보호자에게 물어봐야 하는 카드인지. 예전에는 모르는 약을 모두 먹는 약(ORAL)으로 보내서,
 * 인슐린 같은 주사약도 홈·알림·돌보미 화면·챗봇에 '먹일 약'으로 나갔어요.
 * 질정으로 보이는 이름은 서버가 허가 자료로 경로를 정하지 못했을 때(route가 비었을 때)만 물어봐요.
 * 바르는 약이거나, 이름·제형·단위에 먹는 약이라는 근거가 있으면 묻지 않아요. 고르면(routeChoice) 더 묻지 않아요.
 */
export function needsRouteCheck(card) {
  const name = String(card.name ?? '').trim();
  if (!name || card.routeChoice || card.route === 'EXTERNAL' || isTopical(card)) return false;
  const shortName = name.replace(/\s/g, '').replace(/[([（［][^)\]）］]*[)\]）］]?/g, '');
  if (MAYBE_INJECTION.test(shortName) || /주사/.test(card.timing?.value ?? '')) return true;
  if (card.route === 'ORAL' || isOralGelName(name)) return false;
  if (looksVaginal(name) && !isOralByIngredient(card)) return true;
  // '…액'만으로는 먹는 물약인지 알 수 없어요(주사액·소독액도 있어요). 다른 제형 낱말은 근거로 봐요.
  if (FORM_BY_NAME.some(([pattern]) => pattern.test(name.replace(/액/g, (c, i) => (name.slice(i - 2, i) === '현탁' ? c : ' '))))) return false;
  return !SURE_ORAL_UNITS.has(parseDose(card.dose?.value, card.unit).unit);
}

/* 처방전 약 이름의 포장 단위 표기: '/1포', '/1정', '/100(1)mL/병'. 마지막 표기가 1회 양의 단위예요(ocr/ocr_result_formatter.py와 같은 규칙). */
const PACKAGE_UNIT = /\/\s*\d+(?:\.\d+)?\s*(?:\(\s*\d+\s*\))?\s*(mL|ml|ML|포|정|캡슐|g|개|방울|관|회|병)/g;
const UNIT_BY_FORM = { SYRUP: 'mL', DRY_SYRUP: 'mL', TABLET: '정', CAPSULE: '캡슐', POWDER: '포', EYE_DROP: '방울', SUPPOSITORY: '개' };

/**
 * 1회 양의 단위를 약 이름·제형으로 짐작해요. 보호자가 '5'만 적거나 OCR이 단위를 못 읽어도 '5mL'처럼 채우려고요.
 * 연고·크림처럼 짐작할 수 없으면 null.
 */
export function guessDoseUnit(name, dosageForm = null) {
  const text = name ?? '';
  // 안약·귀약은 병 용량('/5mL/병')이 적혀 있어도 한 번에 넣는 양은 방울 수예요.
  if (dosageForm === 'EYE_DROP' || /점안|안약|눈약|점이|이용액|귀약/.test(text)) return '방울';
  const packageUnit = [...text.matchAll(PACKAGE_UNIT)].at(-1)?.[1];
  const fromPackage = packageUnit && (UNITS[packageUnit.toLowerCase()] ?? UNITS[packageUnit]);
  if (fromPackage) return fromPackage;
  if (PATCH_NAME.test(text)) return '개';
  if (/ml/i.test(text)) return 'mL';
  const form = dosageForm && dosageForm !== 'ETC' ? dosageForm : FORM_BY_NAME.find(([pattern]) => pattern.test(text))?.[1];
  return UNIT_BY_FORM[form] ?? null;
}

/** 숫자만 적힌 1회 양('5', '0.5', '1/2')에 단위를 붙여요. 이미 단위가 있거나 숫자가 아니면 그대로예요. */
export function withDoseUnit(doseText, unit) {
  const value = String(doseText ?? '').trim();
  if (!unit || !/^\d+(?:\.\d+)?$|^\d+\s*\/\s*\d+$/.test(value)) return value;
  return `${value}${unit}`;
}

/**
 * 바르는 약(연고·크림·로션·겔 등)인지 — 한 번에 바를 양은 숫자로 안내하지 않아요(명세 NFR-SAFE-004).
 * 확인 화면은 1회 양 대신 '바르는 양'(적당량(얇게)·직접 입력)을 받고, 서버에는 1회 양·단위를 비워서 보내요.
 */
const TOPICAL_FORMS = new Set(['OINTMENT', 'CREAM']);
const TOPICAL_NAME = /연고|크림|로션|겔(?!포스)|외용액|바르는/; // 겔포스(먹는 위장약)는 빼요
// 먹는 약이면 이름의 '겔'을 보지 않아요: 포타겔현탁액(설사약)·알마겔현탁액(위장약)이 '바르는 약'이 되던 문제.
// 경로·제형을 모르는 곳(홈·알림의 약은 이름만 있어요)도 이름에 먹는 약 낱말이 있으면 먹는 약으로 봐요 (FORM_BY_NAME과 같은 낱말).
const ORAL_FORMS = new Set(['SYRUP', 'DRY_SYRUP', 'POWDER', 'TABLET', 'CAPSULE']);
const ORAL_NAME = /시럽|현탁|캡슐|가루|과립|세립|츄어블|정제|정(?![가-힣])/;
// 이름만으로 바르는 약이 분명한 낱말. 먹는 약 카드의 이름을 '리도멕스크림'으로 고쳐도 경로는 ORAL로 남아서 먼저 봐요 (#216 리뷰)
const SURE_TOPICAL_NAME = /연고|크림|로션|외용액|바르는/;
// 이름이 '겔'로 끝나고 먹는 약 낱말이 없으면 바르는 겔이에요(디페린겔). 시럽 카드의 이름을 '디페린겔'로 고쳐도 바르는 약이 돼요 (#216 리뷰).
export const isTopical = (card) => {
  if (TOPICAL_FORMS.has(card.dosageForm)) return true;
  const name = card.name ?? '';
  if (SURE_TOPICAL_NAME.test(name)) return true;
  const oralGel = isOralGelName(name);
  if (OUTER_GEL_NAME.test(name) && !ORAL_NAME.test(name) && !oralGel) return true;
  if (card.route === 'ORAL' || ORAL_FORMS.has(card.dosageForm)) return false;
  // 경로를 모르는 카드(직접 추가·홈 약)는 짧은 먹는 겔 이름('트리겔')도 먹는 약으로 봐요
  if (card.route !== 'EXTERNAL' && (ORAL_NAME.test(name) || oralGel)) return false;
  return TOPICAL_NAME.test(name);
};
export const TOPICAL_DOSE_DEFAULT = '적당량(얇게)';

/** 카드에 단위가 없을 때 쓸 단위 — OCR 단위가 먼저, 없으면 약 이름·제형으로 짐작해요. */
export const cardDoseUnit = (card) => card.unit ?? guessDoseUnit(card.name, card.dosageForm);

/**
 * 확인 화면 약 카드 하나 → 확정 요청의 약 하나 (명세 7번 medications[])
 * 보호자가 비워 둔 칸(1회 양·하루 횟수·기간)은 null로 보내요. 서버는 약 이름·경로·제형만 꼭 받아요(명세 7번).
 */
export function toConfirmItem(card) {
  const asNeeded = isAsNeeded(card);
  const topical = isTopical(card);
  const { dose, unit } = topical ? { dose: null, unit: null } : parseDose(card.dose?.value, cardDoseUnit(card));
  const inferred = inferForm(card.name, unit);
  // 보호자가 '먹는 약이 아니에요'를 고른 약 — 서버 경로는 먹는 약·외용 둘뿐이라 외용·기타로 보내요. 화면과 알림은 '사용'이라고 말해요.
  const notOral = card.routeChoice === 'EXTERNAL';
  const external = topical || (card.route === 'ORAL' && inferred.route === 'EXTERNAL');
  // 이름을 고치기 전 제형 — 먹는 약 제형이거나, 먹는 약인데 제형을 몰라 기타로 둔 것
  const staleForm = ORAL_FORMS.has(card.dosageForm) || (card.route === 'ORAL' && card.dosageForm === 'ETC');
  return {
    medication_id: card.medicationId ?? null,
    name: card.name.trim(),
    dose_per_time: dose,
    unit,
    daily_count: asNeeded ? null : countOf(card.perDay?.value),
    // 용법을 '필요시'로 바꾼 약은 하루 칸에 '3번'처럼 적혀 있을 수 있어요. 그 숫자를 하루 최대 횟수로 써요.
    max_daily_count: asNeeded ? maxCountOf(card.perDay?.value) ?? countOf(card.perDay?.value) : null,
    total_days: daysOf(card.days?.value),
    as_needed: asNeeded,
    usage: topical ? topicalUsage(card) : String(card.timing?.value ?? '').trim() || null,
    // 먹는 약 카드의 이름을 '리도멕스크림'·'벤토린흡입액'·'점안액'처럼 외용약으로 고치면 OCR 경로·제형(ORAL·SYRUP)이 남아 있어요.
    // 그대로 보내면 서버 알림이 '먹일'로 나가서, 이때는 새 이름으로 추정한 값을 보내요 (#216 리뷰, #246)
    route: notOral ? 'EXTERNAL' : external && card.route === 'ORAL' ? inferred.route : card.route ?? inferred.route,
    dosage_form: notOral ? 'ETC' : external && staleForm ? inferred.dosageForm : card.dosageForm ?? inferred.dosageForm,
    // S-04에서 고른 제품. 안 골랐으면 null — 서버는 이름만 저장하고, 가이드는 예전처럼 이름으로 약 정보를 찾아요
    item_seq: card.itemSeq ?? null,
    // 자동 보정된 약 이름을 보호자가 확인했는지(두 이름 중 고르거나 직접 고침). 서버도 확인하지 않은 보정 약은 확정하지 않아요.
    name_checked: Boolean(card.nameCheck?.choice),
    as_needed_checked: Boolean(card.asNeededChoice),
  };
}

/**
 * 바르는 약의 용법 — 보호자가 바르는 양을 직접 적었으면('손가락 한 마디만큼') 용법 뒤에 붙여서 남겨요.
 * 서버 용법 칸은 100자까지라 넘으면 잘라요.
 */
function topicalUsage(card) {
  const usage = String(card.timing?.value ?? '').trim();
  const amount = String(card.dose?.value ?? '').trim();
  const custom = amount && amount !== TOPICAL_DOSE_DEFAULT ? `바르는 양: ${amount}` : '';
  return [usage, custom].filter(Boolean).join(', ').slice(0, 100) || null;
}

/**
 * 확정 API 응답(confirmed.medications)의 약 번호·약효 분류·먹는 때를 확인 화면 약 카드 목록에 입혀요.
 * - medicationId가 있는 카드는 응답에서 번호가 같은 약과 짝짓고,
 * - 번호가 없는 카드(보호자가 추가한 약)는 응답에서 남은 약과 순서대로 짝지어요(서버는 보낸 순서대로 저장하고 id순으로 돌려줘요).
 * 짝지은 카드에는 medicationId·efficacy·slots(없으면 null)와 확정한 제형·경로를 넣고, 짝이 없는 카드는 slots만 비워요. 응답을 읽지 못했으면 그대로 둬요.
 */
export function withConfirmedMeds(meds, confirmed) {
  if (!Array.isArray(meds) || !Array.isArray(confirmed?.medications)) return meds;
  const byId = new Map();
  for (const item of confirmed.medications) {
    if (item && item.medication_id != null) byId.set(item.medication_id, item);
  }
  const usedIds = new Set();
  for (const card of meds) {
    if (card?.medicationId != null && byId.has(card.medicationId)) usedIds.add(card.medicationId);
  }
  const added = confirmed.medications.filter((item) => item && !usedIds.has(item.medication_id));
  let addedIndex = 0;
  return meds.map((card) => {
    const matched = card?.medicationId != null ? byId.get(card.medicationId) : added[addedIndex++];
    // 확정 응답에 없는 카드는 먹는 때를 모르니 비워요(고치기 전 값이 일정에 남지 않게). 서버에서 다시 받으면 채워져요.
    if (!matched) return { ...card, slots: null };
    return {
      ...card,
      medicationId: matched.medication_id ?? card.medicationId,
      efficacy: matched.efficacy ?? null,
      // 새로 넣은 약·이름을 고친 약은 카드의 제형·경로가 비었거나 예전 값이에요
      dosageForm: matched.dosage_form ?? card.dosageForm,
      route: matched.route ?? card.route,
      // 확정한 값으로 서버가 다시 정한 먹는 때
      slots: Array.isArray(matched.slots) ? matched.slots : null,
    };
  });
}

/** 확정 요청 — 성공하면 서버의 처방 상세(6번과 같은 형식)를 돌려줘요. */
export async function confirmPrescription(prescriptionId, body) {
  const token = sessionStorage.getItem('access_token');
  let response;
  try {
    response = await fetch(`/api/v1/prescriptions/${encodeURIComponent(prescriptionId)}/confirm`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: JSON.stringify(body),
    });
  } catch {
    throw new PrescriptionConfirmError('서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.');
  }
  // 로그인 만료·잘못된 토큰이면 로그인 화면으로 보내요(화면 메모리도 비워요).
  if (response.status === 401) handleUnauthorized();
  const data = await response.json().catch(() => null);
  if (response.ok) return data;
  const message = typeof data?.detail === 'string' ? data.detail : data?.detail?.message || '처방 내용을 저장하지 못했어요. 다시 시도해 주세요.';
  throw new PrescriptionConfirmError(message, response.status, data?.detail);
}
