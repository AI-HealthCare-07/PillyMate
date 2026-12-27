import { useRef, useState } from 'react';
import { BookOpen, ChevronRight, Trash2 } from 'lucide-react';
import { AlarmTimeModal } from '../components/rx/AlarmTimeModal.jsx';
import { AlarmBar, Disclaimer, GuideSummary } from '../components/rx/guide.jsx';
import { DeletePrescriptionDialog } from '../components/records/DeletePrescriptionDialog.jsx';
import { alarmSlots, dateParts, hhmm, useRecords } from '../state/records.jsx';
import { Pager, pageOf } from '../components/ui/Pager.jsx';
import { PushOptIn } from '../components/ui/PushOptIn.jsx';
import { GuideContent } from './guide.jsx';

/** 최근 날짜부터 정렬된 가이드 → [{ key: '2026-12', label: '2026년 12월', guides }] (달마다 한 묶음) */
export function groupByMonth(guides) {
  const groups = [];
  guides.forEach((g) => {
    const { year, month } = dateParts(g.date);
    const key = `${year}-${String(month).padStart(2, '0')}`;
    if (groups.at(-1)?.key !== key) groups.push({ key, label: `${year}년 ${month}월`, guides: [] });
    groups.at(-1).guides.push(g);
  });
  return groups;
}

/**
 * 가이드 탭 — 저장된 복약 가이드를 달마다 묶어 카드로 늘어놓아요. 데스크톱에선 고른 가이드를 옆에 펼쳐요.
 * 상단 칩에서 고른 아이의 가이드만 보여요.
 * 주보호자는 카드에서 처방 기록을 지울 수 있어요(처방 삭제 API — 가이드·복약 일정·알림도 함께 지워져요).
 */
export function GuidesPanel({ child, go, selectedId, onSelect, page, onPage }) {
  const { guidesOf, visitsOf, courseStatus, isAlarmOn, setAlarm, alarmTimeOf } = useRecords();
  const [editing, setEditing] = useState(null); // 알림 시간을 바꾸는 가이드
  const [deleting, setDeleting] = useState(null); // 지울지 묻는 중인 처방 기록
  const list = guidesOf(child.id);
  const shown = pageOf(list, page);
  const listTop = useRef(null);
  // 한 달이 두 쪽에 나뉘어도 제목 옆에는 그 달의 전체 개수를 적어요.
  const monthTotal = Object.fromEntries(groupByMonth(list).map((group) => [group.key, group.guides.length]));
  // 처음 열거나 고른 가이드가 지워졌을 때는 이 쪽에서 가장 최근 가이드를 보여요.
  const guide = onSelect ? shown.rows.find((g) => g.id === selectedId) ?? shown.rows[0] : null;
  // 처방 삭제는 주보호자만 할 수 있어요(서버도 주보호자만 받아요).
  const canDelete = child.role === 'OWNER';
  const visitOf = (g) => visitsOf(child.id).find((v) => v.id === g.visitId);

  return (
    <>
      <div className={`flex min-w-0 flex-1 flex-col gap-5 lg:gap-4 ${list.length ? '' : 'lg:col-span-2 lg:self-stretch'}`}>
        {/* 복약 알림을 휴대폰 알림창으로 받기 (웹 푸시). 가이드가 있을 때만 — 알림을 켤 처방이 있어서요. */}
        {list.length > 0 && <PushOptIn className="!rounded-2xl shadow-card" />}

        {list.length === 0 ? (
          <div className="flex flex-1 flex-col items-center justify-center gap-3 rounded-2xl border border-line bg-surface px-5 py-12 text-center lg:py-16">
            <span className="flex size-12 items-center justify-center rounded-full bg-brand-soft text-brand">
              <BookOpen size={24} strokeWidth={1.75} aria-hidden />
            </span>
            <p className="text-17 font-semibold">저장된 가이드가 없어요</p>
            <p className="max-w-[320px] text-14 text-muted">처방전을 올리고 약 내용을 확인하면 가이드가 여기에 모여요.</p>
            <button type="button" onClick={() => go('upload')} className="mt-2 inline-flex h-13 items-center rounded-lg bg-brand px-6 text-16 font-semibold text-on-brand hover:bg-brand-hover">
              처방 올리기
            </button>
          </div>
        ) : (
          <div ref={listTop} className="flex scroll-mt-16 flex-col gap-5 lg:gap-4">
            {groupByMonth(shown.rows).map((group) => (
              <section key={group.key} aria-labelledby={`guides-${group.key}`} className="flex flex-col gap-3">
                <h3 id={`guides-${group.key}`} className="text-14 font-semibold text-muted">
                  {group.label} <span className="font-normal">· {monthTotal[group.key]}개</span>
                </h3>
                <ul className="flex flex-col gap-3">
                  {group.guides.map((g) => {
                    // 이 처방의 복용 기간으로 판단해요(홈 '오늘 먹을 약'·알림과 같은 기준).
                    const { active, ended } = courseStatus(g.visitId, g.date);
                    const visit = canDelete ? visitOf(g) : null;
                    return (
                      <li key={g.id}>
                        <GuideCard
                          guide={g}
                          child={child}
                          active={active}
                          ended={ended}
                          selected={guide?.id === g.id}
                          onOpen={() => onSelect ? onSelect(g.id) : go('guide', { guideId: g.id, from: 'guides' })}
                          alarmOn={isAlarmOn(g.visitId)}
                          onAlarmChange={(on) => setAlarm(g.visitId, on)}
                          alarmTimes={alarmSlots(g.schedule).map((slot) => hhmm(alarmTimeOf(g.visitId, slot)))}
                          onEditTimes={() => setEditing(g)}
                          onDelete={visit?.prescriptionId ? () => setDeleting(visit) : null}
                        />
                      </li>
                    );
                  })}
                </ul>
              </section>
            ))}
            <Pager {...shown} onPage={onPage} topRef={listTop} label="가이드" />
          </div>
        )}

        {!onSelect && list.length > 0 && <Disclaimer />}
      </div>
      {guide && <GuideContent key={guide.id} guide={guide} child={child} go={go} embedded />}
      <AlarmTimeModal
        open={!!editing}
        onClose={() => setEditing(null)}
        visitId={editing?.visitId}
        slots={editing ? alarmSlots(editing.schedule) : []}
        title={editing ? `${child.name} · ${editing.title}` : ''}
      />
      <DeletePrescriptionDialog visit={deleting} onClose={() => setDeleting(null)} />
    </>
  );
}

