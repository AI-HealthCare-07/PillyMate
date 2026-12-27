/**
 * 처방 확정 → 가이드 생성·조회 → 챗봇 API (API 명세서 v1.0 7·8·9번 + 챗봇)
 *
 * 위치: frontend/src/api/prescriptionFlow.js
 *
 * 백엔드 주소 (모두 로그인 필요)
 *   PUT  /api/v1/prescriptions/{id}/confirm   처방 확정 (S-04)        → 200, 처방 상세
 *   POST /api/v1/prescriptions/{id}/guide     가이드 만들기 (약 20초)  → 201 새로 만듦 / 200 이미 있음
 *   GET  /api/v1/prescriptions/{id}/guide     저장된 가이드 보기       → 200 / 404 아직 없음
 *   POST /api/v1/prescriptions/{id}/chat      챗봇 질문               → 200 { reply, category, needs_professional }
 *
 * 실패하면 ApiError를 던져요. error.status(HTTP 코드)와 error.message(화면에 보여 줄 한국어 문구)를 쓰면 돼요.
 */

import { TOKEN_KEY, handleUnauthorized } from './authSession.js';

const BASE = '/api/v1';

const GUIDE_TIMEOUT_MS = 90_000; // 서버 가이드 제한 60초 + 여유 (명세서: FE 90초 이상)
const CHAT_TIMEOUT_MS = 40_000; // 서버 챗봇 제한 30초 + 여유
const CHAT_HISTORY_TIMEOUT_MS = 10_000;
const DEFAULT_TIMEOUT_MS = 20_000;
const MAX_HISTORY = 20; // 서버가 받는 최근 대화 최대 개수 (질문·답 10번, 서버 CHAT_HISTORY_MAX와 맞춤)

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

/** FastAPI 오류 본문 { detail } → 화면 문구. detail이 목록(입력 형식 오류)이면 일반 문구로 바꿔요. */
function messageOf(body, fallback) {
  const detail = body?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail)) return '입력 내용을 확인해 주세요.';
  return fallback;
}

