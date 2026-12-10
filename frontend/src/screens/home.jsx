import { useEffect, useState, useRef, useId } from 'react';
import { useNavigate } from 'react-router-dom';
import { Sun, Utensils, Sunset, Moon, Pill, AlertTriangle, ArrowRight, Check, ChevronLeft, ChevronRight, Clock, FileText, ScanLine, UserPlus } from 'lucide-react';
import { MedicationRequestHomeStatus, requestableDays } from './medicationRequest.jsx';
import { AppShell } from '../components/ui/layout.jsx';
import { SLOT_TIME, dateParts, fromKey, groupBySlot, useRecords, useToday } from '../state/records.jsx';
import { useSelectedChild } from '../state/selectedChild.jsx';
import { DayDoseNotices, byCourse } from './doseSlots.jsx';
import { startGuideFor } from './fe2Draft.js';
import { isTopical } from '../api/prescriptionConfirm.js';
import { efficacyOf } from '../data/efficacy.js';
import { useAddChildConsent } from '../components/child/AddChildConsent.jsx';
import { GenderMark, avatarTone } from '../components/child/gender.jsx';
import { AsNeededCards } from '../components/rx/guide.jsx';

const DOC_NAME = { PRESCRIPTION: '처방전', PILL_BAG: '약봉투' };

/**
 * 약 이름 아래 약효 분류 배지 (해열진통제, 항생제 등).
 * 분류는 식약처 허가 정보로 검수한 약 데이터(drug_refs.json)에서 제품 이름 → 성분 순으로 찾아요.
 * 찾지 못한 약은 짐작하지 않고 배지를 그리지 않아요.
 * 마우스를 올리면(title) 효능 한 줄 설명이 보여요.
 * inline-flex라서 먹인 약의 취소선이 배지까지 내려오지 않아요.
 */
const EfficacyBadge = ({ med, dim }) => {
  const info = efficacyOf(med);
  if (!info) return null;
  const tone = dim ? 'border-line bg-surface text-muted' : 'border-transparent bg-lav text-lav-ink';
  return (
    <span
      title={info.summary ?? undefined}
      className={`inline-flex max-w-full items-center rounded-pill border px-2 py-px text-12 font-semibold ${tone}`}
    >
      <span className="sr-only">약효 분류: </span>
      <span className="break-keep">{info.label}</span>
    </span>
  );
};


/**
 * 홈 — 지금 고른 아이 기준으로 오늘 먹을 약, 확인할 처방, 최근 기록을 한눈에 보여요.
 * 먹였어요 체크는 기록 탭의 복약 달력과 같은 데이터를 써요.
 */
