import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { fetchPrescriptionDetail } from '../api/prescriptionRecords.js';
import { AlertTriangle, ChevronLeft, Eye, ZoomIn, ZoomOut } from 'lucide-react';
import { Button, SmallButton } from '../components/ui/Button.jsx';
import { Field } from '../components/ui/Field.jsx';
import { SelectChip, SlowOnly } from '../components/ui/misc.jsx';
import { Modal } from '../components/ui/Modal.jsx';
import { AlertDialog } from '../components/ui/AlertDialog.jsx';
import { AppShell, PageHero } from '../components/ui/layout.jsx';
import { LowConfidenceBanner } from '../components/rx/Highlight.jsx';
import { MedList, emptyMed, fillGuessedFields, isMissing, medFields, nameChoiceOf, needsFieldCheck, needsNameCheck, prepareOcrMed } from '../components/rx/meds.jsx';
import { answered, asNeededPerDay, asNeededTiming, confirmPrescription, needsAsNeededCheck, needsRouteCheck, showReadMaxCount, toConfirmItem, withConfirmedMeds } from '../api/prescriptionConfirm.js';
import { draftFieldsFromRegistration, isPdfFile, toConfirmMed } from '../api/prescriptionRegistration.js';
import { PillBagPanel, pillBagSummary } from '../components/rx/pillBag.jsx';
import { usageMode } from '../data/usageOptions.js';
import { OFFICIAL_NAME_SOURCE, suggestDiseaseName } from '../data/diseaseNameSuggestion.js';
import { cleanDiagnosis, cleanSymptoms } from '../data/diagnosisChoices.js';
import { DiagnosisPicker, SymptomPicker } from '../components/rx/DiagnosisInput.jsx';
import { useUnsaved } from '../state/unsaved.js';
// 확정 전에 고친 값(confirmEdits)은 처방 번호별로 fe2Draft에 둬요. 처방·아이를 지울 때 함께 지우려고요.
import {
  clearConfirmEdits, clearRetakeCarry, findUploadByPrescription, forgetPrescriptionDrafts, getConfirmEdits, getPrescriptionDraft, saveConfirmEdits, saveUploadSourceType, setPrescriptionDraft, setRetakeCarry,
} from './fe2Draft.js';
import { dateParts, fromKey, medKey, todayKey, useRecords } from '../state/records.jsx';
import { useSelectedChild } from '../state/selectedChild.jsx';
import { DialogActions } from '../components/ui/DialogActions.jsx';

const countLow = (list) => list.reduce((n, m) => n + medFields.filter(([k]) => needsFieldCheck(m[k])).length, 0);
/** 빈 칸이 있는 약 수 — 알려만 주고, 가이드 만들기를 막지는 않아요. */
const countWithBlank = (list) => list.filter((m) => !m.isNew && medFields.some(([k]) => isMissing(m, k))).length;

/** 처방전·약봉투에 따라 바뀌는 낱말 (조사까지 함께) */
const DOC_WORDS = {
  PRESCRIPTION: { name: '처방전', withAnd: '처방전과', dateLabel: '처방일', dateSuffix: '처방' },
  PILL_BAG: { name: '약봉투', withAnd: '약봉투와', dateLabel: '약 받은 날', dateSuffix: '받은 약' },
};

/** 데스크톱 전용 '돌아가기' 글자 링크 — 가이드 화면(guide.jsx, 가이드 담당)이 아직 써서 남겨 둬요.
 * 다른 화면은 Header의 뒤로가기(onBack)로 통일했어요. */
export function BackLink({ children, onClick }) {
  return (
    <button type="button" onClick={onClick} className="-ml-1 hidden min-h-11 items-center gap-1 self-start rounded-md pl-1 pr-2 text-14 font-medium text-muted hover:text-ink lg:inline-flex">
      <ChevronLeft size={18} aria-hidden />
      {children}
    </button>
  );
}

/** 병명 칸 아래 안내. 칸은 미리 채우지 않으니 진료받을 때 들은 병명을 적거나 아래 버튼으로 고르게 해요. */
const DISEASE_HELPER = '진료받을 때 들은 병명을 골라 주세요. 병에 맞는 생활 안내를 고를 때 써요. 몰라도 가이드를 만들 수 있어요.';

/**
 * S-04 처방 내용 확인
 * 모바일: 한 단 (원본 요약 → 약 목록) + 아래 고정 버튼
 * 데스크톱: 왼쪽 420px 원본 사진, 오른쪽 약 표 + 버튼
 */
/**
 * 원본 사진이 없을 때 — 예시 그림을 실제 원본처럼 보여 주지 않고 사진이 없다고 알려요.
 * 원본 사진은 처방 확인(확정)까지만 보관하고, 확정하면 서버에서 지워요.
 */
function NoOriginalPhoto({ text }) {
  return (
    <p className="flex min-h-[180px] w-full items-center justify-center rounded-md border border-dashed border-line px-4 text-center text-14 text-muted">
      {text}
    </p>
  );
}

/**
 * 원본 사진 모달 — 업로드한 사진이 있을 때만 열어요.
 * 작은 글자를 읽을 수 있게 창 폭에 맞춰 크게 보여 주고(세로는 스크롤), '더 크게'를 누르면 2배로 키워 가로로도 움직여요.
 */
function OriginalModal({ open, onClose, previewUrl, head, words, noPhotoText }) {
  const [zoomed, setZoomed] = useState(false);
  useEffect(() => { if (open) setZoomed(false); }, [open]);
  return (
    <Modal open={open} onClose={onClose} title={`${words.name} 원본`} description={`${head.hospital}, ${head.date}`} className="sm:!max-w-[min(1100px,94vw)]">
      <div className="flex flex-col gap-3 bg-paper p-3 sm:p-4">
        {previewUrl ? (
          <>
            <div className="sticky top-3 z-10 self-end rounded-md bg-surface shadow-popover">
              <SmallButton icon={zoomed ? ZoomOut : ZoomIn} onClick={() => setZoomed((z) => !z)}>{zoomed ? '창에 맞추기' : '더 크게'}</SmallButton>
            </div>
            <div className="overflow-x-auto" tabIndex={zoomed ? 0 : undefined} role={zoomed ? 'region' : undefined} aria-label={zoomed ? `확대한 ${words.name}` : undefined}>
              <img src={previewUrl} alt={`업로드한 ${words.name} 원본`} className={`h-auto rounded-md ${zoomed ? 'w-[200%] max-w-none' : 'w-full'}`} />
            </div>
          </>
        ) : <NoOriginalPhoto text={noPhotoText} />}
      </div>
    </Modal>
  );
}

/** 처방을 찾지 못했거나 확인하는 중일 때 올리브 머리에 걸치는 카드 */
const STATUS_CARD = 'mx-5 flex flex-col gap-4 rounded-2xl border border-line bg-surface p-5 shadow-lift lg:mx-0 lg:p-6';

/**
 * 확인할 처방 번호 — 진행 중인 임시 데이터(draft)에 있거나, 화면 이동 때 함께 넘긴 값(location.state)에 있어요.
 * location.state는 새로고침해도 남아서, 새로고침한 뒤에도 같은 처방을 서버에서 다시 받아 보여 줄 수 있어요.
 * 처방 번호가 없으면 예시 처방을 보여 주지 않고 '확인할 처방을 찾지 못했어요'를 보여요(예시가 실제 기록으로 저장되지 않게).
 */
