import { useEffect, useState } from 'react';
import { Mail } from 'lucide-react';
import { fetchChildConsents } from '../api/childConsents.js';
import { ChildListStatus, ChildPanel, MyAction, MyCard, insetDivider } from '../components/my/MyRows.jsx';
import { Button } from '../components/ui/Button.jsx';
import { AppShell, Body, PageHero } from '../components/ui/layout.jsx';
import { Panel, Tag } from '../components/ui/misc.jsx';
import { PRIVACY_CONTACT_EMAIL, privacyContactText } from '../data/privacy.js';
import { useSelectedChild } from '../state/selectedChild.jsx';

const names = {
  GUARDIAN: '법정대리인 확인 및 자녀 등록 동의',
  PERSONAL: '개인정보 수집·이용',
  HEALTH: '건강정보(민감정보) 처리',
};

const seoulDate = new Intl.DateTimeFormat('ko-KR', { timeZone: 'Asia/Seoul' });
const dateOf = (iso) => seoulDate.format(new Date(iso)).replace(/\s/g, '').replace(/\.$/, '');

function latestRecords(records) {
  const latest = new Map();
  for (const record of records) {
    const key = `${record.item}-${record.subject}`;
    const previous = latest.get(key);
    // 서버는 등록 순서로 보내므로 같은 초에 다시 동의한 경우 뒤쪽 기록이 최신이에요.
    if (!previous || Date.parse(record.agreed_at) >= Date.parse(previous.agreed_at)) {
      latest.set(key, record);
    }
  }
  return [...latest.values()];
}

function ConsentTag({ withdrawn, checkGuardian, confirmed }) {
  if (withdrawn) return <Tag tone="danger">철회함</Tag>;
  if (!checkGuardian) return <Tag tone="ok">동의함</Tag>;
  return confirmed ? <Tag tone="ok">확인함</Tag> : <Tag>확인 필요</Tag>;
}

function ConsentRow({ record, state }) {
  const { item, subject, agreed_at, withdrawn_at, confirmed_at } = record;
  // 만 14세 이상은 이메일 확인 대신 아이 본인 동의가 필요해요.
  const checkGuardian = item === 'GUARDIAN' && (Boolean(confirmed_at) || !state.child_consent_required);
  const name = item === 'GUARDIAN' && !checkGuardian ? '자녀 등록 동의' : names[item];

  return (
    <li className="flex flex-col gap-1 px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-15 font-semibold">{name}</span>
        <ConsentTag withdrawn={withdrawn_at} checkGuardian={checkGuardian} confirmed={confirmed_at} />
      </div>
      <p className="text-14 text-muted">
        {subject === 'CHILD' ? '아이 본인' : '보호자'}, {dateOf(agreed_at)} 동의
        {withdrawn_at ? `, ${dateOf(withdrawn_at)} 철회` : checkGuardian && confirmed_at && `, ${dateOf(confirmed_at)} 확인`}
      </p>
    </li>
  );
}

function ConsentHistory({ childId }) {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (failed) return;
    let cancelled = false;
    fetchChildConsents(childId).then(({ state, records }) => {
      if (!cancelled) setData({ state, records: latestRecords(records) });
    }).catch(() => {
      if (!cancelled) setFailed(true);
    });
    return () => { cancelled = true; };
  }, [childId, failed]);

  if (failed) {
    return (
      <div className="flex flex-col items-start gap-2 p-4">
        <p role="alert" className="text-15 text-danger">동의 기록을 불러오지 못했어요.</p>
        <Button variant="secondary" className="h-11" onClick={() => setFailed(false)}>다시 불러오기</Button>
      </div>
    );
  }
  if (!data) return <p role="status" className="p-4 text-15 text-muted">동의 기록을 불러오고 있어요.</p>;
  if (!data.records.length) return <p className="p-4 text-15 text-muted">남아 있는 동의 기록이 없어요</p>;
  return (
    <ul className={insetDivider}>
      {data.records.map((record) => (
        <ConsentRow key={`${record.item}-${record.subject}`} record={record} state={data.state} />
      ))}
    </ul>
  );
}

export function MyPrivacyScreen({ go, back, onTab }) {
  const { childList, status } = useSelectedChild();
  const owned = childList.filter((child) => child.role === 'OWNER');

  return (
    <AppShell tab="my" onTab={onTab} width="wide" scroll="document" hero={<PageHero title="개인정보 및 동의 내역" onBack={() => back('my')} />}>
      <Body className="!gap-4 !pt-0">
        {status !== 'ready' ? <Panel tone="raised"><ChildListStatus /></Panel> : !owned.length ? (
          <Panel tone="raised" className="p-4 text-15 text-muted">내가 등록한 아이가 없어요</Panel>
        ) : owned.map((child) => (
          <ChildPanel key={child.id} child={child}>
            <ConsentHistory childId={child.id} />
            <MyAction onClick={() => go('child-edit', { childId: child.id, focus: 'consent' })}>동의 관리하기</MyAction>
          </ChildPanel>
        ))}
        <MyCard title="개인정보 문의">
          <div className="px-4 py-3.5">
            <p className="break-words text-14 text-muted">{privacyContactText()}</p>
            {PRIVACY_CONTACT_EMAIL && (
              <a href={`mailto:${PRIVACY_CONTACT_EMAIL}`} className="mt-1 inline-flex min-h-11 items-center gap-2 text-15 font-semibold text-brand hover:underline">
                <Mail size={18} aria-hidden />이메일로 문의하기
              </a>
            )}
          </div>
        </MyCard>
      </Body>
    </AppShell>
  );
}
