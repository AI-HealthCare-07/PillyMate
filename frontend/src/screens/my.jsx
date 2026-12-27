import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Bell, ChevronRight, FileText, LogOut, MessageSquareText, ShieldCheck, UserPlus, UserRound, Users, UserX } from 'lucide-react';
import { fetchMe } from '../api/account.js';
import { signOut } from '../api/authSession.js';
import { fetchCaregivers } from '../api/childShares.js';
import { fetchMedicationRequests } from '../api/medicationRequests.js';
import { useAddChildConsent } from '../components/child/AddChildConsent.jsx';
import { ConsentNotice } from '../components/child/ConsentNotice.jsx';
import { GuardianCodeModal } from '../components/child/GuardianCodeModal.jsx';
import { alarmGroups } from '../components/my/alarmGroups.js';
import { ChildListStatus, MyAction, row } from '../components/my/MyRows.jsx';
import { Button } from '../components/ui/Button.jsx';
import { AppShell, Body, PageHero } from '../components/ui/layout.jsx';
import { Avatar, Panel } from '../components/ui/misc.jsx';
import { Modal } from '../components/ui/Modal.jsx';
import { PushOptIn } from '../components/ui/PushOptIn.jsx';
import { useRecords } from '../state/records.jsx';
import { useSelectedChild } from '../state/selectedChild.jsx';
import { SURVEY_URL } from '../data/survey.js';

const phoneText = (phone) =>
  phone ? phone.replace(/^(01\d)(\d{3,4})(\d{4})$/, '$1-$2-$3') : '등록하지 않았어요';

function ProfileCard({ role }) {
  const [open, setOpen] = useState(false);
  const [me, setMe] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (failed) return;
    let cancelled = false;
    fetchMe().then((data) => {
      if (!cancelled) setMe(data);
    }).catch(() => {
      if (!cancelled) setFailed(true);
    });
    return () => { cancelled = true; };
  }, [failed]);

  const icon = (
    <span className="flex size-12 shrink-0 items-center justify-center rounded-full bg-brand-soft text-brand">
      <UserRound size={24} aria-hidden />
    </span>
  );
  if (!me) {
    return (
      <Panel className="flex items-center gap-4 p-5">
        {icon}
        {failed ? (
          <div className="flex flex-col items-start gap-2">
            <p role="alert" className="text-15 text-danger">내 정보를 불러오지 못했어요</p>
            <Button variant="secondary" className="h-11" onClick={() => setFailed(false)}>다시 불러오기</Button>
          </div>
        ) : <p className="text-15 text-muted">내 정보를 불러오고 있어요.</p>}
      </Panel>
    );
  }

  const joined = new Date(me.created_at).toLocaleDateString('ko-KR', {
    timeZone: 'Asia/Seoul', year: 'numeric', month: 'long', day: 'numeric',
  });
  return (
    <>
      <Panel as="button" type="button" aria-haspopup="dialog" onClick={() => setOpen(true)}
        className="flex w-full items-center gap-4 p-5 text-left hover:bg-paper">
        {icon}
        <span className="min-w-0 flex-1 break-all">
          <span className="flex flex-wrap items-center gap-x-2">
            <span className="text-18 font-bold">{me.name}</span>
            {role && <span className="text-13 font-medium text-muted">{role}</span>}
          </span>
          <span className="text-14 text-muted">{me.email}</span>
        </span>
        <ChevronRight size={18} className="shrink-0 text-faint" aria-hidden />
      </Panel>
      <Modal open={open} onClose={() => setOpen(false)} title="내 정보">
        <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-5 gap-y-4 p-5 text-15">
          <dt className="text-muted">이름</dt><dd className="break-words">{me.name}</dd>
          <dt className="text-muted">이메일</dt><dd className="break-all">{me.email}</dd>
          <dt className="text-muted">전화번호</dt><dd>{phoneText(me.phone_number)}</dd>
          <dt className="text-muted">가입일</dt><dd>{joined}</dd>
        </dl>
      </Modal>
    </>
  );
}

function MySection({ title, children }) {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-17 font-bold">{title}</h2>
      {children}
    </section>
  );
}

