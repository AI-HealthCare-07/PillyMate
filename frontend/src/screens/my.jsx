import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Bell, ChevronRight, FileText, LogOut, MessageSquareText, Plus, ShieldCheck, UserRound, Users, UserX } from 'lucide-react';
import { fetchMe } from '../api/account.js';
import { signOut } from '../api/authSession.js';
import { fetchCaregivers } from '../api/childShares.js';
import { fetchMedicationRequests } from '../api/medicationRequests.js';
import { useAddChildConsent } from '../components/child/AddChildConsent.jsx';
import { ConsentNotice } from '../components/child/ConsentNotice.jsx';
import { GuardianCodeModal } from '../components/child/GuardianCodeModal.jsx';
import { alarmGroups } from '../components/my/alarmGroups.js';
import { dashPhone, ProfileEditForm } from '../components/my/ProfileEditForm.jsx';
import { ChildListStatus, MyAction, MyCard, row } from '../components/my/MyRows.jsx';
import { AppShell, Body, PageHero } from '../components/ui/layout.jsx';
import { Button } from '../components/ui/Button.jsx';
import { Avatar } from '../components/ui/misc.jsx';
import { Modal } from '../components/ui/Modal.jsx';
import { PushSwitchRow } from '../components/ui/PushOptIn.jsx';
import { useRecords } from '../state/records.jsx';
import { useSelectedChild } from '../state/selectedChild.jsx';
import { SURVEY_URL } from '../data/survey.js';

const phoneText = (phone) => dashPhone(phone) || '등록하지 않았어요';

/** 머리 안의 내 정보 막대. 누르면 전화번호와 가입일까지 보고, 이름과 전화번호를 고쳐요. */
function ProfileBar({ role }) {
  const [open, setOpen] = useState(false);
  const [me, setMe] = useState(null);
  const [failed, setFailed] = useState(false);
  const [mode, setMode] = useState('view'); // view | edit | done(고치고 돌아온 뒤)
  const [saving, setSaving] = useState(false);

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

  const bar = 'flex min-h-14 w-full items-center gap-3 rounded-[14px] bg-surface py-[7px] pl-3 pr-3.5 text-left text-ink lg:max-w-[400px]';
  const face = (letter) => (
    <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-brand-soft text-16 font-bold text-brand" aria-hidden>
      {letter ?? <UserRound size={20} />}
    </span>
  );
  if (!me) {
    return (
      <div className={bar}>
        {face()}
        {failed ? (
          <>
            <p role="alert" className="min-w-0 flex-1 text-14 text-danger">내 정보를 불러오지 못했어요</p>
            <button type="button" onClick={() => setFailed(false)} className="min-h-11 shrink-0 px-1 text-13 font-semibold text-brand hover:underline focus-visible:!outline-brand">다시 불러오기</button>
          </>
        ) : <p className="text-14 text-muted">내 정보를 불러오고 있어요.</p>}
      </div>
    );
  }

  const joined = new Date(me.created_at).toLocaleDateString('ko-KR', {
    timeZone: 'Asia/Seoul', year: 'numeric', month: 'long', day: 'numeric',
  });
  return (
    // 창은 올리브 머리의 흰 글자를 물려받지 않게 해요.
    <div className="text-ink">
      <button type="button" aria-haspopup="dialog" onClick={() => { setMode('view'); setOpen(true); }} className={`${bar} hover:bg-paper`}>
        {face([...me.name][0])}
        <span className="flex min-w-0 flex-1 flex-col break-all">
          <span className="flex flex-wrap items-center gap-x-1.5">
            <span className="text-16 font-bold leading-snug">{me.name}</span>
            {role && <span className="rounded-[6px] bg-sunk px-1.5 py-px text-12">{role}</span>}
          </span>
          <span className="text-13 leading-snug text-muted">{me.email}</span>
        </span>
        <ChevronRight size={18} className="shrink-0 text-faint" aria-hidden />
      </button>
      <Modal open={open} onClose={() => setOpen(false)} closeDisabled={saving} keepOnBackdrop={mode === 'edit'} title={mode === 'edit' ? '내 정보 수정' : '내 정보'}>
        {mode === 'edit' ? (
          <ProfileEditForm me={me} saving={saving} setSaving={setSaving} onCancel={() => setMode('done')} onSaved={(saved) => { setMe(saved); setMode('done'); }} />
        ) : (
          <>
            <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-5 gap-y-4 p-5 text-15">
              <dt className="text-muted">이름</dt><dd className="break-words">{me.name}</dd>
              <dt className="text-muted">이메일</dt><dd className="break-all">{me.email}</dd>
              <dt className="text-muted">전화번호</dt><dd>{phoneText(me.phone_number)}</dd>
              <dt className="text-muted">가입일</dt><dd>{joined}</dd>
            </dl>
            <div className="px-5 pb-5">
              {/* 수정 칸에서 돌아오면 초점이 창 밖으로 빠지지 않게 이 버튼으로 돌려놔요. */}
              <Button variant="secondary" className="w-full" autoFocus={mode === 'done'} onClick={() => setMode('edit')}>수정</Button>
            </div>
          </>
        )}
      </Modal>
    </div>
  );
}

