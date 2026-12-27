import { useEffect, useRef, useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { AlertTriangle } from 'lucide-react';
import { Button } from '../components/ui/Button.jsx';
import { AppShell, Header } from '../components/ui/layout.jsx';
import { PushPrimer } from '../components/ui/PushPrimer.jsx';
import { AlarmTimeModal } from '../components/rx/AlarmTimeModal.jsx';
import {
  AgeNotes, AlarmBar, AllergyNotice, AsNeededCards, DangerSignals, Disclaimer, FallbackGuideNotice, GuideAtAGlance, GuideSources, GuideSummary, GuideTabs, HowTo, LifeObserve, LifeSafety, LifeSections, MedTips, Schedule,
} from '../components/rx/guide.jsx';
import { GuideHomeMeds } from '../components/rx/GuideHomeMeds.jsx';
import { createGuide } from '../api/prescriptionGuide.js';
import { DiagnosisEditDialog, LifeScopeNotice } from '../components/rx/DiagnosisEdit.jsx';
import { getPrescriptionDraft, setPrescriptionDraft } from './fe2Draft.js';
import { alarmSlots, hhmm, todayKey, useRecords } from '../state/records.jsx';
import { useSelectedChild } from '../state/selectedChild.jsx';
import { useUnsaved } from '../state/unsaved.js';
import { BackLink } from './confirm.jsx';

/**
 * S-05 복약 가이드 — 방금 만든 가이드(또는 가이드 탭에서 고른 가이드)를 그 아이 이름으로 보여 줘요.
 * 어떤 가이드인지는 이동할 때 넘긴 guideId → 처방 올리기 임시 데이터의 guideId 순서로 찾아요.
 * 맨 위 처방 정보·복약 알림 카드는 기록의 가이드 탭 카드와 같은 컴포넌트예요. 알림 설정도 처방(visitId)별로 같이 써요.
 * 모바일: 한 단 (처방·알림 카드 → 복약 안내·생활 안내 → 위험 신호 → 출처 → 면책)
 * 데스크톱: 본문 + 오른쪽 단(320px)(위험 신호, 저장된 가이드 모두 보기)
 */
export function GuideScreen({ go, back, onTab }) {
  const { state } = useLocation();
  const navigate = useNavigate();
  const { guideById, serverLoaded, serverError } = useRecords();
  // 가이드 탭에서 들어왔으면 뒤로 갈 때 가이드 탭으로 돌아가요.
  const fromGuides = state?.from === 'guides';
  // 그 밖에는 휴대폰·브라우저의 뒤로가기도 홈으로 보내요. 그대로 두면 처방 확인 화면으로 돌아가요.
  useEffect(() => {
    if (fromGuides) return undefined;
    const onPop = () => navigate('/home', { replace: true });
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, [navigate, fromGuides]);
  const { childList, childId, selectChild, status: childStatus } = useSelectedChild();
  const guide = guideById(state?.guideId ?? getPrescriptionDraft()?.guideId);
  const child = guide && childList.find((c) => c.id === guide.childId);
  // 이 화면에서 다른 아이로 바꾸면 그 아이의 가이드 목록으로 가요. 그대로 두면 상단은 바꾼 아이, 본문은 이전 아이의 약이 돼요.
  // 들어올 때부터 다른 아이가 골라져 있던 경우(기록에서 연 가이드 등)는 그대로 보여요.
  const shownChildId = useRef(childId);
  const guideChildId = guide?.childId;
  useEffect(() => {
    if (shownChildId.current === childId) return;
    shownChildId.current = childId;
    if (guideChildId && childId && childId !== guideChildId) navigate('/guides', { replace: true });
  }, [childId, guideChildId, navigate]);
  // 새로고침 직후에는 아이 목록과 기록을 아직 받는 중이라 가이드가 없어요. 다 받기 전에는 목록으로 보내지 않아요.
  const receiving = childStatus === 'idle' || childStatus === 'loading'
    || (childList.length > 0 && !serverLoaded && !serverError);
  if ((!guide || !child) && receiving) {
    return (
      <AppShell tab="history" onTab={onTab} width="wide" scroll="document">
        <p role="status" className="px-5 py-10 text-center text-15 text-muted lg:px-0">가이드를 불러오고 있어요.</p>
      </AppShell>
    );
  }
  // 찾을 가이드가 없으면(주소로 바로 들어온 경우 등) 가이드 목록으로 보내요.
  if (!guide || !child) return <Navigate to="/guides" replace />;

  const openGuides = () => {
    if (childId !== guide.childId) selectChild(guide.childId);
    go('guides');
  };
  // 가이드 탭에서 왔으면 그 탭으로, 아니면 홈으로 가요(만드는 중·확인 화면으로 되돌아가지 않게).
  const goBack = () => (fromGuides ? back('guides') : go('home', undefined, { replace: true }));
  return (
    <AppShell tab="history" onTab={onTab} width="wide" scroll="document"
      header={<Header title="" onBack={goBack} className="lg:hidden" />}>
      <div className="flex flex-col gap-8 px-5 pb-10 pt-1 lg:gap-4 lg:px-0 lg:pb-[72px] lg:pt-6">
        <BackLink onClick={goBack}>{fromGuides ? '가이드 목록으로' : '홈으로'}</BackLink>
        <div className="flex flex-col gap-8 lg:grid lg:grid-cols-[minmax(0,1fr)_300px] lg:items-start lg:gap-12 xl:grid-cols-[minmax(0,1fr)_320px] xl:gap-16">
          <GuideContent key={guide.id} guide={guide} child={child} go={go} justCreated={state?.justCreated} />
          <aside className="hidden min-w-0 flex-col gap-4 lg:sticky lg:top-20 lg:flex">
            {guide.danger.length > 0 && <DangerSignals items={guide.danger} careAccess={guide.careAccess} careLinks={guide.careLinks} />}
            <Button variant="secondary" className="w-full" onClick={openGuides}>저장된 가이드 모두 보기</Button>
          </aside>
        </div>
      </div>
    </AppShell>
  );
}

/** 가이드 화면과 기록의 오른쪽 칸이 같이 써요. 기록에선 알림을 왼쪽 카드에서 바꾸고 위험 신호는 본문에 보여요. */
export function GuideContent({ guide, child, go, embedded = false, justCreated = false }) {
  const { isAlarmOn, setAlarm, alarmTimeOf, courseOf, courseStatus, visitsOf, saveServerGuide, reloadServer, syncVersionOf } = useRecords();
  const { childId, selectChild } = useSelectedChild();
  const [editingTimes, setEditingTimes] = useState(false);
  // 병명·증상 고치기 창 (주보호자만)
  const [editingDiagnosis, setEditingDiagnosis] = useState(false);
  // 기본 가이드 다시 만들기 — { state: 'idle'|'busy'|'still'|'error', error }
  const [regen, setRegen] = useState({ state: 'idle', error: '' });

  // 이 처방의 복용 기간으로 판단해요(홈 '오늘 먹을 약'·알림과 같은 기준). 같은 아이가 처방을 여러 개 먹어도 각각 맞게 보여요.
  const { active, ended } = courseStatus(guide.visitId, guide.date);
  // 필요할 때만 먹는 처방은 복용 일정이 없어 active가 늘 비어요. 처방 당일에만 집 약과 겹치는지 보여 줘요.
  // 처방일이 앞날이면 서버가 그 처방을 비교하지 않아서 보여 주지 않아요('찾지 못했어요'로 잘못 안내하지 않게).
  const showHomeMeds = Boolean(active) || (!courseOf(guide.visitId) && !ended && !(guide.date > todayKey()));
  const slots = alarmSlots(guide.schedule);
  const alarmOn = isAlarmOn(guide.visitId);
  const timeOf = (slot) => alarmTimeOf(guide.visitId, slot);
  const times = slots.map((slot) => hhmm(timeOf(slot)));
  const visitMeds = visitsOf(guide.childId).find((v) => v.id === guide.visitId)?.meds;
  // 서버에 올린 처방(visitId 'rx{번호}')만 병명을 고치거나 기본 가이드를 다시 만들 수 있어요.
  const prescriptionId = Number(String(guide.visitId).match(/^rx(\d+)$/)?.[1]) || null;
  // 병명 추가·고치기는 서버 처방의 주보호자만 (서버도 주보호자만 받아요)
  const canEditDiagnosis = child.role === 'OWNER' && !!prescriptionId;
  const diagnosisSaved = ({ prescription, guide: guideResponse }) => {
    setEditingDiagnosis(false);
    const sourceLabel = prescription?.source_type === 'PILL_BAG' ? '약봉투' : '처방전';
    const title = prescription?.diagnosis_user_input || `${sourceLabel} 기록`;
    if (guideResponse) saveServerGuide(prescriptionId, guideResponse, { title });
    // 건강기록·홈의 처방 제목도 서버 값으로 다시 받아요
    reloadServer();
  };
  const isFallback = guide.serverStatus === 'fallback' && !!prescriptionId;
  // 같은 가이드 만들기 API를 다시 불러요. 서버는 저장된 가이드가 기본 가이드일 때만 새로 만들고(201),
  // 또 기본 가이드가 나오면 저장된 것을 그대로 돌려줘요(200). 화면은 응답의 status로 판단해요.
  const regenerate = async () => {
    if (regen.state === 'busy') return;
    setRegen({ state: 'busy', error: '' });
    try {
      const response = await createGuide(prescriptionId);
      saveServerGuide(prescriptionId, response);
      setRegen({ state: response?.guide_content?.status === 'fallback' ? 'still' : 'idle', error: '' });
    } catch (error) {
      setRegen({ state: 'error', error: error?.message ?? '' });
    }
  };
  // 처방 정보와 한눈에 보기
  const summary = (
    <article className={`overflow-hidden border border-line bg-surface ${embedded ? 'rounded-2xl shadow-lift' : 'rounded-xl'}`}>
      <div className="flex min-h-[72px] items-center gap-3.5 px-4 py-4 lg:gap-4 lg:px-6 lg:py-5">
        <GuideSummary guide={guide} child={child} active={active} ended={ended} titleAs={embedded ? 'h2' : 'h1'} />
      </div>
      <div className="border-t border-line px-4 py-4 lg:px-6 lg:py-5">
        <GuideAtAGlance guide={guide} />
      </div>
      {!embedded && slots.length > 0 && !ended && (
        <AlarmBar
          canEdit={child.role === 'OWNER'}
          on={alarmOn}
          onChange={(on) => setAlarm(guide.visitId, on)}
          times={times}
          onEditTimes={() => setEditingTimes(true)}
          label={`${child.name} ${guide.title}`}
        />
      )}
    </article>
  );
  const asNeededMeds = guide.asNeededMeds ?? [];
  const hasLifeItems = (guide.lifeSections?.length ?? 0) > 0 || guide.life.length > 0 || (guide.lifeSafety?.length ?? 0) > 0;
  const lifeLimited = guide.lifeScope && guide.lifeScope !== 'disease';
  // 질환별 안내라도 병명 없이 질병분류기호만 확인했으면(서버 lifeContext) 무엇을 근거로 했는지 알려요
  const scopeNotice = lifeLimited || Boolean(guide.lifeContext);
  // 복약 안내 탭 — 하루 일정(필요할 때 먹는 약 포함) → 약별 복용법 → 함께 챙길 것
  const medPanel = (
    <>
      {guide.schedule.length > 0 ? (
        <Schedule schedule={guide.schedule} asNeeded={guide.asNeeded} asNeededMeds={asNeededMeds} timeOf={timeOf} />
      ) : asNeededMeds.length > 0 ? (
        <section className="flex flex-col gap-3">
          <h2 className="text-18 font-bold lg:text-20">필요할 때 쓰는 약</h2>
          <AsNeededCards meds={asNeededMeds} />
        </section>
      ) : null}
      {guide.howTo.length > 0 && <HowTo columns={embedded} items={guide.howTo} schedule={guide.schedule} asNeeded={guide.asNeeded} visitMeds={visitMeds} />}
      {showHomeMeds && prescriptionId && (
        <GuideHomeMeds
          childId={guide.childId}
          prescriptionId={prescriptionId}
          version={syncVersionOf(guide.childId).homeMeds}
          onEdit={() => {
            if (childId !== guide.childId) selectChild(guide.childId);
            go('home');
          }}
        />
      )}
      <MedTips
        items={guide.medTips}
        groups={guide.medTipGroups}
        hasTopical={guide.howTo.some((m) => m.route === '외용' || m.route === 'EXTERNAL')}
      />
    </>
  );
  // 생활 안내 탭 — 병명 확인 전·자료 없음 안내 → 서버가 나눈 칸별 카드(문장 그대로) → 나이별 주의.
  // 병명을 몰라도 탭은 늘 보여요(공통 안내·나이별 주의·위험 신호는 그대로 있어요).
  const lifePanel = (
    <>
      {scopeNotice && (
        <LifeScopeNotice
          scope={guide.lifeScope}
          diagnosis={guide.diagnosis}
          symptoms={guide.symptoms}
          fallback={guide.serverStatus === 'fallback'}
          missingQuotes={guide.serverStatus === 'fallback' && !guide.hasHomeCare}
          context={guide.lifeContext}
          canEdit={canEditDiagnosis}
          onEdit={() => setEditingDiagnosis(true)}
        />
      )}
      <LifeSections sections={guide.lifeSections} items={guide.life} />
      <LifeSafety items={guide.lifeSafety} />
      <LifeObserve observe={guide.lifeObserve} />
      <AgeNotes items={guide.ageNotes} />
      {!lifeLimited && !hasLifeItems && !guide.lifeObserve && !(guide.ageNotes?.length > 0) && (
        <p className="text-15 text-muted">
          {guide.serverStatus === 'fallback'
            ? '기본 안내라 질환별 생활 안내를 아직 넣지 못했어요. 위험 신호를 함께 확인해 주세요.'
            : '이 처방에는 따로 정리된 생활 안내가 없어요. 위험 신호를 함께 확인해 주세요.'}
        </p>
      )}
      {!scopeNotice && canEditDiagnosis && (
        <button
          type="button"
          onClick={() => setEditingDiagnosis(true)}
          className="inline-flex min-h-11 w-fit items-center rounded-md px-1 text-14 font-semibold text-brand hover:underline"
        >
          병명·증상 고치기
        </button>
      )}
    </>
  );
  return (
    <>
      <div className={`flex w-full min-w-0 flex-col ${embedded ? 'gap-4' : 'gap-6 lg:gap-8'}`}>
        {summary}
        {isFallback && (
          <FallbackGuideNotice state={regen.state} error={regen.error} onRetry={regenerate} canRetry={child.role === 'OWNER'} />
        )}
        <AllergyNotice text={guide.allergyNotice} />
        <GuideTabs
          embedded={embedded}
          tabs={[
            { key: 'med', label: '복약 안내', panel: medPanel },
            { key: 'life', label: '생활 안내', panel: lifePanel },
          ]}
        />
        {guide.danger.length > 0 && (
          <div className={embedded ? undefined : 'lg:hidden'}>
            <DangerSignals columns={embedded} items={guide.danger} careAccess={guide.careAccess} careLinks={guide.careLinks} />
          </div>
        )}
        <GuideSources sources={guide.sources} />
        <Disclaimer />
      </div>
      {justCreated && slots.length > 0 && !ended && alarmOn && (
        <PushPrimer times={times} />
      )}
      {canEditDiagnosis && (
        <DiagnosisEditDialog
          open={editingDiagnosis}
          prescriptionId={prescriptionId}
          onClose={() => setEditingDiagnosis(false)}
          onSaved={diagnosisSaved}
        />
      )}
      {!embedded && (
        <AlarmTimeModal
          open={editingTimes}
          onClose={() => setEditingTimes(false)}
          visitId={guide.visitId}
          slots={slots}
          title={`${child.name} · ${guide.title}`}
        />
      )}
    </>
  );
}

const Sk = ({ className }) => <div className={`animate-pulse rounded-md bg-sunk ${className}`} />;

/**
 * S-05 만드는 중 — 실제 가이드와 같은 모양의 뼈대.
 * 서버에 올린 처방은 가이드 만들기 API(8번)를 불러서, 받은 가이드를 저장하고 가이드 화면으로 가요. 실패하면 실패 화면으로 가요.
 * 예시 처방(서버 없음)은 확인 화면에서 만든 가이드로 2.5초 뒤 넘어가요.
 */
export function GuideLoadingScreen({ go }) {
  const draft = getPrescriptionDraft();
  const { saveServerGuide } = useRecords();
  const { childList } = useSelectedChild();
  const childName = childList.find((c) => c.id === draft?.childId)?.name ?? '아이';
  const prescriptionId = draft?.prescriptionId;
  useUnsaved('진행 중인 가이드 만들기', Boolean(prescriptionId));

  // 가이드 생성 중 브라우저 뒤로 가기 제한
  useEffect(() => {
    const url = window.location.href;
    const state = window.history.state;

    window.history.pushState(state, '', url);

    const preventBack = () => {
      window.history.pushState(state, '', url);
    };

    window.addEventListener('popstate', preventBack);

    return () => {
      window.removeEventListener('popstate', preventBack);
    };
  }, []);

  useEffect(() => {
    if (!prescriptionId) {
      const t = setTimeout(() => go('guide', { guideId: draft?.guideId }, { replace: true }), 2500);
      return () => clearTimeout(t);
    }
    let cancelled = false;
    createGuide(prescriptionId)
      .then((response) => {
        if (cancelled) return;
        const guideId = saveServerGuide(prescriptionId, response);
        setPrescriptionDraft({ ...getPrescriptionDraft(), guideId });
        go('guide', { guideId, justCreated: true }, { replace: true });
      })
      .catch(() => {
        if (!cancelled) go('guide-error', undefined, { replace: true });
      });
    return () => {
      cancelled = true;
    };
    // 화면에 들어올 때 한 번만 만들어요. 같은 처방을 두 번 부르면 createGuide가 한 번으로 합쳐요.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prescriptionId]);
  return (
    <AppShell tab="history" onTab={() => {}} showTabs={false} showTopBar={false} width="reading" header={<Header title="" />}>
      <div className="flex flex-1 flex-col gap-8 px-5 pb-8 pt-1 lg:px-0 lg:pb-12 lg:pt-4" aria-busy="true" aria-live="polite">
        <div className="flex flex-col gap-2">
          <h1 className="text-22 font-bold lg:text-28">가이드를 만들고 있어요</h1>
          <p className="text-15 text-muted">처방과 {childName}의 정보를 정리하는 중이에요. 보통 10초 안에 끝나요. 화면을 닫지 말고 기다려 주세요.</p>
        </div>
        <div className="flex flex-col gap-3">
          <Sk className="h-[18px] w-[120px]" />
          <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-4">{[0, 1, 2, 3].map((i) => <Sk key={i} className="h-12 rounded-lg sm:h-24" />)}</div>
          <Sk className="h-12 rounded-lg" />
        </div>
        <div className="flex flex-col gap-2.5">
          <Sk className="h-[18px] w-[140px]" />
          {['w-full', 'w-[90%]', 'w-[75%]', 'w-full', 'w-[60%]'].map((w, i) => <Sk key={i} className={`h-3 ${w}`} />)}
        </div>
        <Sk className="h-[120px] rounded-xl" />
      </div>
    </AppShell>
  );
}

/** S-05 실패 — 무엇이 실패했는지, 데이터는 안전한지, 다음에 할 일 */
export function GuideErrorScreen({ go, back, onTab }) {
  const actions = {
    mobile: (
      <>
        <Button className="w-full lg:w-auto lg:min-w-[200px]" onClick={() => go('guide-loading')}>가이드 다시 만들기</Button>
        <Button variant="secondary" className="w-full lg:w-auto lg:min-w-[200px]" onClick={() => go('confirm')}>처방 내용 다시 보기</Button>
      </>
    ),
  };
  return (
    <AppShell tab="history" onTab={onTab} showTabs={false} header={<Header title="" onBack={() => back('confirm')} />} actions={actions}>
      <div role="alert" className="flex flex-1 flex-col items-center justify-center gap-4 px-7 pb-10 text-center lg:items-start lg:justify-start lg:px-0 lg:pb-12 lg:pt-10 lg:text-left">
        <span className="mb-1 flex size-14 items-center justify-center rounded-pill bg-danger-soft text-danger">
          <AlertTriangle size={28} strokeWidth={2} aria-hidden />
        </span>
        <h1 className="text-22 font-bold lg:text-28">가이드를 만들지 못했어요</h1>
        <p className="max-w-[420px] text-15 text-muted">잠시 문제가 생겨 가이드를 만들지 못했어요. 확인한 처방 내용은 저장돼 있으니 다시 만들면 돼요.</p>
      </div>
    </AppShell>
  );
}
