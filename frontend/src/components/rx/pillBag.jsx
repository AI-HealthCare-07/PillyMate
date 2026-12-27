import { useRef, useState } from 'react';
import { Camera, CheckCircle2 } from 'lucide-react';
import { Button } from '../ui/Button.jsx';
import { Panel } from '../ui/misc.jsx';
import { CameraHint } from './CameraHint.jsx';
import { filePicks, openPick } from '../../data/filePicks.js';
import { ACCEPT_ATTRIBUTE, CAMERA_ACCEPT_ATTRIBUTE, PDF_MASK, attachPillBag, imageFileProblem } from '../../api/prescriptionRegistration.js';

// 서버 칸 이름 → 화면 말 (services/pill_bag_attach.FIELD_LABELS와 같아요)
const FIELD_LABELS = {
  dose_per_time: '1회 양',
  unit: '단위',
  daily_count: '하루 횟수',
  total_days: '일수',
  as_needed: '필요할 때만 쓰는 약인지',
  max_daily_count: '하루 최대 횟수',
  usage: '용법',
};
const labels = (fields) => fields.map((f) => FIELD_LABELS[f] ?? f).join(', ');

function shortDate(key) {
  const [, month, day] = String(key ?? '').split('-').map(Number);
  return month && day ? `${month}월 ${day}일` : '';
}

/**
 * 처방 상세(또는 약봉투 더하기 응답) → 결과 요약. 약봉투를 더하지 않았으면 null.
 * 다른 칸·채운 칸은 서버가 더할 때 본 값이에요. 보호자가 카드를 고치면 확정 때 서버가 다시 맞춰 봐요.
 */
export function pillBagSummary(detail, extra = {}) {
  if (!detail?.pill_bag_attached) return null;
  const checked = detail.medications.filter((m) => m.pill_bag_checked);
  return {
    date: detail.pill_bag_dispensed_date ?? null,
    checkedCount: checked.length,
    filled: checked.filter((m) => m.pill_bag_filled?.length).map((m) => ({ name: m.name, fields: m.pill_bag_filled })),
    mismatched: checked.filter((m) => m.pill_bag_mismatches?.length).map((m) => ({ name: m.name, fields: m.pill_bag_mismatches })),
    unmatched: extra.unmatched ?? [],
    // 같은 약인지 확실하지 않아 서버가 값을 채우지 않은 짝 (OCR 오독일 수도, 같은 상표의 다른 제품일 수도 있어요)
    needsCheck: extra.needsCheck ?? [],
    notes: extra.notes ?? [],
  };
}

function Summary({ summary }) {
  const date = shortDate(summary.date);
  return (
    <Panel role="status" className="flex flex-col gap-2.5 px-4 py-3.5">
      <p className="flex items-center gap-2 text-16 font-semibold">
        <CheckCircle2 size={18} strokeWidth={2} className="shrink-0 text-ok" aria-hidden />
        약봉투도 함께 확인했어요{date ? ` (${date} 조제)` : ''}
      </p>
      <ul className="flex list-disc flex-col gap-1.5 pl-5 text-14 text-ink">
        <li>약 {summary.checkedCount}개를 약봉투와 맞춰 봤어요. 약국이 적어 준 보관법·주의는 가이드에 넣어요.</li>
        {summary.filled.map((m) => (
          <li key={`f-${m.name}`}>{m.name}: 처방전에서 비어 있던 {labels(m.fields)}을(를) 약봉투 값으로 채웠어요.</li>
        ))}
        {summary.mismatched.map((m) => (
          <li key={`m-${m.name}`} className="font-medium text-danger">
            {m.name}: 처방전과 약봉투의 {labels(m.fields)}이(가) 달라요. 약봉투를 보고 맞는 값으로 고쳐 주세요. 그대로 두면 가이드에 약사 확인을 붙여요.
          </li>
        ))}
        {summary.needsCheck.map((m) => (
          <li key={`c-${m.medication_id}`} className="font-medium text-danger">
            {m.name}: 약봉투의 {m.bag_name}과(와) 같은 약인지 확실하지 않아 약봉투 값을 넣지 않았어요. 약봉투와 처방전의 약 이름을 직접 확인해 주세요.
          </li>
        ))}
        {summary.unmatched.map((name) => (
          <li key={`u-${name}`}>약봉투의 {name}은(는) 처방전에서 찾지 못했어요. 빠진 약이면 아래에서 약을 추가해 주세요.</li>
        ))}
        {summary.notes.map((note) => <li key={note}>{note}</li>)}
      </ul>
    </Panel>
  );
}