function ChildRow({ child, go }) {
  const info = (
    <>
      <Avatar name={child.name} gender={child.gender} size={40} />
      <span className="flex min-w-0 flex-1 flex-col gap-0.5 break-words">
        <span className="text-16 font-semibold">{child.name}</span>
        <span className="text-14 text-muted">{[child.age, child.weight].filter(Boolean).join(' · ')}</span>
        <span className={`text-14 ${child.allergy ? 'text-danger' : 'text-muted'}`}>{child.allergy || '알레르기 없음'}</span>
        <ConsentNotice consent={child.role === 'OWNER' ? child.consent : null} />
      </span>
    </>
  );
  if (child.role === 'OWNER') {
    return <MyAction onClick={() => go('child-edit', { childId: child.id })}>{info}</MyAction>;
  }
  return (
    <div className={row}>
      {info}
      <span className="rounded-pill bg-sunk px-2 py-1 text-13 text-muted">공유받은 아이</span>
    </div>
  );
}

function caregiverSummary(people) {
  if (!people.length) return '아직 없어요';
  const names = people.slice(0, 2).map((person) => person.name).join(' · ');
  return people.length > 2 ? `${people[0].name} 외 ${people.length - 1}명` : names;
}

/** 주보호자인 아이들의 보낸 의뢰서 수. 한 아이라도 못 받으면 틀린 합계 대신 비워요. */
function useRequestSummary(ownerIds) {
  const [result, setResult] = useState({ ownerIds: '', summary: '' });
  useEffect(() => {
    let cancelled = false;
    const limit = 50;
    Promise.all(ownerIds.split(',').map((id) => fetchMedicationRequests(id, { limit })))
      .then((lists) => {
        if (cancelled) return;
        const total = lists.reduce((sum, list) => sum + list.length, 0);
        const more = lists.some((list) => list.length === limit);
        setResult({ ownerIds, summary: total ? `${total}건${more ? ' 이상' : ''}` : '아직 없어요' });
      }).catch(() => {
        // 요약만 비우고, 투약의뢰서 화면은 열 수 있어요.
      });
    return () => { cancelled = true; };
  }, [ownerIds]);
  return result.ownerIds === ownerIds ? result.summary : '';
}

function CareSection({ ownerIds, onShare, onDaycare }) {
  const [people, setPeople] = useState(null);
  const requests = useRequestSummary(ownerIds);
  useEffect(() => {
    let cancelled = false;
    fetchCaregivers().then((data) => {
      if (!cancelled) setPeople(data);
    }).catch(() => {
      // 목록을 못 받아도 함께 돌보기 화면은 열 수 있어요.
    });
    return () => { cancelled = true; };
  }, []);

  return (
    <MySection title="돌봄">
      <Panel className="divide-y divide-line">
        <MyAction icon={Users} onClick={onShare} value={people ? caregiverSummary(people) : ''}>함께 돌보기</MyAction>
        <MyAction icon={FileText} onClick={onDaycare} value={requests}>어린이집 투약의뢰서</MyAction>
      </Panel>
    </MySection>
  );
}

function alarmSummary(childList, records) {
  if (!records.serverLoaded || records.serverAlarmError) return '';
  const courses = alarmGroups(childList, records).flatMap((group) => group.courses);
  if (!courses.length) return '먹는 중인 약 없음';
  const count = courses.filter((course) => records.isAlarmOn(course.visitId)).length;
  return count ? `${count}개 켜짐` : '모두 꺼짐';
}

