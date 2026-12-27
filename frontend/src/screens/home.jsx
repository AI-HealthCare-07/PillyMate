import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertTriangle, Check, ChevronRight, ScanLine, UserPlus } from 'lucide-react';
import { DuplicatePrescriptionModal } from '../components/home/DuplicatePrescriptionModal.jsx';
import { UncheckedPrescriptionPopup } from '../components/home/UncheckedPrescriptionPopup.jsx';
import { AppShell, PageHero, useSize } from '../components/ui/layout.jsx';
import { StackCarousel } from '../components/ui/StackCarousel.jsx';
import { FirstPrescriptionGuide } from '../components/home/FirstPrescriptionGuide.jsx';
import { SLOT_TIME, fromKey, groupBySlot, useRecords, useToday } from '../state/records.jsx';
import { useSelectedChild } from '../state/selectedChild.jsx';
import { DayDoseNotices, byCourse, getDayDoseNotices } from './doseSlots.jsx';
import { isTopical } from '../api/prescriptionConfirm.js';
import { EfficacyBadge } from '../components/rx/EfficacyBadge.jsx';
import { givenSummary } from '../components/rx/givenSummary.js';
import { careVerb } from '../components/rx/careVerb.js';
import { useAddChildConsent } from '../components/child/AddChildConsent.jsx';
import { GenderMark } from '../components/child/gender.jsx';
import { SurveyCard } from '../components/home/SurveyCard.jsx';
import { AsNeededLog } from '../components/home/AsNeededLog.jsx';
import { MedicationInteractions } from '../components/home/MedicationInteractions.jsx';
import { HomeMedications } from '../components/home/HomeMedications.jsx';
import { HomeMedicationDialog } from '../components/home/HomeMedicationDialog.jsx';
import { useHomeMedications } from '../components/home/useHomeMedications.js';
import { AllergyCheckFailed, AllergyMedBadge, AllergyUncheckedCard, AllergyWarningCard, AllergyWarningModal, useAllergyWarnings } from '../components/home/AllergyWarnings.jsx';

/**
 * 홈 — 지금 고른 아이 기준으로 오늘 먹을 약과 확인할 처방을 한눈에 보여요.
 * 먹였어요 체크는 기록 탭의 복약 달력과 같은 데이터를 써요.
 */