async function request(path, { method = 'GET', body, timeoutMs = DEFAULT_TIMEOUT_MS, fallback } = {}) {
  const token = sessionStorage.getItem(TOKEN_KEY);
  if (!token) throw new ApiError(401, '로그인이 필요해요.');

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(`${BASE}${path}`, {
      method,
      headers: {
        Authorization: `Bearer ${token}`,
        ...(body !== undefined && { 'Content-Type': 'application/json' }),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    const data = await res.json().catch(() => null);
    if (res.status === 401) {
      // 로그인 만료·잘못된 토큰이면 로그인 화면으로 보내요(다른 API 모듈과 같아요).
      handleUnauthorized();
      throw new ApiError(401, '로그인이 만료됐어요. 다시 로그인해 주세요.');
    }
    if (!res.ok) throw new ApiError(res.status, messageOf(data, fallback ?? '요청에 실패했어요.'));
    return data;
  } catch (error) {
    if (error.name === 'AbortError') throw new ApiError(0, '응답이 너무 오래 걸려 멈췄어요. 다시 시도해 주세요.');
    if (error instanceof ApiError) throw error;
    throw new ApiError(0, '서버에 연결하지 못했어요. 인터넷 연결을 확인해 주세요.');
  } finally {
    clearTimeout(timer);
  }
}

/**
 * 처방 확정 (S-04 "확인했어요, 가이드 만들기")
 * body 모양 (서버 PrescriptionConfirmRequest):
 * {
 *   prescription_date: "2026-11-12" | null,
 *   hospital_name: string | null,
 *   diagnosis_user_input: string,          // 필수. 보호자가 적은 병명
 *   symptom_notes: string | null,
 *   medications: [{
 *     medication_id: number | null,        // OCR로 만든 약이면 그 id, 새로 넣은 약이면 null
 *     name, dose_per_time, unit,           // unit: "mL" | "포" | "정" | "캡슐" | "g" | "방울" | "개"
 *     daily_count,                         // 필요할 때 먹는 약이면 null
 *     total_days, as_needed, max_daily_count, usage,
 *     route,                               // "ORAL" | "EXTERNAL"
 *     dosage_form,                         // "SYRUP" | "DRY_SYRUP" | "POWDER" | "TABLET" | "CAPSULE" | "OINTMENT" | "CREAM" | "EYE_DROP" | "SUPPOSITORY" | "ETC"
 *   }]
 * }
 * 보낸 목록에 없는 약은 서버에서 지워져요. 전체 목록을 보내야 해요.
 */
export function confirmPrescription(prescriptionId, body) {
  return request(`/prescriptions/${encodeURIComponent(prescriptionId)}/confirm`, {
    method: 'PUT',
    body,
    fallback: '처방을 확정하지 못했어요.',
  });
}

/** 가이드 만들기. 이미 있으면 서버가 새로 만들지 않고 기존 것을 돌려줘요(같은 버튼을 다시 눌러도 안전). */
export function createGuide(prescriptionId) {
  return request(`/prescriptions/${encodeURIComponent(prescriptionId)}/guide`, {
    method: 'POST',
    timeoutMs: GUIDE_TIMEOUT_MS,
    fallback: '가이드를 만들지 못했어요. 다시 시도해 주세요.',
  });
}

/** 저장된 가이드 보기. 아직 없으면 ApiError(status 404). */
export function getGuide(prescriptionId) {
  return request(`/prescriptions/${encodeURIComponent(prescriptionId)}/guide`, {
    fallback: '가이드를 불러오지 못했어요.',
  });
}

/**
 * 챗봇 질문.
 * messages: 화면의 대화 목록 [{ from: 'me' | 'bot', text }]. 최근 MAX_HISTORY(20)개만 history로 보내요.
 * 반환: { reply, category, needs_professional, sources: [{ title, url }] } — sources는 원문을 인용한 답에만 들어 있어요(없으면 빈 목록)
 */
export function askChat(prescriptionId, question, messages = []) {
  const history = messages
    .filter((m) => m.text && m.text.trim())
    .slice(-MAX_HISTORY)
    .map((m) => ({ role: m.from === 'me' ? 'user' : 'assistant', text: m.text.slice(0, 1000) }));
  return request(`/prescriptions/${encodeURIComponent(prescriptionId)}/chat`, {
    method: 'POST',
    body: { message: question.slice(0, 500), history },
    timeoutMs: CHAT_TIMEOUT_MS,
    fallback: '답변을 만들지 못했어요. 잠시 후 다시 물어봐 주세요.',
  });
}

/** 챗봇 대화를 서버가 보관하는 날 수 — 서버 설정(app/core/config.py CHAT_HISTORY_DAYS), 동의 문구와 같아야 해요. */
export const CHAT_KEEP_DAYS = 30;

/** 이 처방에 내가 물어본 대화 (오래된 것부터) → 화면 말풍선 모양 */
export async function fetchChat(prescriptionId) {
  const data = await request(`/prescriptions/${encodeURIComponent(prescriptionId)}/chat`, {
    timeoutMs: CHAT_HISTORY_TIMEOUT_MS,
    fallback: '지난 대화를 불러오지 못했어요.',
  });
  return (data?.messages ?? []).map((m) => ({
    id: `s${m.id}`,
    from: m.role === 'user' ? 'me' : 'bot',
    text: m.text,
    sources: m.sources,
    warn: m.needs_professional,
    at: m.created_at,
  }));
}

/** 이 아이에 대해 내가 물어본 대화 모두 지우기 (지난 처방 것도) */
export function deleteChat(childId) {
  return request(`/children/${encodeURIComponent(childId)}/chat`, {
    method: 'DELETE',
    timeoutMs: CHAT_HISTORY_TIMEOUT_MS,
    fallback: '대화를 지우지 못했어요. 잠시 후 다시 시도해 주세요.',
  });
}

/* ───────────────────────── S-04 약 카드 → 확정 API 요청 ───────────────────────── */

/** 확정 전에 보호자가 고쳐야 하는 입력 문제. message를 그대로 보여 주면 돼요. */
export class ConfirmInputError extends Error {
  constructor(message) {
    super(message);
    this.name = 'ConfirmInputError';
  }
}

// 서버가 받는 단위 (app/dtos/prescriptions.py Unit)
const UNIT_WORDS = [
  [/^(ml|mL|ML|cc|씨씨|밀리리터)$/, 'mL'],
  [/^포$/, '포'],
  [/^(정|알)$/, '정'],
  [/^캡슐$/, '캡슐'],
  [/^(g|그램)$/i, 'g'],
  [/^방울$/, '방울'],
  [/^(개|매|장)$/, '개'], // 패치 '1매', 좌약 '1개' — 서버 단위 목록에 '매'가 없어서 '개'로 보내요
];
// 약 이름으로 제형 추측 (서버 값이 없을 때만). 위에 있을수록 먼저 봐요: '건조시럽'이 '시럽'보다 먼저.
const FORM_WORDS = [
  [/건조\s*시럽/, 'DRY_SYRUP'],
  [/시럽|현탁|액제|내용액/, 'SYRUP'],
  [/연고/, 'OINTMENT'],
  [/크림|로션/, 'CREAM'],
  [/점안|안약/, 'EYE_DROP'],
  [/좌약|좌제/, 'SUPPOSITORY'],
  [/캡슐/, 'CAPSULE'],
  [/산$|산\(|가루|과립|세립/, 'POWDER'],
  [/정$|정\(|정\s|츄어블/, 'TABLET'],
];
const EXTERNAL_FORMS = ['OINTMENT', 'CREAM', 'EYE_DROP', 'SUPPOSITORY'];
// 이름만 봐도 바르거나 붙이거나 넣는 약 (OCR이 내복으로 잘못 읽어도 이름을 믿어요)
const EXTERNAL_NAME = /패취|패치|플라스타|첩부|연고|크림|로션|겔|젤|점안|안약|점이|귀약|좌약|좌제|스프레이|분무|흡입/;
// 단위를 안 적었을 때 제형으로 채우는 기본 단위
const DEFAULT_UNIT = {
  SYRUP: 'mL', DRY_SYRUP: 'mL', POWDER: '포', TABLET: '정', CAPSULE: '캡슐',
  OINTMENT: 'g', CREAM: 'g', EYE_DROP: '방울', SUPPOSITORY: '개',
};

const numberIn = (text) => {
  const m = String(text ?? '').match(/\d+(?:\.\d+)?/);
  return m ? Number(m[0]) : null;
};
const textOf = (field) => String(field?.value ?? '').trim();

/** '4.2mL' → { amount: 4.2, unit: 'mL' }. 단위를 못 읽으면 unit: null */
function parseDose(text) {
  // '1회 0.5g'처럼 숫자가 여러 개면, 바로 뒤에 단위가 붙은 숫자를 써요.
  const pairs = [...String(text ?? '').matchAll(/(\d+(?:\.\d+)?)\s*([A-Za-z가-힣]*)/g)].map(([, n, word]) => ({
    amount: Number(n),
    unit: UNIT_WORDS.find(([re]) => re.test(word))?.[1] ?? null,
  }));
  return pairs.find((p) => p.unit) ?? pairs[0] ?? { amount: null, unit: null };
}

function guessForm(name) {
  return FORM_WORDS.find(([re]) => re.test(name))?.[1] ?? 'ETC';
}

/**
 * S-04 약 카드 하나 → 서버 MedicationConfirmItem.
 * med: toConfirmMed()가 만든 모양 + 보호자가 고친 값 ({ name, dose, perDay, days, timing } 각 { value })
 * asNeeded: 필요할 때 먹는 약인지 (records.jsx의 isAsNeeded 결과)
 */
export function toConfirmMedication(med, asNeeded) {
  const name = String(med.name ?? '').trim();
  const label = `「${name || '이름 없는 약'}」`;

  // 제형·내복/외용: OCR 값이 있으면 그대로, 없으면(새로 넣은 약 등) 약 이름으로 추측해요.
  const dosageForm = med.dosageForm ?? guessForm(name);
  const external = EXTERNAL_NAME.test(name) || (med.route ?? null) === 'EXTERNAL' || EXTERNAL_FORMS.includes(dosageForm);
  const route = external ? 'EXTERNAL' : 'ORAL';

  // 단위는 적은 것 → OCR 값 → 제형 기본값 순서로 채워요. 붙이는 약('1')은 '개'로 봐요.
  // 바르는 약·안약은 '적당량'처럼 숫자가 없어도 돼요 (NFR-SAFE-004: 외용제 양은 숫자로 안내하지 않아요).
  const { amount, unit: typedUnit } = parseDose(textOf(med.dose));
  const unit = amount ? typedUnit ?? med.unit ?? DEFAULT_UNIT[dosageForm] ?? (external ? '개' : null) : null;
  if (!external && (!amount || amount <= 0)) throw new ConfirmInputError(`${label}의 1회 양을 숫자로 적어 주세요. 예: 5mL, 1포`);
  if (!external && !unit) throw new ConfirmInputError(`${label}의 1회 양에 단위를 함께 적어 주세요. 예: 5mL, 1포, 1정`);

  const count = numberIn(textOf(med.perDay));
  const days = numberIn(textOf(med.days));
  if (asNeeded && !count) {
    throw new ConfirmInputError(`${label}은 필요할 때 쓰는 약이에요. 하루 최대 몇 번까지인지 적어 주세요. 예: 필요할 때, 최대 4번`);
  }
  if (!asNeeded && !count) throw new ConfirmInputError(`${label}의 하루 횟수를 적어 주세요. 예: 3번`);
  if (count && (count < 1 || count > 24)) throw new ConfirmInputError(`${label}의 하루 횟수를 다시 확인해 주세요.`);
  if (days && (days < 1 || days > 365)) throw new ConfirmInputError(`${label}의 복용 기간을 다시 확인해 주세요.`);

  return {
    medication_id: med.medicationId ?? null,
    name,
    dose_per_time: amount ? Math.round(amount * 100) / 100 : null, // 서버는 소수 둘째 자리까지 받아요
    unit,
    daily_count: asNeeded ? null : count,
    total_days: days || null,
    as_needed: Boolean(asNeeded),
    max_daily_count: asNeeded ? count : null,
    usage: textOf(med.timing) || null,
    route,
    dosage_form: dosageForm,
  };
}

/** S-04 확인 화면 값 → PUT /confirm 요청 본문. 문제가 있으면 ConfirmInputError를 던져요. */
export function toConfirmBody({ meds, isAsNeeded, date, disease, note }) {
  const diagnosis = String(disease ?? '').trim();
  if (!diagnosis) throw new ConfirmInputError('진료받은 이유(병명)를 적어 주세요. 예: 목감기, 중이염');
  return {
    prescription_date: date || null,
    hospital_name: null, // 화면에서 고칠 수 없는 값이라 보내지 않아요(서버가 OCR 값을 그대로 둬요)
    diagnosis_user_input: diagnosis.slice(0, 200),
    symptom_notes: note?.trim() || null,
    medications: meds.map((m) => toConfirmMedication(m, isAsNeeded(m))),
  };
}
