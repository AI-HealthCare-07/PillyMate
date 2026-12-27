import { useEffect, useState } from 'react';
import { Bell, BellOff, Check, Clock, Pill } from 'lucide-react';
import { Avatar } from './misc.jsx';
import { Popover } from './Popover.jsx';
import { PushOptIn } from './PushOptIn.jsx';
import { useSelectedChild } from '../../state/selectedChild.jsx';
import { NO_ALARM_SLOTS, hhmm, medKey, useRecords, useToday } from '../../state/records.jsx';
import { careKind } from '../rx/careVerb.js';

/** 알림 문구 — 바르는 약(연고·로션 등)만 있으면 '바를', 먹는 약만 있으면 '먹을', 그 밖(안약·주사약 등)이나 섞이면 '챙길'로 말해요. */
export function careWords(allDoses) {
  // 아직 먹이지(바르지) 않은 약 기준으로 정해요. 모두 끝났으면 전체 기준.
  const pending = allDoses.filter((d) => !d.given);
  const doses = pending.length ? pending : allDoses;
  const kinds = new Set(doses.map(careKind));
  if (kinds.size === 1 && kinds.has('apply')) return { title: '바를 시간이에요', done: '발랐어요' };
  if (kinds.has('apply') || kinds.has('use')) return { title: '챙길 시간이에요', done: '챙겼어요' };
  return { title: '먹을 시간이에요', done: '먹였어요' };
}

/**
 * 알림 약 목록 글 — 같은 약이 여러 처방에 있으면 한 번만 쓰고 '처방 n건'을 붙여요(몇 번 먹여야 하는지 헷갈리지 않게).
 * 용량이 비어 있으면 이름만 써요(빈 쉼표가 남지 않게).
 */
export function doseSummary(doses) {
  const byKey = new Map();
  for (const d of doses) {
    const key = medKey(d.name);
    if (!byKey.has(key)) byKey.set(key, { name: d.name, dose: d.dose, visits: new Set() });
    byKey.get(key).visits.add(d.course.visitId);
  }
  return [...byKey.values()]
    .map((m) => [m.name, String(m.dose ?? '').trim()].filter(Boolean).join(' ') + (m.visits.size > 1 ? ` (처방 ${m.visits.size}건에 있음)` : ''))
    .join(', ');
}

/** 1분마다 다시 그려서, 시간이 되면 알림이 저절로 생겨요. */
function useNow() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 60_000);
    return () => clearInterval(t);
  }, []);
  return now;
}

/**
 * 등록된 아이 모두의 오늘 약을 아이·먹는 때별로 묶어요.
 * due: 시간이 지났는데 아직 다 안 먹인 것(알림) / next: 아직 시간이 안 된 가장 가까운 것(예정)
 * byChild: 알림이 있는 아이별 묶음. 지금 보는 아이가 맨 위에 와요.
 */
function useDoseReminders() {
  const now = useNow();
  const { childList, childId } = useSelectedChild();
  const { dosesOn, isAlarmOn, alarmSince, alarmTimeOf } = useRecords();
  // 자정이 지나면 오늘 날짜도 바뀌어요(1분마다 다시 그리는 now와 같은 기준).
  const today = useToday();
  const minutes = now.getHours() * 60 + now.getMinutes();

  const groups = childList.flatMap((child) => {
    // 처방마다 알림 시각을 따로 정할 수 있어서, 아이·먹는 때·시각이 같은 약끼리 묶어요.
    const byTime = new Map();
    // 복약 가이드에서 알림을 끈 처방의 약은 빼요.
    // 자기 전처럼 알림을 보내지 않는 먹는 때도 빼요.
    for (const d of dosesOn(child.id, today).filter((x) => isAlarmOn(x.course.visitId) && !NO_ALARM_SLOTS.includes(x.slot))) {
      const time = alarmTimeOf(d.course.visitId, d.slot);
      const slotAt = new Date(now.getFullYear(), now.getMonth(), now.getDate(), time[0], time[1]).getTime();
      // 알림을 켠(또는 가이드를 만든) 뒤에 오는 시각만 알려요.
      const since = alarmSince(d.course.visitId);
      if (since != null && slotAt < since) continue;
      const key = `${d.slot}|${hhmm(time)}`;
      if (!byTime.has(key)) byTime.set(key, { id: `${child.id}|${key}`, child, slot: d.slot, time, at: time[0] * 60 + time[1], doses: [] });
      byTime.get(key).doses.push(d);
    }
    return [...byTime.values()];
  });
  const pending = groups.filter((g) => g.doses.some((d) => !d.given));
  const due = pending.filter((g) => g.at <= minutes).sort((a, b) => b.at - a.at);
  const next = pending.filter((g) => g.at > minutes).sort((a, b) => a.at - b.at)[0] ?? null;
  const byChild = childList
    .map((child) => ({ child, items: due.filter((g) => g.child.id === child.id) }))
    .filter((c) => c.items.length)
    .sort((a, b) => (a.child.id === childId ? -1 : b.child.id === childId ? 1 : 0));
  return { due, next, byChild };
}