export function HomeScreen({ go, onTab }) {
  const { childId, child, status: childStatus, loadError, refreshChildren, canAddChild } = useSelectedChild();
  const { activeCourse, dosesOn, guidesOf, toggleSlot, visitsOf, serverLoaded, serverError, reloadServer, alarmTimeOf, syncVersionOf } = useRecords();
  const navigate = useNavigate();
  const [homeMedsVersion, setHomeMedsVersion] = useState(0); // 집 약이 바뀌면 함께 먹는 약 확인을 다시 불러요
  const [homeForm, setHomeForm] = useState(null);
  const nextOpenId = useRef(0);
  const openHomeForm = (mode, med) => {
    setHomeForm({ childId, mode, id: med?.home_medication_id ?? null, openId: ++nextOpenId.current });
  };
  const closeHomeForm = () => setHomeForm((prev) => prev?.openId === homeForm?.openId ? null : prev);
  useEffect(() => { setHomeForm(null); }, [childId, serverLoaded]);
  const [desktop] = useState(() => window.matchMedia('(min-width: 1280px)'));
  const [inAside, setInAside] = useState(desktop.matches);
  useEffect(() => {
    const move = () => setInAside(desktop.matches);
    desktop.addEventListener('change', move);
    return () => desktop.removeEventListener('change', move);
  }, [desktop]);
  const addFlow = useAddChildConsent(go);
  const openHealthLog = () => navigate('/history?tab=health');
  // 자정이 지나면 오늘 날짜가 바뀌어 오늘 먹을 약도 새로 그려요.
  const today = useToday();
  const now = useNow();
  const care = childId ? activeCourse(childId, today) : null;
  const visits = childId ? visitsOf(childId) : [];
  const pending = visits.filter((v) => v.status);
  const sync = syncVersionOf(childId); // 다른 보호자가 바꾸면 값이 달라져요
  const homeMeds = useHomeMedications({
    childId: serverLoaded ? childId : null,
    today,
    version: sync.homeMeds,
    onChange: () => setHomeMedsVersion((n) => n + 1),
  });
  // 처방·집 약이 바뀌면 함께 먹는 약과 알레르기를 다시 확인해요.
  const medsKey = `${today}|${homeMedsVersion}|${sync.records}|${sync.homeMeds}|${visits.map((v) => `${v.id}:${v.status}`).join(',')}`;
  const allergyCheck = useAllergyWarnings(serverLoaded && child?.allergy ? childId : null, `${medsKey}|${child?.allergy}`);
  const doses = childId ? dosesOn(childId, today) : [];
  const notices = getDayDoseNotices(doses);
  const guides = childId ? guidesOf(childId) : [];
  const careGuide = care && guides.find((g) => g.visitId === care.visitId);
  const slots = groupBySlot(doses);
  const dosePlan = doseTarget(slots, alarmTimeOf, now);
  const nextSlot = dosePlan?.target.group.slot;
  const hasTabs = Boolean(care && slots.length);
  // 먹는 때 탭은 아래 카드 묶음이 그리고, 올리브 머리의 빈자리에 겹쳐 보여요. 그래서 머리는 탭 높이만큼 자리를 비워요.
  // 데스크톱은 이름 묶음 오른쪽에 놓여서, 이름 묶음 너비만큼 탭을 오른쪽으로 밀어요.
  const tabsRef = useRef(null);
  const nameRef = useRef(null);
  const tabsHeight = useSize(tabsRef, hasTabs && `${childId}|${today}`).height;
  const nameWidth = useSize(nameRef, child && childId).width;
  const todayLabel = fromKey(today).toLocaleDateString('ko-KR', { month: 'long', day: 'numeric', weekday: 'long' });

  // 아이 목록을 아직 받는 중이거나 받지 못했으면 '아이 없음'으로 보이지 않게 따로 보여요.
  if (!child && childStatus !== 'ready') {
    const failed = childStatus === 'error';
    return (
      <AppShell tab="home" onTab={onTab} width="wide" scroll="document" hero={<HomeHero todayLabel={todayLabel} />}>
        <div role={failed ? 'alert' : 'status'} className={`${EMPTY_CARD} gap-4`}>
          <Illustration className="w-[150px]" />
          <p className="text-18 font-bold">{failed ? '아이 정보를 불러오지 못했어요' : '아이 정보를 불러오고 있어요'}</p>
          {failed && (
            <>
              <p className="text-15 text-muted">{loadError || '인터넷 연결을 확인한 뒤 다시 시도해 주세요.'}</p>
              <button type="button" onClick={refreshChildren} className="inline-flex h-12 items-center gap-2 rounded-lg border border-line bg-surface px-6 text-16 font-semibold hover:bg-paper">
                다시 불러오기
              </button>
            </>
          )}
        </div>
      </AppShell>
    );
  }

  if (!child) {
    return (
      <AppShell tab="home" onTab={onTab} width="wide" scroll="document" hero={<HomeHero todayLabel={todayLabel} />}>
        <div className={`${EMPTY_CARD} gap-5`}>
          <Illustration className="w-[150px]" />
          <p className="text-20 font-bold">먼저 아이를 등록해 주세요</p>
          {canAddChild && (
            <button type="button" onClick={addFlow.start} className="inline-flex h-13 items-center gap-2 rounded-lg bg-brand px-6 text-16 font-semibold text-on-brand hover:bg-brand-hover">
              <UserPlus size={19} aria-hidden />아이 추가하기
            </button>
          )}
          {addFlow.modal}
        </div>
      </AppShell>
    );
  }

  const homeCard = serverLoaded && (
    <HomeMedications
      medications={homeMeds}
      today={today}
      allergyCheck={allergyCheck}
      onOpen={(med) => openHomeForm(med ? 'detail' : 'add', med)}
    />
  );

  const allergyCards = <><AllergyWarningCard check={allergyCheck} /><AllergyUncheckedCard check={allergyCheck} /></>;
  const allergyFailed = <AllergyCheckFailed check={allergyCheck} />;
  // 최신 기록을 못 받았다는 안내, 알레르기 확인에 실패했다는 안내, 겹친 약 안내 — 탭이 있으면 탭과 카드 사이, 없으면 맨 위에 보여요.
  const notes = (
    <>
      {serverError && (
        <div role="alert" className="flex items-center gap-2 rounded-xl border border-danger/30 bg-danger-soft py-2.5 pl-4 pr-2 text-14 text-danger">
          <span className="min-w-0 flex-1 font-semibold">최신 기록을 불러오지 못했어요. 지금 보이는 내용은 이전 정보일 수 있어요.</span>
          <button type="button" onClick={reloadServer} className="inline-flex min-h-11 shrink-0 items-center rounded-md px-2 text-14 font-semibold text-ink hover:bg-surface">다시 불러오기</button>
        </div>
      )}
      {!inAside && allergyFailed}
      {care && <DayDoseNotices notices={notices} className="rounded-xl border border-line bg-surface px-4 py-3" />}
    </>
  );
  const links = (
    <>
      {/* 함께 돌보기·어린이집 투약의뢰서 — MY의 돌봄 메뉴와 같은 곳으로 가요. 내가 등록한 아이에서만 보여요. */}
      {child.role === 'OWNER' && (
        <>
          <ShortcutCard title="함께 돌보기" sub="가족이나 돌봄 선생님과 복약 일정을 나눠요" onClick={() => go('share')} />
          <ShortcutCard title="어린이집 투약의뢰서" sub="어린이집에 보낼 투약의뢰서를 만들어요" onClick={() => navigate('/history?tab=daycare')} />
        </>
      )}
      {/* 보호자 설문 — 처방을 올려 본 뒤에만 보여요. 누르면 이 기기에서는 다시 안 나와요. */}
      {serverLoaded && visits.length > 0 && <SurveyCard />}
    </>
  );

  return (
    <AppShell tab="home" onTab={onTab} width="wide" scroll="document"
      hero={<HomeHero todayLabel={todayLabel} child={child} nameRef={nameRef} tabsHeight={tabsHeight} />}>
      <div className="flex flex-col gap-3.5 px-5 pb-6 lg:px-0 xl:grid xl:grid-cols-[minmax(0,1fr)_400px] xl:items-start xl:gap-x-8 xl:pb-14">
        {/* ── 왼쪽(모바일은 전체) 단 ── */}
        <div className="relative flex min-w-0 flex-col gap-3.5 xl:gap-6" style={{ '--tabs-left': `${nameWidth + 32}px` }}>
          {/* 화면에는 먹는 때 탭만 보이고, 제목은 화면 읽기 프로그램이 읽어요. */}
          {care && <h2 className="sr-only">오늘 먹을 약</h2>}
          {!hasTabs && notes}

          {/* 오늘 먹을 약 — 화면의 핵심 */}
          {care ? (
            <DoseCarousel
              key={`${childId}|${today}`}
              slots={slots}
              nextSlot={nextSlot}
              missed={dosePlan?.missed ?? []}
              alarmTimeOf={alarmTimeOf}
              toggleSlot={toggleSlot}
              allergyCheck={allergyCheck}
              tabsRef={tabsRef}
              above={notes}
            />
          ) : !serverLoaded ? (
            // 기록을 아직 받는 중이면 '약이 없어요'로 보이지 않게 해요(새로고침 직후 깜빡임).
            <section role="status" className="flex min-h-24 flex-col justify-center rounded-2xl border border-line bg-surface p-5 text-15 text-muted shadow-lift xl:p-6">
              오늘 먹을 약을 불러오고 있어요.
            </section>
          ) : !serverError && visits.length === 0 ? (
            <FirstPrescriptionGuide name={child.name} onUpload={() => go('upload')} />
          ) : (
            <section className="flex flex-col gap-4 rounded-2xl border border-line bg-surface p-5 shadow-lift xl:flex-row xl:items-center xl:p-6">
              <span className="flex size-14 shrink-0 items-center justify-center rounded-2xl bg-brand-soft text-brand" aria-hidden>
                <ScanLine size={26} strokeWidth={1.75} />
              </span>
              <span className="flex flex-1 flex-col gap-1">
                <span className="text-18 font-bold">지금 먹고 있는 약이 없어요</span>
                <span className="text-14 text-terra-ink">처방전 사진을 올리면 복약 일정과 가이드를 만들어 드려요.</span>
              </span>
              <button type="button" onClick={() => go('upload')} className="h-13 shrink-0 rounded-lg bg-brand px-6 text-16 font-semibold text-on-brand hover:bg-brand-hover">처방 올리기</button>
            </section>
          )}

          {/* 알레르기에 걸리는 약(약 줄에도 '알레르기 주의'가 붙어요)과 앱이 확인하지 못한 알레르기 — 창으로 먼저 알려요 */}
          {!inAside && allergyCards}

          {/* 함께 먹는 약 확인 — 다른 처방끼리 같은 성분·식약처 DUR 병용금기·효능군 중복. 없으면 보이지 않아요 */}
          {serverLoaded && (
            <MedicationInteractions
              childId={childId}
              refreshKey={medsKey}
            />
          )}

          {/* 필요할 때 먹는 약 — 정해진 때가 없는 약만 따로, 먹인 시각을 남겨요. 약이 없어도 칸은 늘 보여요 */}
          {serverLoaded && (
            <AsNeededLog
              key={`needed-${childId}`}
              homeMedsVersion={homeMedsVersion}
              onOpenHomeForm={(med) => openHomeForm(med ? 'pick' : 'add', med)}
              childId={childId}
              visits={visits}
              guides={guides}
              today={today}
              now={now}
              version={sync}
              recordsFailed={serverError}
              fallbackText={careGuide?.asNeeded}
              allergyCheck={allergyCheck}
            />
          )}

          {/* 집에서 함께 먹이는 약 — 처방전 없이 먹이는 약을 적으면 함께 먹는 약 확인에 들어가요 */}
          {!inAside && homeCard}

          {!inAside && links}
        </div>

        {/* ── 데스크톱 오른쪽 단 ── */}
        {inAside && (
          <aside className="flex flex-col gap-4">
            {allergyFailed}
            {allergyCards}
            {homeCard}
            {links}
          </aside>
        )}
      </div>
      {serverLoaded && (
        <HomeMedicationDialog
          key={childId}
          form={homeForm?.childId === childId ? homeForm : null}
          medications={homeMeds}
          today={today}
          allergyCheck={allergyCheck}
          onPick={(med) => openHomeForm('pick', med)}
          onClose={closeHomeForm}
        />
      )}
      {serverLoaded && (
        <AllergyWarningModal check={allergyCheck} childId={childId} today={today} hold={homeForm?.childId === childId}>
          <DuplicatePrescriptionModal childId={childId} groups={notices.duplicates} onReview={openHealthLog}>
            {pending.length > 0 && (
              <UncheckedPrescriptionPopup childId={childId} pending={pending} go={go} />
            )}
          </DuplicatePrescriptionModal>
        </AllergyWarningModal>
      )}
    </AppShell>
  );
}