function ChildRow({ child, go }) {
  const info = (
    <>
      <Avatar name={child.name} gender={child.gender} size={40} />
      <span className="flex min-w-0 flex-1 flex-col gap-0.5 break-words">
        <span className="text-16 font-semibold">{child.name}</span>
        <span className="text-14 text-muted">{[child.age, child.weight].filter(Boolean).join(', ')}</span>
        {child.allergy ? (
          <span className="mt-0.5 self-start rounded-2xl bg-danger-soft px-2.5 py-0.5 text-13 font-semibold text-danger">
            {/알레르기$/.test(child.allergy) ? child.allergy : `${child.allergy} 알레르기`}
          </span>
        ) : <span className="text-14 text-muted">알레르기 없음</span>}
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
  const names = people.slice(0, 2).map((person) => person.name).join(', ');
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
    <MyCard title="돌봄">
      <MyAction icon={Users} onClick={onShare} value={people ? caregiverSummary(people) : ''}>함께 돌보기</MyAction>
      <MyAction
        icon={FileText}
        onClick={onDaycare}
        value={/건/.test(requests) ? <span className="rounded-pill bg-brand-soft px-2.5 py-[3px] text-13 font-semibold text-brand">{requests}</span> : requests}
      >
        어린이집 투약의뢰서
      </MyAction>
    </MyCard>
  );
}

function alarmSummary(childList, records) {
  if (!records.serverLoaded || records.serverAlarmError) return '';
  const courses = alarmGroups(childList, records).flatMap((group) => group.courses);
  if (!courses.length) return '먹는 중인 약 없음';
  const count = courses.filter((course) => records.isAlarmOn(course.visitId)).length;
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className={`size-2 shrink-0 rounded-full ${count ? 'bg-ok' : 'bg-edge/60'}`} aria-hidden />
      {count ? `${count}개 켜짐` : '모두 꺼짐'}
    </span>
  );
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
    <AppShell tab="my" onTab={onTab} width="wide" scroll="document" hero={<PageHero title="MY"><ProfileBar role={role} /></PageHero>}>
      <Body className="!gap-4 !pt-0">
        <MyCard
          lift
          data-hero-card
          title={<>아이{childList.length > 0 && <span className="font-semibold text-muted">{childList.length}</span>}</>}
        >
          {notice && <p role="status" className="mx-4 mb-3 rounded-lg bg-brand-soft px-3.5 py-2.5 text-15 font-medium text-brand before:!hidden">{notice}</p>}
          {(status === 'error' || (status === 'loading' && !childList.length)) && <ChildListStatus />}
          {status === 'ready' && !childList.length && <p className="p-4 text-15 text-muted">등록된 아이가 없어요.</p>}
          {childList.map((c) => <ChildRow key={c.id} child={c} go={go} />)}
          {canAddChild && (
            <MyAction icon={Plus} onClick={addFlow.start}>아이 추가하기</MyAction>
          )}
        </MyCard>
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
        {firstOwned && (
          <CareSection ownerIds={owned.map((c) => c.id).join(',')} onShare={() => go('share')} onDaycare={openDaycare} />
        )}
        <MyCard title="알림">
          <PushSwitchRow />
          {/* 미리보기와 테스트 알림이 이 화면에 있어서, 아이가 없어도 들어갈 수 있어요. */}
          <MyAction icon={Bell} onClick={() => go('my-alarms')} value={loaded ? alarmSummary(childList, records) : ''}>복약 알림</MyAction>
        </MyCard>
        <MyCard title="설정 및 계정">
          <MyAction icon={ShieldCheck} onClick={() => go('my-privacy')}>개인정보 및 동의 내역</MyAction>
          {SURVEY_URL && (
            <a href={SURVEY_URL} target="_blank" rel="noopener noreferrer" className={`${row} hover:bg-paper`}>
              <MessageSquareText size={20} strokeWidth={1.75} className="shrink-0 text-brand" aria-hidden />
              <span>의견 보내기 (익명 설문)<span className="sr-only"> (새 창)</span></span>
              <ChevronRight size={18} className="ml-auto shrink-0 text-faint" aria-hidden />
            </a>
          )}
          <MyAction icon={LogOut} onClick={signOut}>로그아웃</MyAction>
          <MyAction icon={UserX} onClick={() => go('withdraw')}>회원 탈퇴</MyAction>
        </MyCard>
      </Body>
    </AppShell>
  );
}
