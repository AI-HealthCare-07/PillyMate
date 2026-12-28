/**
 * 가이드 생활 안내 탭의 범위 안내 + 확정한 처방의 병명·증상 고치기 (2026-12-21).
 *
 * - LifeScopeNotice: 병명 확인 전(unknown), 병명은 있으나 자료 없음(no_data), 증상 문서만(symptom)을 서로 다르게 알려요.
 *   질환별 생활 안내가 있으면(disease) 보이지 않고, 병명 없이 질병분류기호만 확인한 처방이면 그 기호를 근거로 밝혀요.
 * - DiagnosisEditDialog: 주보호자만 열어요. 저장하면 서버가 같은 가이드를 새 병명으로 다시 만들어요(약·일정·알림은 그대로).
 */
import { useEffect, useState } from 'react';
import { Check, Info, Minus } from 'lucide-react';
import { Modal } from '../ui/Modal.jsx';
import { Button } from '../ui/Button.jsx';
import { SelectChip } from '../ui/misc.jsx';
import { DiagnosisPicker, SymptomPicker } from './DiagnosisInput.jsx';
import { cleanDiagnosis, cleanSymptoms } from '../../data/diagnosisChoices.js';
import { OFFICIAL_NAME_SOURCE } from '../../data/diseaseNameSuggestion.js';
import { fetchDiagnosis, updateDiagnosis } from '../../api/prescriptionDiagnosis.js';
import { useUnsaved } from '../../state/unsaved.js';
import { DialogActions } from '../ui/DialogActions.jsx';

// 보호자 요청 문구 그대로 (병명 확인 전)
export const UNKNOWN_LIFE_TEXT =
  '아직 아이의 병명이 확인되지 않아 질환별 생활 안내가 제한되어 있어요. 진료 시 확인한 병명이나 질병분류기호가 포함된 처방전을 통해 더 구체적인 생활 안내를 받을 수 있어요.';

// context(서버 lifeContext)가 있으면 증상별 자료 범위를 ScopeFacts가 따로 보여 주므로, 증상만 고른 경우도 병명 확인 전 안내만 써요.
// missingQuotes: context가 없는 예전 응답에서, 기본 가이드(LLM 실패)인데 질병관리청 원문이 없는 경우. 이때는 '원문을 보여 드려요'라고 하지 않아요.
function scopeText(scope, diagnosis, symptoms, missingQuotes, context) {
  if (scope === 'unknown' || (scope === 'symptom' && context)) return { heading: '병명 확인 전이에요', body: UNKNOWN_LIFE_TEXT };
  if (scope === 'symptom') {
    const picked = symptoms.join(', ');
    return {
      heading: '병명 확인 전이에요',
      body: missingQuotes
        ? `${UNKNOWN_LIFE_TEXT} 기본 안내라 고르신 증상(${picked})의 질병관리청 안내를 아직 넣지 못했어요. 위험 신호를 함께 확인해 주세요.`
        : `${UNKNOWN_LIFE_TEXT} 지금은 고르신 증상(${picked}) 중 질병관리청 안내가 있는 증상의 원문만 보여 드려요.`,
    };
  }
  if (scope === 'no_data') {
    // 병명 칸이 비어 있고 처방전 기호만 '맞아요'로 확인한 처방이면 병명이 없어요 — 빈 괄호 대신 기호라고 말해요.
    const target = diagnosis ? `적어 주신 병명(${diagnosis})` : '확인해 주신 질병분류기호';
    return {
      heading: diagnosis ? '이 병명에 맞는 생활 안내 자료가 아직 없어요' : '이 질병분류기호에 맞는 생활 안내 자료가 아직 없어요',
      body: `${target}에 맞는 검토된 생활 안내 자료를 찾지 못해 질환별 안내는 보여 드리지 않아요. 아래 공통 안내와 위험 신호를 참고하고, 궁금한 점은 진료한 의사나 약사에게 물어봐 주세요.`,
    };
  }
  if (scope === 'disease' && context) {
    return {
      heading: '확인해 주신 질병분류기호를 기준으로 안내해요',
      body: '병명은 적지 않으셔서, 처방전에서 맞다고 확인해 주신 기호에 맞는 생활 안내를 골랐어요.',
    };
  }
  return null;
}