const EMPTY_CARD = 'mx-5 flex flex-col items-center rounded-2xl border border-line bg-surface px-5 py-12 text-center shadow-lift lg:mx-0';

/** 올리브 머리 — 날짜, 아이 이름, 나이와 체중, 알레르기. 아래(데스크톱은 오른쪽)에 먹는 때 탭이 놓일 자리를 비워요. */
function HomeHero({ todayLabel, child, nameRef, tabsHeight = 0 }) {
  const date = <p className="text-14 font-semibold text-brand-soft">{todayLabel}</p>;
  if (!child) return <PageHero className="!gap-0">{date}<h1 className="text-28 font-bold xl:text-32">오늘 먹을 약</h1></PageHero>;
  return (
    <PageHero className="!gap-1.5 lg:!pt-6">
      <div ref={nameRef} className="flex items-end justify-between gap-2 [overflow-wrap:anywhere] xl:w-fit xl:max-w-[320px] xl:flex-col xl:items-start">
        <div className="min-w-0 flex-1">
          {date}
          <h1 className="text-28 font-bold xl:text-32">
            {child.name}의 하루
            <GenderMark gender={child.gender} size={20} className="ml-1.5 inline-block align-baseline !text-on-brand" />
          </h1>
        </div>
        <div className="flex max-w-[52%] flex-col items-end gap-1 xl:max-w-none xl:flex-row xl:flex-wrap xl:items-center xl:gap-1.5">
          <span className="rounded-2xl border border-on-brand/30 px-3 py-1 text-13 font-semibold">{[child.age, child.weight].filter(Boolean).join(', ')}</span>
          <AllergyBadge allergy={child.allergy} />
        </div>
      </div>
      <div aria-hidden className="shrink-0 xl:hidden" style={{ height: tabsHeight }} />
    </PageHero>
  );
}

