import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { hasLoginToken } from '../api/children.js';
import { fetchChildVersions } from '../api/childVersions.js';
import { fetchChildAlarms, updatePrescriptionAlarms } from '../api/medicationAlarms.js';
import { fetchChildDoses, saveDoses } from '../api/medicationDoses.js';
import { createHealthRecord, deleteHealthRecord, fetchHealthRecords, visitFromHealthRecord } from '../api/healthRecords.js';
import { fetchGuide } from '../api/prescriptionGuide.js';
import { deletePrescription, fetchChildPrescriptions, fetchPrescriptionDetail } from '../api/prescriptionRecords.js';
import { toConfirmMed } from '../api/prescriptionRegistration.js';
import { useSelectedChild } from './selectedChild.jsx';
import { retirePrescriptionOverrides } from './prescriptionOverrides.js';

/* ── 날짜 도우미: 'YYYY-MM-DD' 문자열을 기준으로 다뤄요(시간대 영향 없음) ── */
const pad = (n) => String(n).padStart(2, '0');
export const toKey = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export const fromKey = (key) => {
  const [y, m, d] = key.split('-').map(Number);
  return new Date(y, m - 1, d);
};
export const todayKey = () => toKey(new Date());
/**
 * 오늘 날짜를 상태로 들고 있어요 — 앱을 켜 둔 채 자정이 지나거나, 다른 탭에 있다가 돌아오면 새 날짜로 다시 그려요.
 * 날짜가 같으면 다시 그리지 않아요.
 */
export function useToday() {
  const [today, setToday] = useState(todayKey);
  useEffect(() => {
    const check = () => setToday(todayKey());
    const timer = setInterval(check, 60_000);
    document.addEventListener('visibilitychange', check);
    window.addEventListener('focus', check);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', check);
      window.removeEventListener('focus', check);
    };
  }, []);
  return today;
}
export const shiftDays = (key, n) => {
  const d = fromKey(key);
  d.setDate(d.getDate() + n);
  return toKey(d);
};
const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'];
/** '2026-11-18' → { year, month: 11, day: 18, weekday: '수' } */
export const dateParts = (key) => {
  const d = fromKey(key);
  return { year: d.getFullYear(), month: d.getMonth() + 1, day: d.getDate(), weekday: WEEKDAYS[d.getDay()] };
};

/**
 * 복약 체크 하나의 키 — 아이|날짜|먹는 때|약 이름|건강기록 id.
 * 같은 약이 여러 처방에 들어 있어도(처방전·약봉투를 따로 올린 경우 등) 처방마다 따로 체크돼요.
 * 서버 처방의 건강기록 id는 rx{처방 번호}라서, 서버 체크 기록(prescription_id)과 이번 방문 기록이 같은 키가 돼요.
 */
const doseKey = (childId, date, slot, name, visitId) => `${childId}|${date}|${slot}|${name}|${visitId}`;