/** MY — 내 정보, 아이 목록(누르면 정보·동의 편집), 돌봄, 알림, 개인정보, 계정. 아이를 추가·편집·삭제하면 이 화면으로 돌아와요. */
export function MyScreen({ go, onTab }) {
  const { childList, child, selectChild, status, refreshChildren, canAddChild } = useSelectedChild();
  const records = useRecords();
  const addFlow = useAddChildConsent(go);
  const navigate = useNavigate();
  // 아이를 삭제하고 돌아오면 무엇이 바뀌었는지, 만 14세 미만 아이를 등록하고 오면 인증번호 창을 바로 보여 줘요.
  const { state: routeState } = useLocation();
  const [notice, setNotice] = useState('');
  const [confirmId, setConfirmId] = useState(null);
  // 받은 값은 주소 기록에서 지워 새로고침·뒤로 가기 때 다시 뜨지 않게 해요.
  useEffect(() => {
    if (!routeState) return;
    if (routeState.notice) setNotice(routeState.notice);
    if (routeState.confirmChildId) setConfirmId(routeState.confirmChildId);
    navigate('/my', { replace: true, state: null });
  }, [routeState, navigate]);
  const confirming = childList.find((c) => c.id === confirmId && c.consent?.guardian_confirm_required);
  // 들어올 때마다 목록을 다시 받아 동의 상태 딱지를 맞춰요(아이 본인 동의는 다른 기기에서 끝나요).
  useEffect(() => {
    refreshChildren();
  }, [refreshChildren]);
  const loaded = status !== 'error' && childList.length > 0;
  const owned = childList.filter((c) => c.role === 'OWNER');
  const firstOwned = owned[0];
  const role = loaded ? (firstOwned ? '주보호자' : '부보호자') : null;

  // 어린이집 탭은 주보호자만 볼 수 있어서 내가 등록한 아이로 바꿔요.
  const openDaycare = () => {
    if (child?.role !== 'OWNER') selectChild(firstOwned.id);
    navigate('/history?tab=daycare');
  };

  return (
    <AppShell tab="my" onTab={onTab} scroll="document" hero={<PageHero title="MY" />}>
      <Body className="!pt-0">
        <div data-hero-card><ProfileCard role={role} /></div>
        <MySection title="아이">
          {notice && <p role="status" className="rounded-lg bg-brand-soft px-4 py-3 text-15 font-medium text-brand">{notice}</p>}
          <Panel className="divide-y divide-line">
            {(status === 'error' || (status === 'loading' && !childList.length)) && <ChildListStatus />}
            {status === 'ready' && !childList.length && <p className="p-4 text-15 text-muted">등록된 아이가 없어요.</p>}
            {childList.map((c) => <ChildRow key={c.id} child={c} go={go} />)}
            {canAddChild && (
              <MyAction icon={UserPlus} onClick={addFlow.start}>아이 추가하기</MyAction>
            )}
          </Panel>
          {addFlow.modal}
          <GuardianCodeModal
            child={confirming}
            onClose={() => setConfirmId(null)}
            onConfirmed={async (confirmed) => {
              await refreshChildren();
              setConfirmId(null);
              setNotice(`${confirmed.name}의 법정대리인 확인을 마쳤어요. 이제 처방을 올릴 수 있어요.`);
            }}
          />
        </MySection>
        {firstOwned && (
          <CareSection ownerIds={owned.map((c) => c.id).join(',')} onShare={() => go('share')} onDaycare={openDaycare} />
        )}
        <MySection title="알림">
          <PushOptIn />
          {childList.length > 0 && (
            <Panel>
              <MyAction icon={Bell} onClick={() => go('my-alarms')} value={loaded ? alarmSummary(childList, records) : ''}>복약 알림</MyAction>
            </Panel>
          )}
        </MySection>
        <MySection title="개인정보">
          <Panel>
            <MyAction icon={ShieldCheck} onClick={() => go('my-privacy')}>개인정보·동의 내역</MyAction>
          </Panel>
        </MySection>
        {SURVEY_URL && (
          <MySection title="의견">
            <Panel>
              <a href={SURVEY_URL} target="_blank" rel="noopener noreferrer" className={`${row} hover:bg-paper`}>
                <MessageSquareText size={20} strokeWidth={1.75} className="shrink-0 text-brand" aria-hidden />
                <span>의견 보내기 (익명 설문)<span className="sr-only"> (새 창)</span></span>
                <ChevronRight size={18} className="ml-auto shrink-0 text-faint" aria-hidden />
              </a>
            </Panel>
          </MySection>
        )}
        <MySection title="계정">
          <Panel className="divide-y divide-line">
            <MyAction icon={LogOut} onClick={signOut}>로그아웃</MyAction>
            <MyAction icon={UserX} onClick={() => go('withdraw')}>회원 탈퇴</MyAction>
          </Panel>
        </MySection>
      </Body>
    </AppShell>
  );
}
