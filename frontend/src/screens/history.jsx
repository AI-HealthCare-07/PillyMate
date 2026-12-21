import { useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ChevronRight, Pill, Plus, ScanLine, Trash2 } from 'lucide-react';
import { AlertDialog } from '../components/ui/AlertDialog.jsx';
import { useLastOpen } from '../components/ui/usePresence.js';
import { Button } from '../components/ui/Button.jsx';
import { Field } from '../components/ui/Field.jsx';
import { Panel, Segmented, Tag } from '../components/ui/misc.jsx';
import { AppShell, Body, Header } from '../components/ui/layout.jsx';
import { GenderMark } from '../components/child/gender.jsx';
import { useSelectedChild } from '../state/selectedChild.jsx';
import { dateParts, todayKey, useRecords, useToday } from '../state/records.jsx';
import { MedicationCalendar } from '../components/records/MedicationCalendar.jsx';
import { forgetPrescriptionDrafts, startGuideFor } from './fe2Draft.js';
import { GuidesPanel } from './guides.jsx';
import { MedicationRequestList, requestableDays } from './medicationRequest.jsx';

const TABS = [
  { value: 'meds', label: '복약' },
  { value: 'guides', label: '가이드' },
  { value: 'health', label: '건강' },
];
// 어린이집 투약(투약의뢰서 작성·목록)은 주보호자에게만 보여요.
const OWNER_TABS = [...TABS, { value: 'daycare', label: '어린이집' }];

/** S-07 기록 — 고른 아이의 복약기록(달력), 가이드, 건강기록(병원 방문 로그), 어린이집 투약을 탭으로 나눠 보여요. */
export function HistoryScreen({ go, onTab }) {
  const { child } = useSelectedChild();
  // 탭은 주소(?tab=guides·?tab=health·?tab=daycare)에 남겨서, 가이드를 보고 뒤로 와도 보던 탭이 그대로 열려요.
  const [params, setParams] = useSearchParams();
  const isOwner = child?.role === 'OWNER';
  const tabs = isOwner ? OWNER_TABS : TABS;
  // 부보호자가 ?tab=daycare로 들어오면 복약기록을 보여요.
  const asked = params.get('tab');
  const tab = tabs.some((t) => t.value === asked) ? asked : 'meds';
  const { reloadServer } = useRecords();
  const setTab = (next) => {
    setParams(next === 'meds' ? {} : { tab: next }, { replace: true });
    // 다른 기기에서 만든 가이드도 보이게, 가이드 탭을 열 때 서버 기록을 다시 받아요(같은 주소라 저절로 받지 않아요).
    if (next === 'guides') reloadServer();
  };

  return (
    <AppShell tab="history" onTab={onTab} width="record" header={
        <Header
          title={
            child ? (
              <span className="inline-flex max-w-full items-center gap-1.5 align-middle">
                <span className="truncate">{child.name}의 기록</span>
                <GenderMark gender={child.gender} size={18} />
              </span>
            ) : (
              '기록'
            )
          }
        />
      }>
      <Body className="gap-5 !pb-5 pt-1 lg:gap-8 lg:!pb-10">
        <Segmented label="기록 종류" value={tab} onChange={setTab} options={tabs} />
        {/* 아이를 바꾸면 달력 월과 열린 복약 기록 팝오버를 초기화해요. */}
        {child && tab === 'meds' && <MedicationCalendar key={child.id} childId={child.id} />}
        {child && tab === 'guides' && <GuidesPanel key={child.id} child={child} go={go} />}
        {/* 아이를 바꾸면 건강기록을 새로 그려요 — 직접 입력하던 병원 기록 폼의 값이 다른 아이에게 넘어가지 않게요. */}
        {child && tab === 'health' && <HealthLog key={child.id} childId={child.id} canWrite={isOwner} go={go} />}
        {isOwner && tab === 'daycare' && <DaycarePanel key={child.id} childId={child.id} go={go} />}
      </Body>
    </AppShell>
  );
}