/** 먹는 때별 기본 복약 알림 시각. 보호자가 바꾼 시각은 서버(MEDICATION_ALARM)에 저장돼요. */
export const SLOT_TIME = { 아침: [8, 0], 점심: [12, 30], 저녁: [18, 30], '자기 전': [21, 0] };
/** 알림을 보내지 않는 먹는 때 — 자기 전 약은 재우면서 챙기니 따로 알리지 않아요. */
export const NO_ALARM_SLOTS = ['자기 전'];
/** 복약 일정에서 알림을 보내는 먹는 때만 골라요. */
export const alarmSlots = (schedule) => schedule.map((s) => s.slot).filter((slot) => !NO_ALARM_SLOTS.includes(slot));
export const hhmm = ([h, m]) => `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;

/**
 * 그날 먹일 약을 먹는 때(아침/점심/저녁/자기 전)별로 묶어요. 한 번에 체크할 때 써요.
 * 같은 날 처방이 여러 개여도 같은 때의 약은 한 칸으로 모으고, 아침 → 점심 → 저녁 → 자기 전 순서로 보여요.
 * 결과: [{ slot, doses, given(먹인 수), done(모두 먹였는지) }]
 */
export function groupBySlot(doses) {
  const bySlot = new Map();
  for (const d of doses) {
    if (!bySlot.has(d.slot)) bySlot.set(d.slot, { slot: d.slot, doses: [] });
    bySlot.get(d.slot).doses.push(d);
  }
  // 정해진 순서에 없는 때는 맨 뒤로 보내요.
  const order = (slot) => (SLOT_ORDER.includes(slot) ? SLOT_ORDER.indexOf(slot) : SLOT_ORDER.length);
  const slots = [...bySlot.values()].sort((a, b) => order(a.slot) - order(b.slot));
  return slots.map((g) => {
    const given = g.doses.filter((d) => d.given).length;
    return { ...g, given, done: given === g.doses.length };
  });
}

/* ── 처방전 약 목록 → 하루 먹는 때 ── */
const SLOT_ORDER = ['아침', '점심', '저녁', '자기 전'];
const firstNumber = (text) => Number(String(text ?? '').match(/\d+/)?.[0] ?? 0);
/** 약 이름 비교용 키 — 괄호·슬래시 뒤 포장 표기와 띄어쓰기를 빼요(처방전 '세파클러건조시럽(내복)/60mL/병' = 약봉투 '세파클러건조시럽'). */
export const medKey = (name) => String(name ?? '').split(/[(/]/)[0].replace(/\s/g, '');

/** 열날 때·필요할 때 먹는 약인지 — 정해진 때와 기간이 없어요. 용법을 '필요시'로 고른 약도 여기에 들어요. */
export const isAsNeeded = (m) => /열|필요|아플|통증/.test(`${m.perDay?.value ?? ''} ${m.days?.value ?? ''} ${m.timing?.value ?? ''}`);

/**
 * 확정한 약 목록으로 복약 일정을 만들어요.
 * 먹는 때는 서버가 정한 값(약마다 slots)을 그대로 써요. 복약 알림·복약 체크·투약의뢰서와 같은 규칙
 * (서버 medication_alarms.scheduled_slots)이라 화면에서 따로 계산하지 않아요.
 * 필요할 때 먹는 약처럼 정해진 때가 없는 약은 slots가 []라서 달력에서 빠져요. slots를 모르는 약(null)도 빼요.
 */
export function scheduleFromMeds(meds) {
  const bySlot = new Map(SLOT_ORDER.map((s) => [s, []]));
  for (const m of meds) {
    const slots = (m.slots ?? []).filter((slot) => bySlot.has(slot));
    const days = firstNumber(m.days?.value);
    if (!slots.length || !days) continue;
    // 네 번째 값은 서버 약 번호(복약 체크 저장용), 다섯 번째 값은 서버가 찾은 약효 분류(홈 배지용),
    // 여섯·일곱 번째 값은 제형·경로('먹였어요/발랐어요' 고르기용). 화면은 [이름, 양, 기간]만 써요.
    const item = [m.name, m.dose?.value ?? '', days, m.medicationId ?? null, m.efficacy ?? null, m.dosageForm ?? null, m.route ?? null];
    for (const slot of slots) bySlot.get(slot).push(item);
  }
  return [...bySlot].filter(([, items]) => items.length).map(([slot, items]) => ({ slot, items }));
}

/**
 * 확정한 처방의 건강기록·복약 일정. 확정한 약 목록(S-04 약 카드 형식)으로 만들어요.
 * 서버 처방과 같은 id(rx{번호})를 써서, 서버에서 다시 불러와도 한 기록으로 보여요.
 * 가이드는 서버가 만든 것만 써요(여기서 지어내지 않아요).
 */
function buildPrescriptionRecord({ prescriptionId, childId, date, hospital, title, note, meds }) {
  const id = `rx${prescriptionId}`;
  const visit = {
    id, prescriptionId, childId, date, hospital, title, note: note ?? '', source: 'ocr',
    meds: meds.map((m) => ({ name: m.name, days: m.days?.value ?? '' })),
  };
  const schedule = scheduleFromMeds(meds);
  const days = Math.max(0, ...schedule.flatMap((s) => s.items.map(([, , d]) => d)));
  const course = schedule.length ? { id: `k${id}`, childId, visitId: id, title, hospital, start: date, days, schedule } : null;
  return { visit, course };
}

/**
 * 서버가 만든 가이드(명세 8·9번 응답의 guide_content) → 기록의 가이드 탭 형식.
 * 서버가 이미 화면 형식(schedule·asNeeded·howTo·life·danger)으로 저장해 둬서 이름만 맞춰요.
 * visit은 그 처방의 건강기록이에요. 가이드 id는 g{건강기록 id}라서 처방마다 하나예요.
 */
/**
 * 생활 안내를 서버가 쓴 칸(집에서 돌보기 등)별로 묶어요. 문장과 순서는 서버 life 그대로예요.
 * 칸 이름은 원래 결과(detail.home_care.sections)에서 같은 문장을 찾아 붙이고, 못 찾은 문장(관리 포인트 행동)은 '관리 포인트'로 둬요.
 * 질병관리청 원문 인용 문장은 서버가 글자를 바꾸지 않고 보내요. 여기서도 글자를 자르거나 고치지 않아요.
 */
function lifeSectionsOf(life, detail) {
  const titleOf = new Map();
  for (const sec of detail?.home_care?.sections ?? []) {
    for (const item of sec.items ?? []) {
      const note = String(item.personal_note ?? '').trim();
      titleOf.set(item.text, sec.title);
      if (note) titleOf.set(`${item.text} (${note})`, sec.title);
    }
  }
  // 서버가 문장 앞부분만 뺀 경우('위 기간은 …')도 원래 칸 제목을 찾아요
  const trimmedTitle = (text) => [...titleOf].find(([full]) => full.endsWith(` ${text}`))?.[1];
  const sections = [];
  for (const text of life) {
    const title = titleOf.get(text) ?? trimmedTitle(text) ?? '관리 포인트';
    let sec = sections.find((s) => s.title === title);
    if (!sec) sections.push((sec = { title, items: [] }));
    sec.items.push(text);
  }
  return sections;
}

/** '세토펜현탁액(아세트아미노펜)/100mL' → '세토펜현탁액' (서버 short_name과 같은 규칙, 자르지는 않아요) */
const baseName = (name) => String(name ?? '').split(/[(/]/)[0].trim() || String(name ?? '');

/**
 * 필요할 때 먹는 약 — 처방에 적힌 1회 양·간격·하루 최대 횟수만 들고 와요(앱이 계산하지 않아요).
 * 간격은 처방에 '4~6시간'처럼 범위로 적혀 있으면 범위 그대로 써요(서버 interval_range_text와 같은 규칙).
 */
function asNeededMedsOf(detail) {
  return (detail?.medications ?? [])
    .filter((m) => m.schedule?.type === 'as_needed')
    .map((m) => {
      const s = m.schedule;
      const range = String(s.usage_original ?? '').match(/(\d+)\s*~\s*(\d+)\s*시간\s*(?:이상\s*)?간격/);
      // '간격' 칸에 들어가요 — 처방 표기('6시간 간격', '4~6시간 간격')와 같게 읽히도록 숫자만 써요.
      const interval = range ? `${range[1]}~${range[2]}시간` : s.min_interval_hours ? `${s.min_interval_hours}시간` : '';
      return {
        name: baseName(m.name),
        dose: String(m.dose_text ?? '').replace(/^1회\s*/, ''),
        interval,
        maxPerDay: s.max_daily_count ? `${s.max_daily_count}번` : '',
      };
    });
}

function guideFromServer(visit, guideResponse) {
  const content = guideResponse.guide_content ?? {};
  const life = content.life ?? [];
  return {
    id: `g${visit.id}`, childId: visit.childId, visitId: visit.id, title: visit.title, hospital: visit.hospital, date: visit.date,
    summary: content.summary ?? '',
    schedule: content.schedule ?? [],
    asNeeded: content.asNeeded || null,
    howTo: content.howTo ?? [],
    life,
    lifeSections: lifeSectionsOf(life, content.detail),
    // 집에서 돌보기 문장이 있는지. 기본 가이드도 질병관리청 원문 앞 몇 문장이 들어가요(예전에 저장된 기본 가이드는 비어 있어요).
    hasHomeCare: (content.detail?.home_care?.sections?.length ?? 0) > 0,
    medTips: content.medTips ?? [],
    // 같은 팁을 약 계열·제형별로 묶은 것 — [{ label, medicines, items }]. 예전 서버 응답이면 비어 있고 medTips를 그대로 보여요.
    medTipGroups: content.medTipGroups ?? [],
    allergyNotice: content.allergyNotice ?? '',
    asNeededMeds: asNeededMedsOf(content.detail),
    // 오늘의 관리 포인트 제목(템플릿의 짧은 이름, 예: '탈수 막기') — 한눈에 보기 칸에 써요.
    focus: (content.detail?.focus_points ?? []).map((f) => f.title).filter(Boolean),
    danger: content.danger ?? [],
    // 나이별 주의 — 위험 신호 카드와 같은 문장은 서버가 빼고 보내요.
    ageNotes: content.ageNotes ?? [],
    // 밤·주말·공휴일 진료 안내 — 위험 신호 카드 아래에 보여요.
    careAccess: content.careAccess ?? [],
    careLinks: content.careLinks ?? [],
    // 참고한 자료 — [{ id, title, url, used_for }]. 질병관리청 원문은 title에 공공누리 제4유형 표시가 들어 있어요.
    sources: content.sources ?? [],
    disclaimer: content.disclaimer ?? '',
    serverStatus: content.status ?? null, // 'ok'(AI가 씀) | 'fallback'(AI 없이 템플릿만)
    // 생활 안내 범위 — 'disease' | 'no_data'(병명은 있으나 자료 없음) | 'symptom'(증상 문서만) | 'unknown'(병명 확인 전).
    // 예전 서버 응답이면 null이라 안내 문구 없이 예전처럼 보여요.
    lifeScope: content.lifeScope ?? null,
    // 생활 안내 위 '확인된 정보·아직 모르는 것·증상별 안내 범위'와 병명 모를 때 '아이 상태 살펴보기' 카드 (fe-10, 예전 응답이면 null)
    lifeContext: content.lifeContext ?? null,
    lifeObserve: content.lifeObserve ?? null,
    // 질병관리청 원문의 '진료가 필요할 때' 문장 — 생활 안내와 따로 보여요 (fe-11, 예전 응답이면 빈 배열이고 생활 안내 안에 섞여 와요)
    lifeSafety: content.lifeSafety ?? [],
    diagnosis: content.title ?? null, // 서버가 정리한 병명. 병명을 모르면 null
    symptoms: content.detail?.symptoms ?? [],
    fromServer: true,
  };
}

const SOURCE_LABEL = { PRESCRIPTION: '처방전', PILL_BAG: '약봉투' };
/** 서버가 확정한 처방(7번 확정 API 이후 상태) — 그때부터 복약 일정과 가이드가 생겨요. */
const CONFIRMED_STATUSES = ['CONFIRMED', 'GUIDE_DONE'];

/**
 * 서버 처방 상세(명세 6번) → 건강기록. 확정 전(OCR_DONE)이면 '확인 전' 기록이라 일정·가이드 없이
 * 읽어 둔 약(ocrMeds)만 들고 있다가, 보호자가 '처방 확인하기'로 확인하면 recordPrescription이 대신해요.
 * 확정한 처방은 복약 일정을 만들고, 가이드는 서버가 만든 것(guideResponse)이 있을 때만 보여요(지어내지 않아요).
 * 약봉투의 날짜는 조제일자(약 받은 날)예요. 날짜를 못 읽은 처방은 올린 날(created_at, KST)을 날짜로 써요.
 */
function recordFromServerPrescription(detail, guideResponse) {
  // 서버가 약효 분류(efficacy: { label, atc_code, source })를 찾았으면 약 카드에 같이 들고 가요.
  const ocrMeds = detail.medications.map((med) => ({ ...toConfirmMed(med), efficacy: med.efficacy ?? null }));
  const base = {
    prescriptionId: detail.prescription_id,
    childId: String(detail.child_id),
    date: detail.prescription_date ?? detail.created_at.slice(0, 10),
    hospital: detail.hospital_name ?? '병원 이름 없음',
    title: detail.diagnosis_user_input || `${SOURCE_LABEL[detail.source_type] ?? '처방'} 기록`,
    // 올린 시각 — 같은 날·같은 병원 처방이 여러 건일 때 서로 구분하는 데 써요.
    uploadedAt: detail.created_at ?? null,
    // 처방 올리기에서 적은 증상 메모 — 확인 전·확정한 기록 모두 보여요.
    note: detail.symptom_notes ?? '',
  };
  if (CONFIRMED_STATUSES.includes(detail.status)) {
    const record = buildPrescriptionRecord({ ...base, meds: ocrMeds });
    const visit = { ...record.visit, sourceType: detail.source_type, uploadedAt: base.uploadedAt };
    // 처방전·약봉투를 복약 화면의 처방 이름표에서도 구분할 수 있게 문서 종류를 같이 들고 가요.
    const course = record.course ? { ...record.course, sourceType: detail.source_type } : null;
    return { visit, course, guide: guideResponse ? guideFromServer(visit, guideResponse) : null };
  }
  return {
    visit: {
      id: `rx${detail.prescription_id}`, ...base, source: 'ocr', status: '확인 전',
      // 날짜를 못 읽었으면(null) 확인 화면에서 약 받은 날을 다시 고르게 해요.
      sourceType: detail.source_type, prescriptionDate: detail.prescription_date, disease: detail.diagnosis_user_input ?? '',
      diagnosisCodes: detail.diagnosis_extracted ?? '', ocrMeds,
      meds: ocrMeds.map((m) => ({ name: m.name, days: m.days.value })),
    },
    course: null,
    guide: null,
  };
}

// loaded: 서버 기록을 한 번이라도 받았는지(받기 전에는 '약이 없어요' 대신 불러오는 중으로 보여요)
// error: 마지막으로 받기에 실패했는지(직전 기록을 보여 주면서 '다시 불러오기'를 안내해요)
// stamps: 지금 보이는 기록을 받을 때의 records 버전 토큰(아이별)
const EMPTY_SERVER_RECORDS = { visits: [], courses: [], guides: [], alarms: {}, doses: {}, stamps: {}, recordReads: {}, loaded: false, error: false, alarmError: false };

/** 서버 알림 설정 하나 → { enabled, times: { 아침: [8, 0] } }. 건강기록 id(rx{번호})로 찾아요. */
const fromServerAlarm = (a) => ({
  enabled: a.enabled,
  times: Object.fromEntries(Object.entries(a.times ?? {}).map(([slot, text]) => [slot, text.split(':').map(Number)])),
});
/** 서버에 올린 처방의 건강기록이면 처방 번호, 아니면(직접 남긴 기록 등) null */
const prescriptionIdOf = (visitId) => Number(String(visitId).match(/^rx(\d+)$/)?.[1]) || null;
/**
 * 서버 기록을 다시 불러오는 화면 — 들어올 때마다 새 처방이 있는지 봐요.
 * 처방 확인 화면도 넣어요. 로그인 직후 바로 올리거나 새로고침해도 이미 확정한 처방과 겹치는지 비교할 수 있게요.
 */
// 가이드 화면도 아이의 약 정보를 보여 줘서 넣어요.
const RECORD_PATHS = ['/home', '/my', '/my/alarms', '/history', '/chat', '/prescriptions/confirm', '/medication-request', '/medication-request/result', '/share', '/guide'];

/** 다른 보호자가 바꾼 것이 있는지 묻는 간격. 화면이 보일 때만 물어요. */
const SYNC_POLL_MS = 5_000;
/** 같은 기록을 받다가 실패했을 때 다시 시도하기까지 — 5초마다 전부 다시 받지 않게 해요. */
const RETRY_MS = 30_000;

/** 체크 기록 → [키, 기록] 목록. 키는 doseKey예요. */
const doseEntries = (childId, logs) =>
  logs.map((d) => [doseKey(childId, d.dose_date, d.slot, d.medication_name, `rx${d.prescription_id}`), d]);

/**
 * 로그인한 보호자의 모든 아이 처방을 서버에서 불러와요(목록 → 상세 → 가이드가 있으면 가이드).
 * 상세·가이드는 그 아이의 records 버전이 같으면 다시 받지 않아요(병명 고치기·가이드 다시 만들기는 버전이 바뀌어요).
 * 화면을 켜 둔 동안에는 버전 토큰을 5초마다 물어 달라진 영역만 다시 받아요(다른 보호자가 바꾼 것).
 * 목록·상세가 실패하면 직전 기록을 그대로 둬요. 가이드만 실패하면 그 처방은 가이드 없이 보여요.
 */
function useServerPrescriptionRecords() {
  const { childList, refreshChildren } = useSelectedChild();
  const { pathname } = useLocation();
  const [records, setRecords] = useState(EMPTY_SERVER_RECORDS);
  const [reloadKey, setReloadKey] = useState(0);
  const detailCache = useRef(new Map());
  const guideCache = useRef(new Map());
  const childIds = childList.map((c) => c.id).join(',');
  const onRecordPage = RECORD_PATHS.includes(pathname);
  // 종 알림은 모든 화면에 있어서, 아직 한 번도 못 받았으면 어느 화면이든 불러와요. 실패하면 화면을 옮길 때 다시 해 봐요.
  const watching = onRecordPage || !records.loaded;
  // 가장 최근에 본 버전 토큰 — 필요시 약·집 약처럼 따로 받는 칸이 이 값이 바뀌면 다시 받아요.
  const [versions, setVersions] = useState({});
  const publish = useCallback(
    (latest) => setVersions((prev) => (JSON.stringify(prev) === JSON.stringify(latest) ? prev : latest)),
    [],
  );
  // seen: 화면에 반영한 토큰(받기에 성공한 것만 적어요), cached: 상세·가이드 캐시를 만든 때의 records 토큰
  const seen = useRef({ profile: {}, records: {}, doses: {} });
  const cached = useRef({});
  const loading = useRef(false);
  const failedLoad = useRef(false);
  const attempted = useRef({ key: '', at: 0 });
  const doseSaves = useRef(0);
  // 완료 순서가 아니라 조회를 시작한 순서로 임시 기록을 걷어요.
  const recordReadSequence = useRef(0);
  const getRecordReadSequence = useCallback(() => recordReadSequence.current, []);

  useEffect(() => {
    if (!hasLoginToken() || !childIds) {
      failedLoad.current = false;
      detailCache.current.clear();
      guideCache.current.clear();
      seen.current = { profile: {}, records: {}, doses: {} };
      cached.current = {};
      setRecords(EMPTY_SERVER_RECORDS);
      return undefined;
    }
    if (!watching) return undefined;
    let cancelled = false;
    loading.current = true;
    failedLoad.current = false;
    const readSequence = ++recordReadSequence.current;
    (async () => {
      try {
        const ids = childIds.split(',');
        // 버전을 먼저 읽어요. 그 뒤에 받는 값은 이 버전과 같거나 더 새 값이에요. 실패해도 기록은 받아요.
        const latest = await fetchChildVersions().catch(() => null);
        if (cancelled) return;
        // 투약의뢰서처럼 이 값을 안 뒤에 받기 시작하는 칸이 있어서, 기록을 다 받기 전에 먼저 알려요.
        if (latest) publish(latest);
        const savesBefore = doseSaves.current;
        for (const childId of latest ? ids : []) {
          const version = latest[childId]?.records;
          if (cached.current[childId] === version) continue;
          for (const cache of [detailCache.current, guideCache.current]) {
            for (const key of [...cache.keys()]) if (key.startsWith(`${childId}|`)) cache.delete(key);
          }
          cached.current[childId] = version;
        }
        const failedGuides = new Set(); // 가이드를 못 받은 아이 — 나중에 다시 받아요.
        // 알림 설정은 따로 받아요. 실패해도 처방 기록은 보여 주고, 알림은 직전 값(처음이면 기본값)을 써요.
        // 아이마다 따로 받아서, 한 아이가 실패해도 다른 아이의 알림·체크 기록은 새 값으로 보여요(실패한 아이만 직전 값).
        const alarmLists = Promise.all(childIds.split(',').map((id) => fetchChildAlarms(id).catch(() => null)));
        // 복약 체크 기록도 따로 받아요. 실패하면 그 아이만 직전 기록을 그대로 둬요.
        const doseLists = Promise.all(childIds.split(',').map((id) => fetchChildDoses(id).catch(() => null)));
        // 직접 남긴 건강기록도 따로 받아요. 실패하면 그 아이만 직전 기록을 그대로 둬요.
        const healthLists = Promise.all(childIds.split(',').map((id) => fetchHealthRecords(id).catch(() => null)));
        const lists = await Promise.all(childIds.split(',').map(fetchChildPrescriptions));
        if (cancelled) return;
        const details = await Promise.all(
          lists.flatMap((list, i) => list.map((summary) => ({ ...summary, childId: ids[i] }))).map(async (summary) => {
            const key = `${summary.childId}|${summary.prescription_id}|${summary.status}`;
            if (!detailCache.current.has(key)) detailCache.current.set(key, fetchPrescriptionDetail(summary.prescription_id));
            const request = detailCache.current.get(key);
            try {
              return await request;
            } catch (error) {
              if (detailCache.current.get(key) === request) detailCache.current.delete(key);
              throw error;
            }
          }),
        );
        if (cancelled) return;
        const guides = await Promise.all(
          details.map(async (detail) => {
            if (detail.status !== 'GUIDE_DONE' && !detail.has_guide) return null;
            const id = detail.prescription_id;
            const key = `${detail.child_id}|${id}`;
            if (!guideCache.current.has(key)) guideCache.current.set(key, fetchGuide(id));
            const request = guideCache.current.get(key);
            try {
              return await request;
            } catch {
              if (guideCache.current.get(key) === request) guideCache.current.delete(key);
              failedGuides.add(String(detail.child_id));
              return null;
            }
          }),
        );
        const alarms = await alarmLists;
        const doseLogs = await doseLists;
        const healthRecords = await healthLists;
        if (cancelled) return;
        const built = details.map((detail, i) => recordFromServerPrescription(detail, guides[i]));
        // 받는 사이 이 화면에서 저장했으면 옛 체크일 수 있어 직전 값을 둬요(다음 조회에서 받아요).
        const savedMeanwhile = savesBefore !== doseSaves.current;
        const stamps = {};
        const recordReads = {};
        ids.forEach((childId, i) => {
          const version = latest?.[childId];
          if (!version) return;
          if (alarms[i] && healthRecords[i] && !failedGuides.has(childId)) {
            seen.current.records[childId] = version.records;
            stamps[childId] = version.records;
            recordReads[childId] = readSequence;
          }
          if (doseLogs[i] && !savedMeanwhile) seen.current.doses[childId] = version.doses;
        });
        const visitsOfChild = (childId) => built.filter((r) => r.visit.childId === childId).map((r) => r.visit.id);
        setRecords((prev) => ({
          visits: [
            ...built.map((r) => r.visit),
            ...ids.flatMap((childId, i) =>
              healthRecords[i]
                ? healthRecords[i].map(visitFromHealthRecord)
                : prev.visits.filter((v) => v.source === 'manual' && v.childId === childId),
            ),
          ],
          courses: built.map((r) => r.course).filter(Boolean),
          guides: built.map((r) => r.guide).filter(Boolean),
          alarms: Object.fromEntries(
            ids.flatMap((childId, i) =>
              alarms[i]
                ? alarms[i].map((a) => [`rx${a.prescription_id}`, fromServerAlarm(a)])
                : visitsOfChild(childId).filter((id) => prev.alarms[id]).map((id) => [id, prev.alarms[id]]),
            ),
          ),
          // 체크 기록 → { '아이|날짜|때|약 이름|rx처방 번호': 먹였는지 }. 키가 없으면 '기록 없음'이에요.
          doses: savedMeanwhile
            ? prev.doses
            : Object.fromEntries(
              ids.flatMap((childId, i) =>
                doseLogs[i]
                  ? doseEntries(childId, doseLogs[i])
                  : Object.entries(prev.doses).filter(([key]) => key.startsWith(`${childId}|`)),
              ),
            ),
          stamps: { ...prev.stamps, ...stamps },
          recordReads: { ...prev.recordReads, ...recordReads },
          loaded: true,
          alarmError: alarms.some((a) => !a),
          error: alarms.some((a) => !a) || doseLogs.some((d) => !d) || healthRecords.some((h) => !h),
        }));
      } catch {
        // 서버에 닿지 않으면 직전 기록을 그대로 보여 주고, '다시 불러오기'를 안내해요.
        if (!cancelled) {
          failedLoad.current = true;
          setRecords((prev) => ({ ...prev, error: true, alarmError: true }));
        }
      } finally {
        if (!cancelled) loading.current = false;
      }
    })();
    return () => {
      cancelled = true;
      loading.current = false;
    };
  }, [childIds, watching, pathname, reloadKey]);

  const reload = useCallback(() => setReloadKey((n) => n + 1), []);
  // 확정 화면에서는 진행 중인 조회를 다시 시작하지 않고, 실패한 조회만 재시도해요.
  const retryFailedLoad = useCallback(() => {
    if (loading.current || !failedLoad.current) return false;
    failedLoad.current = false; // 렌더 전 연속 클릭에도 다시 요청하지 않아요.
    reload();
    return true;
  }, [reload]);
  // 기록 화면을 보다가 다른 탭에 다녀오면(다른 탭에서 체크·삭제했을 수 있어요) 다시 받아요.
  useEffect(() => {
    if (!onRecordPage) return undefined;
    const onVisible = () => {
      if (document.visibilityState === 'visible') reload();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, [onRecordPage, reload]);
  // 화면을 켜 둔 동안 다른 보호자가 바꾼 것을 받아요. 연결이 끊겼다 돌아와도 다음 차례에 최신 값이 돼요.
  // 아이가 0명이어도 물어요 — 공유가 새로 붙은 것을 알아야 해요.
  useEffect(() => {
    if (!onRecordPage) return undefined;
    const ids = childIds ? childIds.split(',') : [];
    let stopped = false;
    let busy = false;
    const poll = async () => {
      if (busy || document.visibilityState !== 'visible' || !hasLoginToken()) return;
      busy = true;
      try {
        const latest = await fetchChildVersions();
        if (stopped) return;
        publish(latest);
        const serverIds = Object.keys(latest);
        const listChanged = serverIds.length !== ids.length || serverIds.some((id) => !ids.includes(id));
        const stale = (area) => ids.filter((id) => latest[id] && seen.current[area][id] !== latest[id][area]);
        // 아이 정보·동의가 바뀌었거나 공유가 붙거나 풀렸어요. 목록이 달라지면 기록은 위 effect가 다시 받아요.
        if (listChanged || stale('profile').length) {
          if (await refreshChildren({ quiet: true })) {
            for (const id of serverIds) seen.current.profile[id] = latest[id].profile;
          }
          if (listChanged) return;
        }
        if (stopped || loading.current) return;
        const staleRecords = stale('records');
        if (staleRecords.length) {
          const key = JSON.stringify(staleRecords.map((id) => [id, latest[id].records]));
          if (key !== attempted.current.key || Date.now() - attempted.current.at > RETRY_MS) {
            attempted.current = { key, at: Date.now() };
            reload();
            return;
          }
        }
        const changed = stale('doses');
        if (!changed.length) return;
        const savesBefore = doseSaves.current;
        const lists = await Promise.all(changed.map((id) => fetchChildDoses(id).catch(() => null)));
        // 받는 사이 이 화면에서 저장했으면 옛 값일 수 있어 버려요(다음 차례에 받아요).
        if (stopped || savesBefore !== doseSaves.current) return;
        const got = changed.filter((_, i) => lists[i]);
        for (const id of got) seen.current.doses[id] = latest[id].doses;
        setRecords((prev) => ({
          ...prev,
          doses: Object.fromEntries([
            ...Object.entries(prev.doses).filter(([key]) => !got.some((id) => key.startsWith(`${id}|`))),
            ...changed.flatMap((id, i) => (lists[i] ? doseEntries(id, lists[i]) : [])),
          ]),
        }));
      } catch {
        // 서버에 닿지 않았어요. 보이는 값은 그대로 두고 다음 차례에 다시 물어요.
      } finally {
        busy = false;
      }
    };
    const timer = setInterval(poll, SYNC_POLL_MS);
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }, [onRecordPage, childIds, refreshChildren, publish, reload]);
  const applySavedDoses = useCallback((doses, items, saved) => {
    doseSaves.current += 1;
    setRecords((prev) => {
      const next = { ...prev.doses };
      doses.forEach((dose, i) => {
        const log = saved.find((row) =>
          row.medication_id === items[i].medication_id &&
          row.slot === items[i].slot &&
          row.dose_date === dose.date
        );
        if (log) next[dose.key] = log;
      });
      return { ...prev, doses: next };
    });
  }, []);

  return useMemo(
    () => ({ ...records, versions, reload, retryFailedLoad, applySavedDoses, getRecordReadSequence }),
    [records, versions, reload, retryFailedLoad, applySavedDoses, getRecordReadSequence],
  );
}

/** 그날 먹여야 하는 약(체크 여부 빼고). 약마다 기간이 다르면 그 약의 기간만큼만 넣어요. */
function scheduledOn(courseList, childId, date) {
  return courseList
    .filter((c) => c.childId === childId && date >= c.start && date < shiftDays(c.start, c.days))
    .flatMap((c) =>
      c.schedule.flatMap(({ slot, items }) =>
        items
          .filter(([, , days]) => !days || date < shiftDays(c.start, days))
          .map(([name, dose, , medicationId, efficacy, dosageForm, route]) => ({ key: doseKey(childId, date, slot, name, c.visitId), date, slot, name, dose, medicationId, efficacy, dosageForm, route, course: c })),
      ),
    );
}

const RecordsContext = createContext(null);

const ALARM_SINCE_KEY = 'pillymate.alarmSince';
function readAlarmSince() {
  try {
    const value = JSON.parse(sessionStorage.getItem(ALARM_SINCE_KEY) ?? '{}');
    return value && typeof value === 'object' ? value : {};
  } catch {
    return {};
  }
}

/**
 * 복약 체크, 건강기록, 복약 일정.
 * 처방 올리기에서 처방 내용을 확인하면 recordPrescription으로 병원기록과 복약 일정이 자동으로 생겨요.
 * 서버에 올린 처방(명세 6·10번)도 불러와서 함께 보여요. 저장 직후 임시 값은 최신 서버 조회가 성공할 때까지만 보여요.
 * 의료 정보라서 브라우저 저장소에는 남기지 않아요(fe2Draft.js와 같은 원칙). 새로고침하면 서버 기록으로 다시 채워요.
 * 서버 처방의 알림 켜기/끄기·시각은 서버에 저장해서 새로고침·재로그인 뒤에도 그대로예요(alarmEnabled·alarmTimes는 저장 직후 값).
 * 서버 처방의 복약 체크(먹였어요·취소)도 서버(MEDICATION_DOSE_LOG)에 저장해요. 체크 기록이 없는 지난 때는 '기록 없음'이에요.
 */
export function RecordsProvider({ children }) {
  const [rawState, setState] = useState(() => ({ prescriptionReads: {}, alarmReads: {}, doses: {}, visits: [], courses: [], guides: [], alarmEnabled: {}, alarmSince: readAlarmSince(), alarmTimes: {}, removedChildIds: [], deletedPrescriptionIds: [], deletedHealthRecordIds: [] }));
  const server = useServerPrescriptionRecords();
  const serverVisitsRef = useRef(server.visits);
  serverVisitsRef.current = server.visits;
  // 렌더에서도 새 서버 값을 바로 쓰고, 메모리의 임시 값도 지워 다시 나타나지 않게 해요.
  const state = useMemo(() => retirePrescriptionOverrides(rawState, server.recordReads), [rawState, server.recordReads]);
  useEffect(() => {
    setState((prev) => retirePrescriptionOverrides(prev, server.recordReads));
  }, [server.recordReads]);
  // 알림을 켠 시각(처방 번호별 숫자만, 의료 정보 아님)은 이 탭에 남겨서, 새로고침해도 이미 지난 때의 알림이 다시 뜨지 않게 해요.
  useEffect(() => {
    try {
      sessionStorage.setItem(ALARM_SINCE_KEY, JSON.stringify(state.alarmSince));
    } catch {
      // 저장이 막힌 브라우저 — 이번 화면 동안만 유지돼요.
    }
  }, [state.alarmSince]);
  const { childList, refreshChildren } = useSelectedChild();
  const alarmRequests = useRef(0);
  // 복약 체크를 누른 순서 — latest: 약별 마지막 누름 번호, queues: 처방·날짜별로 앞 저장이 끝나기를 기다리는 줄
  const doseClicks = useRef({ count: 0, latest: new Map(), queues: new Map() });
  // 저장 실패 안내(복약 체크·알림). 화면 아래에 잠깐 띄워요.
  const [notice, setNotice] = useState(null);
  const showNotice = useCallback((message) => setNotice({ message, at: Date.now() }), []);
  useEffect(() => {
    if (!notice) return undefined;
    const t = setTimeout(() => setNotice(null), 6000);
    return () => clearTimeout(t);
  }, [notice]);

  // 같은 해열 성분 경고 — 창은 한 번에 하나만 띄우고, 답을 받을 때까지 그 저장을 멈춰 둬요(창은 DoseOverlapDialog).
  const [overlapAsk, setOverlapAsk] = useState(null); // { childName, names, slot, overlaps, askedAt }
  const overlapQueue = useRef(Promise.resolve());
  const overlapResolve = useRef(null); // 떠 있는 창의 답을 기다리는 저장. 화면을 다시 그리기 전에도 닫을 수 있게 ref로 둬요
  const overlapRound = useRef(0); // dropOverlaps를 부를 때마다 커져요. 그 전에 누른 체크는 창을 띄우지 않아요
  /** round: 약을 누른 때의 overlapRound. 답은 true(그래도 체크) | false(체크하지 않기) | null(묻지 못하고 닫음) */
  const askOverlap = useCallback((ask, round) => {
    const answer = overlapQueue.current.then(() => (round !== overlapRound.current ? null : new Promise((resolve) => {
      overlapResolve.current = resolve;
      setOverlapAsk({ ...ask, askedAt: Date.now() });
    })));
    overlapQueue.current = answer;
    return answer;
  }, []);
  const answerOverlap = useCallback((answer) => {
    overlapResolve.current?.(answer);
    overlapResolve.current = null;
    setOverlapAsk(null);
  }, []);
  /** 푸시로 아이를 옮길 때 — 떠 있는 창, 줄 선 창, 아직 답이 오지 않은 저장의 창까지 모두 체크하지 않은 것으로 끝내요. */
  const dropOverlaps = useCallback(() => {
    overlapRound.current += 1;
    answerOverlap(null);
  }, [answerOverlap]);

  const value = useMemo(() => {
    // 저장 직후 아직 최신 조회가 끝나지 않은 값만 서버 기록보다 먼저 보여요.
    const localIds = new Set(state.visits.map((v) => v.id));
    // 지운 처방은 서버 기록을 다시 불러오기 전에도 바로 숨겨요.
    const deleted = new Set(state.deletedPrescriptionIds);
    const deletedHealth = new Set(state.deletedHealthRecordIds);
    const serverVisits = server.visits.filter(
      (v) => !deleted.has(v.prescriptionId) && !deletedHealth.has(v.healthRecordId) && !localIds.has(v.id),
    );
    const shownServerIds = new Set(serverVisits.map((v) => v.id));
    const removed = new Set(state.removedChildIds);
    const allVisits = [...state.visits, ...serverVisits].filter((v) => !removed.has(v.childId));
    const allCourses = [...state.courses, ...server.courses.filter((c) => shownServerIds.has(c.visitId))].filter((c) => !removed.has(c.childId));
    // 가이드 — 이번 방문에서 받은 서버 가이드 + 서버 확정 처방의 가이드
    const visibleIds = new Set(allVisits.map((v) => v.id));
    // 이번 방문에서 받은 가이드와 같은 처방(같은 id)의 서버 가이드는 겹쳐 보이지 않아요.
    const localGuideIds = new Set(state.guides.map((g) => g.id));
    const allGuides = [...state.guides, ...server.guides.filter((g) => !localGuideIds.has(g.id))]
      .filter((g) => visibleIds.has(g.visitId))
      .sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0));
    // 먹였는지 — 이번 방문의 체크 > 서버 체크 기록. 기록이 없으면 안 먹인 것으로 시작해요.
    const isGiven = (key) => (key in state.doses ? state.doses[key] : key in server.doses ? server.doses[key].is_taken : false);
    // 체크했거나 취소한 기록이 있는지(없으면 '기록 없음')
    const isRecorded = (key) => key in state.doses || key in server.doses;
    /** 서버 약 번호 — 일정에 없으면(이번 방문에 확정하며 새로 넣은 약) 서버 일정, 그다음 처방 상세에서 이름으로 찾아요. */
    const medicationIdOf = async (prescriptionId, dose) => {
      if (dose.medicationId) return dose.medicationId;
      const known = server.courses
        .find((c) => c.visitId === dose.course.visitId)
        ?.schedule.flatMap((s) => s.items)
        .find(([name, , , id]) => name === dose.name && id)?.[3];
      if (known) return known;
      const detail = await fetchPrescriptionDetail(prescriptionId);
      return detail.medications.find((m) => m.name === dose.name)?.medication_id ?? null;
    };
    /**
     * 복약 체크·취소 — 화면에 먼저 반영하고, 서버 처방이면 처방·날짜별로 묶어 저장해요(직접 남긴 기록은 화면에만 남아요).
     * - 같은 처방·날짜의 저장은 누른 순서대로 하나씩 보내요. 앞 요청이 늦게 도착해 마지막에 누른 값을 덮지 않게요.
     * - 응답은 그 약을 마지막으로 누른 요청의 것만 화면에 반영해요.
     * - 최근 24시간에 같은 해열 성분의 집 약·필요할 때 먹는 약을 먹인 기록이 있으면 서버가 저장하지 않고 되물어요(409). 창에서 답을 받아 다시 보내요.
     * - 응답을 못 받았으면 저장됐는지 모르니 서버 기록을 다시 읽어 확인하고, 결과에 맞는 문구를 보여 줘요.
     */
    const setGiven = async (doses, given) => {
      if (!given && doses.some((d) => !d.canCancel)) return false;
      if (!doses.length) return false;
      const click = (doseClicks.current.count += 1);
      const round = overlapRound.current;
      for (const d of doses) doseClicks.current.latest.set(d.key, click);
      setState((prev) => ({ ...prev, doses: { ...prev.doses, ...Object.fromEntries(doses.map((d) => [d.key, given])) } }));
      const isLatest = (d) => doseClicks.current.latest.get(d.key) === click;
      /** 이 요청이 마지막이면 먼저 반영한 값을 걷고 서버 값을 보여 줘요 */
      const settle = (group) => setState((prev) => {
        const next = { ...prev.doses };
        for (const d of group) if (isLatest(d)) delete next[d.key];
        return { ...prev, doses: next };
      });
      const groups = new Map();
      for (const d of doses) {
        const prescriptionId = prescriptionIdOf(d.course.visitId);
        if (!prescriptionId) continue;
        const groupKey = `${prescriptionId}|${d.date}`;
        if (!groups.has(groupKey)) groups.set(groupKey, { prescriptionId, date: d.date, doses: [] });
        groups.get(groupKey).doses.push(d);
      }
      const save = async (g) => {
        let items = null;
        try {
          items = await Promise.all(
            g.doses.map(async (d) => ({ medication_id: await medicationIdOf(g.prescriptionId, d), slot: d.slot, is_taken: given })),
          );
          if (items.some((item) => !item.medication_id)) throw new Error('약 번호를 찾지 못했어요.');
          const body = { dose_date: g.date, items, check_overlap: given };
          let saved = null;
          while (!saved) {
            try {
              saved = await saveDoses(g.prescriptionId, body);
            } catch (error) {
              if (error.code !== 'SAME_INGREDIENT') throw error;
              // 서버가 저장하지 않고 되물었어요. 그사이 다시 눌러 바뀌었거나 '체크하지 않기'면 누르기 전으로 돌려요.
              const { slot, course } = g.doses[0];
              const childName = childList.find((c) => c.id === course.childId)?.name ?? '아이';
              const ask = { childName, names: [...new Set(g.doses.map((d) => d.name))], slot, overlaps: error.detail.overlaps };
              const answer = g.doses.some(isLatest) && (await askOverlap(ask, round));
              if (!answer) {
                settle(g.doses);
                // 묻지 못하고 되돌렸어요. 조용히 되돌리면 체크된 줄 알 수 있어서 알려요.
                if (answer === null) showNotice(`${childName}의 ${slot} 약은 체크하지 않았어요. ${childName}의 홈에서 다시 확인해 주세요.`);
                return false;
              }
              body.confirm_overlap = error.detail.confirm_overlap;
            }
          }
          server.applySavedDoses(g.doses, items, saved);
          settle(g.doses);
          server.reload();
          return true;
        } catch (error) {
          // 4xx는 서버가 거절한 것이라 저장되지 않았어요. 그 밖(응답 없음·5xx)은 저장됐을 수도 있어서 확인해요.
          const refused = !items || (error.status >= 400 && error.status < 500);
          const rows = !items || (refused && error.status !== 403) ? null : await fetchChildDoses(g.doses[0].course.childId).catch(() => null);
          const saved = rows?.filter((row) => row.prescription_id === g.prescriptionId) ?? [];
          const done = Boolean(rows) && items.every((item) => saved.some((row) =>
            row.medication_id === item.medication_id && row.slot === item.slot && row.dose_date === g.date && row.is_taken === given));
          if (rows) server.applySavedDoses(g.doses, items, saved);
          const current = g.doses.some(isLatest);
          settle(g.doses);
          if (error.status === 404) {
            // 공유가 해제됐거나 지워진 처방이에요. 다시 눌러도 저장되지 않으니 화면에서 빼요.
            refreshChildren();
            showNotice('이 아이의 복약 기록을 더 이상 바꿀 수 없어요. 아이 목록을 다시 불러왔어요.');
          } else if (error.status === 403 && current) {
            showNotice(error.message || '본인이 남긴 복약 기록만 취소할 수 있어요.');
          } else if (!done && current) {
            showNotice(refused || rows
              ? '복약 체크를 저장하지 못했어요. 다시 눌러 주세요.'
              : '복약 체크가 저장됐는지 확인하지 못했어요. 인터넷에 연결되면 화면을 새로고침해 체크를 먼저 확인해 주세요.');
          }
          server.reload();
          return done;
        }
      };
      const results = await Promise.all([...groups].map(([key, g]) => {
        const queue = doseClicks.current.queues;
        const mine = (queue.get(key) ?? Promise.resolve()).then(() => save(g));
        queue.set(key, mine);
        mine.then(() => { if (queue.get(key) === mine) queue.delete(key); });
        return mine;
      }));
      return results.every(Boolean);
    };
    // 처방 하나의 복용 기간 — 홈·알림(dosesOn)과 같은 기준: 시작일 ≤ 날짜 < 시작일 + 기간
    const courseOfVisit = (visitId) => allCourses.find((c) => c.visitId === visitId) ?? null;
    const inCourse = (c, date) => date >= c.start && date < shiftDays(c.start, c.days);
    const isAlarmOn = (visitId) => state.alarmEnabled[visitId] ?? server.alarms[visitId]?.enabled ?? true;
    const alarmTimeOf = (visitId, slot) =>
      state.alarmTimes[visitId]?.[slot] ?? server.alarms[visitId]?.times?.[slot] ?? SLOT_TIME[slot] ?? [9, 0];
    /**
     * 알림 설정을 화면에 먼저 반영하고, 서버 처방이면 저장해요. 저장된 값으로 맞추고, 실패하면 되돌린 뒤 오류를 던져요.
     * local: 화면에 바로 넣을 값 { enabled?, times? } / body: 서버로 보낼 값
     */
    const saveAlarm = async (visitId, local, body) => {
      const before = { enabled: state.alarmEnabled[visitId], times: state.alarmTimes[visitId] };
      const prescriptionId = prescriptionIdOf(visitId);
      const childId = allVisits.find((v) => v.id === visitId)?.childId;
      const requestId = ++alarmRequests.current;
      const put = ({ enabled, times }, afterRead, pending = false) =>
        setState((prev) => {
          // 이전 저장의 늦은 응답이 나중에 누른 설정을 덮지 않아요.
          if (!pending && prescriptionId && childId && prev.alarmReads[visitId]?.requestId !== requestId) return prev;
          const alarmEnabled = { ...prev.alarmEnabled };
          const alarmTimes = { ...prev.alarmTimes };
          if (enabled === undefined) delete alarmEnabled[visitId];
          else alarmEnabled[visitId] = enabled;
          if (times === undefined) delete alarmTimes[visitId];
          else alarmTimes[visitId] = times;
          const alarmReads = prescriptionId && childId
            ? { ...prev.alarmReads, [visitId]: { childId, afterRead, requestId } }
            : prev.alarmReads;
          return { ...prev, alarmEnabled, alarmTimes, alarmReads };
        });
      put({ enabled: local.enabled ?? before.enabled, times: local.times ?? before.times }, null, true);
      if (!prescriptionId) return;
      try {
        const saved = fromServerAlarm(await updatePrescriptionAlarms(prescriptionId, body));
        put(saved, server.getRecordReadSequence());
      } catch (error) {
        put(before, server.getRecordReadSequence());
        throw error;
      } finally {
        server.reload();
      }
    };

    return {
      /** 같은 해열 성분 경고 창에 보일 내용(없으면 null)과 답하기 */
      overlapAsk,
      answerOverlap,
      dropOverlaps,
      /** 저장된 가이드, 최근 처방부터. childId를 주면 그 아이 것만 */
      /** 서버 기록을 한 번이라도 받았는지 — 받기 전에는 빈 화면 문구 대신 불러오는 중으로 보여요. */
      serverLoaded: server.loaded,
      /** 마지막으로 서버 기록 받기에 실패했는지(보이는 값은 직전 값일 수 있어요) */
      serverError: server.error,
      serverAlarmError: server.alarmError,
      /** 서버 기록을 다시 받아요(다시 불러오기 버튼). */
      reloadServer: server.reload,
      retryFailedServerLoad: server.retryFailedLoad,
      /**
       * 따로 받는 칸(필요시 약, 집 약, 함께 먹는 약 확인)이 다시 받을 때를 아는 값. 투약의뢰서도 이 값으로 다시 받아요.
       * records는 지금 보이는 기록을 받은 때의 토큰이라, 바뀌었을 때는 가이드도 새 값이에요.
       */
      syncVersionOf: (childId) => ({
        records: server.stamps[childId] ?? '',
        asNeeded: server.versions[childId]?.as_needed ?? '',
        homeMeds: server.versions[childId]?.home_meds ?? '',
        requests: server.versions[childId]?.requests ?? '',
      }),
      /** 버전 토큰을 한 번이라도 받았는지 */
      syncVersionsKnown: Object.keys(server.versions).length > 0,
      guidesOf: (childId) => (childId ? allGuides.filter((g) => g.childId === childId) : allGuides),
      /** 처방(건강기록 id)별 복약 알림을 켰는지. 처음엔 모두 켜져 있어요. 서버 처방은 저장된 값이에요. */
      isAlarmOn,
      /** 알림을 켠 시각(ms). 이 시각 전에 지난 먹는 때는 알리지 않아요. 켠 기록이 없으면 null(제한 없음). */
      alarmSince: (visitId) => state.alarmSince[visitId] ?? null,
      /** 알림 켜기/끄기. 서버 처방은 저장하고, 저장에 실패하면 스위치를 되돌려요. */
      setAlarm: (visitId, on) => {
        if (on) setState((prev) => ({ ...prev, alarmSince: { ...prev.alarmSince, [visitId]: Date.now() } }));
        saveAlarm(visitId, { enabled: on }, { enabled: on }).catch(() => {
          showNotice('복약 알림 설정을 저장하지 못했어요. 다시 시도해 주세요.');
          server.reload();
        });
      },
      /** 그 처방의 먹는 때 알림 시각 [시, 분]. 보호자가 바꾼 값이 없으면 기본 시각이에요. */
      alarmTimeOf,
      /**
       * times: { 아침: [8, 0], ... } — 바꾼 먹는 때만 넣어도 돼요. null이면 slots의 먹는 때를 기본 시각으로 되돌려요.
       * 서버 처방은 저장이 끝날 때까지 기다리고, 실패하면 서버 문구를 담은 오류를 던져요.
       */
      setAlarmTimes: (visitId, times, slots = Object.keys(times ?? {})) => {
        const next = times ?? Object.fromEntries(slots.map((slot) => [slot, SLOT_TIME[slot] ?? [9, 0]]));
        const body = { times: Object.fromEntries(Object.entries(next).map(([slot, time]) => [slot, hhmm(time)])) };
        return saveAlarm(visitId, { times: { ...state.alarmTimes[visitId], ...next } }, body);
      },
      /** 가이드 하나 */
      guideById: (id) => allGuides.find((g) => g.id === id) ?? null,
      /** 처방(건강기록 id) 하나의 복약 일정(없으면 null) — 가이드가 없어도 알림 설정에 써요. */
      courseOf: courseOfVisit,
      /** 아이의 전체 복약 일정 — 달력 약 색 배정 등 읽기 전용으로 써요. */
      coursesOf: (childId) => allCourses.filter((c) => c.childId === childId),
      /** 그날 먹일 약 + 먹였는지(given) + 체크 기록이 있는지(recorded — 없으면 '기록 없음') */
      dosesOn: (childId, date) =>
        scheduledOn(allCourses, childId, date).map((d) => ({ ...d, given: isGiven(d.key),
          recorded: isRecorded(d.key),
          checkedAt: server.doses[d.key]?.checked_at ?? null,
          checkedByLabel: server.doses[d.key]?.checked_by_label ?? null,
          isSaving: Boolean(prescriptionIdOf(d.course.visitId)) && (d.key in state.doses),
          canCancel: isGiven(d.key) && (
            server.doses[d.key]?.can_cancel === true ||
            // 주보호자의 빠른 연속 체크·취소와 로컬 기록은 기존 저장 큐를 유지해요.
            (!prescriptionIdOf(d.course.visitId) && state.doses[d.key] === true) ||
            (state.doses[d.key] === true && childList.some((c) => c.id === d.course.childId && c.role === 'OWNER'))
          ) })),
      /** dose는 dosesOn이 돌려준 항목 */
      toggleDose: (dose) => setGiven([dose], !dose.given),
      /** group은 groupBySlot 결과 하나 — 다 먹였으면 모두 되돌리고, 아니면 모두 먹인 것으로 */
      toggleSlot: (group) => setGiven(group.doses, !group.done),
      /**
       * 처방(건강기록 id) 하나의 복용 상태 — 홈·알림과 같은 기준이에요.
       * active: 그날이 복용 기간 안이면 그 일정, 아니면 null
       * ended: 복용 기간이 끝났는지. 일정이 없는 처방(필요시 약만 등)은 fallbackDate(처방일)가 지났는지로 봐요.
       */
      courseStatus: (visitId, fallbackDate, date = todayKey()) => {
        const course = courseOfVisit(visitId);
        if (!course) return { active: null, ended: Boolean(fallbackDate) && fallbackDate < date };
        return { active: inCourse(course, date) ? course : null, ended: date >= shiftDays(course.start, course.days) };
      },
      /** 지금 먹고 있는 처방(오늘이 일정 안에 있는 것) */
      activeCourse: (childId, date = todayKey()) =>
        allCourses.find((c) => c.childId === childId && date >= c.start && date < shiftDays(c.start, c.days)) ?? null,
      /** 아이의 건강기록, 최근 날짜부터 */
      visitsOf: (childId) =>
        allVisits.filter((v) => v.childId === childId).sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0)),
      /**
       * 처방전 확인이 끝났을 때 — 병원기록과 복약 일정을 자동으로 남겨요. 같은 처방(같은 id)을 다시 확인하면 덮어써요.
       * 서버에 올린 처방(prescriptionId)은 가이드를 서버가 만들어요. 그래서 여기서는 가이드를 짐작해 만들지 않고
       * 가이드가 오면 saveServerGuide로 넣어요. prescriptionId는 꼭 있어야 해요(서버에 올린 처방만 확정해요).
       */
      recordPrescription: ({ prescriptionId, childId, date, hospital, title, note, meds, sourceType }) => {
        const record = buildPrescriptionRecord({ prescriptionId, childId, date, hospital, title, note, meds });
        // 문서 종류·올린 시각은 서버 기록에서 이어받아요(같은 날·병원 처방을 구분하는 표시용).
        const serverVisit = server.visits.find((v) => v.id === record.visit.id);
        const visit = { ...record.visit, sourceType: sourceType ?? serverVisit?.sourceType, uploadedAt: serverVisit?.uploadedAt ?? null };
        const course = record.course ? { ...record.course, sourceType: visit.sourceType } : null;
        const { id } = visit;
        const mark = { childId, afterRead: server.getRecordReadSequence() };
        setState((prev) => {
          const replaced = prev.visits.filter((v) => v.id === id).map((v) => v.id);
          return {
            ...prev,
            prescriptionReads: { ...prev.prescriptionReads, [id]: mark },
            visits: [visit, ...prev.visits.filter((v) => !replaced.includes(v.id))],
            courses: [...(course ? [course] : []), ...prev.courses.filter((c) => !replaced.includes(c.visitId))],
            // 가이드는 서버가 만들면 saveServerGuide로 붙여요. 다시 확정하면 이전 가이드 화면 값은 비워요.
            guides: prev.guides.filter((g) => !replaced.includes(g.visitId) && g.visitId !== id),
            // 새 처방의 알림은 가이드를 만든 지금부터 시작해요.
            alarmSince: { ...prev.alarmSince, [id]: Date.now() },
          };
        });
        server.reload();
        // guide는 예전 예시 처방용 값이라 이제 항상 null이에요(호출하는 쪽 모양을 유지하려고 남겨 둬요).
        return { visit, guide: null };
      },
      /**
       * 서버가 만든 가이드(명세 8번 응답)를 그 처방의 건강기록에 붙여요. 돌려주는 값은 가이드 id(g rx{번호})예요.
       * recordPrescription으로 건강기록을 먼저 남긴 다음에 불러요.
       */
      saveServerGuide: (prescriptionId, guideResponse, { title } = {}) => {
        const visitId = `rx${prescriptionId}`;
        // 이번 방문에 확정한 처방뿐 아니라, 서버에서 불러온 확정 처방(홈·건강기록에서 '가이드 만들기')에도 붙여요.
        const serverVisit = serverVisitsRef.current.find((v) => v.id === visitId);
        const afterRead = server.getRecordReadSequence();
        setState((prev) => {
          const before = prev.visits.find((v) => v.id === visitId) ?? serverVisit;
          if (!before) return prev;
          // 병명을 고쳤으면(title) 기록 제목도 같이 바꿔서 이전 병명이 남지 않게 해요.
          const visit = title ? { ...before, title } : before;
          const visits = title && prev.visits.some((v) => v.id === visitId)
            ? prev.visits.map((v) => (v.id === visitId ? visit : v))
            : prev.visits;
          const courses = title ? prev.courses.map((c) => (c.visitId === visitId ? { ...c, title } : c)) : prev.courses;
          const guide = guideFromServer(visit, guideResponse);
          return {
            ...prev, visits, courses, guides: [guide, ...prev.guides.filter((g) => g.id !== guide.id)],
            prescriptionReads: { ...prev.prescriptionReads, [visitId]: { childId: visit.childId, afterRead } },
          };
        });
        server.reload();
        return `g${visitId}`;
      },
      /**
       * 처방전 없이 다녀온 진료(예방접종, 검진 등)를 직접 남겨요. 서버(HEALTH_RECORD)에 저장한 뒤에만 화면에 넣어요.
       * 실패하면 HealthRecord API 오류를 그대로 던져요(화면이 문구를 보여 줘요).
       */
      addVisit: async ({ childId, ...visit }) => {
        const saved = visitFromHealthRecord(await createHealthRecord(childId, visit));
        setState((prev) => ({ ...prev, visits: [saved, ...prev.visits.filter((v) => v.id !== saved.id)] }));
        return saved;
      },
      /** 직접 남긴 건강기록을 서버에서 지워요. 이미 지워진 기록(404)도 지운 것으로 봐요. */
      removeVisit: async (visit) => {
        try {
          await deleteHealthRecord(visit.healthRecordId);
        } catch (error) {
          if (error.status !== 404) throw error;
        }
        setState((prev) => ({
          ...prev,
          visits: prev.visits.filter((v) => v.id !== visit.id),
          deletedHealthRecordIds: [...prev.deletedHealthRecordIds, visit.healthRecordId],
        }));
      },
      /**
       * 서버에 올린 처방을 지워요(9절 DELETE). 성공하면 그 처방의 건강기록·복약 일정·가이드를 화면에서도 지워요.
       * 이미 지워진 처방(404)도 지운 것으로 봐요. 그 밖의 실패는 PrescriptionRecordsError를 그대로 던져요.
       */
      deletePrescription: async (visit) => {
        try {
          await deletePrescription(visit.prescriptionId);
        } catch (error) {
          if (error.status !== 404) throw error;
        }
        setState((prev) => ({
          ...prev,
          visits: prev.visits.filter((v) => v.id !== visit.id),
          courses: prev.courses.filter((c) => c.visitId !== visit.id),
          guides: prev.guides.filter((g) => g.visitId !== visit.id),
          deletedPrescriptionIds: [...prev.deletedPrescriptionIds, visit.prescriptionId],
        }));
      },
      /** 아이를 삭제할 때 — 그 아이의 복약 체크·건강기록·복약 일정을 모두 지워요. */
      forgetChild: (childId) =>
        // ...prev로 알림 설정(alarmEnabled·alarmSince·alarmTimes)처럼 여기서 안 건드리는 값도 그대로 남겨요.
        // 빠뜨리면 알림 메뉴가 없는 값을 읽다가 앱 전체가 빈 화면이 돼요.
        setState((prev) => ({
          ...prev,
          doses: Object.fromEntries(Object.entries(prev.doses).filter(([key]) => !key.startsWith(`${childId}|`))),
          visits: prev.visits.filter((v) => v.childId !== childId),
          courses: prev.courses.filter((c) => c.childId !== childId),
          guides: prev.guides.filter((g) => g.childId !== childId),
          removedChildIds: [...prev.removedChildIds, childId],
        })),
      /** 건강정보 동의를 철회했을 때 — 서버가 처방·복약 기록을 지웠어요. 이번 방문 기록도 비우고 서버 기록을 다시 받아요. 아이는 목록에 남아요. */
      forgetHealth: (childId) => {
        setState((prev) => ({
          ...prev,
          doses: Object.fromEntries(Object.entries(prev.doses).filter(([key]) => !key.startsWith(`${childId}|`))),
          visits: prev.visits.filter((v) => v.childId !== childId),
          courses: prev.courses.filter((c) => c.childId !== childId),
          guides: prev.guides.filter((g) => g.childId !== childId),
        }));
        server.reload();
      },
    };
  }, [state, server, showNotice, refreshChildren, childList, askOverlap, overlapAsk, answerOverlap, dropOverlaps]);

  return (
    <RecordsContext.Provider value={value}>
      {children}
      {notice && (
        <div
          role="alert"
          className="fixed inset-x-4 bottom-[calc(88px+env(safe-area-inset-bottom))] z-50 mx-auto flex max-w-[480px] items-start gap-3 rounded-xl border border-danger/30 bg-danger-soft px-4 py-3 text-14 font-medium text-danger shadow-raised lg:bottom-8"
        >
          <span className="flex-1">{notice.message}</span>
          <button type="button" onClick={() => setNotice(null)} className="-my-1 inline-flex min-h-9 shrink-0 items-center rounded-md px-2 text-13 font-semibold text-ink hover:bg-surface">
            닫기
          </button>
        </div>
      )}
    </RecordsContext.Provider>
  );
}

export function useRecords() {
  const ctx = useContext(RecordsContext);
  if (!ctx) throw new Error('useRecords는 RecordsProvider 안에서만 쓸 수 있어요.');
  return ctx;
}
