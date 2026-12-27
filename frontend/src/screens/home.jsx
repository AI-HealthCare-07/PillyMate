import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Sun, Utensils, Sunset, Moon, Pill, AlertTriangle, Check, CircleCheck, Clock, ScanLine, UserPlus, Users, FileText, ChevronRight } from 'lucide-react';
import { DuplicatePrescriptionModal } from '../components/home/DuplicatePrescriptionModal.jsx';
import { UncheckedPrescriptionPopup } from '../components/home/UncheckedPrescriptionPopup.jsx';
import { AppShell } from '../components/ui/layout.jsx';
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
import { GenderMark, avatarTone } from '../components/child/gender.jsx';
import { SurveyCard } from '../components/home/SurveyCard.jsx';
import { AsNeededLog } from '../components/home/AsNeededLog.jsx';
import { MedicationInteractions } from '../components/home/MedicationInteractions.jsx';
import { HomeMedications } from '../components/home/HomeMedications.jsx';
import { HomeMedicationDialog } from '../components/home/HomeMedicationDialog.jsx';
import { useHomeMedications } from '../components/home/useHomeMedications.js';
import { AllergyMedBadge, AllergyWarningCard, useAllergyWarnings } from '../components/home/AllergyWarnings.jsx';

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
  const todayLabel = fromKey(today).toLocaleDateString('ko-KR', { month: 'long', day: 'numeric', weekday: 'long' });

  // 아이 목록을 아직 받는 중이거나 받지 못했으면 '아이 없음'으로 보이지 않게 따로 보여요.
  if (!child && childStatus !== 'ready') {
    const failed = childStatus === 'error';
    return (
      <AppShell tab="home" onTab={onTab} width="wide" scroll="document">
        <div role={failed ? 'alert' : 'status'} className="flex flex-1 flex-col items-center justify-center gap-4 px-5 py-16 text-center">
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
      <AppShell tab="home" onTab={onTab} width="wide" scroll="document">
        <div className="flex flex-1 flex-col items-center justify-center gap-5 px-5 py-16 text-center">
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

  const slots = groupBySlot(doses);
  const dosePlan = doseTarget(slots, alarmTimeOf, now);
  const nextSlot = dosePlan?.target.group.slot;
  const homeCard = serverLoaded && (
    <HomeMedications
      medications={homeMeds}
      today={today}
      allergyCheck={allergyCheck}
      onOpen={(med) => openHomeForm(med ? 'detail' : 'add', med)}
    />
  );

  return (
    <AppShell tab="home" onTab={onTab} width="wide" scroll="document">
      <div className="flex flex-col gap-4 px-4 pb-6 pt-1 min-[390px]:px-5 lg:px-0 lg:pt-6 xl:grid xl:grid-cols-[minmax(0,1fr)_400px] xl:items-start xl:gap-x-8 xl:gap-y-6 xl:pb-14">
        {/* 모바일과 데스크톱 모두 바탕 위에 인사를 보여요. */}
        <section className="xl:col-span-2">
          <div className="flex flex-col gap-1">
            <p className="text-14 font-semibold text-terra-ink">{todayLabel}</p>
            <h1 className="flex items-center gap-1.5 break-words text-22 font-bold leading-[1.3] tracking-[-0.02em] xl:text-32">
              {child.name}의 하루
              <GenderMark gender={child.gender} size={20} />
            </h1>
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-1.5 xl:hidden">
            <span className="rounded-pill bg-surface px-3 py-1.5 text-13 font-semibold ring-1 ring-inset ring-line">{[child.age, child.weight].filter(Boolean).join(' · ')}</span>
            <AllergyBadge allergy={child.allergy} />
          </div>
        </section>

        {/* ── 왼쪽(모바일은 전체) 단 ── */}
        <div className="flex min-w-0 flex-col gap-4 xl:gap-6">
          {serverError && (
            <div role="alert" className="flex items-center gap-3 rounded-xl border border-danger/30 bg-danger-soft px-4 py-3 text-14 text-danger">
              <span className="flex-1 font-medium">최신 기록을 불러오지 못했어요. 지금 보이는 내용은 이전 정보일 수 있어요.</span>
              <button type="button" onClick={reloadServer} className="inline-flex min-h-11 shrink-0 items-center rounded-md px-2 text-14 font-semibold text-ink hover:bg-surface">다시 불러오기</button>
            </div>
          )}

          {/* 알레르기에 걸리는 약 — 먹이기 전에 보이도록 오늘 먹을 약보다 위에 둬요 */}
          <div className="contents xl:hidden">
            <AllergyWarningCard check={allergyCheck} />
          </div>

          {/* 오늘 먹을 약 — 화면의 핵심. 세이지 계열 */}
          {care ? (
            <>
              <DayDoseNotices notices={notices} className="rounded-xl border border-line bg-surface px-4 py-3" />
              <DoseCarousel
                key={`${childId}|${today}`}
                slots={slots}
                nextSlot={nextSlot}
                missed={dosePlan?.missed ?? []}
                alarmTimeOf={alarmTimeOf}
                toggleSlot={toggleSlot}
                allergyCheck={allergyCheck}
              />
            </>
          ) : !serverLoaded ? (
            // 기록을 아직 받는 중이면 '약이 없어요'로 보이지 않게 해요(새로고침 직후 깜빡임).
            <section role="status" className="flex flex-col gap-2 rounded-2xl border border-line bg-surface p-5 text-15 text-muted xl:p-6">
              오늘 먹을 약을 불러오고 있어요.
            </section>
          ) : !serverError && visits.length === 0 ? (
            <FirstPrescriptionGuide name={child.name} onUpload={() => go('upload')} />
          ) : (
            <section className="flex flex-col gap-4 rounded-2xl border border-line bg-surface p-5 xl:flex-row xl:items-center xl:p-6">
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

          {/* 보호자 설문 — 처방을 올려 본 뒤에만, 약 카드 아래에 작게 보여요. 닫으면 이 기기에서는 다시 안 나와요. */}
          {serverLoaded && visits.length > 0 && <SurveyCard />}

          {/* 함께 돌보기·어린이집 투약의뢰서 — MY의 돌봄 메뉴와 같은 곳으로 가요. 내가 등록한 아이에서만 보여요. */}
          {child.role === 'OWNER' && (
            <div className="grid gap-2.5 sm:grid-cols-2">
              <ShortcutCard
                icon={Users}
                title="함께 돌보기"
                sub="가족이나 돌봄 선생님과 복약 일정을 나눠요"
                onClick={() => go('share')}
              />
              <ShortcutCard
                icon={FileText}
                title="어린이집 투약의뢰서"
                sub="어린이집에 보낼 투약의뢰서를 만들어요"
                onClick={() => navigate('/history?tab=daycare')}
              />
            </div>
          )}
        </div>

        {/* ── 데스크톱 오른쪽 단: 아이 정보, 그 아래 알레르기 확인 (색 사용 절제) ── */}
        <aside className="hidden flex-col gap-4 xl:flex">
          <section aria-label="아이 정보" className="flex flex-col gap-4 overflow-hidden rounded-2xl border border-line bg-surface shadow-lift">
            <div className="flex items-center gap-3.5 px-5 pb-4 pt-5">
              <span className={`flex size-12 items-center justify-center rounded-pill text-20 font-bold ${child.gender ? avatarTone(child.gender) : 'bg-surface text-terra-ink'}`} aria-hidden>{child.name[0]}</span>
              <span className="flex flex-1 flex-col">
                <span className="flex items-center gap-1 text-17 font-bold">{child.name}<GenderMark gender={child.gender} size={15} /></span>
                <span className="text-14 text-muted">{[child.age, child.weight].filter(Boolean).join(' · ')}</span>
              </span>
              <Illustration className="w-[72px]" />
            </div>
            <div className="px-5 pb-5">
              <AllergyBadge allergy={child.allergy} block />
            </div>
          </section>
          <AllergyWarningCard check={allergyCheck} />
          {inAside && homeCard}
        </aside>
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
        <DuplicatePrescriptionModal childId={childId} groups={notices.duplicates} onReview={openHealthLog}>
          {pending.length > 0 && (
            <UncheckedPrescriptionPopup childId={childId} pending={pending} go={go} />
          )}
        </DuplicatePrescriptionModal>
      )}
    </AppShell>
  );
}

/** 홈 아래 바로 가기 카드 — 카드마다 따로, 누르면 그 화면으로 가요. */
function ShortcutCard({ icon: Icon, title, sub, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex min-h-[76px] w-full items-center gap-3.5 rounded-2xl border border-line bg-surface p-4 text-left shadow-lift transition-colors hover:bg-paper"
    >
      <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand" aria-hidden>
        <Icon size={22} strokeWidth={1.75} />
      </span>
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="text-16 font-bold">{title}</span>
        <span className="text-13 text-muted">{sub}</span>
      </span>
      <ChevronRight size={20} className="shrink-0 text-muted" aria-hidden />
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

/** 알레르기 — 의료 안전 정보라 팔레트와 별도의 위험 색 + 아이콘으로 구분해요. */
function AllergyBadge({ allergy, block }) {
  if (!allergy) {
    return <span className={`w-fit rounded-pill bg-sunk px-3 py-1.5 text-13 font-semibold text-muted ${block ? 'block' : ''}`}>알레르기 없음</span>;
  }
  return (
    <span className={`inline-flex items-center gap-1.5 border border-danger/30 bg-danger-soft font-semibold text-danger ${block ? 'w-full rounded-xl px-3 py-2.5 text-14' : 'rounded-pill px-3 py-1.5 text-13'}`}>
      <AlertTriangle size={block ? 16 : 14} strokeWidth={2.25} className="shrink-0" aria-hidden />
      {allergy}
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

const courseName = (course) => [course.hospital, course.title].filter(Boolean).join(' · ');
const SLOT_ICON = { '아침': Sun, '점심': Utensils, '저녁': Sunset, '자기 전': Moon };
const hhmm = ([h, m]) => `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;

/** 먹인 사람·시각 한 줄 — 약마다 적지 않고 약 묶음 아래에 한 번만 적어요. */
function GivenLine({ doses }) {
  const text = givenSummary(
    doses.filter((d) => d.given).map((d) => ({ at: d.checkedAt, who: d.checkedByLabel })),
    doses.length,
    { done: careVerb(doses.filter((d) => d.given)).done },
  );
  if (!text) return null;
  return <p className="break-words text-13 text-muted">{text}</p>;
}

/** 약 줄 — 이름 옆에 약 종류 배지, 오른쪽에 양. 먹인 사람·시각은 묶음 아래 한 줄(GivenLine)로.
 * 끝낸 약은 이름을 지우지 않고(취소선 없음) 앞 아이콘을 초록 체크로, '완료' 배지를 붙여 구분해요. */
function CardMedRows({ doses, allergyCheck }) {
  return (
    <>
    <ul className="flex flex-col gap-2">
      {doses.map((d) => (
        <li key={d.key} className="flex items-start gap-2">
          {d.given ? (
            <CircleCheck size={16} strokeWidth={2.5} className="mt-[3px] shrink-0 text-ok" aria-hidden />
          ) : (
            <Pill size={16} className="mt-[3px] shrink-0 text-muted" aria-hidden />
          )}
          <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-1.5 gap-y-1">
            <span className="break-words text-15 font-medium">{d.name}</span>
            {d.given && <span className="rounded-pill bg-brand-soft px-1.5 text-12 font-semibold text-brand">완료</span>}
            {isTopical(d) && <span className="rounded-pill bg-sunk px-1.5 text-12 font-semibold text-muted">바르는 약</span>}
            <EfficacyBadge med={d} />
            <AllergyMedBadge check={allergyCheck} medicationId={d.medicationId} name={d.name} />
          </span>
          <span className="max-w-[40%] shrink-0 break-words text-right text-14 font-semibold text-ink">{d.dose}</span>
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
      className="mt-auto min-h-11 self-start rounded-md px-1 text-14 font-semibold text-muted underline underline-offset-4">
      {targets.length === g.doses.length ? '전체 체크 취소' : '취소 가능한 체크만 취소'}
    </button>
  );
}

/** 약 박스 — 처방 1건이면 약 줄만, 여러 건이면 처방마다 작은 제목과 작은 체크 */
function CardMedBox({ g, toggleSlot, saving, allergyCheck }) {
  const courses = byCourse(g.doses);
  const box = 'rounded-xl border border-line bg-paper px-4 py-3 text-ink';
  // 다 끝낸 처방은 은은한 세이지 배경으로 (흐리게 하지 않아 이름·약효를 그대로 읽을 수 있어요)
  const doneBox = 'rounded-xl border border-brand/20 bg-brand-soft/60 px-4 py-3 text-ink';
  if (courses.length === 1) {
    return <div className={`flex flex-col gap-2 ${g.done ? doneBox : box}`}><CardMedRows doses={g.doses} allergyCheck={allergyCheck} /></div>;
  }
  return (
    <div className="flex flex-col gap-2.5">
      {courses.map((c) => (
        <div key={c.course.id} className={`flex flex-col gap-2 ${c.done ? doneBox : box}`}>
          <div className="flex items-center gap-2">
            <span className="min-w-0 flex-1 break-words text-12 font-semibold text-muted">
              {courseName(c.course)}
            </span>
            {(!c.done || cancellable(c.doses).length > 0) ? (
            <button
              type="button"
              aria-label={`${courseName(c.course)} 처방 ${c.done ? (cancellable(c.doses).length === c.doses.length ? '체크 취소' : '취소 가능한 체크만 취소') : careVerb(c.doses).done}`}
              disabled={saving}
              aria-pressed={c.done}
              onClick={() => toggleSlot({ doses: c.done ? cancellable(c.doses) : c.doses.filter((d) => !d.given), done: c.done })}
              className="-m-2.5 flex size-11 shrink-0 items-center justify-center rounded-full"
            >
              <span className={`flex size-6 items-center justify-center rounded-full border-2 ${
                c.done ? 'border-ok bg-ok text-on-brand' : 'border-edge'}`}>
                {c.done && <Check size={14} strokeWidth={3} aria-hidden />}
              </span>
            </button>
            ) : (
              <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-ok text-on-brand" aria-label="완료">
                <Check size={14} strokeWidth={3} aria-hidden />
              </span>
            )}
          </div>
          <CardMedRows doses={c.doses} allergyCheck={allergyCheck} />
        </div>
      ))}
    </div>
  );
}

/** 카드 한 장의 내용 */
function SlotCard({ g, nextSlot, missed, alarmTimeOf, slots, toggleSlot, onGiven, saving, allergyCheck }) {
  const courses = byCourse(g.doses);
  const multi = courses.length > 1;
  const dayMulti = new Set(slots.flatMap((x) => x.doses.map((d) => d.course.id))).size > 1;
  const source = !multi && dayMulti ? courseName(courses[0].course) : null;
  const now = g.slot === nextSlot && !g.done;
  const late = missed.includes(g.slot) && !g.done;
  const hm = earliestSlotTime(g, alarmTimeOf);
  const i = slots.indexOf(g);
  const after = [...slots.slice(i + 1), ...slots.slice(0, i)].find((x) => !x.done && x !== g);
  const afterHm = after && earliestSlotTime(after, alarmTimeOf);
  const verb = careVerb(g.doses);
  return (
    <article className="flex flex-col gap-3 rounded-2xl border border-line bg-surface p-5 text-ink shadow-lift">
      {g.done ? (
        <>
          <div className="flex items-center gap-2">
            <span className="flex size-9 items-center justify-center rounded-full bg-ok text-on-brand"><Check size={20} strokeWidth={3} aria-hidden /></span>
            <h3 className="text-20 font-bold">{g.slot} 약 다 {verb.done}</h3>
          </div>
          <CardMedBox g={g} toggleSlot={toggleSlot} saving={saving} allergyCheck={allergyCheck} />
          <CancelSlotButton g={g} toggleSlot={toggleSlot} saving={saving} />
          {g.doses.some((d) => d.given && !d.canCancel && !d.isSaving) && (
            <p className="text-13 text-muted">다른 분이 남긴 기록은 여기서 취소할 수 없어요. 주보호자에게 말해 주세요.</p>
          )}
        </>
      ) : (
        <>
          <div className="flex items-center justify-between gap-2">
            <span className={`rounded-pill px-2.5 py-0.5 text-12 font-bold ${now ? 'bg-mark text-mark-ink' : late ? 'bg-mark-soft text-mark-ink' : 'bg-sunk text-muted'}`}>
              {now ? '지금' : late ? '체크 전' : '예정'}{hm ? ` · ${hhmm(hm)}` : ''}
            </span>
            {after && <span className="text-12 text-muted">다음 · {after.slot}{afterHm ? ` ${hhmm(afterHm)}` : ''}</span>}
          </div>
          <h3 className="text-[22px] font-extrabold leading-tight tracking-[-0.02em]">
            {now ? `${g.slot} 약 ${verb.time}` : late ? `${g.slot} 약, ${verb.ask}` : `${g.slot} 약`}
          </h3>
          {source && <p className="-mb-1 break-words text-12 font-semibold text-muted">{source}</p>}
          <CardMedBox g={g} toggleSlot={toggleSlot} saving={saving} allergyCheck={allergyCheck} />
          <button type="button" disabled={saving} onClick={() => onGiven(g)}
            className={`mt-auto flex min-h-12 items-center justify-center gap-1.5 rounded-xl text-16 font-bold ${
              now || late ? 'bg-brand text-on-brand' : 'text-brand ring-1 ring-inset ring-line'}`}>
            <Check size={18} strokeWidth={3} aria-hidden />
            {!now && !late ? `미리 ${multi ? '다 ' : ''}${verb.done}` : `${multi ? '다 ' : ''}${verb.done}`}
          </button>
          <CancelSlotButton g={g} toggleSlot={toggleSlot} saving={saving} />
          {g.doses.some((d) => d.given && !d.canCancel && !d.isSaving) && (
            <p className="text-13 text-muted">다른 분이 남긴 기록은 여기서 취소할 수 없어요. 주보호자에게 말해 주세요.</p>
          )}
        </>
      )}
    </article>
  );
}

function DoseCarousel({ slots, nextSlot, missed, alarmTimeOf, toggleSlot, allergyCheck }) {
  const n = slots.length;
  if (!n) return <h2 className="text-18 font-bold text-brand">오늘 먹을 약</h2>;
  const doneCount = slots.filter((x) => x.done).length;
  const items = slots.map((x) => {
    const Icon = SLOT_ICON[x.slot] ?? Clock;
    const sub = x.done ? `✓ ${careVerb(x.doses).done}` : x.slot === nextSlot ? '지금' : missed.includes(x.slot) ? '체크 전' : hhmm(earliestSlotTime(x, alarmTimeOf));
    // 지금 먹일 때인 탭은 골랐을 때 진한 녹색으로 강조해요(아래 카드의 '먹였어요' 버튼과 같은 색).
    const strong = x.slot === nextSlot && !x.done;
    return {
      key: x.slot,
      label: `${x.slot}, ${sub}`,
      strong,
      tab: ({ on }) => {
        const lit = strong && on;
        return (
          <>
            <Icon size={18} className={lit ? 'text-on-brand' : x.done ? 'text-ok' : 'text-ink'} aria-hidden />
            <b className="text-13">{x.slot}</b>
            <span className={`text-12 ${lit ? 'font-bold text-mark' : x.done ? 'text-ok' : x.slot === nextSlot ? 'font-bold text-terra-ink' : missed.includes(x.slot) ? 'font-semibold text-mark-ink' : 'text-muted'}`}>{sub}</span>
          </>
        );
      },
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
      renderHeading={() => (
        <p className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-2">
          <span role="heading" aria-level={2} className="whitespace-nowrap text-18 font-bold text-brand">오늘 먹을 약</span>
          <span className="whitespace-nowrap text-13 font-semibold text-muted">{doneCount} / {n} 완료</span>
        </p>
      )}
    />
  );
}
