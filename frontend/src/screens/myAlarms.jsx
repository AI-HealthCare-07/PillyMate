import { useState } from 'react';
import { Clock } from 'lucide-react';
import { alarmGroups } from '../components/my/alarmGroups.js';
import { ChildListStatus, ChildPanel, MyCard } from '../components/my/MyRows.jsx';
import { AlarmTimeModal } from '../components/rx/AlarmTimeModal.jsx';
import { Button } from '../components/ui/Button.jsx';
import { AppShell, Body, PageHero } from '../components/ui/layout.jsx';
import { Panel, Switch } from '../components/ui/misc.jsx';
import { PushDeviceSettings } from '../components/ui/PushOptIn.jsx';
import { courseHeadings } from '../data/medicationSpans.js';
import { alarmSlots, dateParts, hhmm, medKey, todayKey, useRecords } from '../state/records.jsx';
import { useSelectedChild } from '../state/selectedChild.jsx';

function AlarmRow({ child, course, heading }) {
  const { isAlarmOn, alarmTimeOf, setAlarm } = useRecords();
  const [editing, setEditing] = useState(false);
  const { visitId, start, schedule } = course;
  const slots = alarmSlots(schedule);
  const on = isAlarmOn(visitId);
  const label = `${child.name} · ${heading}`;
  const canEdit = child.role === 'OWNER';
  const future = start > todayKey() ? dateParts(start) : null;

  return (
    <div className="flex flex-col gap-2 px-4 py-3">
      <h3 className="break-words text-15 font-semibold">{heading}</h3>
      {future && <p className="text-14 text-muted">{future.month}월 {future.day}일부터</p>}
      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1">
          <p className={`text-14 font-medium ${on ? 'text-brand' : 'text-muted'}`}>{on ? '켜짐' : '꺼짐'}</p>
          <p className={`text-14 tabular-nums ${on ? 'text-ink' : 'text-faint'}`}>
            {slots.map((slot) => hhmm(alarmTimeOf(visitId, slot))).join(', ')}
          </p>
        </div>
        {canEdit && (
          <>
            <button
              type="button"
              aria-label={`${label} 알림 시간 설정`}
              onClick={() => setEditing(true)}
              className="inline-flex min-h-11 shrink-0 items-center gap-1 rounded-md px-2 text-14 font-semibold text-brand hover:bg-brand-soft"
            >
              <Clock size={16} aria-hidden />시간
            </button>
            <Switch checked={on} onChange={(next) => setAlarm(visitId, next)} aria-label={`${label} 복약 알림`} />
          </>
        )}
        {!canEdit && <span className="text-12 text-muted">주보호자만 변경 가능</span>}
      </div>
      {canEdit && <AlarmTimeModal open={editing} onClose={() => setEditing(false)} visitId={visitId} slots={slots} title={label} />}
    </div>
  );
}

function AlarmList() {
  const { childList, status } = useSelectedChild();
  const records = useRecords();
  if (status === 'error' || (status !== 'ready' && !childList.length)) {
    return <Panel tone="raised"><ChildListStatus /></Panel>;
  }
  if (records.serverAlarmError) {
    return (
      <Panel tone="raised" className="flex flex-col items-start gap-2 p-4">
        <p role="alert" className="text-15 text-danger">복약 알림을 불러오지 못했어요.</p>
        <Button variant="secondary" className="h-11" onClick={records.reloadServer}>다시 불러오기</Button>
      </Panel>
    );
  }
  // 아이가 없으면 서버 기록 요청 자체가 없어요.
  if (childList.length && !records.serverLoaded) {
    return <p role="status" className="text-15 text-muted">복약 알림을 불러오고 있어요.</p>;
  }

  const groups = alarmGroups(childList, records);
  if (!groups.length) return <Panel tone="raised" className="p-4 text-15 text-muted">먹는 중인 약이 없어요</Panel>;
  return groups.map(({ child, courses }) => {
    const headings = courseHeadings(courses, medKey);
    return (
      <ChildPanel key={child.id} child={child}>
        {courses.map((course) => (
          <AlarmRow key={course.id} child={child} course={course} heading={headings.get(course.id)} />
        ))}
      </ChildPanel>
    );
  });
}

export function MyAlarmsScreen({ back, onTab }) {
  return (
    <AppShell
      tab="my"
      onTab={onTab}
      width="wide"
      scroll="document"
      hero={(
        <PageHero title="복약 알림" onBack={() => back('my')}>
          <p className="max-w-[560px] text-14 text-brand-soft">이 기기에서 알림을 받으려면 MY의 ‘휴대폰으로 복약 알림 받기’도 켜 주세요. 처방별 알림 시각과 켜짐 설정은 주보호자만 바꿀 수 있어요.</p>
        </PageHero>
      )}
    >
      <Body className="!gap-4 !pt-0">
        <MyCard lift title="이 기기 알림"><PushDeviceSettings /></MyCard>
        <AlarmList />
      </Body>
    </AppShell>
  );
}