export function HomeScreen({ go, onTab }) {
  const { childId, child, status: childStatus, loadError, refreshChildren } = useSelectedChild();
  const records = useRecords();
  const { activeCourse, dosesOn, guidesOf, toggleSlot, visitsOf, serverLoaded, serverError, reloadServer, alarmTimeOf } = records;
  const navigate = useNavigate();
  const addFlow = useAddChildConsent(go);
  const openHealthLog = () => navigate('/history?tab=health');
  // 자정이 지나면 오늘 날짜가 바뀌어 오늘 먹을 약도 새로 그려요.
  const today = useToday();
  const now = useNow();
  const care = childId ? activeCourse(childId, today) : null;
  const rows = childId
    ? visitsOf(childId).map((v) => {
        const p = dateParts(v.date);
        return { ...v, month: `${p.month}월`, day: p.day, medCount: v.meds.length };
      })
    : [];
  const pending = rows.filter((r) => r.status);
  const doses = childId ? dosesOn(childId, today) : [];
  // 투약의뢰서는 주보호자만 써요. 오늘이 아니어도 처방 복용 기간 안에 정해진 때에 아직 안 먹인 약이 있는 날이 있으면 만들 수 있어요.
  const isOwner = child?.role !== 'CAREGIVER';
  const canRequest = isOwner && requestableDays(records, childId, today).length > 0;
  const requestButton = (
    <button
      type="button"
      onClick={() => go('medication-request')}
      className="flex min-h-14 w-full items-center gap-3 border-t border-line px-5 py-3.5 text-left transition-colors hover:bg-paper xl:px-6"
    >
      <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-soft text-brand">
        <FileText size={18} strokeWidth={2} aria-hidden />
      </span>
      <span className="flex-1 text-15 font-semibold text-ink">투약의뢰서 만들기</span>
      <ChevronRight size={18} className="shrink-0 text-muted" aria-hidden />
    </button>
  );
  const careGuide = care ? guidesOf(childId).find((g) => g.visitId === care.visitId) : null;
  const dayOf = (course) => Math.round((fromKey(today) - fromKey(course.start)) / 86400000) + 1;
  // 오늘 먹을 약이 나온 처방들(목록과 같은 순서). 약이 없으면 지금 먹는 처방 하나만 보여요.
  const todayCourses = [...new Map(doses.map((d) => [d.course.id, d.course])).values()];
  const headerCourses = todayCourses.length ? todayCourses : care ? [care] : [];
  const todayLabel = fromKey(today).toLocaleDateString('ko-KR', { month: 'long', day: 'numeric', weekday: 'long' });

  // 아이 목록을 아직 받는 중이거나 받지 못했으면 '아이 없음'으로 보이지 않게 따로 보여요.
  if (!child && childStatus !== 'ready') {
    const failed = childStatus === 'error';
    return (
      <AppShell tab="home" onTab={onTab} width="wide">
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
      <AppShell tab="home" onTab={onTab} width="wide">
        <div className="flex flex-1 flex-col items-center justify-center gap-5 px-5 py-16 text-center">
          <Illustration className="w-[150px]" />
          <p className="text-20 font-bold">먼저 아이를 등록해 주세요</p>
          <button type="button" onClick={addFlow.start} className="inline-flex h-13 items-center gap-2 rounded-lg bg-brand px-6 text-16 font-semibold text-on-brand hover:bg-brand-hover">
            <UserPlus size={19} aria-hidden />아이 추가하기
          </button>
          {addFlow.modal}
        </div>
      </AppShell>
    );
  }

  const slots = groupBySlot(doses);
  // 오늘 먹을 약이 두 처방 이상에서 왔는지 — 그럴 때만 처방별로 칸을 나눠요.
  // 다음 복용 — 배너와 같은 기준(지난 때를 놓쳤으면 다가오는 때)이에요.
  const dosePlan = doseTarget(slots, alarmTimeOf, now);
  const nextSlot = dosePlan?.target.group.slot;

  // 처방 올리기는 약이 없을 때 빈 카드에 이미 버튼이 있어서 그땐 빼요.
  const shortcuts = [
    care && { key: 'upload', label: '처방 올리기', icon: ScanLine, tile: 'bg-mark', chip: 'bg-mark text-ink', onClick: () => go('upload') },
    // 가이드·챗봇은 하단 탭(모바일)·왼쪽 메뉴(PC)에 같은 곳이 있어서 바로가기에서 뺐어요.
  ].filter(Boolean);

  return (
    <AppShell tab="home" onTab={onTab} width="wide">
      <div className="flex flex-col gap-4 px-4 pb-6 pt-1 min-[390px]:px-5 xl:grid xl:grid-cols-[minmax(0,1fr)_340px] xl:items-start xl:gap-x-8 xl:gap-y-6 xl:px-0 xl:pb-14 xl:pt-6">
        {/* ── 인사: 모바일은 크림 옐로 카드 + 일러스트, 데스크톱은 바탕 위 텍스트로 절제 ── */}
        <section className="relative overflow-hidden rounded-2xl bg-mark-soft px-4 py-3 xl:col-span-2 xl:flex xl:items-end xl:justify-between xl:rounded-none xl:bg-transparent xl:p-0">
          <div className="flex flex-col gap-1">
            <p className="text-14 font-semibold text-terra-ink">{todayLabel}</p>
            <h1 className="flex items-center gap-1.5 text-22 font-bold leading-[1.3] tracking-[-0.02em] xl:text-32">
              {child.name}의 하루
              <GenderMark gender={child.gender} size={20} />
            </h1>
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-1.5 xl:hidden">
            <span className="rounded-pill bg-surface px-3 py-1.5 text-13 font-semibold">{[child.age, child.weight].filter(Boolean).join(' · ')}</span>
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
          {/* 다음 복약 — 아직 먹이지 않은 첫 때와 남은 시간(알림 시각 기준). 모두 먹였으면 아래 카드가 알려 줘요. */}


          {/* 오늘 먹을 약 — 화면의 핵심. 세이지 계열 */}
          {care ? (
            <section aria-labelledby="today-meds" className="overflow-hidden rounded-2xl border border-line bg-surface">
              <DoseCarousel
                key={`${childId}|${today}`}
                slots={slots}
                nextSlot={nextSlot}
                missed={dosePlan?.missed ?? []}
                alarmTimeOf={alarmTimeOf}
                toggleSlot={toggleSlot}
              />
              <DayDoseNotices doses={doses} className="border-t border-line px-4 py-3" />
              <div className="flex flex-col gap-3 border-t border-line px-4 py-4">
                <h3 className="text-15 font-bold">복용 중인 처방</h3>
                <ul className="flex flex-col gap-1" aria-label="복용 중인 처방">
                  {headerCourses.map((c) => {
                    const p = dateParts(c.start);
                    const guide = guidesOf(childId).find((g) => g.visitId === c.visitId);
                    const prescriptionId = Number(String(c.visitId).replace(/^rx/, '')) || null;
                    const sameHospital = new Set(headerCourses.map((x) => x.hospital)).size === 1;
                    return (
                      <li key={c.id} className="flex items-start gap-2">
                        {/* 모바일에서 말줄임으로 잘리지 않게 줄바꿈해요. */}
                        <span className="min-w-0 flex-1 break-keep py-1 text-13 text-ok">
                          {[`${p.month}월 ${p.day}일`, DOC_NAME[c.sourceType], c.title, !sameHospital && c.hospital, `${c.days}일 중 ${dayOf(c)}일째`].filter(Boolean).join(' · ')}
                        </span>
                        {guide ? (
                          <button type="button" onClick={() => go('guide', { guideId: guide.id })} className="-my-1.5 inline-flex min-h-11 shrink-0 items-center rounded-pill px-2 text-13 font-semibold text-brand underline-offset-2 hover:underline">
                            가이드 보기
                          </button>
                        ) : prescriptionId ? (
                          <button type="button" onClick={() => startGuideFor({ prescriptionId, childId }, go)} className="-my-1.5 inline-flex min-h-11 shrink-0 items-center rounded-pill px-2 text-13 font-semibold text-terra-ink underline-offset-2 hover:underline">
                            가이드 만들기
                          </button>
                        ) : null}
                      </li>
                    );
                  })}
                </ul>
                <button type="button" onClick={() => go('share')}
                  className="min-h-11 rounded-lg border border-line bg-surface px-3 text-14 font-semibold text-brand">
                  복약 일정 공유하기
                </button>
              </div>

              {careGuide?.asNeededMeds?.length > 0 ? (
                <div className="flex flex-col gap-2.5 border-t border-line bg-paper/50 px-5 py-4">
                  <h3 className="text-15 font-bold">필요할 때 먹는 약</h3>
                  <AsNeededCards meds={careGuide.asNeededMeds} compact />
                </div>
              ) : careGuide?.asNeeded && (
                <p className="flex items-start gap-2.5 border-t border-line bg-paper/50 px-5 py-3.5 text-14">
                  <Clock size={18} strokeWidth={1.75} className="mt-0.5 shrink-0 text-muted" aria-hidden />
                  {careGuide.asNeeded}
                </p>
              )}
              {/* 투약의뢰서 만들기 — 어린이집에 약을 맡길 때. 나이와 상관없이, 정해진 때에 아직 안 먹인 약이 있는 날이 있을 때만(필요할 때 먹는 약만 있으면 맡길 약이 없어요). 주보호자만 */}
              {canRequest && requestButton}
            </section>
          ) : !serverLoaded ? (
            // 기록을 아직 받는 중이면 '약이 없어요'로 보이지 않게 해요(새로고침 직후 깜빡임).
            <section role="status" className="flex flex-col gap-2 rounded-2xl border border-line bg-surface p-5 text-15 text-muted xl:p-6">
              오늘 먹을 약을 불러오고 있어요.
            </section>
          ) : (
            <section className="flex flex-col gap-4 rounded-2xl border border-line bg-surface p-5 xl:flex-row xl:items-center xl:p-6">
              <span className="flex size-14 shrink-0 items-center justify-center rounded-2xl bg-mark" aria-hidden>
                <ScanLine size={26} strokeWidth={1.75} />
              </span>
              <span className="flex flex-1 flex-col gap-1">
                <span className="text-18 font-bold">지금 먹고 있는 약이 없어요</span>
                <span className="text-14 text-terra-ink">처방전 사진을 올리면 복약 일정과 가이드를 만들어 드려요.</span>
              </span>
              <button type="button" onClick={() => go('upload')} className="h-13 shrink-0 rounded-lg bg-brand px-6 text-16 font-semibold text-on-brand hover:bg-brand-hover">처방 올리기</button>
            </section>
          )}

          {/* 확인 전 처방 — 가장 최근 것만 카드로 보여 주고, 나머지는 건강기록에서 확인해요. */}
          {pending.slice(0, 1).map((r) => (
            <button
              key={r.id}
              type="button"
              onClick={() => {
                go('confirm', { prescriptionId: r.prescriptionId });
              }}
              className="flex items-center gap-3.5 rounded-xl bg-mark px-4 py-3.5 text-left"
            >
              <span className="flex size-11 shrink-0 items-center justify-center rounded-pill bg-surface" aria-hidden>
                <ScanLine size={21} strokeWidth={1.9} />
              </span>
              <span className="flex flex-1 flex-col gap-0.5">
                <span className="text-15 font-bold">확인하지 않은 처방이 있어요</span>
                <span className="text-14">{r.month} {r.day}일 {r.title}{r.sourceType ? ` (${DOC_NAME[r.sourceType]})` : ''}, 약 {r.medCount}개. 약 내용을 확인하면 가이드를 만들어요.</span>
              </span>
              <ChevronRight size={20} className="shrink-0" aria-hidden />
            </button>
          ))}
          {pending.length > 1 && (
            <button type="button" onClick={openHealthLog} className="-mt-2 inline-flex min-h-11 items-center gap-0.5 self-end rounded-md px-2 text-14 font-semibold text-mark-ink hover:bg-mark-soft">
              확인하지 않은 처방 {pending.length - 1}개 더 보기<ChevronRight size={16} aria-hidden />
            </button>
          )}


          {/* 어린이집 투약 요청·결과 상태 */}
          {/* 오늘 먹는 처방이 없어 위 카드가 안 보여도, 앞으로 먹을 처방이 있으면 미리 쓸 수 있게 같은 버튼을 따로 보여요. */}
          {!care && canRequest && <section className="overflow-hidden rounded-2xl border border-line bg-surface [&>button]:border-t-0">{requestButton}</section>}
          {isOwner && <MedicationRequestHomeStatus childId={childId} />}

          {/* 바로가기 — 모바일: 첫 칸은 넓게, 나머지는 반 칸 */}
          {shortcuts.length > 0 && <nav aria-label="바로가기" className="grid grid-cols-2 gap-2.5 xl:hidden">
            {shortcuts.map((s, i) => {
              const wide = s.key === 'upload';
              return (
                <button
                  key={s.key}
                  type="button"
                  onClick={s.onClick}
                  className={`flex gap-3 rounded-xl px-4 text-left ${s.tile} ${wide ? 'col-span-2 min-h-[64px] items-center' : 'min-h-[88px] flex-col items-start justify-between py-3.5'}`}
                >
                  <span className={`flex size-9 items-center justify-center rounded-pill bg-surface/80 ${s.key === 'chat' ? 'text-lav-ink' : 'text-brand'}`} aria-hidden>
                    <s.icon size={19} strokeWidth={1.9} />
                  </span>
                  <span className="flex flex-1 items-center justify-between self-stretch">
                    <span className="text-15 font-bold">{s.label}</span>
                    <ArrowRight size={17} className="text-muted" aria-hidden />
                  </span>
                </button>
              );
            })}
          </nav>}

          {/* 최근 병원 기록 — 카드 대신 줄로 나눈 목록 */}
          <section className="flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <h2 className="text-17 font-bold">최근 병원 기록</h2>
              <button type="button" onClick={openHealthLog} className="flex min-h-11 items-center gap-0.5 pl-2 text-14 font-semibold text-muted hover:text-ink">
                전체 보기<ChevronRight size={16} aria-hidden />
              </button>
            </div>
            {rows.length ? (
              <ul className="divide-y divide-line rounded-xl border border-line bg-surface">
                {rows.slice(0, 3).map((r) => (
                  <li key={r.id}>
                    <button
                      type="button"
                      onClick={() => {
                        const guideId = guidesOf(childId).find((g) => g.visitId === r.id)?.id;
                        if (r.status) {
                          go('confirm', { prescriptionId: r.prescriptionId });
                        }
                        else if (guideId) go('guide', { guideId });
                        else openHealthLog();
                      }}
                      className="flex w-full items-center gap-3.5 px-4 py-3.5 text-left hover:bg-paper/60"
                    >
                      <span className="flex w-11 shrink-0 flex-col items-center rounded-xl bg-sunk py-1.5">
                        <span className="text-12 font-semibold leading-tight text-muted">{r.month}</span>
                        <span className="text-18 font-bold leading-tight">{r.day}<span className="text-12 font-semibold">일</span></span>
                      </span>
                      <span className="flex min-w-0 flex-1 flex-col">
                        <span className="truncate text-15 font-semibold">{r.title}</span>
                        <span className="truncate text-13 text-muted">{r.hospital}{r.sourceType ? ` · ${DOC_NAME[r.sourceType]}` : ''}{r.medCount ? ` · 약 ${r.medCount}개` : ''}</span>
                      </span>
                      {r.status && <span className="shrink-0 rounded-pill bg-mark px-2.5 py-1 text-12 font-semibold">{r.status}</span>}
                      <ChevronRight size={18} className="shrink-0 text-muted" aria-hidden />
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p role="status" className="rounded-xl border border-line bg-surface px-4 py-6 text-center text-15 text-muted">{serverLoaded ? '아직 올린 처방이 없어요.' : '병원 기록을 불러오고 있어요.'}</p>
            )}
          </section>
        </div>

        {/* ── 데스크톱 오른쪽 단: 아이 정보 + 바로가기 (색 사용 절제) ── */}
        <aside className="hidden flex-col gap-4 xl:flex">
          <section aria-label="아이 정보" className="flex flex-col gap-4 overflow-hidden rounded-2xl border border-line bg-surface">
            <div className="flex items-center gap-3.5 bg-mark-soft px-5 pb-4 pt-5">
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

          {shortcuts.length > 0 && <nav aria-label="바로가기" className="divide-y divide-line rounded-2xl border border-line bg-surface">
            {shortcuts.map((s) => (
              <button key={s.key} type="button" onClick={s.onClick} className="flex min-h-[60px] w-full items-center gap-3 px-4 text-left first:rounded-t-2xl last:rounded-b-2xl hover:bg-paper/60">
                <span className={`flex size-9 shrink-0 items-center justify-center rounded-xl ${s.chip}`} aria-hidden>
                  <s.icon size={18} strokeWidth={1.9} />
                </span>
                <span className="flex-1 text-15 font-semibold">{s.label}</span>
                <ChevronRight size={18} className="text-muted" aria-hidden />
              </button>
            ))}
          </nav>}
        </aside>
      </div>
    </AppShell>
  );
}

/** 알레르기 — 의료 안전 정보라 팔레트와 별도의 위험 색 + 아이콘으로 구분해요. */
/** 1분마다 지금 시각을 새로 받아요(남은 시간 표시용). */
function useNow() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 60_000);
    return () => clearInterval(t);
  }, []);
  return now;
}

