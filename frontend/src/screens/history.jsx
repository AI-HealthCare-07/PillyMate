import { useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ChevronLeft, ChevronRight, Pill, Plus, ScanLine, Trash2 } from 'lucide-react';
import { AlertDialog } from '../components/ui/AlertDialog.jsx';
import { useLastOpen } from '../components/ui/usePresence.js';
import { Button } from '../components/ui/Button.jsx';
import { Field } from '../components/ui/Field.jsx';
import { Panel, Segmented, Switch, Tag } from '../components/ui/misc.jsx';
import { AppShell, Body, Header } from '../components/ui/layout.jsx';
import { GenderMark } from '../components/child/gender.jsx';
import { useSelectedChild } from '../state/selectedChild.jsx';
import { alarmSlots, dateParts, fromKey, groupBySlot, hhmm, shiftDays, todayKey, useRecords, useToday } from '../state/records.jsx';
import { AlarmTimeModal } from '../components/rx/AlarmTimeModal.jsx';
import { forgetPrescriptionDrafts, startGuideFor } from './fe2Draft.js';
import { DayDoseNotices, SlotDoses, defaultOpenSlots } from './doseSlots.jsx';
import { MedicationRequestList } from './medicationRequest.jsx';

/** 그 날짜가 들어 있는 주의 일요일 */
const weekStart = (key) => shiftDays(key, -fromKey(key).getDay());

const TABS = [
  { value: 'meds', label: '복약기록' },
  { value: 'health', label: '건강기록' },
];
// 어린이집 투약(보낸 투약의뢰서)은 주보호자에게만 보여요.
const OWNER_TABS = [...TABS, { value: 'daycare', label: '어린이집 투약' }];

/** S-07 기록 — 고른 아이의 복약기록(달력)과 건강기록(병원 방문 로그)을 탭으로 나눠 보여요. */
export function HistoryScreen({ go, onTab }) {
  const { child } = useSelectedChild();
  // 탭은 주소(?tab=health·?tab=daycare)에 남겨서, 가이드를 보고 뒤로 와도 보던 탭이 그대로 열려요.
  const [params, setParams] = useSearchParams();
  const isOwner = child?.role !== 'CAREGIVER';
  const tabs = isOwner ? OWNER_TABS : TABS;
  // 부보호자가 ?tab=daycare로 들어오면 복약기록을 보여요.
  const asked = params.get('tab');
  const tab = tabs.some((t) => t.value === asked) ? asked : 'meds';
  const setTab = (next) => setParams(next === 'meds' ? {} : { tab: next }, { replace: true });

  return (
    <AppShell tab="history" onTab={onTab} width="wide" header={
        <Header
          title={
            child ? (
              <span className="inline-flex max-w-full items-center gap-1.5 align-middle">
                <span className="truncate">{child.name}의 기록</span>
                <GenderMark gender={child.gender} size={18} />
              </span>
            ) : (
              '기록'
            )
          }
        />
      }>
      <Body className="gap-5 pt-1 lg:gap-8">
        <div className="lg:max-w-[480px]">
          <Segmented label="기록 종류" value={tab} onChange={setTab} options={tabs} />
        </div>
        {/* 아이를 바꾸면 건강기록을 새로 그려요 — 직접 입력하던 병원 기록 폼의 값이 다른 아이에게 넘어가지 않게요. */}
        {child && (tab === 'meds' ? <MedCalendar childId={child.id} /> : tab === 'daycare' ? <MedicationRequestList key={child.id} childId={child.id} /> : <HealthLog key={child.id} childId={child.id} go={go} />)}
      </Body>
    </AppShell>
  );
}

/* ───────────────────────── 복약기록: 달력 ───────────────────────── */

const WEEK = ['일', '월', '화', '수', '목', '금', '토'];

/** 하루 상태 — 모두 먹임 / 일부 / 빼먹음 / 앞으로 / 기록 없음 / 없음 */
function dayStatus(doses, date, today) {
  if (!doses.length) return 'none';
  const n = doses.filter((d) => d.given).length;
  if (n === doses.length) return 'done';
  // 오늘은 하루가 끝나지 않았으니 '빼먹었어요'로 보지 않아요. 일부라도 먹였으면 '일부 먹였어요', 아직 없으면 '먹일 예정'.
  if (date >= today) return n ? 'inprogress' : 'upcoming';
  // 지난날인데 체크도 취소도 한 적이 없으면 못 먹인 게 아니라 '기록 없음'이에요.
  if (!doses.some((d) => d.recorded)) return 'unknown';
  return n ? 'partial' : 'missed';
}

