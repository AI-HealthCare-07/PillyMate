/**
 * 5번 POST /prescriptions (처방전 사진·PDF 등록 + OCR) 호출과 응답 변환.
 *
 * 서버 신뢰도 판정 (ocr/ocr_confidence_policy.py, 11/24 멘토링 3절):
 * - 가장 낮은 약 신뢰도 0.6 미만 또는 약을 못 읽음 → 422 { code: 'OCR_LOW_CONFIDENCE' }, 저장 안 됨 → 다시 찍기
 * - 0.6 이상 0.8 미만 약이 있음 → 201, 그 약은 low_confidence: true → S-04에서 노란 표시로 직접 확인
 * - 모두 0.8 이상 → 201
 * OCR 실패·시간 초과(502)도 저장되지 않으므로 다시 찍기로 안내해요.
 */
import { handleUnauthorized } from './authSession.js';
import { countDoseText } from './doseCount.js';

const ENDPOINT = '/api/v1/prescriptions';
const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
export const PDF_TYPE = 'application/pdf';
const PHOTO_TYPES = ['image/jpeg', 'image/png'];
export const ACCEPTED_IMAGE_TYPES = [...PHOTO_TYPES, PDF_TYPE];
// 안드로이드 브라우저는 받는 종류에 사진과 PDF가 섞이면 앨범 대신 '카메라·캠코더·파일' 창을 열어요.
// 사진을 적지 않고 '일반 파일'(octet-stream)로 적으면 카메라 없이 파일 고르는 화면이 바로 열리고, 사진과 PDF를 모두 고를 수 있어요.
// 다른 종류의 파일도 고를 수 있게 되지만 고른 뒤 imageFileProblem이 걸러요.
export const fileAccept = (userAgent = globalThis.navigator?.userAgent ?? '') =>
  (/Android/i.test(userAgent) ? [PDF_TYPE, 'application/octet-stream'] : ACCEPTED_IMAGE_TYPES).join(',');
// 모바일에서 카메라 대신 파일 선택 창이 열리지 않도록 PDF는 빼요.
export const CAMERA_ACCEPT_ATTRIBUTE = PHOTO_TYPES.join(',');

export function isPdfFile(file) {
  return file?.type === PDF_TYPE;
}

// PDF는 손으로 가릴 수 없어서 따로 안내해요 (#226 리뷰). 처방 올리기와 약봉투 더하기가 같이 써요.
export const PDF_MASK = 'PDF는 손으로 가릴 수 없어요. 이름을 가린 PDF만 올려 주세요. 가리기 어려우면 화면을 캡처해 가린 뒤 사진으로 올려 주세요.';

/** 고른 파일이 서버 규칙에 맞는지 봐요. 맞으면 '', 아니면 보여 줄 문구. */
export function imageFileProblem(file) {
  if (!ACCEPTED_IMAGE_TYPES.includes(file.type)) return 'JPG, PNG 사진이나 PDF만 올릴 수 있어요.';
  if (file.size > MAX_IMAGE_BYTES) return '파일은 10MB 이하로 선택해 주세요.';
  if (!file.size) return '비어 있는 파일은 올릴 수 없어요.';
  return '';
}

export class PrescriptionRegistrationError extends Error {
  constructor(message, { retake = false, status = 0 } = {}) {
    super(message);
    this.name = 'PrescriptionRegistrationError';
    this.retake = retake;
    this.status = status;
  }
}

export async function registerPrescription({ childId, sourceType = 'PRESCRIPTION', file, disease, symptoms = [], note, signal }) {
  const form = new FormData();
  form.append('child_id', String(childId));
  form.append('source_type', sourceType);
  form.append('image', file);
  if (disease) form.append('diagnosis_user_input', disease);
  // 증상 버튼 값은 같은 이름(symptoms)으로 여러 번 보내요 (명세 5번)
  for (const s of symptoms ?? []) form.append('symptoms', s);
  if (note) form.append('symptom_notes', note);

  const token = sessionStorage.getItem('access_token');
  let response;
  try {
    response = await fetch(ENDPOINT, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: form,
      signal,
    });
  } catch {
    throw new PrescriptionRegistrationError('서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.');
  }

  // 로그인 만료·잘못된 토큰이면 로그인 화면으로 보내요(화면 메모리도 비워요).
  if (response.status === 401) handleUnauthorized();
  const data = await response.json().catch(() => ({}));
  if (response.ok) return data;

  const message = typeof data.detail === 'string' ? data.detail : '처방전을 올리지 못했어요.';
  const retake = data.code === 'OCR_LOW_CONFIDENCE' || response.status === 502;
  throw new PrescriptionRegistrationError(message, { retake, status: response.status });
}

// 화면에는 소수 둘째 자리까지만 보여요 (0.3333포 → 0.33포). 확정 때 보낼 원래 숫자는 서버에 그대로 있어요.
const number = (value) => (value === null || value === undefined ? '' : String(Math.round(Number(value) * 100) / 100));