/** 상단 바 알림 버튼 — 아이 모두의 약 먹일 시간 알림 수를 빨간 배지로 보여 줘요. */
export function NotificationMenu({ onNavigate, tone = 'paper' }) {
  const brand = tone === 'brand';
  const { due, next, byChild } = useDoseReminders();
  const { selectChild } = useSelectedChild();
  const { toggleDose } = useRecords();
  const count = due.length;

  // 알림을 누르면 그 아이로 바꾸고 홈(오늘 먹을 약)으로 가요.
  const open = (g, close) => {
    selectChild(g.child.id);
    close();
    onNavigate?.('home');
  };
  const markGiven = (g) => g.doses.filter((d) => !d.given).forEach(toggleDose);

  return (
    <Popover
      label="알림"
      className="w-[340px]"
      trigger={({ open: isOpen, toggle, props }) => (
        <button
          type="button"
          onClick={toggle}
          aria-label={count ? `알림 ${count}개` : '알림'}
          className={`relative inline-flex size-11 items-center justify-center rounded-full transition-colors ${isOpen ? 'bg-brand-soft text-brand' : brand ? 'text-on-brand hover:bg-on-brand/10' : 'text-ink hover:bg-sunk'}`}
          {...props}
        >
          <Bell size={22} strokeWidth={1.75} aria-hidden />
          {count > 0 && (
            <span className={`absolute right-0.5 top-0.5 flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-danger px-1 text-[11px] font-bold leading-none text-on-brand ring-2 ${brand ? 'ring-brand' : 'ring-surface'}`}>
              {count}
            </span>
          )}
        </button>
      )}
    >
      {({ close }) => (
        <div className="flex max-h-[min(70vh,520px)] flex-col">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <h2 className="text-16 font-bold">알림</h2>
            {count > 0 && <span className="text-13 font-semibold text-danger">확인할 알림 {count}개</span>}
          </div>
          <div className="flex flex-col overflow-y-auto p-2">
            {/* 사이트를 닫아도 알림창으로 받게 하는 설정 (웹 푸시). 켜져 있으면 짧게 상태만 보여요. */}
            <PushOptIn compact className="mb-2" />
            {due.length === 0 && (
              <div className="flex flex-col items-center gap-2 px-4 py-6 text-center">
                <BellOff size={26} strokeWidth={1.5} className="text-faint" aria-hidden />
                <p className="text-15 font-semibold">지금 먹일 약이 없어요</p>
                <p className="text-13 text-muted">아이들 약 먹을 시간이 되면 여기에서 알려 드려요.</p>
              </div>
            )}
            {byChild.map(({ child, items }) => (
              <section key={child.id} aria-label={`${child.name} 알림`} className="flex flex-col gap-1 pb-2">
                <h3 className="flex items-center gap-2 px-2 pb-1 pt-2 text-14 font-semibold">
                  <Avatar name={child.name} gender={child.gender} size={24} />
                  {child.name}
                  <span className="text-13 font-medium text-danger">{items.length}개</span>
                </h3>
                <ul className="flex flex-col gap-1">
                  {items.map((g) => (
                    <li key={g.id} className="flex gap-3 rounded-lg bg-mark-soft p-3">
                      <span className="mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-full bg-mark text-mark-ink">
                        <Pill size={18} strokeWidth={2} aria-hidden />
                      </span>
                      <div className="flex min-w-0 flex-1 flex-col gap-2">
                        <button type="button" onClick={() => open(g, close)} className="flex flex-col gap-0.5 text-left">
                          <span className="flex items-center justify-between gap-2">
                            <span className="text-15 font-bold">{g.slot} 약 {careWords(g.doses).title}</span>
                            <span className="shrink-0 text-12 text-muted">{hhmm(g.time)}</span>
                          </span>
                          <span className="text-13 text-muted">
                            {doseSummary(g.doses.filter((d) => !d.given))}
                          </span>
                        </button>
                        <button
                          type="button"
                          onClick={() => markGiven(g)}
                          aria-label={`${child.name} ${g.slot} 약 ${careWords(g.doses).done}`}
                          className="inline-flex min-h-11 items-center gap-1 self-start rounded-md bg-brand px-3.5 py-2 text-14 font-semibold text-on-brand hover:bg-brand-hover"
                        >
                          <Check size={15} strokeWidth={2.5} aria-hidden />{careWords(g.doses).done}
                        </button>
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
            {next && (
              <div className="mt-1 flex items-center gap-3 rounded-lg px-3 py-3 text-14">
                <Clock size={18} strokeWidth={1.75} className="shrink-0 text-faint" aria-hidden />
                <span className="flex-1 text-muted">
                  다음 알림 <span className="font-semibold text-ink">{hhmm(next.time)}</span> · {next.child.name} {next.slot} 약
                </span>
              </div>
            )}
          </div>
        </div>
      )}
    </Popover>
  );
}