/**
 * S-04 확인 화면 — 처방전으로 올린 확인 전 처방에 같은 처방의 약봉투 1장을 더해요(처방 1건 = 처방전 1장 + 약봉투 1장까지).
 * 이미 더했으면 결과만 보여요. 약봉투 사진은 서버가 읽기만 하고 저장하지 않아요.
 * onAttached(응답)으로 바뀐 처방 상세를 넘기면, 확인 화면이 보호자가 고치지 않은 칸만 새 값으로 바꿔요.
 */
export function PillBagPanel({ prescriptionId, canAttach, summary, blocked, onBusyChange, onAttached }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const cameraInput = useRef(null);
  const fileInput = useRef(null);

  if (summary) return <Summary summary={summary} />;
  if (!canAttach) return null;

  const setWorking = (value) => {
    setBusy(value);
    onBusyChange?.(value);
  };
  const choose = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    const problem = imageFileProblem(file);
    if (problem) {
      setError(problem);
      return;
    }
    setError('');
    setWorking(true);
    try {
      onAttached(await attachPillBag({ prescriptionId, file }));
    } catch (e) {
      setError(e.retake ? `${e.message} 약봉투 글자 면 전체가 나오게 다시 찍어 주세요.` : e.message);
    } finally {
      setWorking(false);
    }
  };
  return (
    <Panel className="flex flex-col gap-3 px-4 py-4">
      <div className="flex flex-col gap-1">
        <p className="text-16 font-semibold">같은 처방으로 받은 약봉투도 있나요?</p>
        <p className="text-14 text-muted">
          약봉투를 더하면 약국이 적어 준 보관법·주의를 가이드에 넣고, 처방전과 1회 양·횟수·일수가 같은지 맞춰 봐요.
          약봉투 파일은 저장하지 않아요. PDF는 첫 장만 읽어요.
        </p>
      </div>
      {busy ? (
        <p role="status" className="text-14 font-medium text-brand">약봉투를 읽고 있어요. 최대 30초쯤 걸려요.</p>
      ) : (
        <>
          {/* 찍기 전 가리기 안내 (처방 올리기 upload.jsx와 같은 뜻). 이 사진은 저장하지 않아 보관 기간 문구는 없어요 (#208 리뷰) */}
          <p className="text-14 font-medium text-ink">찍기 전에 아이 이름을 가려 주세요.</p>
          <p className="text-14 text-ink">{PDF_MASK}</p>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Button variant="secondary" className="h-11 flex-1" disabled={blocked} onClick={() => cameraInput.current?.click()}>
              <Camera size={18} className="mr-1.5" aria-hidden />약봉투 찍기
            </Button>
            {filePicks().map((pick) => (
              <Button key={pick.label} variant="secondary" className="h-11 flex-1" disabled={blocked} onClick={() => openPick(fileInput.current, pick)}>
                <pick.Icon size={18} className="mr-1.5" aria-hidden />{pick.label}
              </Button>
            ))}
          </div>
          <CameraHint />
        </>
      )}
      {blocked && !busy && <p className="text-13 text-muted">고치던 약 카드를 먼저 저장하면 약봉투를 더할 수 있어요.</p>}
      {error && <p role="alert" className="text-14 font-medium text-danger">{error}</p>}
      <input ref={cameraInput} type="file" accept={CAMERA_ACCEPT_ATTRIBUTE} capture="environment" className="hidden" tabIndex={-1} onChange={choose} aria-label="카메라로 약봉투 촬영" />
      <input ref={fileInput} type="file" accept={ACCEPT_ATTRIBUTE} className="hidden" tabIndex={-1} onChange={choose} aria-label="약봉투 사진·PDF 선택" />
    </Panel>
  );
}