/**
 * context(서버 lifeContext, fe-10) — { known: [{label, value}], unknown: [이름], written, symptoms: [{symptom, hasGuide, hasDoc}] }.
 * written은 보호자가 메모에 적은 글 그대로예요. 확인된 정보와 나눠 보여 주고, 그 글로 병명이나 증상을 판단하지 않아요.
 * 모두 저장된 사실이에요(나이·처방 약 수·고른 증상·병명 유무). 새 안내 문장을 만들지 않아요. 예전 서버 응답이면 없어서 예전처럼 보여요.
 * fallback(기본 가이드)은 원문이 일부만 들어가요. 서버가 원문이 화면에 나가는 증상만 hasGuide로 줘요 (#227 리뷰).
 */
function ScopeFacts({ context, fallback = false }) {
  if (!context) return null;
  const { known = [], unknown = [], written = null, symptoms = [] } = context;
  return (
    <div className="flex flex-col gap-2.5 rounded-lg bg-surface px-3.5 py-3">
      {known.length > 0 && (
        <p className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-14">
          <span className="shrink-0 font-semibold text-muted">확인된 정보</span>
          <span className="text-ink">{known.map((k) => `${k.label} ${k.value}`).join(' · ')}</span>
        </p>
      )}
      {written && (
        <div className="flex flex-col gap-0.5 text-14">
          <p className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
            <span className="shrink-0 font-semibold text-muted">적어 주신 내용</span>
            <span className="min-w-0 whitespace-pre-line break-words text-ink">{written}</span>
          </p>
          <p className="text-13 text-muted">적어 주신 글만으로 병명이나 증상을 정하지 않아요. 버튼에서 고르지 않은 증상은 확인된 증상 목록에 넣지 않아요.</p>
        </div>
      )}
      {unknown.length > 0 && (
        <p className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-14">
          <span className="shrink-0 font-semibold text-muted">아직 모르는 것</span>
          <span className="text-ink">{unknown.join(' · ')}</span>
        </p>
      )}
      {symptoms.length > 0 && (
        <div className="flex flex-col gap-1.5 border-t border-line pt-2.5">
          <span className="text-13 font-semibold text-muted">증상별 생활 안내</span>
          <ul className="flex flex-col gap-1.5">
            {symptoms.map((s) => (
              <li key={s.symptom} className="flex items-start gap-2 text-14">
                {s.hasGuide ? (
                  <Check size={17} strokeWidth={2.25} className="mt-[2px] shrink-0 text-brand" aria-hidden />
                ) : (
                  <Minus size={17} strokeWidth={2.25} className="mt-[2px] shrink-0 text-faint" aria-hidden />
                )}
                <span>
                  <strong className="font-semibold">{s.symptom}</strong>
                  {s.hasGuide
                    ? ' — 질병관리청 안내를 아래에 원문 그대로 보여 드려요.'
                    : (s.hasDoc ?? false) && fallback
                      ? ' — 기본 안내라 질병관리청 안내를 아직 넣지 못했어요. 가이드를 다시 만들면 보여 드려요.'
                      : (s.hasDoc ?? false)
                        ? ' — 이번 가이드에는 질병관리청 안내가 들어가지 않았어요. 위험 신호를 함께 확인해 주세요.'
                        : ' — 검토된 공식 자료가 없어 따로 안내하지 않아요. 위험 신호를 함께 확인해 주세요.'}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export function LifeScopeNotice({
  scope, diagnosis, symptoms = [], fallback = false, missingQuotes = false, context, canEdit, onEdit,
}) {
  const text = scopeText(scope, diagnosis, symptoms, missingQuotes, context);
  if (!text) return null;
  const known = scope === 'no_data';
  return (
    <section className="flex flex-col gap-3 rounded-2xl bg-sunk p-5 lg:p-6" aria-labelledby="life-scope-heading">
      <p className="flex items-start gap-2.5 text-15 text-ink">
        <Info size={20} strokeWidth={2} className="mt-0.5 shrink-0 text-muted" aria-hidden />
        <span className="flex flex-col gap-1">
          <strong id="life-scope-heading" className="font-semibold">{text.heading}</strong>
          <span>{text.body}</span>
        </span>
      </p>
      <ScopeFacts context={context} fallback={fallback} />
      {canEdit ? (
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={onEdit}
            className="inline-flex min-h-11 w-fit items-center rounded-lg border border-edge/60 bg-surface px-4 text-15 font-semibold text-ink hover:bg-paper"
          >
            {known ? '병명 고치기' : '병명 추가하기'}
          </button>
          {context && !known && (
            <button
              type="button"
              onClick={onEdit}
              className="inline-flex min-h-11 w-fit items-center rounded-lg px-3 text-15 font-semibold text-brand hover:underline"
            >
              {symptoms.length ? '증상 고치기' : '증상 추가하기'}
            </button>
          )}
        </div>
      ) : (
        <p className="text-13 text-muted">병명은 주보호자가 추가하거나 고칠 수 있어요.</p>
      )}
    </section>
  );
}

/** 서버로 보낼 값 (서버도 같은 규칙으로 정리해요). 처음 값과 견줘 바뀐 게 없으면 저장 버튼을 막아요. */
function requestBody(form, hasCodes) {
  return {
    diagnosis_user_input: form.unknown ? null : cleanDiagnosis(form.disease) || null,
    diagnosis_codes_checked: hasCodes ? form.codesAnswer === 'match' : null,
    symptoms: cleanSymptoms(form.symptoms),
  };
}
const bodyKey = (body) => JSON.stringify([body.diagnosis_user_input, body.diagnosis_codes_checked, body.symptoms]);

/**
 * open이 되면 지금 저장된 병명·증상·처방전 기호를 서버에서 다시 받아요(다른 화면에서 고쳤어도 최신 값으로 시작).
 * onSaved({ prescription, guide }) — 화면이 가이드와 기록 제목을 바꿔요.
 */
export function DiagnosisEditDialog({ open, prescriptionId, onClose, onSaved }) {
  const [form, setForm] = useState(null);
  // 처음 불러온 값 (requestBody 모양). 지금 값과 같으면 저장할 게 없어요
  const [initialKey, setInitialKey] = useState('');
  const [loadError, setLoadError] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return undefined;
    let alive = true;
    setForm(null);
    setLoadError('');
    setError('');
    fetchDiagnosis(prescriptionId)
      .then((d) => {
        if (!alive) return;
        const hasCodes = d.codes.codes.length > 0;
        const loaded = {
          disease: d.disease,
          unknown: !d.disease,
          symptoms: cleanSymptoms(d.symptoms),
          codes: d.codes,
          codesAnswer: hasCodes ? (d.codesChecked ? 'match' : 'differ') : null,
        };
        setForm(loaded);
        setInitialKey(bodyKey(requestBody(loaded, hasCodes)));
      })
      .catch((e) => alive && setLoadError(e.message || '처방 정보를 불러오지 못했어요.'));
    return () => { alive = false; };
  }, [open, prescriptionId]);

  const hasCodes = Boolean(form?.codes.codes.length);
  const codesDisease = form?.codes.names.join(', ') ?? '';
  // 병명·기호 확인·증상 중 하나라도 처음과 다를 때만 저장할 수 있어요(되돌리면 다시 막혀요). 서버도 같으면 다시 만들지 않아요.
  const changed = Boolean(form) && bodyKey(requestBody(form, hasCodes)) !== initialKey;
  useUnsaved('고치던 병명과 증상', open && changed);
  const patch = (p) => setForm((f) => ({ ...f, ...p }));
  const changeDisease = ({ value, unknown }) => {
    // '잘 모르겠어요'를 고르면 처방전 기호도 확인하지 않은 것으로 돌려요(기호로 질환 안내가 남지 않게)
    patch({ disease: value, unknown, ...(unknown && form.codesAnswer === 'match' ? { codesAnswer: 'differ' } : {}) });
  };
  const answerCodes = (answer) => {
    const next = { codesAnswer: answer };
    if (answer === 'differ' && form.disease.trim() === codesDisease) next.disease = '';
    if (answer === 'match' && !form.disease.trim()) Object.assign(next, { disease: codesDisease, unknown: false });
    patch(next);
  };

  const save = async () => {
    if (busy || !form || !changed) return;
    setBusy(true);
    setError('');
    try {
      const response = await updateDiagnosis(prescriptionId, requestBody(form, hasCodes));
      setBusy(false);
      onSaved(response);
    } catch (e) {
      setBusy(false);
      setError(e.message || '병명을 저장하지 못했어요. 다시 시도해 주세요.');
    }
  };
  const close = () => { if (!busy) onClose(); };

  return (
    <Modal
      open={open}
      onClose={close}
      title="병명, 증상 고치기"
    >
      <div className="flex flex-col gap-5 px-5 pb-5 pt-4">
        <p className="text-14 text-muted">저장하면 이 처방의 가이드를 새 병명으로 다시 만들어요. 약과 복약 일정·알림은 바뀌지 않아요.</p>
        {loadError && <p role="alert" className="text-14 font-medium text-danger">{loadError}</p>}
        {!form && !loadError && <p className="text-14 text-muted" role="status">불러오는 중…</p>}
        {form && (
          <div className="flex flex-col gap-5">
            {hasCodes && (
              <div role="group" aria-labelledby="edit-codes-question" className="flex flex-col gap-3 rounded-lg bg-sunk px-3.5 py-3 text-14">
                <p id="edit-codes-question">
                  <span className="mb-1 block text-13 font-semibold text-muted">참고: 처방전에서 읽은 질병분류기호</span>
                  {form.codes.labels.join(', ')}
                  <span className="mt-1 block">이 병이 이번 진료에서 들은 병과 맞나요?</span>
                </p>
                <div className="flex gap-2">
                  <SelectChip selected={form.codesAnswer === 'match'} onClick={() => answerCodes('match')}>맞아요</SelectChip>
                  <SelectChip selected={form.codesAnswer === 'differ'} onClick={() => answerCodes('differ')}>달라요</SelectChip>
                </div>
                {form.codes.officialSource && <p className="text-12 text-muted">{OFFICIAL_NAME_SOURCE}</p>}
              </div>
            )}
            <DiagnosisPicker
              value={form.disease}
              unknown={form.unknown}
              onChange={changeDisease}
              unknownNote="병명 없이 저장하면 질환별 생활 안내 없이 복약 안내와 공통 안내로 다시 만들어요."
            />
            <SymptomPicker value={form.symptoms} onChange={(symptoms) => patch({ symptoms })} />
            {error && <p role="alert" className="text-14 font-medium text-danger">{error}</p>}
            <div className="flex flex-col gap-2">
              {!changed && !busy && <p id="edit-diagnosis-unchanged" className="text-13 text-muted">바꾼 내용이 없어요. 병명·증상을 고치면 저장할 수 있어요.</p>}
              <DialogActions>
                <Button
                  className="w-full"
                  onClick={save}
                  disabled={busy || !changed}
                  aria-busy={busy}
                  aria-describedby={!changed && !busy ? 'edit-diagnosis-unchanged' : undefined}
                >
                  {busy ? '저장하고 가이드를 다시 만드는 중… (10~20초)' : '저장하고 가이드 다시 만들기'}
                </Button>
                <Button variant="secondary" className="w-full" onClick={close} disabled={busy}>취소</Button>
              </DialogActions>
            </div>
          </div>
        )}
      </div>
    </Modal>
  );
}
