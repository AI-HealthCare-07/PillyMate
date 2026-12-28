/**
 * 복약 달력 계산 — React 없이 Node에서도 그대로 돌려 볼 수 있는 순수 함수 모음.
 * 날짜는 'YYYY-MM-DD' 로컬 기준만 써요(UTC 변환 없음).
 */

/** 처방 색 순서 — olive, terra, plum, pine, rose, cocoa, berry, stone 순으로 배정해요. */
export const MED_PALETTE = ['olive', 'terra', 'plum', 'pine', 'rose', 'cocoa', 'berry', 'stone'];

/** Tailwind가 클래스를 찾을 수 있게 완성된 문자열로 둬요. */
export const MED_COLOR_STYLES = {
  olive: { bg: 'bg-med-olive-soft', text: 'text-med-olive-ink', border: 'border-med-olive-ink' },
  terra: { bg: 'bg-med-terra-soft', text: 'text-med-terra-ink', border: 'border-med-terra-ink' },
  plum: { bg: 'bg-med-plum-soft', text: 'text-med-plum-ink', border: 'border-med-plum-ink' },
  pine: { bg: 'bg-med-pine-soft', text: 'text-med-pine-ink', border: 'border-med-pine-ink' },
  rose: { bg: 'bg-med-rose-soft', text: 'text-med-rose-ink', border: 'border-med-rose-ink' },
  cocoa: { bg: 'bg-med-cocoa-soft', text: 'text-med-cocoa-ink', border: 'border-med-cocoa-ink' },
  berry: { bg: 'bg-med-berry-soft', text: 'text-med-berry-ink', border: 'border-med-berry-ink' },
  stone: { bg: 'bg-med-stone-soft', text: 'text-med-stone-ink', border: 'border-med-stone-ink' },
};

/** 한 주에 그릴 최대 막대 줄 수. 넘치면 그 날짜 칸 아래에 '+N'으로 보여요. */
export const MAX_LANES = 4;