function DaycarePanel({ childId, go }) {
  const records = useRecords();
  const today = useToday();
  // 투약의뢰서는 주보호자만 써요. 오늘이 아니어도 처방 복용 기간 안에 정해진 때에 아직 안 먹인 약이 있는 날이 있으면 만들 수 있어요.
  const canRequest = requestableDays(records, childId, today).length > 0;

  return (
    <div className="flex flex-col gap-4">
      {/* 투약의뢰서 만들기 — 어린이집에 약을 맡길 때. 나이와 상관없이, 정해진 때에 아직 안 먹인 약이 있는 날이 있을 때만(필요할 때 먹는 약만 있으면 맡길 약이 없어요). 주보호자만 */}
      {canRequest ? (
        <Button onClick={() => go('medication-request')}>투약의뢰서 만들기</Button>
      ) : records.serverError ? (
        <div className="flex flex-col items-start gap-2">
          <p role="alert" className="text-14 text-danger">복약 기록을 불러오지 못했어요.</p>
          <Button variant="secondary" className="h-11" onClick={records.reloadServer}>다시 불러오기</Button>
        </div>
      ) : !records.serverLoaded ? (
        <p role="status" className="text-14 text-muted">복약 기록을 불러오고 있어요.</p>
      ) : (
        <p className="text-14 text-muted">정해진 때에 먹일 약이 남아 있을 때 만들 수 있어요.</p>
      )}
      <MedicationRequestList childId={childId} />
    </div>
  );
}

const DOC_NAME = { PRESCRIPTION: '처방전', PILL_BAG: '약봉투' };

/** 올린 시각 'YYYY-MM-DDTHH:mm…' → '12월 1일 13:49 올림'. 같은 날·같은 병원 처방을 서로 구분하는 데 써요. */
export function uploadedLabel(iso) {
  const m = String(iso ?? '').match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
  return m ? `${Number(m[2])}월 ${Number(m[3])}일 ${m[4]}:${m[5]} 올림` : '';
}

/** 건강기록 카드 꼬리표 — 확인 전이면 상태, 아니면 어떤 문서로 만든 기록인지 */
const visitTag = (v) => (v.status ? v.status : v.source === 'ocr' ? `${DOC_NAME[v.sourceType] ?? '처방전'} 자동 기록` : '직접 기록');

/* ───────────────────────── 건강기록: 병원 방문 로그 ───────────────────────── */

