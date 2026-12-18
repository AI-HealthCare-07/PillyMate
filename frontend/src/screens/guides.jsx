import { useState } from 'react';
import { BookOpen, ChevronRight } from 'lucide-react';
import { AlarmTimeModal } from '../components/rx/AlarmTimeModal.jsx';
import { AlarmBar, Disclaimer, GuideSummary } from '../components/rx/guide.jsx';
import { alarmSlots, hhmm, useRecords } from '../state/records.jsx';
import { PushOptIn } from '../components/ui/PushOptIn.jsx';

/**
 * 가이드 탭 — 저장된 복약 가이드를 카드로 쭉 늘어놓고, 누르면 가이드 화면으로 가요.
 * 상단 칩에서 고른 아이의 가이드만 보여요.
 */
export function GuidesPanel({ child, go }) {
  const { guidesOf, courseStatus, isAlarmOn, setAlarm, alarmTimeOf } = useRecords();
  const [editing, setEditing] = useState(null); // 알림 시간을 바꾸는 가이드
  const list = guidesOf(child.id);

  return (
    <div className="flex min-w-0 flex-1 flex-col gap-5 lg:gap-6">
      {/* 복약 알림을 휴대폰 알림창으로 받기 (웹 푸시). 가이드가 있을 때만 — 알림을 켤 처방이 있어서요. */}
      {list.length > 0 && <PushOptIn />}

      {list.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 rounded-xl border border-line bg-surface px-5 py-12 text-center lg:py-16">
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
        <ul className="flex flex-col gap-3 lg:gap-4">
          {list.map((g) => {
            // 이 처방의 복용 기간으로 판단해요(홈 '오늘 먹을 약'·알림과 같은 기준).
            const { active, ended } = courseStatus(g.visitId, g.date);
            return (
              <li key={g.id}>
                <GuideCard
                  guide={g}
                  child={child}
                  active={active}
                  ended={ended}
                  onOpen={() => go('guide', { guideId: g.id, from: 'guides' })}
                  alarmOn={isAlarmOn(g.visitId)}
                  onAlarmChange={(on) => setAlarm(g.visitId, on)}
                  alarmTimes={alarmSlots(g.schedule).map((slot) => hhmm(alarmTimeOf(g.visitId, slot)))}
                  onEditTimes={() => setEditing(g)}
                />
              </li>
            );
          })}
        </ul>
      )}

      {list.length > 0 && <Disclaimer />}
      <AlarmTimeModal
        open={!!editing}
        onClose={() => setEditing(null)}
        visitId={editing?.visitId}
        slots={editing ? alarmSlots(editing.schedule) : []}
        title={editing ? `${child.name} · ${editing.title}` : ''}
      />
    </div>
  );
}

/** 가이드 카드 — 병명·날짜·병원을 보여 주고, 누르면 가이드 화면으로 가요. */
function GuideCard({ guide: g, child, active, ended, onOpen, alarmOn, onAlarmChange, alarmTimes, onEditTimes }) {
  return (
    <article className="overflow-hidden rounded-xl border border-line bg-surface">
      <h2>
        <button
          type="button"
          onClick={onOpen}
          className="group flex min-h-[72px] w-full flex-col gap-1.5 px-4 py-4 text-left hover:bg-paper sm:flex-row sm:items-center sm:gap-4 lg:px-6 lg:py-5"
        >
          <span className="flex min-w-0 flex-1 items-center gap-3.5 lg:gap-4">
            <GuideSummary guide={g} child={child} active={active} ended={ended} />
          </span>
          {/* 좁은 화면에선 병명 아래에 글자 줄을 맞춰 놓아요(아바타 40px + 간격 14px). */}
          <span className="inline-flex shrink-0 items-center gap-0.5 pl-[54px] text-14 font-semibold text-brand group-hover:underline sm:pl-0">
            가이드 보기<ChevronRight size={16} aria-hidden />
          </span>
        </button>
      </h2>

      {/* 복약 알림 — 가이드를 열지 않아도 켜고 끌 수 있어요. 아직 먹는 중인 처방에만 보여요(끝난 처방은 알릴 약이 없어요). */}
      {alarmTimes.length > 0 && !ended && (
        <AlarmBar on={alarmOn} onChange={onAlarmChange} times={alarmTimes} onEditTimes={onEditTimes} label={`${child.name} ${g.title}`} />
      )}
    </article>
  );
}