/** 바로 가기 카드 — 카드마다 따로, 누르면 그 화면으로 가요. */
function ShortcutCard({ title, sub, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex min-h-[76px] w-full items-center gap-3 rounded-2xl border border-line bg-surface p-4 text-left shadow-card transition-colors hover:bg-paper"
    >
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="text-16 font-semibold">{title}</span>
        <span className="text-13 text-muted">{sub}</span>
      </span>
      <ChevronRight size={18} className="shrink-0 text-muted" aria-hidden />
    </button>
  );
}

/** 1분마다 지금 시각을 새로 받아요(남은 시간 표시용). */
function useNow() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 60_000);
    return () => clearInterval(t);
  }, []);
  return now;
}

/** 복약 예정 시각을 판단하는 기준 */
const DUE_WINDOW_MIN = 60;
/** 처방별 알림 시각 중 가장 이른 시각 */
function earliestSlotTime(g, timeOf) {
  const times = [...new Set(g.doses.map((d) => d.course.visitId))]
    .map((visitId) => timeOf(visitId, g.slot) ?? SLOT_TIME[g.slot] ?? [0, 0]);
  return times.sort((a, b) => a[0] * 60 + a[1] - (b[0] * 60 + b[1]))[0]
    ?? SLOT_TIME[g.slot] ?? [0, 0];
}