/**
 * 약 이름 확인 — 서버가 저장된 OCR 값으로 정한 단계(name_review)를 그대로 써요. 화면에서 다시 판단하지 않아요.
 * - 자동 보정한 약: { original: 처음 인식한 이름, corrected: 자동 보정된 이름, level, reason, choice: null }
 * - 보정하지 않았는데 보험코드와 이름이 다른 약(code_conflict): { conflict: true, level: 'required', reason, choice: null }
 * - 그 밖: null
 * level: notice(안내만, 골라야 확정되는 것 아님) | required(골라야 확정). 예전 서버라 단계가 없으면 보정한 약은 required로 둬요.
 */
function nameCheckOf(med) {
  const original = String(med.name_before_correction ?? '').trim();
  const corrected = String(med.ocr_corrected_name ?? '').trim();
  const level = med.name_review;
  if (original && corrected && original !== corrected) {
    return { original, corrected, level: level === 'notice' ? 'notice' : 'required', reason: med.name_review_reason ?? null, choice: null };
  }
  // readName: 사진에서 인식한 이름(보호자가 고쳐도 덮어쓰지 않아요)
  if (level === 'required') return { conflict: true, readName: med.name, level: 'required', reason: med.name_review_reason ?? null, choice: null };
  return null;
}

/** 확인 이유 — 항목별 신뢰도가 0.8 미만인 칸(서버 low_fields)만. 카드 칸 하나에 서버 칸 여러 개가 들어가요. */
const FIELD_REASONS = {
  // 숫자·단위 신뢰도는 따로 받지만(서버 low_fields) 화면에는 4mL처럼 함께 보이니 '복용량 확인' 하나로 묶어요
  dose: [['dose_per_time', '복용량 확인'], ['unit', '복용량 확인']],
  perDay: [['daily_count', '횟수 확인'], ['max_daily_count', '횟수 확인']],
  days: [['total_days', '기간 확인']],
  timing: [['usage', '용법 확인']],
};

/**
 * 카드 칸 하나의 확인 표시. 값이 없으면 표시하지 않아요('비어 있음'은 따로 보여요).
 * - low_fields가 있으면(항목별 신뢰도): 그 칸에 해당하는 서버 칸만 확인 필요, 이유를 붙여요. 약 한 줄 신뢰도는 쓰지 않아요.
 * - low_fields가 없으면(항목별 신뢰도를 남기기 전 데이터): 예전처럼 약 한 줄 신뢰도(low_confidence)로 모든 칸에 '확인 필요'.
 */
function fieldMark(med, key, value) {
  if (!value) return { value };
  if (Array.isArray(med.low_fields)) {
    // 질문에 답하기 전에는 하루 횟수만 보여요. 최대 횟수는 필요시로 고른 뒤에 따로 표시해요.
    const asking = med.as_needed_check && !med.as_needed;
    const low = FIELD_REASONS[key].filter(([field]) =>
      med.low_fields.includes(field) && !(asking && field === 'max_daily_count'));
    if (!low.length) return { value };
    const reasons = [...new Set(low.map(([, why]) => why))];
    const mismatch = low.some(([field]) => med.mismatch_low_fields?.includes(field));
    const question = low.every(([field]) => med.as_needed_low_fields?.includes(field));
    return { value, low: true, reason: reasons.join(', '), mismatch, question };
  }
  return med.low_confidence ? { value, low: true } : { value };
}

/** 응답 약 하나 → S-04 약 카드 형식. 확인이 필요한 칸에만 '확인 필요'(가능하면 이유)를 달아요. */
export function toConfirmMed(med) {
  const perDay = med.as_needed
    ? med.max_daily_count ? `필요할 때, 최대 ${med.max_daily_count}번` : '필요할 때'
    : med.daily_count ? `${med.daily_count}번` : '';
  const values = {
    // 단위가 없는 흡입기·코 스프레이는 횟수로 보여요('2' → '2번 흡입'). 홈·기록의 1회 양도 이 글자를 써요.
    dose:
      med.dose_per_time === null
        ? ''
        : med.unit
          ? `${number(med.dose_per_time)}${med.unit}`
          : countDoseText(med.name, number(med.dose_per_time), med.usage),
    perDay,
    days: med.total_days ? `${med.total_days}일` : '',
    timing: med.usage ?? '',
  };
  const fields = Object.fromEntries(Object.entries(values).map(([key, value]) => [key, fieldMark(med, key, value)]));
  return {
    id: `rx-med-${med.medication_id}`,
    medicationId: med.medication_id,
    name: med.name,
    confidence: med.confidence,
    // 이름 칸의 신뢰도가 0.8 미만(보정하지 않은 이름) — 이름 아래에 '이름 확인'을 보여요. 이름을 고치면 사라져요.
    nameLow: Array.isArray(med.low_fields) && med.low_fields.includes('name'),
    // 단위를 처방전·약봉투에서 읽지 않고 약 정보로 자동 입력했는지 — 목록 위에 한 번만 안내해요(신뢰도 경고와 따로).
    // 보호자가 1회 양(단위)을 고치면 false가 돼요.
    unitGuessed: Boolean(med.unit_inferred && med.unit && values.dose),

    // 카드에는 보이지 않지만 확정 API(PUT /confirm)에 그대로 돌려보내야 하는 OCR 값이에요.
    // 카드를 고쳐도 MedEdit가 ...med로 남겨 두고, 1회 양에서 단위를 지우고 고쳐도 원래 단위를 써요.
    unit: med.unit ?? null,
    route: med.route ?? null,
    dosageForm: med.dosage_form ?? null,
    asNeededCheck: Boolean(med.as_needed_check),
    asNeededChoice: null,
    maxDailyCount: med.max_daily_count ?? null,
    maxDailyCountLow: Boolean(med.low_fields?.includes('max_daily_count')),
    // 보호자가 전에 고른 제품 — 다시 확정할 때 돌려보내지 않으면 서버에서 지워져요.
    itemSeq: med.item_seq ?? null,
    ingredient: med.ingredient ?? null,
    // OCR이 약 이름을 자동 보정했거나 보험코드와 이름이 다른 약 — 서버가 정한 확인 단계와, 처음 인식한 이름·자동 보정된 이름.
    // name(지금 적용된 이름)은 보호자가 고르거나 고치면 바뀌지만, 이 두 이름은 덮어쓰지 않아요. choice: 보호자가 고른 것(처음엔 null).
    nameCheck: nameCheckOf(med),
    // 서버가 정한 먹는 때(아침·점심·저녁·자기 전) — 복약 달력·홈은 이 값만 써요(알림·복약 체크와 같은 규칙).
    // 칸을 고치면 맞지 않으니, 확정 응답의 값으로 다시 받아요(withConfirmedMeds).
    slots: Array.isArray(med.slots) ? med.slots : null,
    ...fields,
  };
}