/** canWrite: 주보호자만 직접 기록을 남기고 지워요(서버도 주보호자만 받아요). 부보호자는 보기만 해요. */
function HealthLog({ childId, canWrite, go }) {
  const { visitsOf, addVisit } = useRecords();
  const [adding, setAdding] = useState(false);
  // 지울지 묻는 중인 서버 처방 기록. 지우면 되돌릴 수 없어서 한 번 더 물어요.
  const [deleting, setDeleting] = useState(null);
  // 지울지 묻는 중인 직접 남긴 기록
  const [deletingManual, setDeletingManual] = useState(null);
  const list = visitsOf(childId);

  return (
    <div className="flex flex-col gap-5 lg:grid lg:grid-cols-[minmax(0,1fr)_300px] lg:items-start lg:gap-x-8">
      <div className="flex flex-col gap-4 lg:sticky lg:top-6 lg:col-start-2 lg:row-start-1">
      <div className="flex items-start gap-3 rounded-xl bg-sunk px-4 py-3.5">
        <ScanLine size={20} strokeWidth={1.75} className="mt-0.5 shrink-0 text-brand" aria-hidden />
        <p className="flex-1 text-14">
          처방 올리기에서 처방전을 확인하면 <span className="font-semibold">병원, 날짜, 병명, 약과 며칠분</span>이 여기에 자동으로 남아요.
        </p>
      </div>
      {canWrite && (adding ? (
        <VisitForm
          onCancel={() => setAdding(false)}
          onSave={async (v) => {
            // 서버에 저장한 뒤에만 닫아요. 실패하면 VisitForm이 문구를 보여 주고 적은 값은 그대로 둬요.
            await addVisit({ ...v, childId });
            setAdding(false);
          }}
        />
      ) : (
        <Button variant="secondary" className="w-full gap-1.5" onClick={() => setAdding(true)}>
          <Plus size={18} strokeWidth={2} aria-hidden />직접 기록 남기기
        </Button>
      ))}
      </div>

      <div className="flex min-w-0 flex-col lg:col-start-1 lg:row-start-1">
      {list.length === 0 && !adding && (
        <p className="py-10 text-center text-15 text-muted">아직 남긴 건강기록이 없어요.</p>
      )}

      <ol className="flex flex-col" aria-label="건강기록">
        {list.map((v, i) => {
          const p = dateParts(v.date);
          const newYear = i === 0 || dateParts(list[i - 1].date).year !== p.year;
          return (
            <li key={v.id} className="flex flex-col">
              {newYear && <h3 className={`pb-3 text-14 font-semibold text-muted ${i ? 'pt-3' : ''}`}>{p.year}년</h3>}
              <div className="flex gap-3 lg:gap-4">
                {/* 날짜 + 세로 선 */}
                <div className="flex w-12 shrink-0 flex-col items-center">
                  <span className="text-13 font-semibold text-muted">{p.month}월</span>
                  <span className="text-20 font-bold leading-tight tabular-nums">{p.day}</span>
                  <span className="text-12 text-muted">{p.weekday}</span>
                  {i < list.length - 1 && <span className="mb-1 mt-2 w-px flex-1 bg-line" aria-hidden />}
                </div>
                <Panel className="mb-3 flex min-w-0 flex-1 flex-col gap-3 px-4 py-4 lg:px-5">
                  <div className="flex items-start gap-2">
                    <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                      <p className="break-words text-16 font-semibold">{v.title}</p>
                      <p className="break-words text-14 text-muted">{v.hospital}</p>
                      {v.source === 'ocr' && (v.sourceType || v.uploadedAt) && (
                        <p className="text-13 text-faint">
                          {[v.status ? DOC_NAME[v.sourceType] : null, uploadedLabel(v.uploadedAt)].filter(Boolean).join(' · ')}
                        </p>
                      )}
                    </div>
                    {v.status ? <Tag tone="warn">{visitTag(v)}</Tag> : <Tag tone="faint">{visitTag(v)}</Tag>}
                  </div>
                  {v.meds.length > 0 ? (
                    <ul className="flex flex-wrap gap-1.5" aria-label="처방받은 약">
                      {v.meds.map((m) => (
                        <li key={m.name} className="flex items-center gap-1 rounded-md bg-brand-soft px-2 py-1 text-13 text-ink">
                          <Pill size={13} strokeWidth={2} className="text-brand" aria-hidden />{m.name}
                          {m.days && <span className="text-muted">· {m.days}{/^\d+일$/.test(m.days) ? '분' : ''}</span>}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-13 text-faint">처방받은 약 없음</p>
                  )}
                  {v.note && <p className="text-14 text-muted">{v.note}</p>}
                  {v.prescriptionId && !v.status && <MakeGuide visit={v} go={go} />}
                  <VisitActions
                    visit={v}
                    canRemove={canWrite}
                    onConfirm={() => {
                      go('confirm', { prescriptionId: v.prescriptionId });
                    }}
                    onRemove={() => (v.prescriptionId ? setDeleting(v) : setDeletingManual(v))}
                  />
                </Panel>
              </div>
            </li>
          );
        })}
      </ol>
      </div>
      <DeletePrescriptionDialog visit={deleting} onClose={() => setDeleting(null)} />
      <DeleteHealthRecordDialog visit={deletingManual} onClose={() => setDeletingManual(null)} />
    </div>
  );
}

/**
 * 확정했지만 아직 가이드가 없는 서버 처방 — '가이드 만들기'(실제 처방 번호로 서버 가이드 생성).
 * 만든 가이드와 복약 알림은 가이드 탭에서 봐요. 가이드가 없는 처방의 알림은 MY > 복약 알림에서 바꿔요.
 */
function MakeGuide({ visit: v, go }) {
  const { guidesOf } = useRecords();
  if (guidesOf(v.childId).some((g) => g.visitId === v.id)) return null;
  return (
    <div className="flex items-center gap-2 rounded-lg bg-paper px-3 py-2">
      <span className="min-w-0 flex-1 text-13 text-muted">아직 복약 가이드가 없어요</span>
      <button type="button" onClick={() => startGuideFor({ prescriptionId: v.prescriptionId, childId: v.childId }, go)} className="-my-1.5 inline-flex min-h-11 shrink-0 items-center rounded-md px-2 text-14 font-semibold text-terra-ink hover:underline">
        가이드 만들기
      </button>
    </div>
  );
}

/**
 * 건강기록 카드 아래 버튼.
 * - 확인 전 처방: 처방 확인하기 (복약 가이드는 기록의 가이드 탭에서 봐요)
 * - 서버에 올린 처방: 지우기 (서버에서 지워요)
 * - 직접 남긴 기록: 지우기 (서버에서 지워요. 한 번 더 물어요).
 * 부보호자(canRemove=false)는 지우기 버튼이 없어요.
 */
function VisitActions({ visit: v, canRemove: allowed, onConfirm, onRemove }) {
  const canConfirm = v.source === 'ocr' && Boolean(v.status);
  const canRemove = allowed && (Boolean(v.prescriptionId) || v.source === 'manual');
  if (!canConfirm && !canRemove) return null;

  return (
    <div className="-my-2 flex items-center gap-3">
      {canConfirm && (
        <button
          type="button"
          onClick={onConfirm}
          className="-ml-1 flex min-h-11 items-center gap-0.5 rounded-md px-1 text-14 font-semibold text-brand hover:underline"
        >
          처방 확인하기<ChevronRight size={16} aria-hidden />
        </button>
      )}
      {canRemove && (
        <button
          type="button"
          onClick={onRemove}
          aria-label={`${dateParts(v.date).month}월 ${dateParts(v.date).day}일 ${v.hospital} 기록 지우기`}
          className={`flex min-h-11 items-center gap-1 rounded-md px-1 text-13 font-medium text-muted hover:text-danger ${canConfirm ? '-mr-1 ml-auto' : '-ml-1'}`}
        >
          <Trash2 size={14} aria-hidden />지우기
        </button>
      )}
    </div>
  );
}

/** 서버 처방 기록 지우기 확인 — 지우면 약·복약 일정·가이드도 함께 사라지고 되돌릴 수 없어요. */
function DeletePrescriptionDialog({ visit: current, onClose }) {
  const { deletePrescription } = useRecords();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  // 닫힐 때도 다른 다이얼로그처럼 사라지는 움직임을 보이도록, 닫히는 동안 마지막 처방 내용을 그대로 그려요.
  const open = Boolean(current);
  const visit = useLastOpen(open, current);
  // 확인 버튼을 빠르게 두 번 눌러도 삭제 요청은 한 번만 보내요.
  const busyRef = useRef(false);
  if (!visit) return null;

  const { month, day } = dateParts(visit.date);
  const close = () => {
    setError('');
    onClose();
  };
  const confirm = async () => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setError('');
    try {
      await deletePrescription(visit);
      // 서버에서 지운 뒤에만 그 처방의 임시 데이터(확정 전 고친 값, 처방 올리기의 사진 연결·작성 값, 가이드 연결 번호)를 지워요.
      // 실패하면 위에서 오류가 나서 여기까지 오지 않아요(임시 데이터도 그대로).
      forgetPrescriptionDrafts(visit.prescriptionId);
      close();
    } catch (e) {
      setError(e.message || '처방 기록을 지우지 못했어요. 잠시 후 다시 시도해 주세요.');
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };
  // 같은 날·같은 병원 처방이 여러 건이어도 어떤 기록인지 알 수 있게 문서 종류·병명·약 개수·올린 시각을 함께 보여요.
  const which = [
    DOC_NAME[visit.sourceType] ?? '처방',
    visit.title,
    `약 ${visit.meds.length}개`,
    visit.status ? '확인 전' : null,
    uploadedLabel(visit.uploadedAt),
  ].filter(Boolean).join(' · ');

  return (
    <AlertDialog
      open={open}
      title="이 처방 기록을 지울까요?"
      description={`${month}월 ${day}일 ${visit.hospital} — ${which}. 약 목록, 복약 일정과 복약 기록, 알림, 복약 가이드도 함께 지워지고 되돌릴 수 없어요.`}
    >
      {error && <p role="alert" className="text-13 text-danger">{error}</p>}
      <div className="flex flex-col gap-2">
        <button
          type="button"
          onClick={confirm}
          disabled={busy}
          className="inline-flex h-13 w-full items-center justify-center rounded-lg bg-danger px-5 text-16 font-semibold text-white transition-opacity disabled:opacity-60"
        >
          {busy ? '지우는 중…' : '지우기'}
        </button>
        <Button variant="secondary" className="w-full" onClick={close} disabled={busy}>
          취소
        </Button>
      </div>
    </AlertDialog>
  );
}

/** 직접 남긴 건강기록 지우기 확인 — 서버에서 지우고 되돌릴 수 없어요. */
function DeleteHealthRecordDialog({ visit: current, onClose }) {
  const { removeVisit } = useRecords();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const open = Boolean(current);
  const visit = useLastOpen(open, current);
  const busyRef = useRef(false);
  if (!visit) return null;

  const { month, day } = dateParts(visit.date);
  const close = () => {
    setError('');
    onClose();
  };
  const confirm = async () => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setError('');
    try {
      await removeVisit(visit);
      close();
    } catch (e) {
      setError(e.message || '건강기록을 지우지 못했어요. 잠시 후 다시 시도해 주세요.');
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };

  return (
    <AlertDialog open={open} title="이 건강기록을 지울까요?" description={`${month}월 ${day}일 ${visit.hospital} — ${visit.title}. 지우면 되돌릴 수 없어요.`}>
      {error && <p role="alert" className="text-13 text-danger">{error}</p>}
      <div className="flex flex-col gap-2">
        <button
          type="button"
          onClick={confirm}
          disabled={busy}
          className="inline-flex h-13 w-full items-center justify-center rounded-lg bg-danger px-5 text-16 font-semibold text-white transition-opacity disabled:opacity-60"
        >
          {busy ? '지우는 중…' : '지우기'}
        </button>
        <Button variant="secondary" className="w-full" onClick={close} disabled={busy}>
          취소
        </Button>
      </div>
    </AlertDialog>
  );
}

/** 병원 기록 남기기 — 날짜, 병원, 이유, 처방받은 약(칩으로 하나씩 추가), 메모 */
function VisitForm({ onSave, onCancel }) {
  const [date, setDate] = useState(todayKey());
  const [hospital, setHospital] = useState('');
  const [title, setTitle] = useState('');
  const [note, setNote] = useState('');
  const [meds, setMeds] = useState([]);
  const [med, setMed] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const addMed = () => {
    const name = med.trim();
    // 서버는 약을 20개까지 받아요.
    if (name && !meds.includes(name) && meds.length < 20) setMeds((prev) => [...prev, name]);
    setMed('');
  };
  const submit = async () => {
    if (saving) return;
    if (!hospital.trim() || !title.trim()) {
      setError('병원과 진료 이유를 적어 주세요.');
      return;
    }
    const pending = med.trim();
    setSaving(true);
    setError('');
    try {
      await onSave({
        date,
        hospital: hospital.trim(),
        title: title.trim(),
        note: note.trim(),
        meds: (pending && !meds.includes(pending) ? [...meds, pending] : meds).map((name) => ({ name })),
      });
    } catch (e) {
      setError(e.message || '건강기록을 저장하지 못했어요. 잠시 후 다시 시도해 주세요.');
      setSaving(false);
    }
  };

  return (
    <Panel className="flex flex-col gap-4 p-4 lg:p-5">
      <div className="flex flex-col gap-0.5">
        <h3 className="text-17 font-bold">직접 기록 남기기</h3>
        <p className="text-13 text-muted">처방전이 없는 진료(예방접종, 검진 등)를 적어 두세요.</p>
      </div>
      <Field label="다녀온 날" type="date" value={date} max={todayKey()} onChange={(e) => setDate(e.target.value)} />
      <Field label="병원" placeholder="예: 튼튼소아청소년과" maxLength={100} value={hospital} onChange={(e) => setHospital(e.target.value)} />
      <Field label="진료 이유" placeholder="예: 감기, 예방접종, 정기 검진" maxLength={100} value={title} onChange={(e) => setTitle(e.target.value)} />
      <div className="flex flex-col gap-2">
        <label htmlFor="visit-med" className="text-14 font-semibold text-ink">처방받은 약</label>
        {meds.length > 0 && (
          <ul className="flex flex-wrap gap-1.5">
            {meds.map((m) => (
              <li key={m}>
                <button
                  type="button"
                  onClick={() => setMeds((prev) => prev.filter((x) => x !== m))}
                  aria-label={`${m} 빼기`}
                  className="flex min-h-11 items-center gap-1.5 rounded-pill bg-brand-soft px-3.5 text-14 font-medium text-brand hover:bg-brand-soft/70"
                >
                  {m}<span aria-hidden>×</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        <div className="flex gap-2">
          <input
            id="visit-med"
            maxLength={100}
            value={med}
            onChange={(e) => setMed(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); addMed(); }
            }}
            placeholder="약 이름을 적고 추가"
            className="h-13 min-w-0 flex-1 rounded-md border border-edge/50 bg-surface px-4 text-16 placeholder:text-faint hover:border-edge/70 focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand-soft"
          />
          <button type="button" onClick={addMed} disabled={!med.trim()} className="h-13 shrink-0 rounded-md border border-edge/60 bg-surface px-4 text-15 font-semibold hover:bg-paper disabled:cursor-not-allowed disabled:opacity-40">
            추가
          </button>
        </div>
      </div>
      <Field label="메모" multiline placeholder="예: 열 38.5도, 일주일 뒤 다시 오래요" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
      {error && <p role="alert" className="text-13 text-danger">{error}</p>}
      <div className="flex gap-2 pt-1">
        <Button variant="secondary" className="flex-1" onClick={onCancel} disabled={saving}>취소</Button>
        <Button className="flex-1" onClick={submit} disabled={saving}>{saving ? '저장하는 중…' : '저장하기'}</Button>
      </div>
    </Panel>
  );
}
