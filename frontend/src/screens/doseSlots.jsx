import { useEffect, useId, useRef, useState } from 'react';
import { Check, ChevronDown, Minus } from 'lucide-react';
import { Collapse } from '../components/ui/Collapse.jsx';
import { dateParts, medKey } from '../state/records.jsx';

/**
 * 한 먹는 때(아침 등)의 약 — 홈 '오늘 먹을 약'과 기록 탭 복약 달력이 함께 써요(체크 상태도 같은 데이터).
 *
 *   [아침] (○ 전체 체크) ··········· 처방 2건 · 약 7개 · 1/2 완료  ⌄   ← 머리 줄
 *   [다음 복용]
 *   ── 11월 29일 · 처방전 / QA테스트 · 병원 ············ (○)   ← 처방이 2건 이상이면 처방마다 이름표 + 처방 체크
 *   약 이름 ································ 양
 * - 시간대마다 따로 접고 펼쳐요(여러 개 동시에 펼칠 수 있어요). 접혀 있어도 처방 수·약 수·완료 처방 수·상태가 보여요.
 * - 체크 버튼과 접기 버튼은 따로예요 — 체크를 눌러도 접히거나 펼쳐지지 않아요.
 * - 처방이 1건이면 제목 옆 체크 하나만, 2건 이상이면 제목 옆 '전체 체크' + 처방마다 체크. 약 하나하나의 체크는 없어요.
 * - 서로 다른 처방의 약은 합치거나 숨기지 않아요.
 */

/** 처방별로 묶어요. 순서는 일정에 나온 순서 그대로예요. */
export function byCourse(doses) {
  const groups = new Map();
  for (const d of doses) {
    if (!groups.has(d.course.id)) groups.set(d.course.id, { course: d.course, doses: [] });
    groups.get(d.course.id).doses.push(d);
  }
  return [...groups.values()].map((g) => {
    const given = g.doses.filter((d) => d.given).length;
    return { ...g, given, done: given === g.doses.length };
  });
}

/** 처방 전체 약 목록(이 때의 약만이 아니라) — 점심 약만 같은 다른 처방을 같은 처방으로 보지 않게 해요. */
const allMedKeys = (course) => [...new Set(course.schedule.flatMap((x) => x.items.map(([name]) => medKey(name))))].sort().join(',');
const courseSig = (course) => `${course.start}|${course.hospital}|${allMedKeys(course)}`;

/**
 * 하루 안내(시간대마다 반복하지 않고 하루에 한 번) — 두 가지를 따로 판단해요.
 * 1) 중복 등록 의심: 같은 날·같은 병원·처방 전체 약 목록이 같은 처방이 두 건 이상
 *    (확정 단계 비교 화면이 생기기 전에 등록된 기록일 수 있어요)
 * 2) 같은 약 동시 복용: 그날 복용 기간인 처방 두 건 이상에 같은 이름의 약이 있어요(중복 등록 쌍은 한 건으로 묶은 뒤 비교).
 *    이름만 비교해요 — 성분이 같은지, 같이 먹여도 되는지는 판단하지 않아요(약 정보 담당 협의).
 */
export function DayDoseNotices({ doses, className = '' }) {
  const courses = [...new Map(doses.map((d) => [d.course.id, d.course])).values()];
  if (courses.length < 2) return null;
  const bySig = new Map();
  for (const c of courses) bySig.set(courseSig(c), [...(bySig.get(courseSig(c)) ?? []), c]);
  const dup = [...bySig.values()].some((list) => list.length > 1);
  const unique = new Set([...bySig.values()].map((list) => list[0].id));
  const where = new Map();
  for (const d of doses) {
    if (!unique.has(d.course.id)) continue;
    const k = medKey(d.name);
    if (!where.has(k)) where.set(k, { name: d.name, courses: new Set() });
    where.get(k).courses.add(d.course.id);
  }
  const shared = [...where.values()].filter((v) => v.courses.size > 1).map((v) => v.name);
  if (!dup && !shared.length) return null;
  return (
    <div className={`flex flex-col gap-1 text-13 text-muted ${className}`} role="note">
      {dup && <p>같은 날·같은 병원의 같은 처방이 두 번 등록돼 있을 수 있어요. 건강기록에서 확인해 주세요.</p>}
      {shared.length > 0 && <p>처방 여러 건에 같은 약이 있어요: {shared.join(', ')}. 같은 약을 겹쳐 쓰지 않도록 처방을 확인해 주세요.</p>}
    </div>
  );
}