/**
 * 처방 상세의 질병분류기호별 병명(diagnosis_codes). 서버가 쉬운 병명·공식 병명을 붙여서 줘요.
 * 그 칸이 없는 옛 응답이면 diagnosis_extracted를 쉼표로 나눠 기호만이라도 보여 줘요(병명은 비움).
 */
function diagnosisCodeNamesOf(data) {
  if (Array.isArray(data.diagnosis_codes)) return data.diagnosis_codes;
  return String(data.diagnosis_extracted ?? '')
    .split(',')
    .map((code) => code.trim())
    .filter(Boolean)
    .map((code) => ({ code, easy_name: null, official_name: null, official_name_code: null, known: null }));
}

/** 등록 응답·처방 상세 → 처방 임시 데이터(fe2Draft draft)에 넣을 값 */
export function draftFieldsFromRegistration(data) {
  return {
    prescriptionId: data.prescription_id,
    sourceType: data.source_type,
    ocr: {
      hospital: data.hospital_name ?? '병원 이름을 읽지 못했어요',
      // 약봉투는 처방일 대신 조제일자(약 받은 날)가 와요. 못 읽었으면 null이라 확인 화면에서 직접 고르게 해요.
      date: data.prescription_date ?? null,
      // 질병분류기호(J00 등)는 참고용이라 병명으로 바로 쓰지 않아요. 확인 화면에서 쉬운 병명을 버튼으로만 보여 줘요.
      disease: data.diagnosis_user_input || '',
      diagnosisCodeNames: diagnosisCodeNamesOf(data),
      // 보호자가 확인 화면에서 기호가 맞다고 확인했는지 (다시 고칠 때 체크 상태로 시작해요)
      diagnosisCodesChecked: Boolean(data.diagnosis_codes_checked),
      // 보호자가 고른 증상 버튼 값 (병명과 따로 저장해요)
      symptoms: data.symptoms ?? [],
    },
    ocrMeds: data.medications.map(toConfirmMed),
  };
}

/**
 * 5-1번 POST /prescriptions/{id}/pill-bag — 처방전으로 올린 확인 전 처방에 같은 처방의 약봉투 1장을 더해요.
 * 약봉투 사진은 서버가 읽기만 하고 저장하지 않아요. 응답: { prescription(처방 상세), dispensed_date, matched, unmatched_bag_names, notes }
 * 흐리면 422 OCR_LOW_CONFIDENCE(다시 찍기), 같은 약이 하나도 없으면 422, 더할 수 없는 처방이면 409예요.
 */
export async function attachPillBag({ prescriptionId, file, signal }) {
  const form = new FormData();
  form.append('image', file);
  const token = sessionStorage.getItem('access_token');
  let response;
  try {
    response = await fetch(`${ENDPOINT}/${prescriptionId}/pill-bag`, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: form,
      signal,
    });
  } catch {
    throw new PrescriptionRegistrationError('서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.');
  }
  if (response.status === 401) handleUnauthorized();
  const data = await response.json().catch(() => ({}));
  if (response.ok) return data;
  const message = typeof data.detail === 'string' ? data.detail : '약봉투를 더하지 못했어요.';
  const retake = data.code === 'OCR_LOW_CONFIDENCE' || response.status === 502;
  throw new PrescriptionRegistrationError(message, { retake, status: response.status });
}
