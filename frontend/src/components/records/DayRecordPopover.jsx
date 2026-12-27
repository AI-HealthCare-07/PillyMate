import { useEffect, useId, useState } from 'react';
import { Pill, X } from 'lucide-react';
import { dateParts, groupBySlot, medKey } from '../../state/records.jsx';
import { MED_COLOR_STYLES, MED_PALETTE, courseHeadings, courseLabels } from '../../data/medicationSpans.js';
import { DayDoseNotices, byCourse } from '../../screens/doseSlots.jsx';
import { useDayPopoverPosition } from './useDayPopoverPosition.js';
import { EfficacyBadge } from '../rx/EfficacyBadge.jsx';
import { givenSummary } from '../rx/givenSummary.js';
import { careVerb, dayStatusWords } from '../rx/careVerb.js';

const KST_DATE_FMT = new Intl.DateTimeFormat('en-US', {
  timeZone: 'Asia/Seoul',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

/** 체크 시각(ISO)의 한국 날짜({ key: 'YYYY-MM-DD', month, day }) */
function checkedKstDate(iso) {
  if (!iso) return null;
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return null;
  const parts = Object.fromEntries(KST_DATE_FMT.formatToParts(dt).map((p) => [p.type, p.value]));
  return {
    key: `${parts.year}-${parts.month}-${parts.day}`,
    month: Number(parts.month),
    day: Number(parts.day),
  };
}

/** 체크 시각(ISO) → '오후 5:49' (한국 시간) */
function formatCheckedTime(iso) {
  if (!iso) return '';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return '';
  return dt.toLocaleTimeString('ko-KR', {
    hour: 'numeric',
    minute: '2-digit',
    timeZone: 'Asia/Seoul',
  });
}

/** 체크한 때 — 그날 체크했으면 시각, 다른 날 체크했으면 'M월 D일에 체크' */
function checkedWhen(d, date) {
  const checked = checkedKstDate(d.checkedAt);
  if (!checked) return '';
  return checked.key === date ? formatCheckedTime(d.checkedAt) : `${checked.month}월 ${checked.day}일에 체크`;
}

/** 안 먹인 약의 상태. 먹인 약은 약마다 적지 않고 묶음 아래 한 줄(givenSummary)로 적어요. 말은 약 종류에 맞춰요(바르는 약 '안 발랐어요'). */
function doseStatusInfo(d, { date, today, status }) {
  if (d.given) return null;
  const v = careVerb([d]);
  if (date >= today) {
    // 그날 전체가 '먹일 예정'이면 머리 줄에 이미 나오므로 약마다 되풀이하지 않아요.
    if (status === 'upcoming') return null;
    return { text: `${v.will} 예정`, tone: 'text-muted' };
  }
  if (!d.recorded) return { text: '기록 없음', tone: 'text-faint' };
  return { text: v.notYet.replace('아직 ', ''), tone: 'text-danger' };
}

/** 모바일에서는 고른 날짜 칸 위나 아래에 복약 기록을 띄워요. */
export function DayRecordPopover({ rootRef, cellRefs, cellTopHeight, popoverRef, id, ...record }) {
  const position = useDayPopoverPosition(rootRef, cellRefs, popoverRef, record.date, cellTopHeight);
  const titleId = useId();
  if (!position) return null;
  const { below, offset, maxHeight, width, left, tailLeft } = position;

  return (
    <section
      ref={popoverRef}
      id={id}
      role="dialog"
      aria-modal="false"
      aria-labelledby={titleId}
      className="absolute z-20 flex flex-col rounded-2xl border border-edge/50 bg-surface shadow-popover"
      style={{ left, width, maxHeight, [below ? 'top' : 'bottom']: offset }}
    >
      <span
        aria-hidden
        className={`absolute size-3 -translate-x-1/2 rotate-45 border-edge/50 bg-surface ${
          below ? '-top-px -translate-y-1/2 border-l border-t' : '-bottom-px translate-y-1/2 border-b border-r'
        }`}
        style={{ left: tailLeft - 1 }}
      />
      {/* 팝오버가 페이지 맨 끝이 돼도 아래에 여백이 남게 해요. 모바일은 아래 탭 바 위까지 올릴 수 있어야 해요. */}
      {below && <span aria-hidden className="absolute top-full h-[calc(80px+env(safe-area-inset-bottom))] w-px lg:h-3" />}
      <DayRecordContent {...record} titleId={titleId} maxHeight={maxHeight} />
    </section>
  );
}

// 상단바 56px와 위아래 여백 16px씩을 남겨요.
const panelHeight = () => window.innerHeight - 88;

/** 데스크톱에서는 달을 넘겨도 오른쪽에 고른 날의 기록이 남아요. */
export function DayRecordPanel({ id, ...record }) {
  const titleId = useId();
  const [maxHeight, setMaxHeight] = useState(panelHeight);
  useEffect(() => {
    const resize = () => setMaxHeight(panelHeight());
    window.addEventListener('resize', resize);
    return () => window.removeEventListener('resize', resize);
  }, []);

  return (
    <section
      id={id}
      aria-labelledby={titleId}
      className="sticky top-[72px] flex min-w-0 flex-col rounded-2xl border border-line bg-surface shadow-lift"
      style={{ maxHeight }}
    >
      <DayRecordContent {...record} titleId={titleId} maxHeight={maxHeight} />
    </section>
  );
}

/** 지난 날짜에서만 '기록 고치기'로 먹는 때·처방 묶음 단위 체크를 바꿀 수 있어요. */
function DayRecordContent({ titleId, maxHeight, date, today, doses, homeMeds, status, dotClass, colorMap, onToggleSlot, onClose }) {
  const [editing, setEditing] = useState(false);
  const [busyKey, setBusyKey] = useState(null);

  const isPast = date < today;
  const isToday = date === today;
  const canEdit = isPast && doses.some((d) => !d.given || d.canCancel || d.isSaving);

  // 고칠 약이 없어지면 읽기 모드로 돌려놔요.
  useEffect(() => {
    if (!canEdit) setEditing(false);
  }, [canEdit]);

  const sel = dateParts(date);
  const todayParts = dateParts(today);
  const yearPrefix = sel.year !== todayParts.year ? `${sel.year}년 ` : '';
  const slots = groupBySlot(doses);
  const dayCourses = byCourse(doses).map((group) => group.course);
  const dayMulti = dayCourses.length > 1;
  const headings = dayMulti ? courseHeadings(dayCourses, medKey) : null;

  // 머리의 처방 띠 — 달력 막대처럼 먼저 시작한 처방부터. 이름이 같은 처방끼리는 시작일까지 붙여 구분해요.
  const bands = [...dayCourses]
    .sort((a, b) => a.start.localeCompare(b.start) || String(a.id).localeCompare(String(b.id), 'ko', { numeric: true }))
    .map((course) => ({ course, label: courseLabels(course, medKey).label }))
    .map((band, _, all) => (
      all.filter((x) => x.label === band.label).length > 1 ? { ...band, label: headings.get(band.course.id) } : band
    ));
  const courseList = bands.length > 0 && (
    <ul className="flex flex-col gap-1" aria-label="이 날 먹는 처방">
      {bands.map(({ course, label }) => {
        const tone = MED_COLOR_STYLES[colorMap[course.id]] ?? MED_COLOR_STYLES.olive;
        return (
          <li key={course.id} className={`break-words rounded-[4px] border-l-[3px] border-solid px-2 py-1 text-13 font-semibold ${tone.bg} ${tone.text} ${tone.border}`}>
            {label}
          </li>
        );
      })}
    </ul>
  );
  const bandList = (bands.length > 0 || homeMeds.length > 0) && (
    <div className="flex flex-col gap-2.5">
      {courseList}
      {homeMeds.length > 0 && (
        <ul className="flex flex-wrap gap-1.5" aria-label="이 날 집에서 쓴 약">
          {homeMeds.map(({ id, name, tone }) => (
            <li key={id} className={`flex max-w-full items-center gap-1 rounded-pill px-2.5 py-1 text-13 font-semibold text-ink ${tone.soft}`}>
              <Pill size={14} className={`shrink-0 ${tone.icon}`} aria-hidden />
              <span className="min-w-0 break-words">{name}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
  // 약이 많거나 화면이 낮으면 처방 띠와 집 약 칩도 본문과 함께 스크롤해요.
  const pinBands = bands.length <= 4 && homeMeds.length <= 4 && maxHeight >= 360;

  const handleToggle = async (groupKey, targetDoses, cancel) => {
    if (busyKey) return;
    setBusyKey(groupKey);
    try {
      await onToggleSlot({ doses: targetDoses, done: cancel });
    } finally {
      setBusyKey(null);
    }
  };

  const renderEditAction = (slot, group) => {
    const groupKey = `${slot}|${group.course.id}`;
    const labelPrefix = dayMulti ? `${slot} ${headings.get(group.course.id)}` : slot;
    const busy = busyKey === groupKey;
    const toGive = group.doses.filter((d) => !d.given);
    const toCancel = group.doses.filter((d) => d.given && d.canCancel);
    const actions = [
      { doses: toGive, cancel: false, label: `${careVerb(group.doses).done}로 바꾸기` },
      { doses: toCancel, cancel: true, label: toCancel.length === group.doses.length ? '체크 취소' : '취소 가능한 체크만 취소' },
    ].filter((action) => action.doses.length > 0);
    return (
      <div className="flex flex-wrap justify-end gap-2">
        {actions.map((action) => (
          <button
            key={String(action.cancel)}
            type="button"
            disabled={Boolean(busyKey)}
            onClick={() => handleToggle(groupKey, action.doses, action.cancel)}
            aria-label={`${labelPrefix} ${action.label}`}
            className="relative -my-1 inline-flex h-9 min-w-11 shrink-0 items-center justify-center rounded-pill border border-line bg-surface px-3 text-13 font-semibold text-brand transition-colors before:absolute before:-inset-y-[5px] before:inset-x-0 before:content-[''] hover:bg-brand-soft disabled:opacity-50"
          >
            {busy ? '저장 중…' : action.label}
          </button>
        ))}
      </div>
    );
  };

  const renderMeds = (list) => {
    const given = givenSummary(
      list.filter((d) => d.given).map((d) => ({ at: d.checkedAt, who: d.checkedByLabel, when: checkedWhen(d, date) || undefined })),
      list.length,
      { done: careVerb(list.filter((d) => d.given)).done },
    );
    return (
    <>
    <ul className="flex flex-col gap-2">
      {list.map((d) => {
        const color = colorMap[d.course.id] ?? MED_PALETTE[0];
        const tone = MED_COLOR_STYLES[color] ?? MED_COLOR_STYLES.olive;
        const info = doseStatusInfo(d, { date, today, status });
        return (
          <li key={d.key} className="flex items-start gap-2.5">
            <span
              className={`mt-[3.5px] h-[14px] w-3 shrink-0 rounded-[3px] border-l-[3px] border-solid ${tone.bg} ${tone.border}`}
              aria-hidden
            />
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="flex flex-wrap items-center gap-x-1.5 gap-y-1">
                <span className="min-w-0 break-words text-14 font-medium text-ink">{d.name}</span>
                <EfficacyBadge med={d} />
              </span>
              {info && <span className={`text-12 ${info.tone}`}>{info.text}</span>}
            </div>
            {d.dose && (
              <span className="max-w-[38%] shrink-0 break-words text-right text-13 text-muted">{d.dose}</span>
            )}
          </li>
        );
      })}
    </ul>
    {given && <p className="break-words text-12 text-ok">{given}</p>}
    </>
    );
  };

  // relative — 팝오버 꼬리 안쪽 절반이 목록 글자를 덮지 않게 위에 그려요.
  return (
    <div className="relative flex min-h-0 flex-col overflow-hidden rounded-[inherit]">
      {/* 머리 — 날짜 제목, 그날 상태, 지난 날 '기록 고치기', 닫기 버튼, 그날 먹는 처방 띠 */}
      <div className="flex shrink-0 flex-col gap-2.5 border-b border-line px-4 py-3">
        <div className="flex items-start gap-2">
          <div className="flex min-w-0 flex-1 flex-col gap-0.5 pt-0.5">
            <h3 id={titleId} className="text-16 font-bold text-ink">
              {yearPrefix}{sel.month}월 {sel.day}일 ({sel.weekday}){isToday && ' · 오늘'}
            </h3>
            {status !== 'none' && (
              <p className="flex items-center gap-1.5 text-13 text-muted">
                <span className={`size-2 shrink-0 rounded-full ${dotClass}`} aria-hidden />
                <span>{dayStatusWords(doses)[status]}</span>
              </p>
            )}
          </div>
          <div className="flex shrink-0 items-center gap-1">
            {canEdit && (
              <button
                type="button"
                onClick={() => setEditing((v) => !v)}
                className={`relative inline-flex h-9 min-w-11 shrink-0 items-center justify-center rounded-pill border border-line px-3 text-13 font-semibold text-brand transition-colors before:absolute before:-inset-y-[5px] before:inset-x-0 before:content-[''] ${
                  editing ? 'bg-brand-soft' : 'bg-surface hover:bg-brand-soft'
                }`}
              >
                {editing ? '완료' : '기록 고치기'}
              </button>
            )}
            {onClose && (
              <button
                type="button"
                onClick={onClose}
                aria-label="복약 기록 닫기"
                className="-mr-2 inline-flex size-11 shrink-0 items-center justify-center rounded-md text-muted hover:bg-paper hover:text-ink"
              >
                <X size={20} aria-hidden />
              </button>
            )}
          </div>
        </div>
        {pinBands && bandList}
      </div>

      {/* 본문 — 최대 높이 안에서 안쪽만 스크롤해요 */}
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-3">
        {!pinBands && bandList && <div className="mb-3">{bandList}</div>}
        {doses.length > 0 && (
          <DayDoseNotices doses={doses} className="mb-3 rounded-lg bg-paper px-3 py-2" />
        )}
        {isPast && doses.some((d) => d.given && !d.canCancel && !d.isSaving) && (
          <p className="mb-3 text-13 text-muted">다른 분이 남긴 기록은 여기서 취소할 수 없어요. 주보호자에게 말해 주세요.</p>
        )}
        {doses.length === 0 ? (
          <p className="py-5 text-center text-14 text-muted">
            {homeMeds.length ? '이 날은 처방 약이 없어요.' : '이 날은 먹일 약이 없어요.'}
          </p>
        ) : (
          <ul className="flex flex-col" aria-label="이 날 복약 기록">
            {slots.map((g, idx) => {
              const courses = byCourse(g.doses);
              const slotMulti = courses.length > 1;
              return (
                <li key={g.slot} className={`flex flex-col gap-2.5 ${idx ? 'mt-3 border-t border-line pt-3' : ''}`}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-14 font-bold text-brand">{g.slot}</span>
                    {editing && !slotMulti && renderEditAction(g.slot, courses[0])}
                  </div>

                  {dayMulti ? (
                    <div className="flex flex-col gap-3">
                      {courses.map((c) => {
                        const caption = headings.get(c.course.id);
                        return (
                          <div key={c.course.id} className="flex flex-col gap-2 rounded-xl bg-paper px-3 py-2.5">
                            <div className="flex items-center justify-between gap-2">
                              <span className="min-w-0 flex-1 break-words text-12 font-semibold text-muted">{caption}</span>
                              {editing && slotMulti && renderEditAction(g.slot, c)}
                            </div>
                            {renderMeds(c.doses)}
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    renderMeds(g.doses)
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