const DOC_NAME = { PRESCRIPTION: '처방전', PILL_BAG: '약봉투' };
const shortDate = (key) => {
  const p = dateParts(key);
  return `${p.month}월 ${p.day}일`;
};
/** 처방 이름표 글(읽어 주기용) — 처방 날짜 · 병명 · 병원 · 문서 종류 */
const courseLabel = (course) => [shortDate(course.start), course.title, course.hospital, DOC_NAME[course.sourceType]].filter(Boolean).join(' · ');

const stateWord = (g, { future, unrecorded }) =>
  future ? '먹일 예정' : g.done ? '먹였어요' : g.given > 0 ? `${g.doses.length}개 중 ${g.given}개 먹였어요` : unrecorded ? '기록 없음' : '아직 안 먹였어요';

/** 작은 체크 — 동그라미는 18px(전체)·22px(처방), 누르는 영역은 44px 이상이에요. */
function CheckButton({ done, partial, onClick, label, text, size = 18 }) {
  const box = size === 22 ? 'size-[22px]' : 'size-[18px]';
  const icon = size === 22 ? 14 : 12;
  return (
    <button
      type="button"
      aria-pressed={done}
      aria-label={label}
      onClick={onClick}
      className="-my-2.5 inline-flex min-h-11 min-w-11 shrink-0 items-center justify-center gap-1.5 rounded-pill px-2 hover:bg-brand-soft"
    >
      <span
        className={`flex ${box} items-center justify-center rounded-pill border-2 transition-colors ${
          done ? 'border-brand bg-brand text-on-brand' : partial ? 'border-brand bg-surface text-brand' : 'border-edge bg-surface text-transparent'
        }`}
        aria-hidden
      >
        {partial ? <Minus size={icon} strokeWidth={3} /> : <Check size={icon} strokeWidth={3} />}
      </span>
      {text && <span className="text-13 font-semibold text-brand">{text}</span>}
    </button>
  );
}

/**
 * group: groupBySlot 결과 하나 { slot, doses, given, done }
 * onToggle(doses, done): 그 약들을 한 번에 체크·취소 (records.toggleSlot({ doses, done }))
 * renderDoses(doses, { dim }): 약 목록 그리기(화면마다 약 줄 모양이 조금 달라요)
 * defaultOpen: 처음 펼칠지(화면이 정해요 — 다음 복용 때·일부만 먹인 때 등). 아이·날짜가 바뀌면 key로 다시 정해요.
 * label: 때 이름 아래 표시(예: '다음 복용') · future: 아직 안 온 날(체크 불가) · unrecorded: 지난 때인데 기록이 없음
 */