/* ── Node 단독 실행용 로컬 날짜·약 키 기본 도우미(records.jsx와 같은 규칙) ── */
const pad = (n) => String(n).padStart(2, '0');
const defaultToKey = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const defaultFromKey = (key) => {
  const [y, m, d] = key.split('-').map(Number);
  return new Date(y, m - 1, d);
};
const defaultShiftDays = (key, n) => {
  const d = defaultFromKey(key);
  d.setDate(d.getDate() + n);
  return defaultToKey(d);
};
const defaultMedKey = (name) => String(name ?? '').split(/[(/]/)[0].replace(/\s/g, '');

function resolveHelpers(helpers = {}) {
  return {
    toKey: helpers.toKey ?? defaultToKey,
    fromKey: helpers.fromKey ?? defaultFromKey,
    shiftDays: helpers.shiftDays ?? defaultShiftDays,
    medKey: helpers.medKey ?? defaultMedKey,
  };
}

/** 막대 표시용 약 이름 — 괄호·슬래시 뒤 포장 표기만 빼고 띄어쓰기는 남겨요. */
export const baseMedName = (name) => String(name ?? '').split(/[(/]/)[0].trim() || String(name ?? '');

/** 연·월 이동(month는 1~12) */
export function shiftMonth(year, month, delta) {
  const total = year * 12 + (month - 1) + delta;
  return { year: Math.floor(total / 12), month: ((total % 12) + 12) % 12 + 1 };
}

/** 해당 연·월에 속하는 모든 날짜 키('YYYY-MM-DD') */
export function monthDayKeys(year, month, helpers) {
  const { toKey, shiftDays } = resolveHelpers(helpers);
  const first = toKey(new Date(year, month - 1, 1));
  const last = toKey(new Date(year, month, 0));
  const days = [];
  for (let cur = first; cur <= last; cur = shiftDays(cur, 1)) {
    days.push(cur);
  }
  return days;
}

/** 일요일 시작 월간 달력 주 배열(4~6주 × 7일) */
export function buildMonthWeeks(year, month, helpers) {
  const { toKey, fromKey, shiftDays } = resolveHelpers(helpers);
  const first = toKey(new Date(year, month - 1, 1));
  const last = toKey(new Date(year, month, 0));
  const start = shiftDays(first, -fromKey(first).getDay());
  const end = shiftDays(last, 6 - fromKey(last).getDay());

  const weeks = [];
  let cur = start;
  while (cur <= end) {
    const week = [];
    for (let i = 0; i < 7; i += 1) {
      week.push(cur);
      cur = shiftDays(cur, 1);
    }
    weeks.push(week);
  }
  return weeks;
}

/* ── 집에서 함께 쓰는 약 ── */
const HOME_MED_COLORS = [
  { soft: 'bg-homemed-orange-soft', icon: 'text-homemed-orange', border: 'border-homemed-orange', circle: 'bg-homemed-orange', ring: 'ring-homemed-orange' },
  { soft: 'bg-homemed-violet-soft', icon: 'text-homemed-violet', border: 'border-homemed-violet', circle: 'bg-homemed-violet', ring: 'ring-homemed-violet' },
  { soft: 'bg-homemed-teal-soft', icon: 'text-homemed-teal', border: 'border-homemed-teal', circle: 'bg-homemed-teal', ring: 'ring-homemed-teal' },
  { soft: 'bg-homemed-raspberry-soft', icon: 'text-homemed-raspberry', border: 'border-homemed-raspberry', circle: 'bg-homemed-raspberry', ring: 'ring-homemed-raspberry' },
  { soft: 'bg-homemed-blue-soft', icon: 'text-homemed-blue', border: 'border-homemed-blue', circle: 'bg-homemed-blue', ring: 'ring-homemed-blue' },
  { soft: 'bg-homemed-mustard-soft', icon: 'text-homemed-mustard', border: 'border-homemed-mustard', circle: 'bg-homemed-mustard', ring: 'ring-homemed-mustard' },
];

const IN_USE = { take: '먹는 중', apply: '바르는 중', use: '사용하는 중' };

function homeMedicationPeriod(start, end, ended, kind, today) {
  const crossesYear = start.slice(0, 4) !== end.slice(0, 4);
  const label = (date) => {
    const [year, month, day] = date.split('-');
    const prefix = crossesYear || year !== today.slice(0, 4) ? `${year}년 ` : '';
    return `${prefix}${Number(month)}월 ${Number(day)}일`;
  };
  if (!ended) return `${label(start)}부터 ${IN_USE[kind]}`;
  if (ended > today) return `${label(start)}부터 ${IN_USE[kind]}, ${label(ended)}까지`;
  if (start === end) return `${label(start)}, 1일`;
  const days = Math.round((defaultFromKey(end) - defaultFromKey(start)) / 86_400_000) + 1;
  return `${label(start)} ~ ${label(end)}, ${days}일`;
}

/** 전체 등록 순으로 색을 먼저 정한 뒤 시작일 순으로 정렬해요. 쓰는 기간은 오늘까지만 잡아요. */
export function buildHomeMedicationSpans(items, today, careKind) {
  return [...(items ?? [])]
    .sort((a, b) => a.home_medication_id - b.home_medication_id)
    .flatMap(({ home_medication_id: id, name, started_on: start, ended_on: ended }, index) => {
      const end = ended && ended < today ? ended : today;
      if (start > end) return [];
      const tone = HOME_MED_COLORS[index % HOME_MED_COLORS.length];
      const kind = careKind({ name });
      const period = homeMedicationPeriod(start, end, ended, kind, today);
      return [{ id, name, start, end, tone, kind, period }];
    })
    .sort((a, b) => a.start.localeCompare(b.start) || a.id - b.id);
}

/** 그 달과 하루라도 겹치는 약만 보여요. 달력 양쪽에 보이는 다른 달 날짜는 빼요. */
export function homeMedicationsInMonth(spans, monthDates) {
  return spans.filter(({ start, end }) => start <= monthDates.at(-1) && end >= monthDates[0]);
}

export function homeMedicationsOn(spans, date) {
  return spans.filter(({ start, end }) => start <= date && date <= end);
}

export function homeMedicationTitle(meds) {
  if (meds.every((med) => med.kind === 'take')) return '집에서 먹는 약';
  if (meds.every((med) => med.kind === 'apply')) return '집에서 바르는 약';
  return '집에서 쓰는 약';
}

const DOC_NAME = { PRESCRIPTION: '처방전', PILL_BAG: '약봉투' };
const AUTO_TITLES = new Set(['처방전 기록', '약봉투 기록', '처방 기록']);
const compareIds = (a, b) => String(a).localeCompare(String(b), 'ko', { numeric: true });

/** 병명이 없으면 일정의 첫 약을 대표로 쓰고, 여러 번 먹는 약은 한 번만 세요. */
function courseName(course, medKey, docName) {
  const title = course.title?.trim();
  if (title && !AUTO_TITLES.has(title)) return title;

  let firstName;
  const keys = new Set();
  for (const slot of course.schedule ?? []) {
    for (const [name] of slot.items ?? []) {
      const key = medKey(name);
      if (!key) continue;
      firstName ??= baseMedName(name);
      keys.add(key);
    }
  }
  if (!firstName) return docName;
  return keys.size > 1 ? `${firstName} 외 ${keys.size - 1}개` : firstName;
}

/** 막대와 팝오버에서 같은 처방 이름을 써요. */
export function courseLabels(course, medKey = defaultMedKey) {
  const docName = DOC_NAME[course.sourceType] ?? '처방';
  const name = courseName(course, medKey, docName);
  const hospital = course.hospital?.trim();
  const label = hospital && hospital !== '병원 이름 없음' ? `${name} · ${hospital}` : name;
  const heading = `${label} · ${docName}`;
  const [, month, day] = course.start.split('-');
  return { label, heading, fullName: `${heading} · ${Number(month)}월 ${Number(day)}일` };
}

/** 그날 머리글이 겹치는 처방에만 시작일을 붙이고, 그래도 같으면 번호를 매겨요. */
export function courseHeadings(courses, medKey = defaultMedKey) {
  const labels = courses.map((course) => courseLabels(course, medKey));
  const counts = new Map();
  for (const { heading } of labels) counts.set(heading, (counts.get(heading) ?? 0) + 1);

  const groups = new Map();
  labels.forEach(({ heading, fullName }, i) => {
    const caption = counts.get(heading) > 1 ? fullName : heading;
    if (!groups.has(caption)) groups.set(caption, []);
    groups.get(caption).push(courses[i].id);
  });
  const headings = new Map();
  for (const [caption, ids] of groups) {
    ids.forEach((id, i) => headings.set(id, ids.length > 1 ? `${caption} (${i + 1})` : caption));
  }
  return headings;
}

/** 아이의 전체 처방을 시작일과 번호 순으로 보며, 기간이 겹치지 않는 색 중 가장 덜 쓴 색을 줘요. */
export function assignCourseColors(courses = [], palette = MED_PALETTE, helpers) {
  const { shiftDays } = resolveHelpers(helpers);
  const ordered = courses
    .filter((course) => course?.start && course.days > 0)
    .sort((a, b) => a.start.localeCompare(b.start) || compareIds(a.id, b.id));
  const usage = Object.fromEntries(palette.map((color) => [color, 0]));
  const lastEnd = {};
  const colorMap = {};

  for (const { id, start, days } of ordered) {
    const available = palette.filter((color) => !lastEnd[color] || lastEnd[color] < start);
    const pool = available.length ? available : palette;
    const chosen = pool.reduce((best, color) => usage[color] < usage[best] ? color : best);
    colorMap[id] = chosen;
    usage[chosen] += 1;
    const end = shiftDays(start, days - 1);
    if (!lastEnd[chosen] || lastEnd[chosen] < end) lastEnd[chosen] = end;
  }
  return colorMap;
}

/**
 * 날짜별 복약 기록에서 같은 처방이 이어지는 날을 막대 하나로 묶어요.
 * 한 주 안에서 같은 막대는 같은 줄을 지키고, maxLanes를 넘기면 해당 날짜 칸의 overflow(+N)에 세요.
 */
export function buildCalendarWeeks({ weeks = [], getDoses, colorMap = {}, maxLanes = MAX_LANES, helpers } = {}) {
  const { shiftDays, medKey } = resolveHelpers(helpers);
  const visibleDates = weeks.flat();
  if (!visibleDates.length) return [];

  const totalDays = visibleDates.length;
  const dosesAt = (date) => getDoses?.(date) ?? [];
  // 보이는 첫날 앞날·마지막날 뒷날도 확인해 달 경계를 넘어 이어지는 막대의 시작/끝을 정확히 표시해요.
  const prevIds = new Set(dosesAt(shiftDays(visibleDates[0], -1)).map((d) => d.course.id));
  const nextIds = new Set(dosesAt(shiftDays(visibleDates[totalDays - 1], 1)).map((d) => d.course.id));

  const dayCourseCounts = [];
  const dayMedCounts = [];
  const lastSpan = new Map();
  const spans = [];
  for (const [i, date] of visibleDates.entries()) {
    // 이름이 같은 약도 처방이 다르면 따로 세요.
    const meds = new Map();
    for (const { course, name } of dosesAt(date)) {
      const { id } = course;
      if (!meds.has(id)) {
        meds.set(id, new Set());
        const previous = lastSpan.get(id);
        if (previous && previous.endIdx === i - 1) {
          previous.endIdx = i;
        } else {
          const { label, fullName } = courseLabels(course, medKey);
          const span = {
            id: `${id}|${i}`,
            courseId: id,
            label,
            fullName,
            color: colorMap[id] ?? MED_PALETTE[0],
            startIdx: i,
            endIdx: i,
          };
          spans.push(span);
          lastSpan.set(id, span);
        }
      }
      const key = medKey(name) || String(name ?? '').trim();
      if (key) meds.get(id).add(key);
    }
    dayCourseCounts.push(meds.size);
    dayMedCounts.push([...meds.values()].reduce((sum, names) => sum + names.size, 0));
  }

  // 주별로 자르고 이어지는 처방은 지난주 줄에 먼저 배치해요.
  const prevWeekLane = new Map();
  return weeks.map((dates, w) => {
    const weekFirst = w * 7;
    const weekLast = weekFirst + 6;
    const raw = [];

    for (const span of spans) {
      if (span.endIdx < weekFirst || span.startIdx > weekLast) continue;
      const startCol = Math.max(0, span.startIdx - weekFirst);
      const endCol = Math.min(6, span.endIdx - weekFirst);
      raw.push({
        key: `${span.id}|w${w}`,
        spanId: span.id,
        courseId: span.courseId,
        label: span.label,
        fullName: span.fullName,
        color: span.color,
        startCol,
        endCol,
        colSpan: endCol - startCol + 1,
        isStart: weekFirst + startCol === span.startIdx && !(span.startIdx === 0 && prevIds.has(span.courseId)),
        isEnd: weekFirst + endCol === span.endIdx && !(span.endIdx === totalDays - 1 && nextIds.has(span.courseId)),
        prevLane: prevWeekLane.has(span.id) ? prevWeekLane.get(span.id) : null,
      });
    }

    raw.sort((a, b) => {
      if (a.startCol !== b.startCol) return a.startCol - b.startCol;
      const aCont = a.prevLane !== null ? 0 : 1;
      const bCont = b.prevLane !== null ? 0 : 1;
      if (aCont !== bCont) return aCont - bCont;
      if (a.prevLane !== null && b.prevLane !== null && a.prevLane !== b.prevLane) {
        return a.prevLane - b.prevLane;
      }
      if (a.colSpan !== b.colSpan) return b.colSpan - a.colSpan;
      return compareIds(a.courseId, b.courseId);
    });

    const laneEnd = Array(maxLanes).fill(-1);
    const placed = [];
    prevWeekLane.clear();

    for (const seg of raw) {
      let lane = seg.prevLane;
      if (lane === null || lane >= maxLanes || laneEnd[lane] >= seg.startCol) {
        lane = laneEnd.findIndex((endCol) => endCol < seg.startCol);
      }
      if (lane === -1) lane = laneEnd.length;
      laneEnd[lane] = seg.endCol;
      prevWeekLane.set(seg.spanId, lane);
      placed.push({ ...seg, lane });
    }

    const segments = placed.filter((s) => s.lane < maxLanes);
    const hidden = placed.filter((s) => s.lane >= maxLanes);
    const overflow = [0, 0, 0, 0, 0, 0, 0];
    for (const seg of hidden) {
      for (let col = seg.startCol; col <= seg.endCol; col += 1) {
        overflow[col] += 1;
      }
    }

    const visibleLaneCount = segments.length ? Math.max(...segments.map((s) => s.lane)) + 1 : 0;
    const hasOverflow = overflow.some((n) => n > 0);
    const courseCounts = dayCourseCounts.slice(weekFirst, weekFirst + 7);
    const medCounts = dayMedCounts.slice(weekFirst, weekFirst + 7);

    return { dates, segments, overflow, visibleLaneCount, hasOverflow, courseCounts, medCounts };
  });
}