/** [18, 30] → '오후 6:30' */
const clockText = ([h, m]) => `${h < 12 ? '오전' : '오후'} ${h % 12 || 12}:${String(m).padStart(2, '0')}`;
/** 80 → '1시간 20분' */
const durationText = (min) => [Math.floor(min / 60) && `${Math.floor(min / 60)}시간`, min % 60 && `${min % 60}분`].filter(Boolean).join(' ') || '1분';

/**
 * 다음 복약 배너 — 오늘 아직 체크하지 않은 때 가운데 지금 볼 때 하나, 남은 시간, 바로 체크하는 버튼.
 * 시각은 그 처방의 알림 시각(alarmTimeOf)이고, 처방이 여럿이면 가장 이른 시각이에요.
 * - 정해진 시각부터 1시간 안: '먹일 시간이에요'
 * - 그 밖에는 다음에 올 때까지 남은 시간
 * - 지난 때를 체크하지 않았으면 '아직 체크하지 않았어요'라고만 알려요. 놓친 약을 지금 먹이라고 하지 않아요
 *   (놓쳤을 때 어떻게 할지는 약마다 달라서 가이드·약사 안내를 따라요).
 * 오늘 약을 모두 체크했으면 보이지 않아요(아래 '오늘 먹을 약' 카드가 알려 줘요).
 */