export function SlotDoses({ group: g, onToggle, renderDoses, defaultOpen = true, label = null, future = false, unrecorded = false, rowClass = '', individualOnly = false }) {
  const courses = byCourse(g.doses);
  const multi = courses.length > 1;
  const partial = !g.done && g.given > 0;
  const doneCourses = courses.filter((c) => c.done).length;
  const [open, setOpen] = useState(defaultOpen);
  const bodyId = useId();
  const hovering = useRef(false);
  const pendingClose = useRef(false);
  const wasDone = useRef(g.done);
  const doneNow = useRef(g.done);
  doneNow.current = g.done;

  // 이 때를 모두 먹이면 잠시 뒤 접어요. 보고 있는 중(마우스가 올라가 있음)이면 바로 닫지 않고, 마우스를 떼면 접어요.
  useEffect(() => {
    const becameDone = g.done && !wasDone.current;
    wasDone.current = g.done;
    // 완료를 취소했거나 일부만 먹인 상태가 되면, 마우스를 뗄 때 접기로 한 예약도 지워요(접히지 않게).
    if (!g.done) pendingClose.current = false;
    if (!becameDone || future || individualOnly) return undefined;
    const t = setTimeout(() => {
      if (hovering.current) pendingClose.current = true;
      else setOpen(false);
    }, 1200);
    return () => clearTimeout(t);
  }, [g.done, future, individualOnly]);

  const summary = [
    multi && `처방 ${courses.length}건`,
    `약 ${g.doses.length}개`,
    future ? '예정' : multi ? `${doneCourses}/${courses.length} 완료` : g.done ? '먹였어요' : partial ? '일부' : unrecorded ? '기록 없음' : '안 먹였어요',
  ].filter(Boolean).join(' · ');

  return (
    <div
      className={`flex flex-col ${rowClass}`}
      onPointerEnter={() => { hovering.current = true; }}
      onPointerLeave={() => {
        hovering.current = false;
        if (pendingClose.current) {
          pendingClose.current = false;
          // 그 사이 완료를 취소했으면 접지 않아요.
          setTimeout(() => {
            if (doneNow.current) setOpen(false);
          }, 400);
        }
      }}
    >
      <div className="flex min-h-11 items-center gap-1">
        <span className={`shrink-0 text-15 font-bold ${g.done && !future ? 'text-muted' : 'text-brand'}`}>{g.slot}</span>
        {!future && !individualOnly && (
          <CheckButton
            done={g.done}
            partial={partial}
            text={multi ? '전체 체크' : null}
            onClick={() => onToggle(g.doses, g.done)}
            label={`${g.slot} 약 ${multi ? `처방 ${courses.length}건 ` : ''}${g.doses.length}개${multi ? ' 전체' : ''}, ${stateWord(g, { future, unrecorded })}`}
          />
        )}
        {/* 접기·펼치기 — 체크 버튼과 따로 있는 버튼이에요. */}
        <button
          type="button"
          aria-expanded={open}
          aria-controls={bodyId}
          aria-label={`${g.slot} 약 목록 ${open ? '접기' : '펼치기'}, ${summary}`}
          onClick={() => setOpen((v) => !v)}
          className="-my-1 ml-auto inline-flex min-h-11 min-w-11 items-center justify-end gap-1.5 overflow-hidden rounded-md pl-2 text-right text-13 text-muted hover:text-ink"
        >
          <span className="min-w-0 truncate">{summary}</span>
          <ChevronDown size={18} className={`shrink-0 transition-transform duration-200 ${open ? 'rotate-180' : ''}`} aria-hidden />
        </button>
      </div>
      {label}

      <Collapse open={open} id={bodyId}>
        <div className="pt-2">
          {/* 처방이 여러 건이면 모바일은 1열, 넓은 화면(lg)은 2열로 놓고 3건부터는 다음 줄로 넘어가요. 각 줄 위에 얇은 선으로 나눠요. */}
          {multi ? (
            <ul className="grid grid-cols-1 gap-y-2 lg:grid-cols-2 lg:gap-x-6 lg:gap-y-3">
              {courses.map((c, i) => (
                <li key={c.course.id} className={`flex min-w-0 flex-col gap-1.5 ${i ? 'border-t border-line pt-2' : ''} ${i === 1 ? 'lg:border-t-0 lg:pt-0' : ''}`}>
                  <div className="flex items-center gap-2">
                    <span className={`min-w-0 flex-1 text-12 leading-snug ${c.done && !future ? 'text-faint' : 'text-muted'}`}>
                      <span className="font-semibold">{shortDate(c.course.start)} · {DOC_NAME[c.course.sourceType] ?? '처방'}</span>
                      <span className="block truncate">{[c.course.title, c.course.hospital].filter(Boolean).join(' · ')}</span>
                    </span>
                    {!future && !individualOnly && (
                      <CheckButton
                        size={22}
                        done={c.done}
                        partial={!c.done && c.given > 0}
                        onClick={() => onToggle(c.doses, c.done)}
                        label={`${g.slot} · ${courseLabel(c.course)} 처방 약 ${c.doses.length}개, ${stateWord(c, { future, unrecorded })}`}
                      />
                    )}
                  </div>
                  {renderDoses(c.doses, { dim: c.done && !future })}
                </li>
              ))}
            </ul>
          ) : (
            renderDoses(g.doses, { dim: g.done && !future })
          )}
        </div>
      </Collapse>
    </div>
  );
}

/**
 * 처음에 펼칠 시간대 — 이미 다 먹인 때는 접고, 일부만 먹인 때는 펼쳐요.
 * 오늘: 다음 복용 때(처음으로 다 안 먹인 때) + 일부만 먹인 때 / 지난 날: 일부만 먹인 때, 없으면 처음으로 다 안 먹인 때
 * 앞으로의 날: 첫 시간대
 */
export function defaultOpenSlots(slots, { past = false, future = false } = {}) {
  if (future) return new Set(slots.slice(0, 1).map((g) => g.slot));
  const open = new Set(slots.filter((g) => !g.done && g.given > 0).map((g) => g.slot));
  const firstPending = slots.find((g) => !g.done)?.slot;
  if (firstPending && (!past || open.size === 0)) open.add(firstPending);
  return open;
}

/**
 * 시간대 진행 칸 하나의 채움 비율 — 다 먹였으면 1, 아니면 다 먹인 처방 수 ÷ 처방 수.
 * (완료된 시간대 수·남은 시간대 수는 기존 기준 그대로: 시간대 약을 모두 먹였을 때만 완료)
 */
export const slotFill = (g) => {
  if (g.done) return 1;
  const courses = byCourse(g.doses);
  return courses.filter((c) => c.done).length / courses.length;
};