const DOT = {
  done: 'bg-ok',
  partial: 'bg-warn',
  // 오늘 일부 먹임 — 반만 채운 동그라미(지난 날 '일부 빼먹었어요'와 구분)
  inprogress: 'border-[1.5px] border-brand bg-[linear-gradient(90deg,#34482E_50%,transparent_50%)]',
  missed: 'bg-danger',
  upcoming: 'border-[1.5px] border-brand bg-surface',
  unknown: 'bg-edge',
};
const LEGEND = [
  ['done', '다 먹였어요'],
  ['partial', '일부 빼먹었어요'],
  ['inprogress', '일부 먹였어요(오늘)'],
  ['missed', '못 먹였어요'],
  ['upcoming', '먹일 예정'],
  ['unknown', '기록 없음'],
];

const DOC_NAME = { PRESCRIPTION: '처방전', PILL_BAG: '약봉투' };

/** 올린 시각 'YYYY-MM-DDTHH:mm…' → '12월 1일 13:49 올림'. 같은 날·같은 병원 처방을 서로 구분하는 데 써요. */
export function uploadedLabel(iso) {
  const m = String(iso ?? '').match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
  return m ? `${Number(m[2])}월 ${Number(m[3])}일 ${m[4]}:${m[5]} 올림` : '';
}

/** 건강기록 카드 꼬리표 — 확인 전이면 상태, 아니면 어떤 문서로 만든 기록인지 */
const visitTag = (v) => (v.status ? v.status : v.source === 'ocr' ? `${DOC_NAME[v.sourceType] ?? '처방전'} 자동 기록` : '직접 기록');

