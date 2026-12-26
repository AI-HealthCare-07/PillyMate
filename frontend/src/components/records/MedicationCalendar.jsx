import { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { dateParts, fromKey, groupBySlot, medKey, shiftDays, toKey, useRecords, useToday } from '../../state/records.jsx';
import {
  MED_COLOR_STYLES,
  MED_PALETTE,
  assignCourseColors,
  buildCalendarWeeks,
  buildHomeMedicationSpans,
  buildMonthWeeks,
  homeMedicationsInMonth,
  homeMedicationsOn,
  monthDayKeys,
  shiftMonth,
} from '../../data/medicationSpans.js';
import { useHomeMedications } from '../home/useHomeMedications.js';
import { careKind, careVerb, dayStatusWords } from '../rx/careVerb.js';
import { useIsDesktop } from '../ui/useIsDesktop.js';
import { DayRecordPanel, DayRecordPopover } from './DayRecordPopover.jsx';
import { HomeMedicationBanner, HomeMedicationList } from './HomeMedicationList.jsx';

const WEEK = ['일', '월', '화', '수', '목', '금', '토'];
const DATE_HELPERS = { toKey, fromKey, shiftDays, medKey };

// 날짜 숫자와 상태 점 아래부터 처방 선을 그려요. 마지막 줄 뒤에는 줄 간격을 더하지 않아요.
const MOBILE = { cellTop: 48, laneStep: 21, barHeight: 19, minWeek: 56 };
const DESKTOP = { cellTop: 60, laneStep: 27, barHeight: 23, minWeek: 120 };

/** 하루 상태 — 모두 먹임 / 일부 / 빼먹음 / 앞으로 / 기록 없음 / 없음 */
export function dayStatus(doses, date, today) {
  if (!doses.length) return 'none';
  const n = doses.filter((d) => d.given).length;
  if (n === doses.length) return 'done';
  // 오늘은 하루가 끝나지 않았으니 '빼먹었어요'로 보지 않아요. 일부라도 먹였으면 '일부 먹였어요', 아직 없으면 '먹일 예정'.
  if (date >= today) return n ? 'inprogress' : 'upcoming';
  // 지난날인데 체크도 취소도 한 적이 없으면 못 먹인 게 아니라 '기록 없음'이에요.
  if (!doses.some((d) => d.recorded)) return 'unknown';
  return n ? 'partial' : 'missed';
}

export const DOT = {
  done: 'bg-ok',
  partial: 'bg-warn',
  // 오늘 일부 먹임 — 반만 채운 동그라미(지난 날 '일부 빼먹었어요'와 구분)
  inprogress: 'border-[1.5px] border-brand bg-gradient-to-r from-brand from-50% to-transparent to-50%',
  missed: 'bg-danger',
  upcoming: 'border-[1.5px] border-brand bg-surface',
  unknown: 'bg-edge',
};

const LEGEND_ORDER = ['done', 'partial', 'inprogress', 'missed', 'upcoming', 'unknown'];

/** 범례·날짜 상태 이름 — 이 달 약 종류에 맞춰요(바르는 약만 있으면 '다 발랐어요'). */
function legendOf(meds) {
  const words = dayStatusWords(meds);
  return LEGEND_ORDER.map((k) => [k, k === 'inprogress' ? `${words[k]}(오늘)` : words[k]]);
}

/** 띠는 실제 시작일과 마지막 날에만 둥글게 닫고, 주가 바뀌는 곳에서는 끝까지 이어요. */
function DayNumber({ date, day, inMonth, isToday, on, med }) {
  const first = date === med?.start;
  const last = date === med?.end;
  let color = inMonth ? 'font-medium text-ink' : 'font-medium text-faint';
  if (on) color = 'font-bold text-brand';
  if (med && !inMonth) color = on ? 'font-bold text-ink/75' : 'font-medium text-ink/75';
  if (first || last) color = `${med.tone.circle} font-bold text-on-brand`;
  if (isToday) {
    color = 'bg-ink font-bold text-on-brand';
    if (first && last) color += ` ring-2 ${med.tone.ring}`;
  }

  return (
    <span className="relative flex w-full justify-center">
      {med && !(first && last) && (
        <span
          aria-hidden
          className={`absolute -inset-y-0.5 ${med.tone.soft} ${
            first ? 'left-[calc(50%-18px)] rounded-l-full lg:left-[calc(50%-21px)]' : 'left-0'
          } ${last ? 'right-[calc(50%-18px)] rounded-r-full lg:right-[calc(50%-21px)]' : 'right-0'}`}
        />
      )}
      <span className={`relative flex size-7 items-center justify-center rounded-full text-13 tabular-nums sm:text-14 lg:size-[34px] lg:text-15 ${color}`}>
        {day}
      </span>
    </span>
  );
}

/** 기록 > 복약 탭 — 날짜를 누르면 모바일은 팝오버, 데스크톱은 오른쪽 칸에 그날의 기록을 보여요. */
export function MedicationCalendar({ childId }) {
  const { dosesOn, toggleSlot, coursesOf, syncVersionOf } = useRecords();
  const desktop = useIsDesktop();
  const { cellTop, laneStep, barHeight, minWeek } = desktop ? DESKTOP : MOBILE;
  // 자정이 지나면 '오늘'이 바뀌어요.
  const today = useToday();
  const todayParts = dateParts(today);
  const { items, failed } = useHomeMedications({
    childId, today, version: syncVersionOf(childId).homeMeds, onChange: () => {},
  });
  const homeSpans = useMemo(() => buildHomeMedicationSpans(items, today, careKind), [items, today]);

  const [view, setView] = useState(() => ({ year: todayParts.year, month: todayParts.month }));
  const [homeMedId, setHomeMedId] = useState(null);
  const [picked, setPicked] = useState(null);
  // 두 칸에서 한 칸으로 바뀔 때는 누르지 않은 팝오버가 열리지 않게 해요.
  if (picked && picked.desktop !== desktop) setPicked(null);
  const selected = picked?.date ?? (desktop ? today : null);

  const recordId = useId();
  const calendarRef = useRef(null);
  const rootRef = useRef(null);
  const popoverRef = useRef(null);
  const cellRefs = useRef(new Map());

  // 아이의 전체 일정으로 색을 정해 달을 넘겨도 같은 처방은 같은 색이에요.
  const colorMap = useMemo(
    () => assignCourseColors(coursesOf(childId), MED_PALETTE, DATE_HELPERS),
    [coursesOf, childId],
  );

  const weeks = useMemo(
    () => buildMonthWeeks(view.year, view.month, DATE_HELPERS),
    [view.year, view.month],
  );
  const monthDates = useMemo(
    () => monthDayKeys(view.year, view.month, DATE_HELPERS),
    [view.year, view.month],
  );

  const monthHomeMeds = homeMedicationsInMonth(homeSpans, monthDates);
  // 달을 넘겨도 고른 약은 그대로예요. 쓰지 않은 달에는 위의 이름과 기간만 남아요.
  const highlighted = homeSpans.find((med) => med.id === homeMedId);
  // 다른 보호자가 그 약을 지우면 선택도 지워요.
  if (homeMedId !== null && !highlighted) setHomeMedId(null);

  const selectHomeMed = (id) => {
    if (id === homeMedId) {
      setHomeMedId(null);
      return;
    }
    setHomeMedId(id);
    const calendar = calendarRef.current;
    if (calendar.getBoundingClientRect().top < 56) {
      const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      calendar.scrollIntoView({ block: 'start', behavior: reduce ? 'instant' : 'smooth' });
    }
  };

  // 보이는 날짜별 복약 데이터·상태를 한 번만 계산해 달력·범례·막대에 같이 써요.
  const visibleDoses = new Map();
  const visibleStatus = new Map();
  const presentStatuses = new Set();
  for (const week of weeks) {
    for (const date of week) {
      const doses = dosesOn(childId, date);
      const status = dayStatus(doses, date, today);
      visibleDoses.set(date, doses);
      visibleStatus.set(date, status);
      if (status !== 'none') presentStatuses.add(status);
    }
  }

  const calendarWeeks = buildCalendarWeeks({
    weeks,
    getDoses: (date) => (visibleDoses.has(date) ? visibleDoses.get(date) : dosesOn(childId, date)),
    colorMap,
    helpers: DATE_HELPERS,
  });

  // 이번 달 요약: 오늘까지 먹일 횟수 중 먹인 횟수(먹는 때 단위)
  const monthDoses = monthDates
    .filter((d) => d <= today)
    .flatMap((d) => groupBySlot(visibleDoses.get(d) ?? dosesOn(childId, d)));
  const givenCount = monthDoses.filter((g) => g.done).length;

  const isThisYear = view.year === todayParts.year;
  const isThisMonth = isThisYear && view.month === todayParts.month;
  const monthTitle = isThisYear ? `${view.month}월` : `${view.year}년 ${view.month}월`;
  const monthMeds = monthDates.flatMap((d) => visibleDoses.get(d) ?? dosesOn(childId, d));
  const LEGEND = legendOf(monthMeds);
  const STATUS_LABEL = Object.fromEntries(LEGEND);
  const monthVerb = careVerb(monthMeds);
  const visibleLegend = LEGEND.filter(([k]) => presentStatuses.has(k));

  const hasPrescription = monthMeds.length > 0;

  const moveMonth = (delta) => {
    setView((v) => shiftMonth(v.year, v.month, delta));
    if (!desktop) setPicked(null);
  };
  const goToday = () => {
    setView({ year: todayParts.year, month: todayParts.month });
    setPicked(null);
  };

  // Esc나 X로 닫으면 포커스를 눌렀던 날짜 버튼으로 돌려줘요.
  const closeWithFocus = useCallback(() => {
    const target = cellRefs.current.get(selected);
    setPicked(null);
    target?.focus({ preventScroll: true });
  }, [selected]);

  // 바깥·달력 빈 곳 누르기 및 Esc로 닫기(뒤를 막는 막 없이 누른 요소는 그대로 동작)
  useEffect(() => {
    if (desktop || !selected) return undefined;
    const onPointerDown = (e) => {
      const target = e.target;
      if (popoverRef.current?.contains(target)) return;
      if (target instanceof Element && target.closest('[data-cal-day]')) return;
      setPicked(null);
    };
    const onKeyDown = (e) => {
      if (e.key !== 'Escape') return;
      e.preventDefault();
      closeWithFocus();
    };
    document.addEventListener('pointerdown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [desktop, selected, closeWithFocus]);

  const selectedDoses = selected ? (visibleDoses.get(selected) ?? dosesOn(childId, selected)) : [];
  const selectedStatus = selected ? (visibleStatus.get(selected) ?? dayStatus(selectedDoses, selected, today)) : 'none';

  const record = {
    id: recordId,
    date: selected,
    today,
    doses: selectedDoses,
    homeMeds: selected ? homeMedicationsOn(homeSpans, selected) : [],
    status: selectedStatus,
    dotClass: DOT[selectedStatus] ?? '',
    colorMap,
    onToggleSlot: toggleSlot,
  };

  return (
    <div className="flex w-full min-w-0 flex-1 flex-col gap-x-8 lg:grid lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start xl:grid-cols-[minmax(0,1fr)_400px]">
      <div ref={rootRef} className="relative flex min-w-0 flex-1 flex-col gap-3 lg:gap-4">
        <section
          ref={calendarRef}
          aria-label={`${view.year}년 ${view.month}월 복약 달력`}
          className="flex flex-1 scroll-mt-16 flex-col overflow-hidden rounded-2xl border border-line bg-surface shadow-lift lg:flex-none"
        >
          {/* 달 이동 헤더 */}
          <div className="flex items-center justify-between gap-1 px-2 py-2 sm:px-3 lg:py-3">
            <button
              type="button"
              onClick={() => moveMonth(-1)}
              aria-label="이전 달"
              className="inline-flex size-11 shrink-0 items-center justify-center rounded-md text-muted hover:bg-paper hover:text-ink"
            >
              <ChevronLeft size={20} aria-hidden />
            </button>
            <div className="flex min-w-0 items-center justify-center gap-1">
              <h2 className="text-17 font-bold tabular-nums text-ink sm:text-18 lg:text-22" aria-live="polite">
                {monthTitle}
              </h2>
              {!isThisMonth && (
                <button
                  type="button"
                  onClick={goToday}
                  className="inline-flex h-11 min-w-11 items-center justify-center rounded-md px-2.5 text-13 font-semibold text-brand hover:bg-brand-soft"
                >
                  오늘
                </button>
              )}
            </div>
            <button
              type="button"
              onClick={() => moveMonth(1)}
              aria-label="다음 달"
              className="inline-flex size-11 shrink-0 items-center justify-center rounded-md text-muted hover:bg-paper hover:text-ink"
            >
              <ChevronRight size={20} aria-hidden />
            </button>
          </div>

          {highlighted && <HomeMedicationBanner med={highlighted} onClose={() => setHomeMedId(null)} />}

          {/* 요일 머리 줄 */}
          <div className="grid grid-cols-7 pb-2 text-center lg:pb-3">
            {WEEK.map((w, i) => (
              <span key={w} className={`text-12 font-semibold lg:text-14 ${i === 0 ? 'text-danger' : 'text-muted'}`}>
                {w}
              </span>
            ))}
          </div>

          {/* 주별 날짜 행 + 이어지는 처방 막대 — 화면이 남으면 주마다 같은 높이로 늘어나 아래까지 채워요 */}
          <div className="flex flex-1 flex-col">
            {calendarWeeks.map((week, wIdx) => {
              const barsHeight = week.visibleLaneCount > 0 ? week.visibleLaneCount * laneStep - (laneStep - barHeight) : 0;
              const overflowHeight = week.hasOverflow ? 20 : 0;
              const rowHeight = Math.max(minWeek, cellTop + barsHeight + overflowHeight + 6);

              return (
                <div
                  key={week.dates[0]}
                  data-cal-week={wIdx}
                  className="relative flex flex-1 flex-col border-t border-line"
                  style={{ minHeight: `${rowHeight}px` }}
                >
                  {/* 날짜 버튼 7칸 — 세로선 없이 누르기를 모두 받아요 */}
                  <div className="grid flex-1 grid-cols-7">
                    {week.dates.map((date, col) => {
                      const p = dateParts(date);
                      const inMonth = p.year === view.year && p.month === view.month;
                      const isToday = date === today;
                      const on = date === selected;
                      const med = highlighted && highlighted.start <= date && date <= highlighted.end ? highlighted : null;
                      const status = visibleStatus.get(date) ?? 'none';
                      const courseCount = week.courseCounts[col];
                      const medCount = week.medCounts[col];
                      const statusText = status !== 'none' ? STATUS_LABEL[status] : `${monthVerb.will} 약 없음`;
                      const medText = courseCount > 0 ? `, 처방 ${courseCount}건, 약 ${medCount}개` : '';

                      return (
                        <button
                          key={date}
                          ref={(el) => {
                            if (el) cellRefs.current.set(date, el);
                            else cellRefs.current.delete(date);
                          }}
                          type="button"
                          data-cal-day={date}
                          onClick={() => setPicked(!desktop && on ? null : { date, desktop })}
                          aria-expanded={desktop ? undefined : on}
                          aria-pressed={desktop ? on : undefined}
                          aria-controls={on ? recordId : undefined}
                          aria-label={`${p.month}월 ${p.day}일${isToday ? ', 오늘' : ''}, ${statusText}${medText}${med ? `, ${med.name} 쓴 날` : ''}`}
                          className={`flex min-w-0 flex-col items-center pt-1.5 transition-colors ![scale:none] lg:pt-2 ${
                            on ? 'bg-brand-soft' : 'hover:bg-paper'
                          }`}
                        >
                          <DayNumber date={date} day={p.day} inMonth={inMonth} isToday={isToday} on={on} med={med} />
                          <span
                            className={`mt-1 size-1.5 rounded-full ${DOT[status] ?? 'opacity-0'} ${
                              !inMonth && status !== 'none' ? 'opacity-60' : ''
                            }`}
                            aria-hidden
                          />
                        </button>
                      );
                    })}
                  </div>

                  {/* 장식용 처방 막대 레이어 — pointer-events-none으로 날짜 클릭을 통과시켜요 */}
                  {(week.segments.length > 0 || week.hasOverflow) && (
                    <div
                      className="pointer-events-none absolute inset-x-0"
                      style={{ top: `${cellTop}px` }}
                      aria-hidden="true"
                    >
                      {week.segments.map((seg) => {
                        const tone = MED_COLOR_STYLES[seg.color] ?? MED_COLOR_STYLES.olive;
                        const leftInset = seg.isStart ? 2 : 0;
                        const rightInset = seg.isEnd ? 2 : 0;
                        return (
                          <div
                            key={seg.key}
                            title={seg.fullName}
                            style={{
                              left: `calc(${(seg.startCol / 7) * 100}% + ${leftInset}px)`,
                              width: `calc(${(seg.colSpan / 7) * 100}% - ${leftInset + rightInset}px)`,
                              top: `${seg.lane * laneStep}px`,
                              height: barHeight,
                              lineHeight: `${barHeight}px`,
                            }}
                            className={`absolute truncate text-12 font-semibold lg:text-13 ${tone.bg} ${tone.text} ${
                              seg.isStart ? 'rounded-l-full pl-2' : 'pl-1.5'
                            } ${seg.isEnd ? 'rounded-r-full pr-1.5' : 'pr-1'}`}
                          >
                            {seg.label}
                          </div>
                        );
                      })}

                      {week.hasOverflow && (
                        <div
                          className="absolute inset-x-0 grid grid-cols-7"
                          style={{ top: `${week.visibleLaneCount * laneStep}px` }}
                        >
                          {week.overflow.map((count, col) => (
                            <span key={col} className="truncate px-1 text-center text-12 font-semibold leading-5 text-muted">
                              {count > 0 ? `+${count}` : ''}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* 범례 — 그 달에 실제로 나온 상태만 보여 줘요 */}
          {(visibleLegend.length > 0 || hasPrescription) && (
            <ul className="flex flex-wrap gap-x-4 gap-y-1.5 border-t border-line px-4 py-3">
              {visibleLegend.map(([k, label]) => (
                <li key={k} className="flex items-center gap-1.5 text-12 text-muted">
                  <span className={`size-2 rounded-full ${DOT[k]}`} aria-hidden />
                  {label}
                </li>
              ))}
              {hasPrescription && (
                <li className="flex items-center gap-1.5 text-12 text-muted">
                  <span className="h-2.5 w-5 rounded-full border border-med-olive-ink/50 bg-med-olive-soft" aria-hidden />
                  처방
                </li>
              )}
            </ul>
          )}
        </section>

        {!desktop && selected && (
          <DayRecordPopover
            // 집 약을 받기 전에 연 창은, 받은 뒤 높이에 맞춰 자리를 다시 잡아요(안 그러면 머리가 화면 위로 밀려요).
            key={`${selected}:${items !== null}`}
            {...record}
            rootRef={rootRef}
            cellRefs={cellRefs}
            cellTopHeight={cellTop}
            popoverRef={popoverRef}
            onClose={closeWithFocus}
          />
        )}

        {monthDoses.length > 0 && (
          <p className="px-1 text-14 text-muted lg:rounded-2xl lg:border lg:border-line lg:bg-surface lg:px-5 lg:py-4 lg:shadow-card">
            {isThisMonth ? '이번 달' : '이 달에'} {monthVerb.will} 약 <span className="font-semibold text-ink">{monthDoses.length}번</span> 중{' '}
            <span className="font-semibold text-brand">{givenCount}번</span> {monthVerb.done}.
          </p>
        )}

        {failed && !items ? (
          <p role="status" className="text-14 text-muted">집에서 쓰는 약을 불러오지 못했어요. 잠시 뒤 다시 불러올게요.</p>
        ) : (
          <HomeMedicationList meds={monthHomeMeds} selectedId={homeMedId} onSelect={selectHomeMed} />
        )}
      </div>

      {desktop && <DayRecordPanel key={selected} {...record} />}
    </div>
  );
}