/** 가이드 카드 — 병명·날짜·병원을 보여 주고, 누르면 가이드를 열어요. onDelete가 있으면 아래에 지우기 버튼. */
function GuideCard({ guide: g, child, active, ended, selected, onOpen, alarmOn, onAlarmChange, alarmTimes, onEditTimes, onDelete }) {
  const { month, day } = dateParts(g.date);
  return (
    <article className={`overflow-hidden rounded-2xl border bg-surface shadow-lift ${selected ? 'border-brand ring-1 ring-brand' : 'border-line'}`}>
      <h2>
        <button
          type="button"
          onClick={onOpen}
          aria-current={selected || undefined}
          className="group flex min-h-[72px] w-full flex-col gap-1.5 px-4 py-4 text-left hover:bg-paper sm:flex-row sm:items-center sm:gap-4 lg:flex-col lg:items-start lg:gap-1.5 lg:focus-visible:-outline-offset-4"
        >
          <span className="flex min-w-0 flex-1 items-center gap-3.5 lg:w-full">
            <GuideSummary guide={g} child={child} active={active} ended={ended} />
          </span>
          {/* 좁은 화면에선 병명 아래에 글자 줄을 맞춰 놓아요(아바타 40px + 간격 14px). */}
          <span className="inline-flex shrink-0 items-center gap-0.5 pl-[54px] text-14 font-semibold text-brand group-hover:underline sm:pl-0 lg:pl-[54px]">
            {selected ? '보는 중' : '가이드 보기'}<ChevronRight size={16} aria-hidden />
          </span>
        </button>
      </h2>

      {/* 복약 알림 — 가이드를 열지 않아도 켜고 끌 수 있어요. 아직 먹는 중인 처방에만 보여요(끝난 처방은 알릴 약이 없어요). */}
      {alarmTimes.length > 0 && !ended && (
        <AlarmBar canEdit={child.role === 'OWNER'} on={alarmOn} onChange={onAlarmChange} times={alarmTimes} onEditTimes={onEditTimes} label={`${child.name} ${g.title}`} />
      )}

      {onDelete && (
        <div className="flex justify-end border-t border-line px-3 lg:px-5">
          <button
            type="button"
            onClick={onDelete}
            aria-label={`${month}월 ${day}일 ${g.hospital} ${g.title} 처방 기록 지우기`}
            className="flex min-h-11 items-center gap-1 rounded-md px-1 text-13 font-medium text-muted hover:text-danger"
          >
            <Trash2 size={14} aria-hidden />지우기
          </button>
        </div>
      )}
    </article>
  );
}