function MedCalendar({ childId }) {
  const { dosesOn, toggleSlot } = useRecords();
  // 자정이 지나면 '오늘'이 바뀌어요.
  const today = useToday();
  const [selected, setSelected] = useState(today);
  // 한 주(일~토)씩 보여요. 화살표로 넘기면 같은 요일이 선택돼요.
  const thisWeek = weekStart(today);
  const [week, setWeek] = useState(thisWeek);
  const cells = Array.from({ length: 7 }, (_, i) => shiftDays(week, i));
  const move = (delta) => {
    setWeek((w) => shiftDays(w, delta * 7));
    setSelected((d) => shiftDays(d, delta * 7));
  };
  const goToday = () => {
    setWeek(thisWeek);
    setSelected(today);
  };

  // 이번 주 요약: 오늘까지 먹일 횟수 중 먹인 횟수
  // 먹는 때 단위로 세요(아침에 약 3개를 먹어도 1번).
  const weekDoses = cells.filter((d) => d <= today).flatMap((d) => groupBySlot(dosesOn(childId, d)));
  const givenCount = weekDoses.filter((g) => g.done).length;
  const a = dateParts(cells[0]);
  const b = dateParts(cells[6]);
  const range = `${a.month}월 ${a.day}일 – ${b.month === a.month ? '' : `${b.month}월 `}${b.day}일`;
  const yearLabel = b.year !== dateParts(today).year ? `${b.year}년 ` : '';

  const sel = dateParts(selected);
  const selDoses = dosesOn(childId, selected);
  const selSlots = groupBySlot(selDoses);
  const future = selected > today;
  // 처음 펼칠 시간대 — 그날 상태에 맞게(다 먹인 때는 접고, 일부만 먹인 때는 펼쳐요).
  const openSlots = defaultOpenSlots(selSlots, { past: selected < today, future });
  const courseNames = [...new Set(selDoses.map((d) => `${d.course.title}, ${d.course.hospital}`))];

  return (
    <div className="flex flex-col gap-6 lg:grid lg:grid-cols-[minmax(0,420px)_minmax(0,1fr)] lg:items-start lg:gap-x-10">
      <div className="flex flex-col gap-3 lg:sticky lg:top-6">
      <Panel className="flex flex-col gap-2 px-2 pb-4 pt-2 min-[390px]:px-3">
        <div className="flex items-center justify-between gap-1">
          <button type="button" onClick={() => move(-1)} aria-label="이전 주" className="inline-flex size-11 shrink-0 items-center justify-center rounded-md text-muted hover:bg-paper hover:text-ink">
            <ChevronLeft size={20} aria-hidden />
          </button>
          <div className="flex min-w-0 flex-wrap items-center justify-center gap-x-1">
            <h2 className="text-16 font-bold tabular-nums min-[390px]:text-17" aria-live="polite">{yearLabel}{range}</h2>
            {week !== thisWeek && (
              <button type="button" onClick={goToday} className="inline-flex h-11 items-center rounded-md px-2.5 text-13 font-semibold text-brand hover:bg-brand-soft">
                오늘
              </button>
            )}
          </div>
          <button type="button" onClick={() => move(1)} aria-label="다음 주" className="inline-flex size-11 shrink-0 items-center justify-center rounded-md text-muted hover:bg-paper hover:text-ink">
            <ChevronRight size={20} aria-hidden />
          </button>
        </div>

        <div className="grid grid-cols-7 text-center" role="grid" aria-label={`${range} 복약 달력`}>
          {WEEK.map((w, i) => (
            <span key={w} className={`pb-2 text-12 font-semibold ${i === 0 ? 'text-danger' : 'text-muted'}`}>{w}</span>
          ))}
          {cells.map((date) => {
            const status = dayStatus(dosesOn(childId, date), date, today);
            const on = date === selected;
            const isToday = date === today;
            const { month, day } = dateParts(date);
            return (
              <button
                key={date}
                type="button"
                onClick={() => setSelected(date)}
                aria-pressed={on}
                aria-label={`${month}월 ${day}일${isToday ? ', 오늘' : ''}${status !== 'none' ? `, ${LEGEND.find(([k]) => k === status)[1]}` : ''}`}
                className={`flex h-[60px] flex-col items-center justify-center gap-1.5 rounded-lg transition-colors ${on ? 'bg-brand-soft' : 'hover:bg-paper'}`}
              >
                <span
                  className={`flex size-8 items-center justify-center rounded-full text-15 tabular-nums ${
                    isToday ? 'bg-ink font-bold text-on-brand' : on ? 'font-bold text-brand' : 'font-medium'
                  }`}
                >
                  {day}
                </span>
                <span className={`size-1.5 rounded-full ${DOT[status] ?? ''}`} aria-hidden />
              </button>
            );
          })}
        </div>

        <ul className="mt-1 flex flex-wrap gap-x-4 gap-y-1.5 border-t border-line px-2 pt-3">
          {LEGEND.map(([k, label]) => (
            <li key={k} className="flex items-center gap-1.5 text-12 text-muted">
              <span className={`size-2 rounded-full ${DOT[k]}`} aria-hidden />{label}
            </li>
          ))}
        </ul>
      </Panel>

      {weekDoses.length > 0 && (
        <p className="px-1 text-14 text-muted lg:px-0">
          {week === thisWeek ? '이번 주' : '이 주에'} 먹일 약 <span className="font-semibold text-ink">{weekDoses.length}번</span> 중{' '}
          <span className="font-semibold text-brand">{givenCount}번</span> 먹였어요.
        </p>
      )}
      </div>

      <section className="flex flex-col gap-3">
        <div className="flex flex-col gap-0.5 px-1 lg:px-0">
          <h3 className="text-18 font-bold lg:text-22">{sel.month}월 {sel.day}일 ({sel.weekday}){selected === today && ' · 오늘'}</h3>
          {courseNames.length > 0 && <p className="text-13 text-muted">{courseNames.join(' / ')}</p>}
        </div>
        <DayDoseNotices doses={selDoses} className="px-1 lg:px-0" />
        {selDoses.length ? (
          <Panel as="ul" aria-label="이 날 먹일 약">
            {selSlots.map((g, j) => {
              // 지난 때인데 체크 기록이 하나도 없으면 '안 먹였어요' 대신 '기록 없음'으로 읽어 줘요.
              const unrecorded = !future && !g.done && !g.doses.some((d) => d.recorded) && selected < today;
              return (
                <li key={`${childId}|${selected}|${g.slot}`} className={j ? 'border-t border-line' : ''}>
                  <SlotDoses
                    group={g}
                    defaultOpen={openSlots.has(g.slot)}
                    future={future}
                    unrecorded={unrecorded}
                    rowClass="px-4 py-2.5 lg:px-5"
                    onToggle={(ds, done) => toggleSlot({ doses: ds, done })}
                    renderDoses={(ds, { dim }) => (
                      <ul className="flex min-w-0 flex-1 flex-col gap-1.5">
                        {ds.map((d) => (
                          <li key={d.key} className={`flex items-baseline justify-between gap-2 ${!future && (dim || d.given) ? 'text-faint' : ''}`}>
                            <span className="min-w-0 text-15 font-medium">{d.name}</span>
                            <span className={`shrink-0 text-13 ${!future && (dim || d.given) ? '' : 'text-muted'}`}>{d.dose}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  />
                </li>
              );
            })}
          </Panel>
        ) : (
          <Panel className="px-4 py-8 text-center text-15 text-muted">이 날은 먹일 약이 없어요.</Panel>
        )}
        {!future && selDoses.length > 0 && <p className="px-1 text-13 text-muted lg:px-0">먹는 때를 누르면 그때 먹을 약을 한 번에 고쳐요. 처방이 여러 건이면 처방마다 따로 체크할 수 있어요.</p>}
      </section>
    </div>
  );
}

/* ───────────────────────── 건강기록: 병원 방문 로그 ───────────────────────── */

function HealthLog({ childId, go }) {
  const { visitsOf, addVisit, removeVisit } = useRecords();
  const [adding, setAdding] = useState(false);
  // 알림 시각을 바꾸는 처방(건강기록) — 가이드가 없어도 알림을 바꿀 수 있어요.
  const [editingAlarm, setEditingAlarm] = useState(null);
  // 지울지 묻는 중인 서버 처방 기록. 지우면 되돌릴 수 없어서 한 번 더 물어요.
  const [deleting, setDeleting] = useState(null);
  const list = visitsOf(childId);

  return (
    <div className="flex flex-col gap-5 lg:grid lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start lg:gap-x-10">
      <div className="flex flex-col gap-4 lg:sticky lg:top-6 lg:col-start-2 lg:row-start-1">
      <div className="flex items-start gap-3 rounded-xl bg-sunk px-4 py-3.5">
        <ScanLine size={20} strokeWidth={1.75} className="mt-0.5 shrink-0 text-brand" aria-hidden />
        <p className="flex-1 text-14">
          처방 올리기에서 처방전을 확인하면 <span className="font-semibold">병원, 날짜, 병명, 약과 며칠분</span>이 여기에 자동으로 남아요.
        </p>
      </div>
      {adding ? (
        <VisitForm
          onCancel={() => setAdding(false)}
          onSave={(v) => {
            addVisit({ ...v, childId });
            setAdding(false);
          }}
        />
      ) : (
        <div className="flex flex-col gap-1.5">
          <Button variant="secondary" className="w-full gap-1.5" onClick={() => setAdding(true)}>
            <Plus size={18} strokeWidth={2} aria-hidden />직접 기록 남기기
          </Button>
          {/* 직접 기록은 아직 서버에 저장하지 않아요(저장 API 없음). 새로고침하면 사라진다는 걸 미리 알려요. */}
          <p className="text-center text-13 text-muted">직접 남긴 기록은 아직 서버에 저장되지 않아요. 새로고침하거나 다시 로그인하면 사라져요.</p>
        </div>
      )}
      </div>

      <div className="flex min-w-0 flex-col lg:col-start-1 lg:row-start-1">
      {list.length === 0 && !adding && (
        <p className="py-10 text-center text-15 text-muted">아직 남긴 건강기록이 없어요.</p>
      )}

      <ol className="flex flex-col" aria-label="건강기록">
        {list.map((v, i) => {
          const p = dateParts(v.date);
          const newYear = i === 0 || dateParts(list[i - 1].date).year !== p.year;
          return (
            <li key={v.id} className="flex flex-col">
              {newYear && <h3 className={`pb-3 text-14 font-semibold text-muted ${i ? 'pt-3' : ''}`}>{p.year}년</h3>}
              <div className="flex gap-3 lg:gap-4">
                {/* 날짜 + 세로 선 */}
                <div className="flex w-12 shrink-0 flex-col items-center">
                  <span className="text-13 font-semibold text-muted">{p.month}월</span>
                  <span className="text-20 font-bold leading-tight tabular-nums">{p.day}</span>
                  <span className="text-12 text-muted">{p.weekday}</span>
                  {i < list.length - 1 && <span className="mb-1 mt-2 w-px flex-1 bg-line" aria-hidden />}
                </div>
                <Panel className="mb-3 flex min-w-0 flex-1 flex-col gap-3 px-4 py-4 lg:px-5">
                  <div className="flex items-start gap-2">
                    <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                      <p className="break-words text-16 font-semibold">{v.title}</p>
                      <p className="break-words text-14 text-muted">{v.hospital}</p>
                      {v.source === 'ocr' && (v.sourceType || v.uploadedAt) && (
                        <p className="text-13 text-faint">
                          {[v.status ? DOC_NAME[v.sourceType] : null, uploadedLabel(v.uploadedAt)].filter(Boolean).join(' · ')}
                        </p>
                      )}
                    </div>
                    {v.status ? <Tag tone="warn">{visitTag(v)}</Tag> : <Tag tone="faint">{visitTag(v)}</Tag>}
                  </div>
                  {v.meds.length > 0 ? (
                    <ul className="flex flex-wrap gap-1.5" aria-label="처방받은 약">
                      {v.meds.map((m) => (
                        <li key={m.name} className="flex items-center gap-1 rounded-md bg-brand-soft px-2 py-1 text-13 text-ink">
                          <Pill size={13} strokeWidth={2} className="text-brand" aria-hidden />{m.name}
                          {m.days && <span className="text-muted">· {m.days}{/^\d+일$/.test(m.days) ? '분' : ''}</span>}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-13 text-faint">처방받은 약 없음</p>
                  )}
                  {v.note && <p className="text-14 text-muted">{v.note}</p>}
                  {v.prescriptionId && !v.status && <PrescriptionCare visit={v} go={go} onEditTimes={setEditingAlarm} />}
                  <VisitActions
                    visit={v}
                    onConfirm={() => {
                      go('confirm', { prescriptionId: v.prescriptionId });
                    }}
                    onRemove={() => (v.prescriptionId ? setDeleting(v) : removeVisit(v.id))}
                  />
                </Panel>
              </div>
            </li>
          );
        })}
      </ol>
      </div>
      <DeletePrescriptionDialog visit={deleting} onClose={() => setDeleting(null)} />
      <AlarmTimeModal
        open={Boolean(editingAlarm)}
        onClose={() => setEditingAlarm(null)}
        visitId={editingAlarm?.visitId}
        slots={editingAlarm?.slots ?? []}
        title={editingAlarm?.title}
      />
    </div>
  );
}

/**
 * 확정한 서버 처방의 가이드·알림 — 가이드가 있으면 '가이드 보기', 없으면 '가이드 만들기'(실제 처방 번호로 서버 가이드 생성).
 * 복약 알림은 가이드와 상관없이 켜고 끄고 시각을 바꿀 수 있어요(기존 알림 API, 서버 저장). 복용이 끝난 처방은 알림을 숨겨요.
 */
function PrescriptionCare({ visit: v, go, onEditTimes }) {
  const { guidesOf, courseOf, courseStatus, isAlarmOn, setAlarm, alarmTimeOf } = useRecords();
  const guide = guidesOf(v.childId).find((g) => g.visitId === v.id);
  const course = courseOf(v.id);
  const { ended } = courseStatus(v.id, v.date);
  const slots = course ? alarmSlots(course.schedule) : [];
  const on = isAlarmOn(v.id);
  return (
    <div className="flex flex-col gap-2 rounded-lg bg-paper px-3 py-2">
      <div className="flex items-center gap-2">
        <span className="min-w-0 flex-1 text-13 text-muted">{guide ? '복약 가이드가 있어요' : '아직 복약 가이드가 없어요'}</span>
        {guide ? (
          <button type="button" onClick={() => go('guide', { guideId: guide.id })} className="-my-1.5 inline-flex min-h-11 shrink-0 items-center rounded-md px-2 text-14 font-semibold text-brand hover:underline">
            가이드 보기
          </button>
        ) : (
          <button type="button" onClick={() => startGuideFor({ prescriptionId: v.prescriptionId, childId: v.childId }, go)} className="-my-1.5 inline-flex min-h-11 shrink-0 items-center rounded-md px-2 text-14 font-semibold text-terra-ink hover:underline">
            가이드 만들기
          </button>
        )}
      </div>
      {slots.length > 0 && !ended && (
        <div className="flex items-center gap-2 border-t border-line pt-2">
          <span className="min-w-0 flex-1 text-13 text-muted">
            복약 알림 {on ? '켜짐' : '꺼짐'}
            <span className="ml-1 tabular-nums">{slots.map((slot) => hhmm(alarmTimeOf(v.id, slot))).join(' · ')}</span>
          </span>
          <button
            type="button"
            onClick={() => onEditTimes({ visitId: v.id, slots, title: `${v.title} · ${v.hospital}` })}
            className="-my-1.5 inline-flex min-h-11 shrink-0 items-center rounded-md px-2 text-13 font-semibold text-brand hover:underline"
          >
            시간
          </button>
          <Switch checked={on} onChange={(next) => setAlarm(v.id, next)} aria-label={`${v.title} 복약 알림`} />
        </div>
      )}
    </div>
  );
}

/**
 * 건강기록 카드 아래 버튼.
 * - 확인 전 처방: 처방 확인하기 (복약 가이드는 가이드 탭에서 봐요)
 * - 서버에 올린 처방: 지우기 (서버에서 지워요)
 * - 직접 남긴 기록: 지우기 (이번 방문에서만 있는 기록이라 바로 지워요).
 */
function VisitActions({ visit: v, onConfirm, onRemove }) {
  const canConfirm = v.source === 'ocr' && Boolean(v.status);
  const canRemove = Boolean(v.prescriptionId) || v.source === 'manual';
  if (!canConfirm && !canRemove) return null;

  return (
    <div className="-my-2 flex items-center gap-3">
      {canConfirm && (
        <button
          type="button"
          onClick={onConfirm}
          className="-ml-1 flex min-h-11 items-center gap-0.5 rounded-md px-1 text-14 font-semibold text-brand hover:underline"
        >
          처방 확인하기<ChevronRight size={16} aria-hidden />
        </button>
      )}
      {canRemove && (
        <button
          type="button"
          onClick={onRemove}
          aria-label={`${dateParts(v.date).month}월 ${dateParts(v.date).day}일 ${v.hospital} 기록 지우기`}
          className={`flex min-h-11 items-center gap-1 rounded-md px-1 text-13 font-medium text-muted hover:text-danger ${canConfirm ? '-mr-1 ml-auto' : '-ml-1'}`}
        >
          <Trash2 size={14} aria-hidden />지우기
        </button>
      )}
    </div>
  );
}

/** 서버 처방 기록 지우기 확인 — 지우면 약·복약 일정·가이드도 함께 사라지고 되돌릴 수 없어요. */
function DeletePrescriptionDialog({ visit: current, onClose }) {
  const { deletePrescription } = useRecords();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  // 닫힐 때도 다른 다이얼로그처럼 사라지는 움직임을 보이도록, 닫히는 동안 마지막 처방 내용을 그대로 그려요.
  const open = Boolean(current);
  const visit = useLastOpen(open, current);
  // 확인 버튼을 빠르게 두 번 눌러도 삭제 요청은 한 번만 보내요.
  const busyRef = useRef(false);
  if (!visit) return null;

  const { month, day } = dateParts(visit.date);
  const close = () => {
    setError('');
    onClose();
  };
  const confirm = async () => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setError('');
    try {
      await deletePrescription(visit);
      // 서버에서 지운 뒤에만 그 처방의 임시 데이터(확정 전 고친 값, 처방 올리기의 사진 연결·작성 값, 가이드 연결 번호)를 지워요.
      // 실패하면 위에서 오류가 나서 여기까지 오지 않아요(임시 데이터도 그대로).
      forgetPrescriptionDrafts(visit.prescriptionId);
      close();
    } catch (e) {
      setError(e.message || '처방 기록을 지우지 못했어요. 잠시 후 다시 시도해 주세요.');
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };
  // 같은 날·같은 병원 처방이 여러 건이어도 어떤 기록인지 알 수 있게 문서 종류·병명·약 개수·올린 시각을 함께 보여요.
  const which = [
    DOC_NAME[visit.sourceType] ?? '처방',
    visit.title,
    `약 ${visit.meds.length}개`,
    visit.status ? '확인 전' : null,
    uploadedLabel(visit.uploadedAt),
  ].filter(Boolean).join(' · ');

  return (
    <AlertDialog
      open={open}
      title="이 처방 기록을 지울까요?"
      description={`${month}월 ${day}일 ${visit.hospital} — ${which}. 약 목록, 복약 일정과 복약 기록, 알림, 복약 가이드도 함께 지워지고 되돌릴 수 없어요.`}
    >
      {error && <p role="alert" className="text-13 text-danger">{error}</p>}
      <div className="flex flex-col gap-2">
        <button
          type="button"
          onClick={confirm}
          disabled={busy}
          className="inline-flex h-13 w-full items-center justify-center rounded-lg bg-danger px-5 text-16 font-semibold text-white transition-opacity disabled:opacity-60"
        >
          {busy ? '지우는 중…' : '지우기'}
        </button>
        <Button variant="secondary" className="w-full" onClick={close} disabled={busy}>
          취소
        </Button>
      </div>
    </AlertDialog>
  );
}

/** 병원 기록 남기기 — 날짜, 병원, 이유, 처방받은 약(칩으로 하나씩 추가), 메모 */
function VisitForm({ onSave, onCancel }) {
  const [date, setDate] = useState(todayKey());
  const [hospital, setHospital] = useState('');
  const [title, setTitle] = useState('');
  const [note, setNote] = useState('');
  const [meds, setMeds] = useState([]);
  const [med, setMed] = useState('');
  const [error, setError] = useState('');

  const addMed = () => {
    const name = med.trim();
    if (name && !meds.includes(name)) setMeds((prev) => [...prev, name]);
    setMed('');
  };
  const submit = () => {
    if (!hospital.trim() || !title.trim()) {
      setError('병원과 진료 이유를 적어 주세요.');
      return;
    }
    const pending = med.trim();
    onSave({
      date,
      hospital: hospital.trim(),
      title: title.trim(),
      note: note.trim(),
      meds: (pending && !meds.includes(pending) ? [...meds, pending] : meds).map((name) => ({ name })),
    });
  };

  return (
    <Panel className="flex flex-col gap-4 p-4 lg:p-5">
      <div className="flex flex-col gap-0.5">
        <h3 className="text-17 font-bold">직접 기록 남기기</h3>
        <p className="text-13 text-muted">처방전이 없는 진료(예방접종, 검진 등)를 적어 두세요.</p>
      </div>
      <Field label="다녀온 날" type="date" value={date} max={todayKey()} onChange={(e) => setDate(e.target.value)} />
      <Field label="병원" placeholder="예: 튼튼소아청소년과" value={hospital} onChange={(e) => setHospital(e.target.value)} />
      <Field label="진료 이유" placeholder="예: 감기, 예방접종, 정기 검진" value={title} onChange={(e) => setTitle(e.target.value)} />
      <div className="flex flex-col gap-2">
        <label htmlFor="visit-med" className="text-14 font-semibold text-ink">처방받은 약</label>
        {meds.length > 0 && (
          <ul className="flex flex-wrap gap-1.5">
            {meds.map((m) => (
              <li key={m}>
                <button
                  type="button"
                  onClick={() => setMeds((prev) => prev.filter((x) => x !== m))}
                  aria-label={`${m} 빼기`}
                  className="flex min-h-11 items-center gap-1.5 rounded-pill bg-brand-soft px-3.5 text-14 font-medium text-brand hover:bg-brand-soft/70"
                >
                  {m}<span aria-hidden>×</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        <div className="flex gap-2">
          <input
            id="visit-med"
            value={med}
            onChange={(e) => setMed(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); addMed(); }
            }}
            placeholder="약 이름을 적고 추가"
            className="h-13 min-w-0 flex-1 rounded-md border border-edge/50 bg-surface px-4 text-16 placeholder:text-faint hover:border-edge/70 focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand-soft"
          />
          <button type="button" onClick={addMed} disabled={!med.trim()} className="h-13 shrink-0 rounded-md border border-edge/60 bg-surface px-4 text-15 font-semibold hover:bg-paper disabled:cursor-not-allowed disabled:opacity-40">
            추가
          </button>
        </div>
      </div>
      <Field label="메모" multiline placeholder="예: 열 38.5도, 일주일 뒤 다시 오래요" value={note} onChange={(e) => setNote(e.target.value)} />
      {error && <p role="alert" className="text-13 text-danger">{error}</p>}
      <div className="flex gap-2 pt-1">
        <Button variant="secondary" className="flex-1" onClick={onCancel}>취소</Button>
        <Button className="flex-1" onClick={submit}>저장하기</Button>
      </div>
    </Panel>
  );
}
