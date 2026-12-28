import { CircleAlert, CircleCheck } from 'lucide-react';
import { Button } from '../ui/Button.jsx';
import { AppShell, Body, PageHero } from '../ui/layout.jsx';
import { Panel, SlowOnly } from '../ui/misc.jsx';
import { requiredConsents } from '../../data/consents.js';
import { useRecords } from '../../state/records.jsx';
import { useSelectedChild } from '../../state/selectedChild.jsx';

/** 동의가 빠져 처방을 올릴 수 없는 아이인지. 동의 정보가 없으면(예전 서버) 막지 않고 서버가 확인해요. */
export const isConsentBlocked = (child) => Boolean(child?.consent && !child.consent.can_register_prescription);

/** 처방 올리기가 막혔을 때 — 필요한 동의마다 완료 여부를 보여 주고, 주보호자는 동의 관리로 바로 가요. */
export function ConsentRequiredCard({ child, go }) {
  return (
    <Panel role="alert" className="flex flex-col gap-3 p-4">
      <div className="flex flex-col gap-0.5">
        <p className="text-16 font-semibold">동의를 마쳐야 처방을 올릴 수 있어요</p>
        <p className="break-words text-14 text-muted">{child.name}의 아래 두 항목이 모두 끝나야 해요.</p>
      </div>
      <ul className="flex flex-col gap-2">
        {requiredConsents(child.consent).map(({ key, label, done }) => {
          const Icon = done ? CircleCheck : CircleAlert;
          return (
            <li key={key} className="flex items-center gap-2 text-15">
              <Icon size={18} className={`shrink-0 ${done ? 'text-ok' : 'text-danger'}`} aria-hidden />
              <span className="min-w-0 flex-1">{label}</span>
              <span className={`shrink-0 text-14 font-semibold ${done ? 'text-ok' : 'text-danger'}`}>{done ? '완료' : '필요해요'}</span>
            </li>
          );
        })}
      </ul>
      {child.role === 'OWNER'
        ? <Button className="w-full" onClick={() => go('child-edit', { childId: child.id, focus: 'consent' })}>동의하러 가기</Button>
        : <p className="text-14 text-muted">동의는 아이를 등록한 주보호자만 할 수 있어요.</p>}
    </Panel>
  );
}

/**
 * 처방 확인(확정) 화면의 문 — 아직 '확인 전'인 처방은 아이의 동의가 모두 끝나야 열려요.
 * 이미 확정한 처방을 다시 보는 것은 막지 않아요. prescriptionId는 확인 화면이 여는 것과 같은 번호예요.
 */
export function PrescriptionConsentGate({ prescriptionId, go, back, onTab, children }) {
  const { childList, status } = useSelectedChild();
  const { visitsOf, serverLoaded, serverError } = useRecords();
  const child = childList.find((c) => isConsentBlocked(c)
    && visitsOf(c.id).some((v) => v.status && v.prescriptionId === Number(prescriptionId)));
  // 새로고침 직후에는 아이 목록을 받은 뒤에 판단해요. 불러오지 못했으면 확인 화면이 스스로 오류를 보여 줘요.
  // 동의가 빠진 아이가 있을 때만 어느 아이의 처방인지 기록을 기다려요. 없으면 막을 처방도 없어서 바로 열어요
  // (예전에는 모든 아이의 처방·가이드·알림을 다 받을 때까지 '불러오고 있어요'만 보였어요).
  const waiting = !childList.length
    ? status === 'idle' || status === 'loading'
    : childList.some(isConsentBlocked) && !serverLoaded && !serverError;
  if (waiting) {
    return (
      <AppShell tab="upload" onTab={onTab} hero={<PageHero title="처방 내용 확인" onBack={() => back('history')} />}>
        <Body className="!pt-0"><SlowOnly><Panel role="status" className="p-5 text-15 text-muted shadow-lift">처방을 불러오고 있어요.</Panel></SlowOnly></Body>
      </AppShell>
    );
  }
  if (!child) return children;
  return (
    <AppShell tab="upload" onTab={onTab} hero={<PageHero title="처방 내용 확인" onBack={() => back('history')} />}>
      <Body className="!gap-4 !pt-0">
        <ConsentRequiredCard child={child} go={go} />
        <p className="text-14 text-muted">읽은 처방은 기록에 남아 있어요. 동의를 마치고 다시 열어 주세요.</p>
      </Body>
    </AppShell>
  );
}