export function ConfirmScreen(props) {
  const location = useLocation();
  // 이동할 때 넘긴 처방 번호가 먼저예요(다른 처방의 임시 데이터가 남아 있어도 그 처방을 열어요).
  const prescriptionId = location.state?.prescriptionId ?? getPrescriptionDraft()?.prescriptionId ?? null;
  const [access, setAccess] = useState(null);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (!prescriptionId) return;

    let cancelled = false;

    async function checkPrescription() {
      try {
        const detail = await fetchPrescriptionDetail(prescriptionId);

        if (cancelled) return;

        if (detail.status === 'GUIDE_DONE') {
          setAccess({ id: prescriptionId, state: 'blocked' });
        } else if (['OCR_DONE', 'CONFIRMED'].includes(detail.status)) {
          // 처방 내용(병원·날짜·병명·약)은 항상 서버 상세로 보여 줘요. 프론트에는 가이드 연결용 번호만 남겨요.
          setPrescriptionDraft({ prescriptionId, childId: detail.child_id });
          setAccess({ id: prescriptionId, state: 'allowed', serverStatus: detail.status, detail });
        } else {
          setAccess({ id: prescriptionId, state: 'error' });
        }
      } catch {
        if (!cancelled) {
          setAccess({ id: prescriptionId, state: 'error' });
        }
      }
    }

    checkPrescription();

    return () => {
      cancelled = true;
    };
  }, [prescriptionId, retry]);

  const state = access?.id === prescriptionId
    ? access?.state
    : null;

  if (!prescriptionId) {
    return (
      <AppShell tab="upload" onTab={props.onTab} showTabs={false} hero={<PageHero title="처방 내용 확인" onBack={() => props.back('history')} />}>
        <div className={STATUS_CARD} role="status">
          <h2 className="text-22 font-bold">확인할 처방을 찾지 못했어요</h2>
          <p className="text-15 text-muted">
            처방을 읽은 뒤 화면을 새로 열면 진행 중이던 내용이 사라질 수 있어요. 이미 읽은 처방은 건강기록의 &lsquo;확인 전&rsquo; 기록에서 이어서 확인할 수 있어요.
          </p>
          <Button onClick={() => props.go('history', undefined, { replace: true })}>건강기록에서 찾기</Button>
          <Button variant="secondary" onClick={() => props.go('upload', undefined, { replace: true })}>처방 올리기</Button>
        </div>
      </AppShell>
    );
  }

  if (state !== 'allowed') {
    const goHome = (
      <Button variant="secondary" onClick={() => props.go('home', undefined, { replace: true })}>
        홈으로 돌아가기
      </Button>
    );
    return (
      <AppShell
        tab="upload"
        onTab={props.onTab}
        showTabs={false}
        hero={<PageHero title="처방 내용 확인" onBack={() => props.back('home')} />}
      >
        <div className={state ? STATUS_CARD : ''}>
          {state === 'blocked' ? (
            <>
              <h2 className="text-22 font-bold">
                이미 가이드가 생성된 처방이에요.
              </h2>
              <p>가이드 생성이 완료된 처방은 수정할 수 없어요.</p>
              <Button onClick={() => props.go('guides', undefined, { replace: true })}>
                가이드 목록 보기
              </Button>
            </>
          ) : state === 'error' ? (
            <>
              <p>처방 상태를 확인하지 못했어요.</p>
              <Button onClick={() => {
                setAccess(null);
                setRetry((n) => n + 1);
              }}>
                다시 확인하기
              </Button>
            </>
          ) : (
            <SlowOnly>
              <div className={STATUS_CARD}>
                <p role="status">처방 상태를 확인하고 있어요…</p>
                {goHome}
              </div>
            </SlowOnly>
          )}
          {state && goHome}
        </div>
      </AppShell>
    );
  }

  return <ConfirmForm key={prescriptionId} serverStatus={access.serverStatus} detail={access.detail} {...props} />;
}


/** 두 이름 키의 글자 차이(편집 거리). 2를 넘으면 더 세지 않아요. */
function editDistance(a, b) {
  if (Math.abs(a.length - b.length) > 1) return 2;
  const prev = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i += 1) {
    let diag = prev[0];
    prev[0] = i;
    for (let j = 1; j <= b.length; j += 1) {
      const up = prev[j];
      prev[j] = Math.min(prev[j] + 1, prev[j - 1] + 1, diag + (a[i - 1] === b[j - 1] ? 0 : 1));
      diag = up;
    }
  }
  return prev[b.length];
}

/**
 * 같은 약 이름인지 — OCR·표기 차이를 조금 허용해요.
 * - 포장 표기·띄어쓰기를 뺀 이름(medKey)이 같으면 같아요('세파클러건조시럽(내복)/60mL/병' = '세파클러건조시럽').
 * - 한쪽이 다른 쪽으로 시작하면 같아요(4글자 이상, '오구멘틴듀오시럽228mg' = '오구멘틴듀오시럽').
 * - 5글자 이상에서 한 글자만 다르면 같아요(OCR 오인식 '뮤코팩트시럽' = '뮤코펙트시럽').
 * 성분이 같은지는 보지 않아요(이름이 다른 같은 성분 약은 같은 약으로 보지 않아요).
 */
export function sameMedName(nameA, nameB) {
  const a = medKey(nameA);
  const b = medKey(nameB);
  if (!a || !b) return false;
  if (a === b) return true;
  if (Math.min(a.length, b.length) >= 4 && (a.startsWith(b) || b.startsWith(a))) return true;
  return a.length >= 5 && b.length >= 5 && editDistance(a, b) <= 1;
}

/** 두 약 목록에서 같은 약끼리 짝을 지어요(한 약은 한 번만 짝지어요). 결과: [[새 약, 기존 약], …] */
function pairMeds(newMeds, oldMeds) {
  const used = new Set();
  const pairs = [];
  for (const m of newMeds) {
    const i = oldMeds.findIndex((o, idx) => !used.has(idx) && sameMedName(m.name, o.name));
    if (i >= 0) {
      used.add(i);
      pairs.push([m, oldMeds[i]]);
    }
  }
  return pairs;
}

/** 병원 이름을 못 읽었을 때 화면이 넣는 자리 표시 문구 — 실제 병원 이름이 아니라서 비교에서 빼요. */
const NO_HOSPITAL = new Set(['병원 이름 없음', '병원 이름을 읽지 못했어요']);
const hospitalOf = (name) => {
  const text = String(name ?? '').trim();
  return NO_HOSPITAL.has(text) ? '' : text;
};
/** 두 처방이 같은 병원인지 — 둘 다 실제 병원 이름이 있고 같을 때만. 둘 다 비어 있으면 같은 병원으로 보지 않아요. */
const sameHospital = (a, b) => Boolean(hospitalOf(a) && hospitalOf(b) && hospitalOf(a) === hospitalOf(b));

const DAY_MS = 86400000;
/** 처방전 발행일과 약봉투 조제일은 하루 이틀 다를 수 있어요(처방전 유효기간 안에 조제). 그래서 3일 안이면 같은 진료일 수 있다고 봐요. */
const NEAR_DAYS = 3;
const daysApart = (a, b) => Math.abs(fromKey(a) - fromKey(b)) / DAY_MS;

/**
 * 확정 전에 비교할 '같은 아이의 기존 처방' 후보 (확정·확인 전 모두). 최종 판단은 보호자가 해요 — 기존 처방은 합치거나 덮어쓰거나 지우지 않아요.
 *
 * 일치율 = 짝지어진 약 수 ÷ (이번 처방 약 수와 기존 처방 약 수 중 큰 쪽)
 *   - 큰 쪽으로 나눠서, 약이 많이 추가되거나 빠지면 일치율이 낮아져요(한쪽이 다른 쪽에 '포함'만 돼도 같다고 보지 않게).
 *   - 약 이름은 sameMedName으로 비교해요(포장 표기·OCR 한 글자 차이 허용). 1회 양·횟수·기간·용법이 달라도 이름이 같으면 짝이 되고,
 *     비교 화면에서 '바뀐 약'으로 보여 줘요.
 * 후보 조건
 *   1) 날짜가 3일 안(처방전 발행일 ↔ 약봉투 조제일 차이, 같은 날 재촬영)
 *   2) 그리고 다음 중 하나
 *      - 일치율 100%(약 목록이 같음) — 병원 이름을 다르게 읽었어도 후보
 *      - 일치율 50% 이상이고 병원이 같음(약이 1~2개 추가·제외된 같은 진료)
 * 후보가 아닌 경우: 날짜·병원만 같고 약이 반 넘게 다름(같은 날 다른 진료), 다른 병원에서 흔한 약 하나만 겹침, 날짜가 3일 넘게 차이.
 */
function findOverlaps(visits, { prescriptionId, date, hospital, meds }) {
  const mine = meds.filter((m) => medKey(m.name));
  if (!mine.length || !date) return [];
  return visits
    .filter((v) => v.prescriptionId && v.prescriptionId !== prescriptionId && v.date && daysApart(v.date, date) <= NEAR_DAYS)
    .filter((v) => {
      const theirs = v.meds.filter((m) => medKey(m.name));
      if (!theirs.length) return false;
      const ratio = pairMeds(mine, theirs).length / Math.max(mine.length, theirs.length);
      return ratio === 1 || (ratio >= 0.5 && sameHospital(v.hospital, hospital));
    });
}

const fieldText = (m, key) => String(m?.[key]?.value ?? '').replace(/\s+/g, ' ').trim();
const MED_FIELDS = [['dose', '1회 양'], ['perDay', '하루'], ['days', '기간'], ['timing', '용법']];

/**
 * 약 목록 비교 — 이름(포장 표기 제외)으로 짝을 맞추고, 1회 양·하루 횟수·기간·용법을 비교해요.
 * 결과: { same: [이름], changed: [{ name, diffs: [[칸, 기존, 이번]] }], added: [이름], removed: [이름] }
 */
function compareMeds(oldMeds, newMeds) {
  const pairs = pairMeds(newMeds, oldMeds);
  const pairedNew = new Set(pairs.map(([m]) => m));
  const pairedOld = new Set(pairs.map(([, o]) => o));
  const result = { same: [], changed: [], added: [], removed: [] };
  for (const [m, before] of pairs) {
    const diffs = MED_FIELDS.filter(([key]) => fieldText(before, key) !== fieldText(m, key)).map(([key, label]) => [label, fieldText(before, key) || '—', fieldText(m, key) || '—']);
    // 이름 표기만 다른 경우(OCR 차이)도 알려 줘요.
    if (medKey(before.name) !== medKey(m.name)) diffs.unshift(['이름', before.name, m.name]);
    if (diffs.length) result.changed.push({ name: m.name, diffs });
    else result.same.push(m.name);
  }
  for (const m of newMeds) if (!pairedNew.has(m)) result.added.push(m.name);
  for (const o of oldMeds) if (!pairedOld.has(o)) result.removed.push(o.name);
  return result;
}