function doseTarget(slots, timeOf, now) {
  const nowMin = now.getHours() * 60 + now.getMinutes();
  const pending = slots
    .filter((g) => !g.done)
    .map((g) => {
      const [h, m] = earliestSlotTime(g, timeOf);
      return { group: g, hm: [h, m], at: h * 60 + m };
    });
  if (!pending.length) return null;
  const due = pending.filter((p) => p.at <= nowMin && nowMin - p.at < DUE_WINDOW_MIN).at(-1);
  const upcoming = pending.find((p) => p.at > nowMin);
  const target = due ?? upcoming ?? pending.at(-1);
  const missed = pending.filter((p) => p.at <= nowMin && p !== target).map((p) => p.group.slot);
  return { nowMin, due, upcoming, target, missed };
}

/** 알레르기 — 의료 안전 정보라 팔레트와 별도의 위험 색 + 아이콘으로 구분해요. 길면 줄을 바꿔 모두 보여요. */
function AllergyBadge({ allergy }) {
  if (!allergy) return <span className="rounded-2xl border border-on-brand/30 px-3 py-1 text-13 font-semibold">알레르기 없음</span>;
  return (
    <span className="flex items-center gap-1.5 rounded-2xl bg-danger-soft px-3 py-[5px] text-13 font-bold text-danger">
      <AlertTriangle size={14} strokeWidth={2.25} className="shrink-0" aria-hidden />
      <span className="min-w-0">{/알레르기$/.test(allergy) ? allergy : `${allergy} 알레르기`}</span>
    </span>
  );
}