const DUE_WINDOW_MIN = 60;
/** 오늘 체크하지 않은 때 가운데 지금 볼 때(target)와 놓친 때(missed). 배너와 목록의 '다음 복용' 표시가 같이 써요. */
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


const SLOT_ICON = { '아침': Sun, '점심': Utensils, '저녁': Sunset, '자기 전': Moon };
const hhmm = ([h, m]) => `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;

/** 약 줄 — 이름 옆에 약 종류 배지, 오른쪽에 양 */
function CardMedRows({ doses, dark, dim }) {
  return (
    <ul className={`flex flex-col gap-2 ${dim ? 'opacity-60' : ''}`}>
      {doses.map((d) => (
        <li key={d.key} className="flex items-center gap-2">
          <Pill size={16} className={`shrink-0 ${dark ? 'text-brand-soft' : 'text-muted'}`} aria-hidden />
          <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-1.5 gap-y-1">
            <span className={`break-words text-15 font-medium ${d.given ? 'line-through' : ''}`}>{d.name}</span>
            {isTopical(d) && <span className="rounded-pill bg-sunk px-1.5 text-12 font-semibold text-muted">바르는 약</span>}
            <EfficacyBadge med={d} dim={false} />
          </span>
          <span className={`max-w-[40%] shrink-0 break-words text-right text-14 font-semibold ${dark ? 'text-on-brand' : 'text-ink'}`}>{d.dose}</span>
        </li>
      ))}
    </ul>
  );
}

/** 약 박스 — 처방 1건이면 약 줄만, 여러 건이면 처방마다 작은 제목과 작은 체크 */
function CardMedBox({ g, dark, toggleSlot, saving }) {
  const courses = byCourse(g.doses);
  const box = dark ? 'bg-brand-active/45 text-on-brand' : 'bg-paper text-ink';
  if (courses.length === 1) {
    return <div className={`rounded-xl px-4 py-3.5 ${box}`}><CardMedRows doses={g.doses} dark={dark} /></div>;
  }
  return (
    <div className={`flex flex-col rounded-xl px-4 py-1 ${box}`}>
      {courses.map((c, i) => (
        <div key={c.course.id} className={`flex flex-col gap-2 py-3 ${i ? `border-t ${dark ? 'border-on-brand/15' : 'border-line'}` : ''}`}>
          <div className="flex items-center gap-2">
            <span className={`min-w-0 flex-1 truncate text-12 font-semibold ${dark ? 'text-brand-soft' : 'text-muted'}`}>
              {[c.course.hospital, c.course.title].filter(Boolean).join(' · ')}
            </span>
            <button
              type="button"
              aria-label={`${c.course.hospital} 처방 ${c.done ? '체크 취소' : '먹였어요'}`}
              disabled={saving}
              aria-pressed={c.done}
              onClick={() => toggleSlot({ doses: c.done ? c.doses : c.doses.filter((d) => !d.given), done: c.done })}
              className="-m-2.5 flex size-11 shrink-0 items-center justify-center rounded-full"
            >
              <span className={`flex size-6 items-center justify-center rounded-full border-2 ${
                c.done ? (dark ? 'border-on-brand bg-on-brand text-brand' : 'border-ok bg-ok text-on-brand')
                  : dark ? 'border-on-brand/60' : 'border-edge'}`}>
                {c.done && <Check size={14} strokeWidth={3} aria-hidden />}
              </span>
            </button>
          </div>
          <CardMedRows doses={c.doses} dark={dark} dim={c.done} />
        </div>
      ))}
    </div>
  );
}

/* 순환 스택 — 시안 B1 v5와 같은 값(11px·0.95배씩, 뒤로 넣기 0.5초, 올라오기 0.32초, 스와이프 40px) */
/** 카드 한 장의 내용 */
function SlotCard({ g, nextSlot, missed, alarmTimeOf, slots, toggleSlot, onGiven, saving }) {
  const courses = byCourse(g.doses);
  const multi = courses.length > 1;
  const dayMulti = new Set(slots.flatMap((x) => x.doses.map((d) => d.course.id))).size > 1;
  const source = !multi && dayMulti ? [courses[0].course.hospital, courses[0].course.title].filter(Boolean).join(' · ') : null;
  const now = g.slot === nextSlot && !g.done;
  const late = missed.includes(g.slot) && !g.done;
  const hm = earliestSlotTime(g, alarmTimeOf);
  const i = slots.indexOf(g);
  const after = [...slots.slice(i + 1), ...slots.slice(0, i)].find((x) => !x.done && x !== g);
  const afterHm = after && earliestSlotTime(after, alarmTimeOf);
  const dark = now;
  return (
    <article className={`flex flex-col gap-3 rounded-2xl p-5 shadow-paper ${
      dark ? 'bg-brand text-on-brand' : late ? 'bg-mark-soft text-ink' : 'bg-surface text-ink'}`}>
      {g.done ? (
        <>
          <div className="flex items-center gap-2">
            <span className="flex size-9 items-center justify-center rounded-full bg-ok text-on-brand"><Check size={20} strokeWidth={3} aria-hidden /></span>
            <h3 className="text-20 font-bold">{g.slot} 약 다 먹였어요</h3>
          </div>
          <CardMedBox g={g} dark={false} toggleSlot={toggleSlot} saving={saving} />
          <button type="button" disabled={saving} onClick={() => toggleSlot({ doses: g.doses, done: true })}
            className="mt-auto min-h-11 self-start rounded-md px-1 text-14 font-semibold text-muted underline underline-offset-4">전체 체크 취소</button>
        </>
      ) : (
        <>
          <div className="flex items-center justify-between gap-2">
            <span className={`rounded-pill px-2.5 py-0.5 text-12 font-bold ${dark ? 'bg-mark text-mark-ink' : late ? 'bg-surface text-mark-ink' : 'bg-sunk text-muted'}`}>
              {now ? '지금' : late ? '체크 전' : '예정'}{hm ? ` · ${hhmm(hm)}` : ''}
            </span>
            {after && <span className={`text-12 ${dark ? 'text-brand-soft' : 'text-muted'}`}>다음 · {after.slot}{afterHm ? ` ${hhmm(afterHm)}` : ''}</span>}
          </div>
          <h3 className="text-[22px] font-extrabold leading-tight tracking-[-0.02em]">
            {now ? `${g.slot} 약 먹일 시간이에요` : late ? `${g.slot} 약, 먹였나요?` : `${g.slot} 약`}
          </h3>
          {source && <p className={`-mb-1 truncate text-12 font-semibold ${dark ? 'text-brand-soft' : 'text-muted'}`}>{source}</p>}
          <CardMedBox g={g} dark={dark} toggleSlot={toggleSlot} saving={saving} />
          <button type="button" disabled={saving} onClick={() => onGiven(g)}
            className={`mt-auto flex min-h-12 items-center justify-center gap-1.5 rounded-xl text-16 font-bold ${
              dark ? 'bg-surface text-brand' : late ? 'bg-brand text-on-brand' : 'text-brand ring-1 ring-inset ring-line'}`}>
            <Check size={18} strokeWidth={3} aria-hidden />
            {multi ? '다 먹였어요' : '먹였어요'}
          </button>
        </>
      )}
    </article>
  );
}

function DoseCarousel({ slots, nextSlot, missed, alarmTimeOf, toggleSlot }) {
  const n = slots.length;
  const [cur, setCur] = useState(() => Math.max(0, slots.findIndex((x) => x.slot === nextSlot)));
  const [fly, setFly] = useState(null); // { slot, dir } — 옆으로 빠졌다 들어가는 카드
  const x0 = useRef(null);
  const lock = useRef(false);
  const [saving, setSaving] = useState(false);
  const timer = useRef(null);
  useEffect(() => () => clearTimeout(timer.current), []);
  const uid = useId();
  if (!n) return <h2 id="today-meds" className="px-4 pt-4 text-18 font-bold text-brand">오늘 먹을 약</h2>;
  const index = ((cur % n) + n) % n;
  const reduce = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

  // dir: 1 = 다음(맨 앞 카드가 맨 뒤로), -1 = 이전(맨 뒤 카드가 맨 앞으로), 0 = 탭·점으로 바로 가기
  const go = (to, dir = 0, afterSave = false) => {
    if (fly || (lock.current && !afterSave)) return;
    const next = ((to % n) + n) % n;
    if (next === index) return;
    if (dir && !reduce) setFly({ slot: slots[dir === 1 ? index : next].slot, dir, key: Date.now() });
    else setFly(null);
    setCur(next);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setFly(null), 550);
  };
  const save = async (group, advance = false) => {
    if (lock.current || fly) return false;
    lock.current = true;
    setSaving(true);
    try {
      const ok = await toggleSlot(group);
      if (ok === true && advance) go(index + 1, 1, true);
      return ok;
    } finally {
      lock.current = false;
      setSaving(false);
    }
  };
  const doneCount = slots.filter((x) => x.done).length;
  const sub = (x) => (x.done ? '✓ 먹였어요' : x.slot === nextSlot ? '지금' : missed.includes(x.slot) ? '체크 전' : (earliestSlotTime(x, alarmTimeOf) ? hhmm(earliestSlotTime(x, alarmTimeOf)) : ''));

  return (
    <section aria-label="먹는 때별 약" aria-roledescription="carousel" className="flex flex-col gap-3 overflow-hidden px-4 pb-4 pt-3">
      <div className="flex items-center gap-2">
        <p className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-2">
          <span id="today-meds" role="heading" aria-level={2} className="whitespace-nowrap text-18 font-bold text-brand">오늘 먹을 약</span>
          <span className="whitespace-nowrap text-13 font-semibold text-muted">{doneCount} / {n} 먹였어요</span>
        </p>
        <button type="button" aria-label="이전 먹는 때" disabled={n < 2 || saving || Boolean(fly)} onClick={() => go(index - 1, -1)}
          className="flex size-11 items-center justify-center rounded-full bg-surface text-ink ring-1 ring-inset ring-line"><ChevronLeft size={20} aria-hidden /></button>
        <button type="button" aria-label="다음 먹는 때" disabled={n < 2 || saving || Boolean(fly)} onClick={() => go(index + 1, 1)}
          className="flex size-11 items-center justify-center rounded-full bg-surface text-ink ring-1 ring-inset ring-line"><ChevronRight size={20} aria-hidden /></button>
      </div>

      <div className="grid gap-1.5" role="tablist" aria-label="먹는 때" style={{ gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))` }}
        onKeyDown={(e) => {
          const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
          if (!step) return;
          e.preventDefault();
          const to = (index + step + n) % n;
          go(to, step);
          requestAnimationFrame(() => document.getElementById(`${uid}-tab-${to}`)?.focus());
        }}>
        {slots.map((x, i) => {
          const Icon = SLOT_ICON[x.slot] ?? Clock;
          const on = i === index;
          return (
            <button key={x.slot} type="button" role="tab" id={`${uid}-tab-${i}`} aria-controls={`${uid}-panel-${i}`} tabIndex={on ? 0 : -1}
              aria-selected={on} aria-label={`${x.slot}, ${sub(x)}`} onClick={() => go(i)}
              className={`flex flex-col items-center gap-0.5 rounded-lg px-1 py-2 transition-colors ${on ? 'bg-surface ring-2 ring-inset ring-brand' : 'bg-sunk/70'}`}>
              <Icon size={18} className={x.done ? 'text-ok' : 'text-ink'} aria-hidden />
              <b className="text-13">{x.slot}</b>
              <span className={`text-12 ${x.done ? 'text-ok' : x.slot === nextSlot ? 'font-bold text-terra-ink' : missed.includes(x.slot) ? 'font-semibold text-mark-ink' : 'text-muted'}`}>{sub(x)}</span>
            </button>
          );
        })}
      </div>

      <div
        className="select-none"
        style={{ touchAction: 'pan-y', paddingBottom: Math.min(n - 1, 3) * 11 + 1 }}
        onPointerDown={(e) => { x0.current = e.clientX; }}
        onPointerUp={(e) => {
          if (x0.current === null) return;
          const dx = e.clientX - x0.current;
          x0.current = null;
          if (Math.abs(dx) > 40) go(index + (dx < 0 ? 1 : -1), dx < 0 ? 1 : -1);
        }}
        onPointerCancel={() => { x0.current = null; }}
      >
        <div className="relative">
        {slots.map((x, k) => {
          const d = (k - index + n) % n;
          const anim = fly && fly.slot === x.slot ? (fly.dir === 1 ? 'tuck' : 'untuck') : '';
          return (
            <div key={x.slot} className={`hs-card ${anim}`} data-pos={d < 4 ? String(d) : 'far'}
              id={`${uid}-panel-${k}`} role="tabpanel" aria-labelledby={`${uid}-tab-${k}`}
              inert={d !== 0 ? '' : undefined}
              onAnimationEnd={(e) => { if (e.target === e.currentTarget) setFly(null); }}>
              <SlotCard g={x} nextSlot={nextSlot} missed={missed} alarmTimeOf={alarmTimeOf} slots={slots} toggleSlot={save} saving={saving || Boolean(fly)}
                onGiven={(g) => save({ doses: g.doses.filter((d) => !d.given), done: false }, true)} />
            </div>
          );
        })}
        </div>
      </div>

      <div className="-mt-1.5 flex justify-center gap-1.5" aria-hidden>
        {slots.map((x, i) => (
          <i key={x.slot} className={`block h-1.5 rounded-full transition-all ${i === index ? 'w-[18px] bg-brand' : 'w-1.5 bg-line'}`} />
        ))}
      </div>
    </section>
  );
}