/** 기존 처방 하나와 이번 처방을 나란히 비교해요. 기존 처방의 약은 서버에서 다시 받아 정확히 비교해요. */
function OverlapCompare({ visit, current }) {
  const [detail, setDetail] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let cancelled = false;
    fetchPrescriptionDetail(visit.prescriptionId)
      .then((d) => !cancelled && setDetail(d))
      .catch(() => !cancelled && setFailed(true));
    return () => {
      cancelled = true;
    };
  }, [visit.prescriptionId]);
  // 이번 처방 약(current.meds)은 확인 화면에 올릴 때 prepareOcrMed로 1회 양 단위를 채우고('1' → '1정') 용법 입력 방식을 정해요.
  // 기존 처방 약도 같은 기준으로 맞춰야 표기만 다른 같은 약을 '바뀐 약'으로 잘못 보지 않아요. 실제 양·단위가 다르면 그대로 달라요.
  const oldMeds = detail ? detail.medications.map((m) => prepareOcrMed(toConfirmMed(m), detail.source_type)) : null;
  const diff = oldMeds ? compareMeds(oldMeds, current.meds) : null;
  const sameAll = diff && !diff.changed.length && !diff.added.length && !diff.removed.length;
  const fmt = (d) => {
    if (!d) return '—';
    const p = dateParts(d);
    return `${p.month}월 ${p.day}일`;
  };
  const rows = [
    ['아이', current.childName, current.childName],
    ['처방 날짜', fmt(visit.date), fmt(current.date)],
    ['병원', visit.hospital, current.hospital],
    ['병명', visit.disease || visit.title, current.disease],
    ['문서', SOURCE_NAME[visit.sourceType] ?? '처방', SOURCE_NAME[current.sourceType] ?? '처방'],
    ['상태', visit.status ? '확인 전' : '확정됨', '확정하려는 중'],
  ];
  return (
    <section className="flex flex-col gap-3 rounded-lg border border-line px-3.5 py-3" aria-label="기존 처방과 비교">
      <p className="text-14 font-semibold">
        {diff ? (sameAll ? '약 목록과 복용법이 같아요' : '약 목록이 비슷해요') : '기존 처방을 불러오고 있어요…'}
      </p>
      <table className="w-full table-fixed text-13">
        <thead>
          <tr className="text-left text-muted">
            <th className="w-[64px] pb-1 font-medium" scope="col">항목</th>
            <th className="pb-1 font-medium" scope="col">기존 처방</th>
            <th className="pb-1 font-medium" scope="col">이번 처방</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([k, a, b]) => (
            <tr key={k} className="border-t border-line align-top">
              <th scope="row" className="py-1.5 text-left font-medium text-muted">{k}</th>
              <td className={`break-words py-1.5 pr-2 ${a !== b ? 'font-semibold' : ''}`}>{a || '—'}</td>
              <td className={`break-words py-1.5 ${a !== b ? 'font-semibold' : ''}`}>{b || '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {failed && <p className="text-13 text-danger">기존 처방의 약을 불러오지 못했어요. 건강기록에서 확인해 주세요.</p>}
      {diff && (
        <div className="flex flex-col gap-1.5 text-13">
          {diff.same.length > 0 && <p><span className="font-semibold">같은 약 {diff.same.length}개</span> · {diff.same.join(', ')}</p>}
          {diff.changed.map((c) => (
            <p key={c.name}>
              <span className="font-semibold text-mark-ink">바뀐 약</span> · {c.name}: {c.diffs.map(([label, a, b]) => `${label} ${a} → ${b}`).join(', ')}
            </p>
          ))}
          {diff.added.length > 0 && <p><span className="font-semibold text-brand">이번에만 있는 약</span> · {diff.added.join(', ')}</p>}
          {diff.removed.length > 0 && <p><span className="font-semibold text-muted">기존에만 있는 약</span> · {diff.removed.join(', ')}</p>}
        </div>
      )}
    </section>
  );
}

const SOURCE_NAME = { PRESCRIPTION: '처방전', PILL_BAG: '약봉투' };

const CARD_FIELDS = ['dose', 'perDay', 'days', 'timing'];
const sameValue = (a, b) => JSON.stringify(a?.value ?? '') === JSON.stringify(b?.value ?? '');

/**
 * 칸 하나에 약봉투 결과를 반영해요. 보호자가 고친 값은 그대로 두고, 서버가 처음 읽은 값 그대로이고
 * 아직 확인하지 않은 칸만 새 값과 확인 표시로 바꿔요. edited: 보호자가 하루 칸을 직접 고쳤는지.
 */
function mergeField(field, before, after, edited) {
  // 질문에 답한 뒤라도 약봉투에서 숫자가 다르거나 흐리게 읽혔으면 다시 확인해요.
  const newMismatch = after.mismatch && !before.mismatch;
  const newBlur = !edited && before.question && after.low && !after.question;
  if ((newMismatch || newBlur) && field.resolved !== 'edited') {
    const { resolved: _, ...rest } = sameValue(field, before) ? after : field;
    return { ...rest, low: true, mismatch: after.mismatch, question: false, reason: after.reason };
  }
  if (field.resolved || !sameValue(field, before)) return field;
  const markChanged = ['low', 'reason', 'mismatch', 'question'].some((prop) => before[prop] !== after[prop]);
  return !sameValue(before, after) || markChanged ? after : field;
}

/**
 * '필요할 때만'을 고른 카드는 하루와 용법 칸에 필요시 글자가 있어요. 약봉투 값은 보관해 둔 '정해진 대로' 값에 넣고,
 * 보이는 글자를 다시 만들어요. 그래야 약봉투를 먼저 더하든 답을 먼저 고르든 같은 값이 돼요.
 */
function mergeAsNeededCard(merged, med, old, next) {
  const saved = med.regularValues;
  const savedPerDay = typeof saved.perDay === 'string' ? { value: saved.perDay } : saved.perDay;
  const perDay = answered(mergeField(savedPerDay, old.perDay, next.perDay, med.perDayEdited));
  const newTiming = saved.timing === old.timing.value ? next.timing : null;
  const timing = newTiming?.value ?? saved.timing;
  const mode = newTiming ? newTiming.mode : saved.mode;
  merged.regularValues = { ...saved, perDay, timing, mode };
  if (timing !== saved.timing && med.timing.value === asNeededTiming(saved.timing)) {
    const value = asNeededTiming(timing);
    merged.timing = { ...med.timing, value, mode: usageMode({ value }) };
  }
  if (med.perDayEdited) return;
  if (next.maxDailyCount == null) {
    if (JSON.stringify(perDay) !== JSON.stringify(savedPerDay)) merged.perDay = asNeededPerDay({ perDay, maxDailyCount: null });
  } else if (med.maxDailyCount !== next.maxDailyCount || med.maxDailyCountLow !== next.maxDailyCountLow) {
    merged.perDay = asNeededPerDay(next);
  }
}

export function mergePillBagMeds(meds, oldServerMeds, newServerMeds, sourceType) {
  const prepare = (m) => prepareOcrMed(toConfirmMed(m), sourceType);
  const before = new Map(oldServerMeds.map((m) => [m.medication_id, prepare(m)]));
  const after = new Map(newServerMeds.map((m) => [m.medication_id, prepare(m)]));
  return meds.map((med) => {
    const old = before.get(med.medicationId);
    const next = after.get(med.medicationId);
    if (!old || !next) return med;
    const merged = { ...med };
    const asNeeded = med.asNeededChoice === 'PRN' && med.regularValues;
    for (const key of CARD_FIELDS) {
      if (asNeeded && (key === 'perDay' || key === 'timing')) continue;
      const field = mergeField(med[key], old[key], next[key], key === 'perDay' && med.perDayEdited);
      // 이미 답한 카드에는 질문 때문에 붙는 표시를 새로 만들지 않아요.
      merged[key] = med.asNeededChoice && field !== med[key] ? answered(field) : field;
    }
    if (asNeeded) mergeAsNeededCard(merged, med, old, next);
    if (!med.asNeededChoice) merged.asNeededCheck = next.asNeededCheck;
    if (!med.perDayEdited) {
      merged.maxDailyCount = next.maxDailyCount;
      merged.maxDailyCountLow = next.maxDailyCountLow;
      if (!med.asNeededChoice) merged.wordPerDay = next.wordPerDay;
    }
    if (merged.dose !== med.dose) {
      merged.unit = next.unit;
      merged.unitGuessed = next.unitGuessed;
    }
    return merged;
  });
}

// 임시 저장 뒤 약봉투가 더해졌으면 아직 답하지 않은 약의 질문과 최대 횟수를 갱신해요.
function restoreDraftMeds(meds, serverMeds) {
  const latest = new Map(serverMeds.map((m) => [m.medicationId, m]));
  return meds.map((med) => {
    const next = latest.get(med.medicationId);
    if (med.asNeededChoice || med.medicationId == null || !next) return med;
    const restored = { ...med, asNeededCheck: next.asNeededCheck };
    if (med.perDayEdited) return restored;
    return showReadMaxCount({ ...restored, maxDailyCount: next.maxDailyCount, maxDailyCountLow: next.maxDailyCountLow });
  });
}

function ConfirmForm({ go, back, onTab, serverStatus, detail }) {
  // 서버 처방 상세 → 화면 값(병원·날짜·병명·약). 등록 응답과 같은 모양이라 같은 변환을 써요.
  const rx = useMemo(() => draftFieldsFromRegistration(detail), [detail]);
  const prescriptionId = rx.prescriptionId;
  const childId = String(detail.child_id);
  const sourceType = rx.sourceType;
  // 사진은 업로드 직후의 미리보기를 쓰고, PDF는 서버가 첫 장을 변환한 JPG를 보여 줘요.
  // 브라우저에서 열 수 없는 로컬 저장 경로(file://)는 제외해요.
  const [previewUrl, setPreviewUrl] = useState(() => {
    const entry = findUploadByPrescription(prescriptionId)?.entry;
    if (entry?.previewUrl && !isPdfFile(entry.file)) return entry.previewUrl;
    return /^https?:\/\//.test(detail.image_url ?? '') ? detail.image_url : '';
  });
  const [photoDiscarded, setPhotoDiscarded] = useState(false);
  // 사진이 없을 때 이유 — 확정한 처방은 원본 사진을 보여 주지 않고, 확인 전이면 사진을 불러오지 못한 것이에요.
  // 서버의 사진 삭제가 실패해 다시 지우는 중일 수 있어서 '지웠어요(삭제 완료)'라고 단정하지 않아요.
  const noPhotoText = photoDiscarded || serverStatus !== 'OCR_DONE'
    ? '확인한 처방은 원본 사진을 보여 주지 않아요. 원본 사진은 처방을 확인하면 서버에서 지워요.'
    : '원본 사진을 불러올 수 없어요.';
  // 이 처방에서 보호자가 이미 고친 값(화면을 옮겼다 왔을 때)이 있으면 그 값으로 시작해요.
  // 화면을 열 때 한 번만 읽어요. 렌더마다 읽으면 확정 뒤 지운 값이 '이어서 보여 준 값'으로 바뀌며 다시 저장돼요.
  const [edits] = useState(() => getConfirmEdits(prescriptionId));
  const { recordPrescription, visitsOf, deletePrescription, serverLoaded, retryFailedServerLoad } = useRecords();
  const navigate = useNavigate();
  const { child: selectedChild, childList, selectChild } = useSelectedChild();
  // 처방의 주인 아이 — 위 칩에서 다른 아이를 골라도 이 처방은 원래 아이 것이에요.
  const child = childList.find((c) => c.id === childId) ?? selectedChild;
  const otherChildSelected = Boolean(selectedChild && child && selectedChild.id !== child.id);
  // 처방전 머리 정보 — 서버 처방(등록 응답이나 처방 상세)에서 온 값이에요. 이 화면은 처방 번호가 있을 때만 열려요.
  const ocr = rx.ocr;
  const words = DOC_WORDS[sourceType] ?? DOC_WORDS.PRESCRIPTION;
  // 약봉투는 조제일자를 약 받은 날로 써요. OCR이 날짜를 못 읽었으면(서버가 null) 보호자가 골라야 복약 일정을 시작할 수 있어요.
  const needsDate = !ocr.date;
  const [pickedDate, setPickedDate] = useState(() => edits?.pickedDate ?? '');
  const [dateError, setDateError] = useState('');
  const date = ocr.date || pickedDate || null;
  const when = date ? dateParts(date) : null;
  const head = {
    hospital: ocr.hospital,
    date: when ? `${when.year}년 ${when.month}월 ${when.day}일` : '날짜를 골라 주세요',
    shortDate: when ? `${when.month}월 ${when.day}일` : '날짜 미입력',
  };
  // 서버가 읽은 약 목록(OCR 결과)으로 시작해요. 숫자만 읽힌 1회 양에는 단위를 붙이고, 용법은 처방전이면 읽은 글 그대로(직접 입력), 약봉투면 드롭다운 값으로 둬요.
  // 자동 보정된 약 이름은 보호자가 고르기 전까지 확정할 수 없어요. 이미 확정한 처방(다시 고치는 경우)은 그때 정한 이름을 확인한 것으로 봐요.
  const [meds, setMeds] = useState(() => {
    if (edits?.meds) {
      return serverStatus === 'CONFIRMED' ? edits.meds : restoreDraftMeds(edits.meds, rx.ocrMeds);
    }
    return rx.ocrMeds.map((m) => {
      const med = prepareOcrMed(m, sourceType);
      if (serverStatus === 'CONFIRMED') {
        if (med.nameCheck) med.nameCheck = { ...med.nameCheck, choice: med.nameCheck.conflict ? 'confirmed' : nameChoiceOf(med.nameCheck, med.name) };
        if (needsAsNeededCheck(med)) med.asNeededChoice = 'REGULAR';
      }
      return med;
    });
  });
  // 병명 — 처방 올리기에서 적은 값이 있으면 그 값, 없으면 빈칸으로 시작해요(2026-12-21).
  // 처방전 질병분류기호는 참고 정보로만 따로 보여 주고, 보호자가 '맞아요'를 골랐을 때만 병명 칸을 채우고 가이드·챗봇이 써요.
  // 기호가 있으면 '맞아요/달라요' 중 하나를 골라야 등록할 수 있어요(NFR-SAFE-002). 병명은 몰라도 등록할 수 있어요.
  const suggestion = suggestDiseaseName(ocr.diagnosisCodeNames);
  const hasCodes = suggestion.codes.length > 0;
  // 처방 올리기에서 적은 병명은 등록 때 서버에 저장돼 상세의 병명(ocr.disease)으로 와요.
  const typedDisease = (ocr.disease || '').trim();
  const codesDisease = suggestion.names.join(', ');
  const [disease, setDisease] = useState(() => edits?.disease ?? typedDisease);
  // '병명을 잘 모르겠어요'를 골랐는지. 다시 고칠 때 확정된 처방에 병명이 없었으면 그대로 시작해요.
  const [diseaseUnknown, setDiseaseUnknown] = useState(() => edits?.diseaseUnknown ?? (serverStatus === 'CONFIRMED' && !typedDisease));
  const [symptoms, setSymptoms] = useState(() => edits?.symptoms ?? cleanSymptoms(ocr.symptoms));
  // 기저질환 — 이 화면에서만 물어요. 이미 서버에 있으면(예전에 처방 올리기에서 적은 값) 그 값으로 시작해요.
  const [note, setNote] = useState(() => edits?.note ?? detail.symptom_notes ?? '');
  // 처방전 질병분류기호가 이번 처방과 맞는지 — 'match'(맞아요) / 'differ'(달라요) / null(아직 안 고름).
  // '맞아요'일 때만 가이드·챗봇이 기호를 써요. 다시 고칠 때 지난번에 '맞아요'였으면 그대로 시작해요.
  const [codesAnswer, setCodesAnswer] = useState(() => edits?.codesAnswer ?? (ocr.diagnosisCodesChecked ? 'match' : null));
  const codesUnanswered = hasCodes && !codesAnswer;
  const codesQuestionRef = useRef(null);
  const changeDisease = ({ value, unknown }) => {
    setDisease(value);
    setDiseaseUnknown(unknown);
    // '잘 모르겠어요'를 고르면 처방전 기호를 '맞아요'로 둔 채 남기지 않아요(확인하지 않은 기호를 병명처럼 쓰지 않게)
    if (unknown && codesAnswer === 'match') setCodesAnswer('differ');
  };
  const answerCodes = (answer) => {
    setCodesAnswer(answer);
    // 달라요: 기호로 채운 병명이 그대로면 지워서 직접 적게 해요. 맞아요: 칸이 비었으면 기호 병명으로 채워요.
    if (answer === 'differ' && disease.trim() === codesDisease) setDisease('');
    if (answer === 'match' && !disease.trim()) {
      setDisease(codesDisease);
      setDiseaseUnknown(false);
    }
  };
  const restored = Boolean(edits);
  // 고친 값은 처방 번호별로 바로 남겨요(확정 전 다른 화면에 다녀와도 그대로).
  // 처음 값(OCR 결과 또는 이어서 보여 준 값)과 달라졌을 때만 저장해요. 화면을 열기만 해도 '고친 내용'으로 남지 않게요.
  // 고쳤다가 처음 값으로 되돌리면 저장해 둔 값도 지워요. 그대로 두면 지운 글이 다시 나와요.
  const initialEdits = useRef(null);
  useEffect(() => {
    const snapshot = JSON.stringify({ meds, disease, diseaseUnknown, symptoms, note, codesAnswer, pickedDate });
    if (initialEdits.current === null) initialEdits.current = snapshot;
    if (snapshot !== initialEdits.current || restored) {
      saveConfirmEdits(prescriptionId, childId, { meds, disease, diseaseUnknown, symptoms, note, codesAnswer, pickedDate });
    } else {
      clearConfirmEdits(prescriptionId);
    }
  }, [prescriptionId, childId, meds, disease, diseaseUnknown, symptoms, note, codesAnswer, pickedDate, restored]);
  const [saving, setSaving] = useState(false);
  // 같은 순간 여러 번 눌러도 확정 요청은 한 번만 — state는 다음 렌더 전까지 바뀌지 않아서 ref로 잠가요.
  const savingRef = useRef(false);
  // 화면이 열려 있는지 — 확정 응답이 화면을 떠난 뒤 오면(그 사이 처방을 지웠을 수도 있어요) 가이드 연결·기록 추가를 하지 않아요.
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);
  const [overlaps, setOverlaps] = useState(null);
  const [retakeAsk, setRetakeAsk] = useState(false);
  const [retakeBusy, setRetakeBusy] = useState(false);
  const [retakeError, setRetakeError] = useState('');
  // 확정을 마친 뒤 '등록 완료' 안내(가이드 바로 만들기 / 나중에 만들기)
  const [registered, setRegistered] = useState(false);
  const [formError, setFormError] = useState('');
  // 다시 찍기나 뒤로 가기로 처방 올리기에 돌아가면, 적은 값을 바로 다음 사진 한 번에만 이어 줘요.
  // 처방전 기호로 채운 병명은 빼요. 새 사진에서 읽은 기호로 다시 물어요. 등록을 마친 처방의 값은 이어 주지 않아요.
  const keepForRetake = () => {
    if (registered) return;
    const fromCodes = codesAnswer === 'match' && disease.trim() === codesDisease;
    setRetakeCarry(childId, sourceType, { disease: fromCodes ? '' : disease, diseaseUnknown, symptoms, note });
  };
  // 이미 확정한 처방을 다시 보다가 뒤로 가는 것은 다시 찍기가 아니라서 이어 주지 않아요.
  const keepOnBack = () => {
    if (serverStatus !== 'CONFIRMED') keepForRetake();
  };
  // 처방을 열면 이어 줄 값은 이미 이 처방으로 옮겨졌어요. 남아 있는 값은 쓰지 않은 것이라 지워요.
  useEffect(() => clearRetakeCarry(), []);
  const goBack = () => {
    keepOnBack();
    back('upload');
  };
  const keepRef = useRef(keepOnBack);
  keepRef.current = keepOnBack;
  const goBackRef = useRef(goBack);
  goBackRef.current = goBack;
  const [showOriginal, setShowOriginal] = useState(false);
  // 같은 처방의 약봉투 — 처방전으로 올린 확인 전 처방에 한 번 더할 수 있어요. 더한 뒤에는 결과 요약을 보여요.
  const [bagSummary, setBagSummary] = useState(() => pillBagSummary(detail));
  const [bagBusy, setBagBusy] = useState(false);
  const serverMedsRef = useRef(detail.medications);
  const onPillBagAttached = (result) => {
    const next = result.prescription;
    setMeds((list) => mergePillBagMeds(list, serverMedsRef.current, next.medications, sourceType));
    serverMedsRef.current = next.medications;
    setBagSummary(
      pillBagSummary(next, { unmatched: result.unmatched_bag_names, needsCheck: result.needs_check, notes: result.notes }),
    );
  };
  const [editingIds, setEditingIds] = useState(() => new Set());
  const onEditingChange = useCallback((id, editing) => {
    setEditingIds((previous) => {
      if (previous.has(id) === editing) return previous;
      const next = new Set(previous);
      if (editing) next.add(id);
      else next.delete(id);
      return next;
    });
  }, []);
  // ── 저장하지 않은 약 카드 편집값이 있을 때 화면 이탈 안내 ──
  // 앱 안 이동(뒤로, 탭·메뉴, 다시 찍기)은 이 화면이 먼저 물어보고, 새로고침·창 닫기는 브라우저가 물어봐요.
  // 브라우저 뒤로가기는 편집을 시작할 때 같은 주소의 기록을 하나 더 넣어 두고(가드), 뒤로가기로 그 기록이 빠지면 물어봐요.
  const editing = editingIds.size > 0;
  const [leaveAsk, setLeaveAsk] = useState(null); // 나가기로 하면 할 일
  const leaveGuard = useRef({ pushed: false, ignorePop: false, afterPop: null });
  const pushGuard = () => {
    window.history.pushState(window.history.state, '', window.location.href);
    leaveGuard.current.pushed = true;
  };
  /** 가드 기록을 빼고(뒤로 한 칸) 나서 next를 해요. 가드가 없으면 바로 해요. */
  const dropGuardThen = (next) => {
    const g = leaveGuard.current;
    if (!g.pushed) {
      next?.();
      return;
    }
    g.pushed = false;
    g.ignorePop = true;
    g.afterPop = next ?? null;
    window.history.back();
  };
  useEffect(() => {
    if (editing && !leaveGuard.current.pushed) pushGuard();
    if (!editing && leaveGuard.current.pushed) dropGuardThen(null);
  }, [editing]);
  useEffect(() => {
    const onPop = () => {
      const g = leaveGuard.current;
      if (g.ignorePop) {
        g.ignorePop = false;
        const next = g.afterPop;
        g.afterPop = null;
        next?.();
        return;
      }
      // 브라우저 뒤로가기로 가드 기록이 빠졌어요 — 아직 이 화면이에요. 나갈지 물어봐요.
      if (g.pushed) {
        g.pushed = false;
        setRetakeAsk(false);
        setLeaveAsk(() => () => goBackRef.current());
      }
    };
    // 휴대폰의 뒤로 가기 동작도 화면의 뒤로 버튼과 같게 적은 값을 이어 줘요. 라우터가 화면을 바꾸기 전에 받도록 capture로 들어요.
    const onLeave = () => {
      if (!leaveGuard.current.pushed && !leaveGuard.current.ignorePop) keepRef.current();
    };
    window.addEventListener('popstate', onLeave, true);
    window.addEventListener('popstate', onPop);
    return () => {
      window.removeEventListener('popstate', onLeave, true);
      window.removeEventListener('popstate', onPop);
    };
  }, []);
  // 새로고침·창 닫기는 RefreshGuard가 물어봐요. 로그인이 만료돼 로그인 화면으로 보낼 때는 묻지 않아요 (#215 리뷰)
  useUnsaved('고치던 약 정보', editing);
  /** 앱 안에서 이 화면을 떠나는 동작 — 편집 중인 카드가 있으면 먼저 물어봐요. */
  const leaveWith = (next) => () => (editing ? setLeaveAsk(() => next) : next());
  const stayEditing = () => {
    setLeaveAsk(null);
    if (editing && !leaveGuard.current.pushed) pushGuard();
  };
  const leaveAnyway = () => {
    const next = leaveAsk;
    setLeaveAsk(null);
    dropGuardThen(next);
  };
  const guardedTab = (key, ...rest) => leaveWith(() => onTab(key, ...rest))();

  const openOriginal = () => setShowOriginal(true);
  const closeOriginal = useCallback(() => setShowOriginal(false), []);

  const updateMed = (next) => setMeds((list) => list.map((m) => (m.id === next.id ? fillGuessedFields(next) : m)));
  const removeMed = (id) => setMeds((list) => list.filter((m) => m.id !== id));
  const addMed = () => setMeds((list) => [...list, emptyMed()]);
  const lowCount = countLow(meds);
  const hasMismatchOrQuestion = meds.some((m) =>
    medFields.some(([k]) => needsFieldCheck(m[k]) && (m[k].mismatch || m[k].question)));
  const blankCount = countWithBlank(meds);
  // 자동 보정된 이름을 아직 고르지 않은 약 — 하나라도 있으면 확정 버튼을 막고 이유를 보여 줘요.
  const pendingNames = meds.filter(needsNameCheck).length;
  // 먹는 약인지 아직 고르지 않은 약 — 앱이 먹는 약으로 짐작하지 않도록 고를 때까지 확정을 막아요.
  const pendingRoutes = meds.filter(needsRouteCheck).length;
  const pendingAsNeeded = meds.filter(needsAsNeededCheck).length;
  const asNeededMessage = `필요할 때만 쓰는 약인지 확인하지 않은 약이 ${pendingAsNeeded}개 있어요.`;
  const registerDisabled = saving || bagBusy || pendingNames > 0 || pendingRoutes > 0 || pendingAsNeeded > 0 || codesUnanswered;
  const showPending = (kind) => {
    const card = document.querySelector(`[data-${kind}-pending="true"]`);
    card?.scrollIntoView({ block: 'center', behavior: 'smooth' });
    card?.querySelector('[role="radio"]')?.focus({ preventScroll: true });
  };
  const saved = meds.filter((m) => !m.isNew);

  // 가이드를 못 만드는 이유는 알림창 대신 버튼 바로 위에 보여요. 앱 안 브라우저처럼 알림창이 안 뜨는 곳에서도 보이게요.
  const fail = (message) => setFormError(message);
  const showCodesQuestion = () => {
    codesQuestionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    codesQuestionRef.current?.querySelector('button')?.focus({ preventScroll: true });
  };
  const make = async ({ skipOverlapCheck = false, acknowledgedIds = [] } = {}) => {
    if (saving || savingRef.current) return;
    setFormError('');
    if (pendingNames > 0) {
      fail(`아직 약 이름을 확인하지 않은 약이 ${pendingNames}개 있어요.`);
      return;
    }
    if (pendingRoutes > 0) {
      fail(`먹는 약인지 확인하지 않은 약이 ${pendingRoutes}개 있어요.`);
      return;
    }
    if (pendingAsNeeded > 0) {
      fail(asNeededMessage);
      return;
    }
    if (editingIds.size > 0) {
      fail('수정 중인 약 정보가 있습니다. 저장하거나 취소한 후 가이드를 만들어 주세요.');
      return;
    }
    if (meds.length === 0) {
      fail('확인할 약이 없습니다. 약을 추가한 후 가이드를 만들어 주세요.');
      return;
    }
    if (codesUnanswered) {
      showCodesQuestion();
      return;
    }
    if (needsDate && !pickedDate) {
      setDateError(`${words.dateLabel}을 골라 주세요.`);
      fail(`${words.name}에서 날짜를 읽지 못했어요. ${words.dateLabel}을 골라 주세요.`);
      return;
    }
    if (meds.some((m) => m.isNew || !m.name.trim())) {
      fail('추가 중인 약을 저장하고 약 이름을 확인해 주세요.');
      return;
    }
    // 1회 양·하루 횟수·기간·용법은 비어 있어도 가이드를 만들어요. 빈 칸은 위 안내와 카드의 노란 표시로만 알려요.
    // 병명은 몰라도 돼요. '잘 모르겠어요'·'모름'·'없음'은 병명으로 보내지 않아요(서버도 NULL로 저장해요).
    const diseaseName = diseaseUnknown ? '' : cleanDiagnosis(disease);

    // 같은 아이에게 이미 확정된 처방 중 겹쳐 보이는 것이 있으면 먼저 물어봐요(같은 처방이 두 번 확정돼 복약 일정·알림이 두 배가 되지 않게).
    if (!skipOverlapCheck) {
      // 이전 처방을 아직 못 받았으면 '겹치는 처방 없음'으로 보지 않아요. 실패했을 때만 다시 받아요.
      if (!child || !serverLoaded) {
        if (!serverLoaded) retryFailedServerLoad();
        fail('이전 처방 기록을 불러오는 중이에요. 잠시 후 다시 눌러 주세요.');
        return;
      }
      const found = findOverlaps(visitsOf(child.id), { prescriptionId, date, hospital: ocr.hospital, meds });
      if (found.length) {
        setOverlaps(found);
        return;
      }
    }

    // 서버에 올린 처방이면 확정 API(7번)로 보호자가 고친 약 목록과 병명을 저장해요. 저장에 성공해야 가이드를 만들어요.
    let confirmed = null;
    if (prescriptionId) {
      const items = meds.map(toConfirmItem);
      savingRef.current = true;
      setSaving(true);
      try {
        confirmed = await confirmPrescription(prescriptionId, {
          // 처방일은 약봉투처럼 서버에 없을 때만 보내요. 병원 이름은 이 화면에서 고치지 않으니 서버 값을 그대로 둬요.
          prescription_date: needsDate ? pickedDate : null,
          hospital_name: null,
          diagnosis_user_input: diseaseName || null,
          symptoms: cleanSymptoms(symptoms),
          // 기호가 있는 처방은 맞아요(true)/달라요(false)를 꼭 보내요(비우면 서버가 422). 기호가 없으면 null.
          diagnosis_codes_checked: hasCodes ? codesAnswer === 'match' : null,
          // 비웠으면 ''로 보내요. null이면 서버가 예전 값을 그대로 둬요.
          symptom_notes: note.trim(),
          medications: items,
          acknowledged_duplicate_ids: acknowledgedIds,
        });
      } catch (error) {
        savingRef.current = false;
        setSaving(false);
        if (error.status === 409 && error.detail?.code === 'DUPLICATE_PRESCRIPTION' && Array.isArray(error.detail.candidates)) {
          if (mountedRef.current) setOverlaps(error.detail.candidates.map((candidate) => ({
            id: `rx${candidate.prescription_id}`, prescriptionId: candidate.prescription_id,
            date: candidate.prescription_date, hospital: candidate.hospital_name ?? '병원 이름 없음',
            disease: candidate.diagnosis_user_input, sourceType: candidate.source_type,
            status: ['CONFIRMED', 'GUIDE_DONE'].includes(candidate.status) ? null : '확인 전',
          })));
          return;
        }
        fail(error.message || '처방 내용을 저장하지 못했어요.');
        return;
      }
      savingRef.current = false;
      setSaving(false);
      // 확정을 마쳤으니 고친 값 임시 보관과, 처방 올리기에 고른 사진을 정리해요.
      // 다른 종류(처방전↔약봉투)의 사진은 그대로 남아요.
      forgetPrescriptionDrafts(prescriptionId);
      clearRetakeCarry();
      // 서버는 확정을 저장한 뒤 원본 사진을 지워요. 화면의 사진(미리보기)도 더 보여 주지 않아요.
      setPreviewUrl('');
      setPhotoDiscarded(true);
      // 응답이 오기 전에 화면을 떠났으면 여기서 멈춰요. 그 사이 처방을 지웠다면 지운 처방이 기록·가이드 연결로 다시 생기지 않게요.
      // 지우지 않았다면 홈·건강기록에 들어갈 때 서버에서 다시 불러와 확정된 처방이 보여요.
      if (!mountedRef.current) return;
    }

    // 가이드 만드는 중 화면(가이드 담당)이 이 처방 번호로 가이드를 만들어요.
    setPrescriptionDraft({ prescriptionId, childId: child?.id ?? childId });
    // 확인한 병원·날짜·병명·약으로 건강기록과 복약 일정을 자동으로 남겨요.
    if (child) {
      recordPrescription({
        prescriptionId,
        childId: child.id,
        date,
        hospital: ocr.hospital,
        // 병명을 모르면 건강기록 제목은 서버 기록과 같게 '처방전 기록'·'약봉투 기록'으로 둬요
        title: diseaseName || `${sourceType === 'PILL_BAG' ? '약봉투' : '처방전'} 기록`,
        note: note.trim(),
        meds: withConfirmedMeds(meds, confirmed),
        sourceType,
      });
    }
    // 확정이 끝나면 복약 관리가 시작돼요(홈·건강기록·복약 일정·알림). 가이드는 지금 만들지 나중에 만들지 고르게 해요.
    setRegistered(true);
  };
  // 다시 찍기 — 읽은 결과(확인 전 처방)는 서버에 남아 있어요. 지울지 보호자에게 물어봐요.
  const retake = () => {
    setRetakeError('');
    setRetakeAsk(true);
  };
  // 다시 찍기는 자기 확인 창 하나로 물어봐요(편집 중이면 그 창에서 안내해요). 실제로 화면을 떠날 때만 뒤로가기 가드를 빼요.
  // 처방 올리기는 이 처방의 아이와 문서 종류로 열어요. 위에서 다른 아이를 골라 뒀어도 다른 아이의 처방이 되지 않게요.
  const goRetake = (options) => dropGuardThen(() => {
    keepForRetake();
    if (childList.some((c) => c.id === childId)) selectChild(childId);
    saveUploadSourceType(childId, sourceType);
    go('upload', undefined, options);
  });
  const retakeKeep = () => {
    setRetakeAsk(false);
    clearConfirmEdits(prescriptionId);
    goRetake();
  };
  const retakeDelete = async () => {
    setRetakeBusy(true);
    setRetakeError('');
    try {
      await deletePrescription({ id: `rx${prescriptionId}`, prescriptionId });
    } catch (error) {
      setRetakeBusy(false);
      setRetakeError(error.message || '읽은 결과를 지우지 못했어요. 다시 시도해 주세요.');
      return;
    }
    // 지운 처방의 고친 값, 가이드 연결 번호, 처방 올리기에 고른 사진을 지워요.
    forgetPrescriptionDrafts(prescriptionId);
    setRetakeBusy(false);
    setRetakeAsk(false);
    goRetake({ replace: true });
  };
  const nameNote = pendingNames > 0 && (
    <p role="status" className="flex items-center justify-between gap-3 rounded-lg border border-mark bg-mark-soft py-1 pl-3.5 pr-1 text-14 text-mark-ink">
      <span className="min-w-0 py-1.5">아직 약 이름을 확인하지 않은 약이 {pendingNames}개 있어요.</span>
      <button type="button" onClick={() => showPending('name')} className="inline-flex min-h-11 shrink-0 items-center rounded-md px-2.5 font-semibold underline hover:bg-mark">확인하기</button>
    </p>
  );
  const routeNote = pendingRoutes > 0 && (
    <p role="status" className="flex items-center justify-between gap-3 rounded-lg border border-mark bg-mark-soft py-1 pl-3.5 pr-1 text-14 text-mark-ink">
      <span className="min-w-0 py-1.5">먹는 약인지 확인하지 않은 약이 {pendingRoutes}개 있어요.</span>
      <button type="button" onClick={() => showPending('route')} className="inline-flex min-h-11 shrink-0 items-center rounded-md px-2.5 font-semibold underline hover:bg-mark">확인하기</button>
    </p>
  );
  const asNeededNote = pendingAsNeeded > 0 && (
    <p role="status" className="flex items-center justify-between gap-3 rounded-lg border border-mark bg-mark-soft py-1 pl-3.5 pr-1 text-14 text-mark-ink">
      <span className="min-w-0 py-1.5">{asNeededMessage}</span>
      <button type="button" onClick={() => showPending('asneeded')} className="inline-flex min-h-11 shrink-0 items-center rounded-md px-2.5 font-semibold underline hover:bg-mark">확인하기</button>
    </p>
  );
  // 맞아요/달라요를 안 골라 버튼이 꺼진 이유를 버튼 위에 보여요. 질문은 약 목록보다 위라 놓치기 쉬워요 (#207 리뷰)
  const codesNote = codesUnanswered && (
    <p role="status" className="flex items-center justify-between gap-3 rounded-lg border border-mark bg-mark-soft py-1 pl-3.5 pr-1 text-14 text-mark-ink">
      <span className="min-w-0 py-1.5">처방전에 적힌 병이 맞는지 아직 고르지 않았어요.</span>
      <button type="button" onClick={showCodesQuestion} className="inline-flex min-h-11 shrink-0 items-center rounded-md px-2.5 font-semibold underline hover:bg-mark">확인하기</button>
    </p>
  );
  const errorNote = formError && (
    <p role="alert" className="rounded-lg bg-danger-soft px-3.5 py-3 text-14 text-danger">{formError}</p>
  );
  const actions = {
    mobile: (
      <>
        {errorNote && <div className="lg:hidden">{errorNote}</div>}
        {nameNote && <div className="lg:hidden">{nameNote}</div>}
        {routeNote && <div className="lg:hidden">{routeNote}</div>}
        {asNeededNote && <div className="lg:hidden">{asNeededNote}</div>}
        {codesNote && <div className="lg:hidden">{codesNote}</div>}
        <Button className="w-full" onClick={() => make()} disabled={registerDisabled}>{saving ? '저장하는 중…' : '확인했어요, 처방 등록하기'}</Button>
        <Button variant="secondary" className="w-full" onClick={retake} disabled={saving}>다시 찍기</Button>
      </>
    ),
    desktop: null,
  };
  const cardClass = 'rounded-2xl border border-line bg-surface shadow-lift';
  return (
    <AppShell tab="upload" onTab={guardedTab} showTabs={false} width="wide" actions={actions}
      hero={<PageHero title="처방 내용 확인" onBack={leaveWith(goBack)} className="lg:!pt-6" />}>
      <div className="flex flex-col gap-3.5 px-5 pb-8 lg:grid lg:grid-cols-[minmax(0,380px)_minmax(0,1fr)] lg:items-start lg:gap-8 lg:px-0 lg:pb-16">
        <div className="flex min-w-0 flex-col gap-3.5 lg:col-start-2 lg:row-start-1 lg:gap-4">
          {/* ── 확인할 것 ── */}
          <section className={`flex flex-col gap-3 p-5 lg:p-6 ${cardClass}`}>
            <h2 className="text-20 font-bold lg:text-24">읽은 내용이 {words.withAnd} 같은지 확인해 주세요</h2>
            <p className="text-15 text-muted">확인을 누르면 병원, {words.dateLabel}, 병명, 약이 {child?.name ?? '아이'}의 건강기록에 자동으로 남고, 복약 달력에 먹일 약이 채워져요.</p>
            {/* 어느 아이에게 등록하는지 맨 위에 한 번 더 — 사진 속 이름은 가려져 있어서 보호자가 직접 확인해요 */}
            {child && (
              <p role="note" className="flex flex-wrap items-baseline gap-x-1.5 text-14 text-ink">
                <span><strong className="font-semibold">{child.name}</strong>{child.age ? ` (${child.age})` : ''}의 처방으로 등록해요.</span>
                <span className="text-muted">다른 아이의 {words.name === '약봉투' ? '약봉투면' : '처방전이면'} 등록하지 말고 처방 올리기에서 아이를 바꿔 주세요.</span>
              </p>
            )}
            {otherChildSelected && (
              <p role="note" className="rounded-lg bg-mark-soft px-3.5 py-3 text-14">
                위에서 고른 아이는 {selectedChild.name}이지만, 이 처방은 <strong>{child.name}</strong>의 처방이에요. 확인하면 {child.name}의 기록에 남아요.
              </p>
            )}
            {child?.allergies?.length > 0 && (
              <p role="note" className="flex items-start gap-2 rounded-lg border border-danger/30 bg-danger-soft px-3.5 py-3 text-14 text-ink">
                <AlertTriangle size={17} strokeWidth={2} className="mt-0.5 shrink-0 text-danger" aria-hidden />
                <span>
                  {child.name}은(는) <strong className="text-danger">{child.allergies.join(', ')}</strong> 알레르기가 있어요. 약 이름과 성분을 한 번 더 확인하고, 걱정되면 약사에게 물어봐 주세요.
                </span>
              </p>
            )}
            {restored && <p role="status" className="text-13 text-muted">이전에 고친 내용을 이어서 보여 드려요.</p>}
            {serverStatus === 'CONFIRMED' && <p role="status" className="text-13 text-muted">이미 확정한 처방이에요. 고친 뒤 다시 확인하면 내용이 바뀌어요.</p>}
            {lowCount > 0 && <LowConfidenceBanner count={lowCount} onlyBlurry={!hasMismatchOrQuestion} />}
            {blankCount > 0 && (
              <p role="note" className="rounded-lg bg-sunk px-3.5 py-3 text-14">
                {blankCount}개 약에 읽지 못한 칸이 있어요. 비워 둔 채로 가이드를 만들 수 있고,
                {' '}{words.name} 원본이나 약국 안내를 보고 연필 버튼으로 채우면 가이드가 더 정확해져요.
              </p>
            )}
          </section>

          {/* ── 병명, 증상, 기저질환 ── */}
          <section aria-label="병명과 증상" className={`flex flex-col gap-5 p-4 lg:p-6 ${cardClass}`}>
            {needsDate && (
              <Field
                label={words.dateLabel}
                type="date"
                value={pickedDate}
                onChange={(e) => { setPickedDate(e.target.value); setDateError(''); }}
                max={todayKey()}
                helper={sourceType === 'PILL_BAG'
                  ? '약봉투의 조제일자를 읽지 못했어요. 약봉투에 적힌 조제일자(약 받은 날)를 골라 주세요. 복약 일정이 이 날부터 시작돼요.'
                  : `${words.name}에서 ${words.dateLabel}을 읽지 못했어요. 날짜를 골라 주세요. 복약 일정이 이 날부터 시작돼요.`}
                error={dateError}
              />
            )}
            {hasCodes && (
              <div ref={codesQuestionRef} role="group" aria-labelledby="codes-question" className={`flex flex-col gap-3 rounded-lg px-3.5 py-3 text-14 ${codesUnanswered ? 'border border-mark bg-mark-soft' : 'bg-sunk'}`}>
                <p id="codes-question">
                  <span className="mb-1 block text-13 font-semibold text-muted">참고: 처방전에서 읽은 질병분류기호</span>
                  {suggestion.labels.join(', ')}
                  <span className="mt-1 block">이 병이 이번 진료에서 들은 병과 맞나요?</span>
                  <span className="mt-0.5 block text-13 text-muted">맞아요를 고르면 이 기호로 병에 맞는 위험 신호와 생활 안내를 더 찾아요. 다르거나 잘 모르겠으면 달라요를 골라 주세요. 글자를 잘못 읽었을 수도 있어요.</span>
                </p>
                <div className="flex gap-2">
                  <SelectChip selected={codesAnswer === 'match'} onClick={() => answerCodes('match')}>맞아요</SelectChip>
                  <SelectChip selected={codesAnswer === 'differ'} onClick={() => answerCodes('differ')}>달라요</SelectChip>
                </div>
                {suggestion.officialSource && <p className="text-12 text-muted">{OFFICIAL_NAME_SOURCE}</p>}
              </div>
            )}
            <DiagnosisPicker
              label="병명"
              value={disease}
              unknown={diseaseUnknown}
              onChange={changeDisease}
              helper={DISEASE_HELPER}
            />
            <SymptomPicker value={symptoms} onChange={setSymptoms} />
            <Field
              label="기저질환"
              labelNote="(선택)"
              multiline
              placeholder="예: 천식이 있어요, 간 질환 의심, 심장 수술 병력이 있어요"
              helper="알고 있는 질환이나 과거 병력, 의심되는 질환을 적어 주세요. 버튼에 없는 현재 증상도 여기에 적을 수 있어요. 약품 주의사항과 생활 안내에 참고해요."
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </section>

          {/* ── 약 — 원본, 약봉투, 약 목록을 한 카드에 선으로 나눠 담아요 ── */}
          <section aria-labelledby="confirm-meds" className={`flex flex-col divide-y divide-line overflow-hidden ${cardClass}`}>
            <div className="flex flex-col gap-3 px-4 py-4 lg:px-6">
              <h3 id="confirm-meds" className="text-18 font-bold lg:text-20">약 {saved.length}개</h3>
              {/* 모바일 원본 요약 */}
              <div className="flex items-center gap-3 lg:hidden">
                {previewUrl && <img src={previewUrl} alt={`${words.name} 미리보기`} className="h-[66px] w-[54px] shrink-0 rounded-sm border border-line object-cover" />}
                <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <p className="break-words text-15 font-semibold">{head.hospital}</p>
                  <p className="text-13 text-muted">{when ? `${head.shortDate} ${words.dateSuffix}` : head.shortDate}, {previewUrl ? '사진 1장' : '원본 사진 없음'}</p>
                </div>
                {previewUrl && <SmallButton icon={Eye} onClick={openOriginal} className="shrink-0">원본</SmallButton>}
              </div>
              {/* 단위를 처방전·약봉투에서 읽지 않고 약 정보로 자동 입력한 약이 있으면 목록 위에 한 번만 알려요(신뢰도 경고와 따로). */}
              {meds.some((m) => m.unitGuessed) && (
                <p role="note" className="rounded-lg bg-sunk px-3.5 py-3 text-14">
                  일부 복용 단위는 약품 정보를 바탕으로 자동 입력되었어요. 처방 내용과 비교해 주세요.
                </p>
              )}
            </div>
            <PillBagPanel
              prescriptionId={prescriptionId}
              canAttach={sourceType === 'PRESCRIPTION' && serverStatus === 'OCR_DONE' && !photoDiscarded}
              summary={bagSummary}
              blocked={editing || saving}
              onBusyChange={setBagBusy}
              onAttached={onPillBagAttached}
            />
            <MedList meds={meds} onChange={updateMed} onAdd={addMed} onRemove={removeMed} onEditingChange={onEditingChange} docWithAnd={words.withAnd} docName={words.name} />
          </section>

          {errorNote && <div className="hidden lg:block">{errorNote}</div>}
          {nameNote && <div className="hidden lg:block">{nameNote}</div>}
          {routeNote && <div className="hidden lg:block">{routeNote}</div>}
          {asNeededNote && <div className="hidden lg:block">{asNeededNote}</div>}
          {codesNote && <div className="hidden lg:block">{codesNote}</div>}
          <div className="hidden justify-end gap-3 lg:flex">
            <Button variant="secondary" className="min-w-[140px]" onClick={retake} disabled={saving}>다시 찍기</Button>
            <Button className="min-w-[260px]" onClick={() => make()} disabled={registerDisabled}>{saving ? '저장하는 중…' : '확인했어요, 처방 등록하기'}</Button>
          </div>
        </div>

        {/* 데스크톱 원본 — 왼쪽에 보이지만, 화면 읽기는 제목과 알레르기 안내부터 읽도록 뒤에 둬요 */}
        <div className={`hidden flex-col overflow-hidden lg:sticky lg:top-20 lg:col-start-1 lg:row-start-1 lg:flex ${cardClass}`}>
          <div className="flex justify-center bg-paper p-5">
            {previewUrl ? <img src={previewUrl} alt={`업로드한 ${words.name} 원본`} className="max-h-[520px] w-full rounded-md object-contain" /> : <NoOriginalPhoto text={noPhotoText} />}
          </div>
          {/* 데스크톱 메타 */}
          <dl className="flex flex-col divide-y divide-line border-t border-line px-5">
            {[['병원', head.hospital], [words.dateLabel, head.date], ['아이', child ? `${child.name}, ${child.age}` : '-']].map(([k, v]) => (
              <div key={k} className="flex items-baseline justify-between gap-4 py-3">
                <dt className="shrink-0 text-14 text-muted">{k}</dt>
                <dd className="min-w-0 text-right text-15 font-medium">{v}</dd>
              </div>
            ))}
          </dl>
          {previewUrl && (
            <div className="flex border-t border-line px-5 py-3">
              <SmallButton icon={Eye} onClick={openOriginal}>크게 보기</SmallButton>
            </div>
          )}
        </div>
      </div>
      <OriginalModal open={showOriginal} onClose={closeOriginal} previewUrl={previewUrl} head={head} words={words} noPhotoText={noPhotoText} />
      <AlertDialog
        onClose={() => setOverlaps(null)}
        open={Boolean(overlaps)}
        title="비슷한 처방이 이미 있어요"
        description={`${child?.name ?? '아이'}에게 가까운 날짜의 비슷한 처방이 있어요. 같은 처방을 두 번 확정하면 복약 일정과 알림이 두 번씩 나와요. 기존 처방은 바꾸지 않아요.`}
      >
        <div className="flex flex-col gap-3">
          {(overlaps ?? []).map((visit) => (
            <OverlapCompare
              key={visit.id}
              visit={visit}
              current={{ childName: child?.name ?? '아이', date, hospital: ocr.hospital, disease: disease.trim(), sourceType, meds }}
            />
          ))}
        </div>
        <div className="flex flex-col gap-2">
          <DialogActions>
            <Button className="w-full" onClick={() => { setOverlaps(null); make({ skipOverlapCheck: true, acknowledgedIds: overlaps.map((v) => v.prescriptionId) }); }}>별도 처방으로 등록하기</Button>
            <Button variant="secondary" className="w-full" onClick={() => { setOverlaps(null); navigate('/history?tab=health'); }}>기존 처방 확인하기</Button>
          </DialogActions>
          <button type="button" onClick={() => setOverlaps(null)} className="inline-flex min-h-11 items-center self-center rounded-md px-3 text-14 font-medium text-muted hover:bg-paper hover:text-ink">등록 취소(확정하지 않기)</button>
          {/* 사진을 읽을 때 서버에 이미 '확인 전' 처방이 생겨요. 등록 취소는 확정만 하지 않는 거라, 그 기록은 남는다고 알려 줘요(임의로 지우지 않아요). */}
          <p className="text-center text-13 text-muted">등록을 취소해도 이번에 읽은 내용은 건강기록에 &lsquo;확인 전&rsquo;으로 남아요. 필요 없으면 건강기록에서 지울 수 있어요.</p>
        </div>
      </AlertDialog>
      <AlertDialog
        onClose={() => go('home', undefined, { replace: true })}
        open={registered}
        title="처방을 등록했어요"
        description={`${child?.name ?? '아이'}의 복약 일정이 시작됐어요. 홈과 건강기록에서 오늘 먹을 약을 확인하고 체크할 수 있어요. 복약 가이드는 지금 만들거나 나중에 만들 수 있어요.`}
      >
        <div className="flex flex-col gap-2">
          <DialogActions>
            <Button className="w-full" onClick={() => go('guide-loading', undefined, { replace: true })}>복약 가이드 만들기</Button>
            <Button variant="secondary" className="w-full" onClick={() => go('home', undefined, { replace: true })}>나중에 만들기</Button>
          </DialogActions>
          <p className="text-center text-13 text-muted">가이드는 홈, 건강기록에서 언제든 만들 수 있어요.</p>
        </div>
      </AlertDialog>
      <AlertDialog
        onClose={stayEditing}
        open={Boolean(leaveAsk)}
        title="저장하지 않은 약 정보가 있어요"
        description="고치던 약 카드의 내용은 아직 저장되지 않았어요. 지금 나가면 그 카드에서 고친 내용이 사라져요."
      >
        <DialogActions>
          <Button className="w-full" onClick={stayEditing}>계속 고치기</Button>
          <Button variant="secondary" className="w-full" onClick={leaveAnyway}>저장하지 않고 나가기</Button>
        </DialogActions>
      </AlertDialog>
      <AlertDialog
        onClose={() => setRetakeAsk(false)}
        closeDisabled={retakeBusy}
        open={retakeAsk}
        title="다시 찍을까요?"
        description={serverStatus === 'CONFIRMED'
          ? '이 처방은 이미 확정돼 복약 일정이 있어요. 지우면 복약 기록과 알림도 함께 지워져요.'
          : '지금 읽은 결과는 확인 전 기록으로 남아 있어요. 지우지 않으면 다시 찍은 처방과 함께 두 건이 돼요.'}
      >
        {editing && (
          <p role="note" className="rounded-lg bg-mark-soft px-3.5 py-3 text-14 text-ink">고치던 약 카드의 내용은 아직 저장되지 않았어요. 다시 찍으면 그 카드에서 고친 내용이 사라져요.</p>
        )}
        {retakeError && <p role="alert" className="text-14 font-medium text-danger">{retakeError}</p>}
        <div className="flex flex-col gap-2">
          <DialogActions>
            <Button className="w-full" onClick={retakeDelete} disabled={retakeBusy}>{retakeBusy ? '지우는 중…' : '읽은 결과 지우고 다시 찍기'}</Button>
            <Button variant="secondary" className="w-full" onClick={retakeKeep} disabled={retakeBusy}>남겨 두고 다시 찍기</Button>
          </DialogActions>
          <button type="button" onClick={() => setRetakeAsk(false)} disabled={retakeBusy} className="inline-flex min-h-11 items-center self-center rounded-md px-3 text-14 font-medium text-muted hover:bg-paper hover:text-ink">취소</button>
        </div>
      </AlertDialog>
    </AppShell>
  );
}