/** 장식용 일러스트 — 햇살, 잎, 약병. 평면 색만 쓰고 그라데이션·그림자 없음. */
function Illustration({ className = '' }) {
  return (
    <svg viewBox="0 0 120 100" className={className} aria-hidden>
      <circle cx="84" cy="30" r="20" className="fill-mark" />
      <path d="M22 88c4-24 16-40 34-46-2 20-14 38-34 46z" className="fill-sage" />
      <path d="M22 88c8-14 18-26 30-38" className="stroke-brand" strokeWidth="1.6" fill="none" strokeLinecap="round" />
      <path d="M40 90c2-14 10-24 22-28-1 13-9 24-22 28z" className="fill-brand-soft" />
      <rect x="62" y="50" width="30" height="40" rx="7" className="fill-surface stroke-brand" strokeWidth="1.6" />
      <rect x="65" y="42" width="24" height="10" rx="3" className="fill-terra" />
      <rect x="68" y="62" width="18" height="14" rx="3" className="fill-lav" />
      <path d="M77 65v8M73 69h8" className="stroke-lav-ink" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}

const courseName = (course, separator = ', ') => [course.hospital, course.title].filter(Boolean).join(separator);
const hhmm = ([h, m]) => `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;

/** 먹인 사람·시각 한 줄 — 약마다 적지 않고 약 묶음 아래에 한 번만 적어요. */
function GivenLine({ doses }) {
  const text = givenSummary(
    doses.filter((d) => d.given).map((d) => ({ at: d.checkedAt, who: d.checkedByLabel })),
    doses.length,
    { done: careVerb(doses.filter((d) => d.given)).done },
  );
  if (!text) return null;
  return <p className="break-words text-12 text-muted">{text}</p>;
}

/** '5mL' → 큰 숫자와 작은 단위. 숫자로 시작하지 않는 양(적당량)은 글자 그대로 보여요. */
function Dose({ text }) {
  const [, amount, unit] = /^([\d./~-]+)(.*)$/.exec(text ?? '') ?? [];
  if (!amount) return <span className="max-w-[40%] shrink-0 break-words text-right text-15 font-bold text-brand">{text}</span>;
  return (
    <span className="max-w-[45%] shrink-0 break-words text-right text-24 font-bold text-brand">
      {amount}<span className="ml-px text-13">{unit}</span>
    </span>
  );
}

/** 약 줄 — 이름 아래에 약 종류 배지, 오른쪽에 양. 먹인 사람·시각은 묶음 아래 한 줄(GivenLine)로.
 * 끝낸 약은 이름을 지우지 않고(취소선 없음) '완료' 배지를 붙여 구분해요. */
function CardMedRows({ doses, allergyCheck }) {
  return (
    <>
      <ul className="flex flex-col gap-2">
        {doses.map((d) => (
          <li key={d.key} className="flex items-center gap-2">
            <span className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="break-words text-15 font-semibold">{d.name}</span>
              <span className="flex flex-wrap gap-1 empty:hidden">
                {d.given && <span className="rounded-pill bg-brand-soft px-2 py-px text-12 font-semibold text-brand">완료</span>}
                {isTopical(d) && <span className="rounded-pill bg-sunk px-2 py-px text-12 font-semibold text-muted">바르는 약</span>}
                <EfficacyBadge med={d} />
                <AllergyMedBadge check={allergyCheck} medicationId={d.medicationId} name={d.name} />
              </span>
            </span>
            <Dose text={d.dose} />
          </li>
        ))}
      </ul>
      <GivenLine doses={doses} />
    </>
  );
}

const cancellable = (doses) => doses.filter((d) => d.given && d.canCancel);

function CancelSlotButton({ g, toggleSlot, saving }) {
  const targets = cancellable(g.doses);
  if (!targets.length) return null;
  return (
    <button type="button" disabled={saving} onClick={() => toggleSlot({ doses: targets, done: true })}
      className="min-h-11 self-start rounded-md px-1 text-14 font-semibold text-muted underline underline-offset-4">
      {targets.length === g.doses.length ? '전체 체크 취소' : '취소 가능한 체크만 취소'}
    </button>
  );
}

/** 처방마다 한 칸 — 얇은 선으로 나누고, 여러 건이면 처방 이름 옆에 작은 체크를 둬요. */
function CardCourses({ courses, showName, toggleSlot, saving, allergyCheck }) {
  const multi = courses.length > 1;
  return courses.map((c) => {
    const canCancel = cancellable(c.doses);
    const label = courseName(c.course, ' · ');
    return (
      <div key={c.course.id} className="flex flex-col gap-2 border-t border-line pt-2.5">
        {(multi || (showName && label)) && (
          <div className="flex min-h-6 items-center gap-2">
            <span className="min-w-0 flex-1 break-words text-12 font-semibold text-muted">{courseName(c.course)}</span>
            {multi && ((!c.done || canCancel.length > 0) ? (
              <button
                type="button"
                aria-label={`${label} 처방 ${c.done ? (canCancel.length === c.doses.length ? '체크 취소' : '취소 가능한 체크만 취소') : careVerb(c.doses).done}`}
                disabled={saving}
                aria-pressed={c.done}
                onClick={() => toggleSlot({ doses: c.done ? canCancel : c.doses.filter((d) => !d.given), done: c.done })}
                className="-m-2.5 flex size-11 shrink-0 items-center justify-center rounded-full"
              >
                <span className={`flex size-6 items-center justify-center rounded-full border-2 ${c.done ? 'border-ok bg-ok text-on-brand' : 'border-edge'}`}>
                  {c.done && <Check size={14} strokeWidth={3} aria-hidden />}
                </span>
              </button>
            ) : (
              <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-ok text-on-brand" role="img" aria-label="완료">
                <Check size={14} strokeWidth={3} aria-hidden />
              </span>
            ))}
          </div>
        )}
        <CardMedRows doses={c.doses} allergyCheck={allergyCheck} />
      </div>
    );
  });
}

/** 카드 한 장의 내용 */
function SlotCard({ g, nextSlot, missed, alarmTimeOf, slots, toggleSlot, onGiven, saving, allergyCheck }) {
  const courses = byCourse(g.doses);
  const multi = courses.length > 1;
  const dayMulti = new Set(slots.flatMap((x) => x.doses.map((d) => d.course.id))).size > 1;
  const now = g.slot === nextSlot && !g.done;
  const late = missed.includes(g.slot) && !g.done;
  const hm = earliestSlotTime(g, alarmTimeOf);
  const i = slots.indexOf(g);
  const after = [...slots.slice(i + 1), ...slots.slice(0, i)].find((x) => !x.done && x !== g);
  const verb = careVerb(g.doses);
  const all = multi ? '다 ' : '';
  return (
    <article className="flex flex-col gap-3 rounded-[24px] border border-line bg-surface p-[18px] text-ink shadow-front">
      <div className="flex items-center justify-between gap-2">
        <span className={`rounded-pill px-3 py-0.5 text-12 font-bold ${g.done ? 'bg-brand-soft text-brand' : now ? 'bg-mark text-mark-ink' : late ? 'bg-mark-soft text-mark-ink' : 'bg-sunk text-muted'}`}>
          {g.done ? '완료' : now ? '지금' : late ? '체크 전' : '예정'}, {hhmm(hm)}
        </span>
        {after && <span className="text-right text-12 text-muted">다음: {after.slot} {hhmm(earliestSlotTime(after, alarmTimeOf))}</span>}
      </div>
      <h3 className="text-20 font-bold">
        {g.done ? `${g.slot} 약 다 ${verb.done}` : now ? `${g.slot} 약 ${verb.time}` : late ? `${g.slot} 약, ${verb.ask}` : `${g.slot} 약`}
      </h3>
      <CardCourses courses={courses} showName={dayMulti} toggleSlot={toggleSlot} saving={saving} allergyCheck={allergyCheck} />
      <div className="mt-auto flex flex-col gap-1">
        {!g.done && (
          <button type="button" disabled={saving} onClick={() => onGiven(g)}
            className={`flex min-h-[54px] items-center justify-center rounded-[14px] px-4 text-16 font-bold ${
              now || late ? 'bg-brand text-on-brand hover:bg-brand-hover' : 'text-brand ring-1 ring-inset ring-line hover:bg-paper'}`}>
            {!now && !late ? `미리 ${all}${verb.done}` : `${all}${verb.done}`}
          </button>
        )}
        <CancelSlotButton g={g} toggleSlot={toggleSlot} saving={saving} />
        {g.doses.some((d) => d.given && !d.canCancel && !d.isSaving) && (
          <p className="text-13 text-muted">다른 분이 남긴 기록은 여기서 취소할 수 없어요. 주보호자에게 말해 주세요.</p>
        )}
      </div>
    </article>
  );
}

/** 탭의 동그라미 — 먹인 때는 체크, 지금은 노란 점, 못 챙긴 때는 노란 테두리, 앞으로 올 때는 빈 원 */
function SlotDot({ done, now, late }) {
  const look = done ? 'bg-brand-soft text-brand'
    : now ? 'bg-mark ring-[5px] ring-inset ring-sage'
      : late ? 'bg-brand ring-2 ring-inset ring-mark'
        : 'bg-brand ring-2 ring-inset ring-sage';
  return (
    <span className={`mb-0.5 flex size-6 shrink-0 items-center justify-center rounded-full ${look}`} aria-hidden>
      {done && <Check size={16} strokeWidth={3} />}
    </span>
  );
}

function DoseCarousel({ slots, nextSlot, missed, alarmTimeOf, toggleSlot, allergyCheck, tabsRef, above }) {
  if (!slots.length) return null;
  const items = slots.map((x) => {
    const now = x.slot === nextSlot && !x.done;
    const late = missed.includes(x.slot) && !x.done;
    const sub = now ? '지금' : late ? '체크 전' : hhmm(earliestSlotTime(x, alarmTimeOf));
    return {
      key: x.slot,
      label: `${x.slot}, ${x.done ? `✓ ${careVerb(x.doses).done}` : sub}`,
      strong: now, // 지금 먹일 때는 노란 점으로 눈에 띄어서, 골랐을 때 바탕을 더 칠하지 않아요.
      tab: (
        <>
          <SlotDot done={x.done} now={now} late={late} />
          <span className="flex flex-wrap items-baseline justify-center gap-x-1 leading-tight lg:flex-col lg:items-center">
            <b className="whitespace-nowrap text-13 font-bold">{x.slot}</b>
            <span className={`whitespace-nowrap text-12 ${now ? 'font-bold text-mark' : late ? 'font-semibold text-mark' : 'font-medium text-brand-soft'}`}>{x.done ? '완료' : sub}</span>
          </span>
        </>
      ),
      renderCard: ({ save, busy }) => (
        <SlotCard g={x} nextSlot={nextSlot} missed={missed} alarmTimeOf={alarmTimeOf} slots={slots} toggleSlot={save} saving={busy} allergyCheck={allergyCheck}
          onGiven={(g) => save({ doses: g.doses.filter((d) => !d.given), done: false }, true)} />
      ),
    };
  });

  return (
    <StackCarousel
      items={items}
      label="먹는 때별 약"
      itemLabel="먹는 때"
      initialIndex={Math.max(0, slots.findIndex((x) => x.slot === nextSlot))}
      onSave={toggleSlot}
      tabsRef={tabsRef}
      above={above}
    />
  );
}
