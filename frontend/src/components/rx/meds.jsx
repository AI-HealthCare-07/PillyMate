import { useEffect, useRef, useState } from 'react';
import { Pencil, Plus, Trash2 } from 'lucide-react';
import { Button, IconButton } from '../ui/Button.jsx';
import { Field, SelectField } from '../ui/Field.jsx';
import { Highlight, LowValue } from './Highlight.jsx';
import { USAGE_MAX_LENGTH, USAGE_OPTIONS, initialUsage, usageMode } from '../../data/usageOptions.js';
import { isAsNeeded } from '../../state/records.jsx';
import { TOPICAL_DOSE_DEFAULT, cardDoseUnit, isTopical, withDoseUnit } from '../../api/prescriptionConfirm.js';
import { countDoseText } from '../../api/doseCount.js';
import { MIN_QUERY_LENGTH, searchDrugs } from '../../api/drugs.js';

/** 약 카드 칸 — 1회 양·하루·기간·용법(확인 화면과 약 카드가 같이 써요). */
export const medFields = [
  ['dose', '1회 양'],
  ['perDay', '하루'],
  ['days', '기간'],
  ['timing', '용법'],
];

/** 새로 추가하는 약의 빈 값 */
export const emptyMed = () => ({
  id: crypto.randomUUID(),
  name: '',
  isNew: true,
  ...Object.fromEntries(medFields.map(([k]) => [k, { value: '' }])),
});

/** 바르는 약의 '바르는 양' 드롭다운 — 기본값 하나와 직접 입력 */
const TOPICAL_DOSE_OPTIONS = [TOPICAL_DOSE_DEFAULT];
const TOPICAL_DOSE_MAX_LENGTH = 50;

/** 칸 이름 — 바르는 약은 1회 양 대신 '바르는 양'이라고 불러요. */
const fieldLabel = (med, k, label) => (k === 'dose' && isTopical(med) ? '바르는 양' : label);

/**
 * 처음 불러올 때와 보호자가 저장할 때 1회 양을 다듬어요.
 * - 먹는 약: 숫자뿐이면('5') OCR 단위나 약 이름·제형으로 짐작한 단위를 붙여요('5mL').
 * - 흡입기·코 스프레이: 단위를 짐작할 수 없으면 횟수로 보여요('2' → '2번 흡입').
 * - 바르는 약: 비어 있으면 '적당량(얇게)'으로 채워요. 숫자 양은 안내하지 않아요.
 */
export function fillGuessedFields(med) {
  const doseText = med.dose?.value ?? '';
  if (isTopical(med)) {
    return doseText.trim() ? med : { ...med, dose: { ...med.dose, value: TOPICAL_DOSE_DEFAULT, mode: 'select' } };
  }
  const unit = cardDoseUnit(med);
  // 단위를 짐작할 수 없는 흡입기·코 스프레이는 횟수로 보여요('2' → '2번 흡입')
  const dose = unit ? withDoseUnit(doseText, unit) : countDoseText(med.name, doseText, med.timing?.value);
  return dose === doseText ? med : { ...med, dose: { ...med.dose, value: dose } };
}

/**
 * OCR로 읽은 약 카드를 확인 화면에 처음 올릴 때 — 1회 양 단위를 채우고, 용법은 문서 종류에 맞는 입력 방식으로 둬요.
 * 처방전은 읽은 용법 글 그대로(직접 입력), 약봉투는 드롭다운 값(식전 30분·식후 30분·필요시)이 기본이에요.
 * 바르는 약은 OCR이 읽은 숫자 양('1', '1g')이나 '적당량'을 '적당량(얇게)'으로 바꾸고, 그 밖의 글은 직접 입력으로 남겨요.
 */
export function prepareOcrMed(med, sourceType) {
  const usage = initialUsage(med.timing?.value, { sourceType, asNeeded: isAsNeeded(med) });
  const timing = { ...med.timing, value: usage.value, mode: usage.mode };
  if (isTopical(med)) {
    const text = String(med.dose?.value ?? '').trim();
    const dose = !text || /^\d|적당/.test(text) ? { value: TOPICAL_DOSE_DEFAULT, mode: 'select' } : { value: text, mode: 'custom' };
    return { ...med, dose: { ...med.dose, ...dose }, timing };
  }
  return { ...fillGuessedFields(med), timing };
}

/** 비어 있는 칸인지 — 필요할 때 먹는 약은 정해진 기간이 없어서 비어 있어도 돼요. 비어 있어도 가이드는 만들 수 있어요. */
export const isMissing = (med, k) => !String(med[k]?.value ?? '').trim() && !(k === 'days' && isAsNeeded(med));

function Value({ v, missing }) {
  // 읽지 못한 칸은 노란 형광펜으로 표시해요. 채우지 않아도 가이드는 만들 수 있어요.
  if (missing) return <Highlight className="text-14">비어 있음</Highlight>;
  if (!v.value) return <span className="text-14 font-medium text-faint">정해진 기간 없음</span>;
  if (v.low) return <LowValue value={v.value} stacked size="text-16" />;
  return <span className="text-16 font-medium">{v.value}</span>;
}

/** 보기 상태 — 약 이름 17 SemiBold + 값 칸(모바일 2×2, 데스크톱 4칸) */
function MedView({ med, onEdit, editRef }) {
  return (
    <>
      <div className="flex items-center gap-1">
        <h4 className="min-w-0 flex-1 break-words text-17 font-semibold">{med.name}</h4>
        <IconButton ref={editRef} icon={Pencil} label={`${med.name} 고치기`} tone="muted" onClick={onEdit} />
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3.5 pr-2 sm:grid-cols-4">
        {medFields.map(([k, label]) => (
          <div key={k} className="flex min-w-0 flex-col gap-0.5">
            <dt className="text-13 text-muted">{fieldLabel(med, k, label)}</dt>
            <dd><Value v={med[k]} missing={isMissing(med, k)} /></dd>
          </div>
        ))}
      </dl>
    </>
  );
}

const CUSTOM = '직접 입력'; // 드롭다운 맨 아래 항목 — 고르면 글 입력칸이 나와요
const INPUT_BOX = 'h-13 w-full rounded-md border border-edge/50 bg-surface px-4 text-16 text-ink placeholder:text-faint hover:border-edge/70 focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand-soft';

/**
 * 드롭다운 + 직접 입력 — 용법(식전 30분·식후 30분·필요시)과 바르는 양(적당량(얇게))에 써요.
 * '직접 입력'을 고르면 아래에 글 입력칸이 나와요. 드롭다운 값에서 바꾸면 그 글을 입력칸에 넣어 둬서 조금만 고칠 수 있어요.
 */
function ChoiceField({ label, name, value, mode, options, onChange, helper, maxLength, placeholder }) {
  const inputRef = useRef(null);
  const switchedToCustom = useRef(false);
  useEffect(() => {
    if (mode === 'custom' && switchedToCustom.current) inputRef.current?.focus();
    switchedToCustom.current = false;
  }, [mode]);
  const pick = (e) => {
    const picked = e.target.value;
    if (picked === CUSTOM) {
      switchedToCustom.current = true;
      onChange({ value, mode: 'custom' });
    } else {
      onChange({ value: picked, mode: 'select' });
    }
  };
  return (
    <div className={`flex flex-col gap-2 ${mode === 'custom' ? 'col-span-2' : ''}`}>
      <SelectField
        label={label}
        name={name}
        value={mode === 'custom' ? CUSTOM : value}
        onChange={pick}
        options={[...options, CUSTOM]}
        helper={mode === 'custom' ? undefined : helper}
      />
      {mode === 'custom' && (
        <>
          <input
            ref={inputRef}
            aria-label={`${label} 직접 입력`}
            value={value}
            onChange={(e) => onChange({ value: e.target.value, mode: 'custom' })}
            maxLength={maxLength}
            placeholder={placeholder}
            className={INPUT_BOX}
          />
          {helper && <p className="text-13 text-muted">{helper}</p>}
        </>
      )}
    </div>
  );
}

const SEARCH_DELAY_MS = 300; // 글자를 칠 때마다가 아니라, 손을 멈춘 뒤 한 번만 검색해요

/**
 * 약 이름 칸 + 제품 고르기 (S-04).
 * 적은 이름으로 허가 품목을 찾아 보여 주고, 보호자가 고르면 그 제품(item_seq)으로 정해요.
 * 고르지 않아도 저장할 수 있어요 — 그때는 이름만 저장되고 가이드는 이름으로 약 정보를 찾아요.
 */
function DrugNameField({ value, picked, onType, onPick, onUnpick, error }) {
  const [found, setFound] = useState({ query: '', items: [] }); // 어떤 검색어로 찾은 결과인지 함께 기억해요
  const query = value.trim();

  useEffect(() => {
    if (picked || query.length < MIN_QUERY_LENGTH) return undefined;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      searchDrugs(query, { signal: controller.signal })
        .then((items) => setFound({ query, items }))
        .catch(() => {}); // 더 새로운 검색이 시작돼 취소된 것 — 무시해요
    }, SEARCH_DELAY_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, picked]);

  // 지금 칸에 적힌 글자로 찾은 결과만 보여 줘요 (예전 검색어의 결과가 남아 보이지 않게)
  const searched = !picked && query.length >= MIN_QUERY_LENGTH && found.query === query;
  const candidates = searched ? found.items : [];

  return (
    <div className="flex flex-col gap-2">
      <Field
        label="약 이름"
        value={value}
        onChange={(e) => onType(e.target.value)}
        error={error}
        placeholder="예: 아목시실린 건조시럽"
        autoComplete="off"
        helper={picked ? undefined : '아래 목록에서 맞는 약을 고르면 가이드가 더 정확해져요'}
      />
      {picked ? (
        <div className="flex items-start justify-between gap-3 rounded-md bg-brand-soft px-3.5 py-3">
          <p className="text-14">
            <span className="font-semibold">✓ {picked.officialName}</span>
            <span className="block text-13 text-muted">성분: {picked.ingredient}</span>
          </p>
          <button type="button" onClick={onUnpick} className="shrink-0 text-13 font-medium text-muted underline">
            다시 고르기
          </button>
        </div>
      ) : candidates.length > 0 ? (
        <ul aria-label="약 후보" className="flex max-h-60 flex-col divide-y divide-line overflow-y-auto rounded-md border border-line">
          {candidates.map((d) => (
            <li key={d.item_seq}>
              <button
                type="button"
                onClick={() => onPick(d)}
                className="flex min-h-11 w-full items-center justify-between gap-3 px-3.5 py-2 text-left hover:bg-sunk"
              >
                <span className="text-15">{d.name}</span>
                <span className="shrink-0 text-13 text-muted">{d.ingredient}</span>
              </button>
            </li>
          ))}
        </ul>
      ) : searched ? (
        <p className="text-13 text-muted">목록에서 찾지 못했어요. 적은 이름 그대로 저장돼요.</p>
      ) : null}
    </div>
  );
}

/** 고치기 상태 — 같은 카드 안에서 입력칸으로 바뀌어요. 저장하면 '확인 필요' 표시가 사라져요 */
function MedEdit({ med, onSave, onCancel, onDelete }) {
  const [draft, setDraft] = useState(() => ({
    name: med.name,
    ...Object.fromEntries(medFields.map(([k]) => [k, med[k].value])),
  }));
  // S-04에서 고른 제품 — 이미 골라 둔 약을 다시 고칠 때는 그 값으로 시작해요
  const [picked, setPicked] = useState(() =>
    med.itemSeq ? { itemSeq: med.itemSeq, officialName: med.officialName ?? med.name, ingredient: med.ingredient ?? '' } : null,
  );
  const [usage, setUsage] = useState(() => ({ value: med.timing.value, mode: usageMode(med.timing) }));
  // 바르는 양 — 지금은 먹는 약이어도 이름을 '○○연고'로 고치면 바로 쓸 수 있게 기본값을 들고 있어요.
  const [amount, setAmount] = useState(() =>
    isTopical(med) && med.dose.value
      ? { value: med.dose.value, mode: med.dose.mode ?? (med.dose.value === TOPICAL_DOSE_DEFAULT ? 'select' : 'custom') }
      : { value: TOPICAL_DOSE_DEFAULT, mode: 'select' },
  );
  const [error, setError] = useState('');
  const formRef = useRef(null);
  // 고치는 중인 약 이름으로 단위와 바르는 약인지를 다시 짐작해요(새로 추가하는 약은 이름을 적어야 알 수 있어요).
  const editing = { ...med, name: draft.name };
  const guessedUnit = cardDoseUnit(editing);
  const topical = isTopical(editing);

  useEffect(() => {
    formRef.current?.querySelector('input')?.focus();
  }, []);

  const typeName = (value) => {
    setDraft((d) => ({ ...d, name: value }));
    setPicked(null); // 이름을 고치면 고른 제품과 달라질 수 있어서, 다시 고르게 해요
    setError('');
  };
  const pickDrug = (d) => {
    setDraft((s) => ({ ...s, name: d.name })); // 칸에는 짧은 이름을 넣어요
    setPicked({ itemSeq: d.item_seq, officialName: d.official_name, ingredient: d.ingredient });
    setError('');
  };
  const set = (k) => (e) => {
    const value = e.target.value;
    setDraft((d) => ({ ...d, [k]: value }));
    if (k === 'name') setError('');
  };
  const submit = (e) => {
    e.preventDefault();
    const name = draft.name.trim();
    if (!name) {
      setError('약 이름을 적어 주세요.');
      formRef.current?.querySelector('input')?.focus();
      return;
    }
    onSave({
      ...med,
      name,
      isNew: false,
      ...Object.fromEntries(medFields.map(([k]) => [k, { value: draft[k].trim() }])),
      timing: { value: usage.value.trim(), mode: usage.mode },
      ...(topical ? { dose: { value: amount.value.trim(), mode: amount.mode } } : {}),
      itemSeq: picked?.itemSeq ?? null,
      officialName: picked?.officialName ?? null,
      ingredient: picked?.ingredient ?? null,
    });
  };

  return (
    <form ref={formRef} onSubmit={submit} className="flex flex-col gap-4 py-1 pr-2" aria-label={med.isNew ? '새 약 추가' : `${med.name} 고치기`}>
      <DrugNameField
        value={draft.name}
        picked={picked}
        onType={typeName}
        onPick={pickDrug}
        onUnpick={() => setPicked(null)}
        error={error}
      />

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {medFields.map(([k, label]) => (k === 'timing' ? (
          <ChoiceField
            key={k}
            label={label}
            name={k}
            value={usage.value}
            mode={usage.mode}
            options={USAGE_OPTIONS}
            onChange={setUsage}
            maxLength={USAGE_MAX_LENGTH}
            placeholder="예: 1일 3회 식후 즉시, 자기 전"
            helper={med[k].low ? '흐릿하게 읽혔어요' : undefined}
          />
        ) : k === 'dose' && topical ? (
          <ChoiceField
            key={k}
            label="바르는 양"
            name={k}
            value={amount.value}
            mode={amount.mode}
            options={TOPICAL_DOSE_OPTIONS}
            onChange={setAmount}
            maxLength={TOPICAL_DOSE_MAX_LENGTH}
            placeholder="예: 손가락 한 마디만큼"
            helper="바르는 약은 양을 숫자로 적지 않아도 돼요"
          />
        ) : (
          <Field
            key={k}
            label={label}
            name={k}
            value={draft[k]}
            onChange={set(k)}
            placeholder={k === 'dose' ? '예: 5mL' : undefined}
            helper={med[k].low ? '흐릿하게 읽혔어요' : k === 'dose' && guessedUnit ? `숫자만 적어도 돼요 (단위 ${guessedUnit})` : undefined}
          />
        )))}
      </div>
      <div className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
        {onDelete && (
          <button type="button" onClick={onDelete} className="-ml-2 mr-auto inline-flex min-h-11 items-center gap-1.5 rounded-md px-2 text-14 font-medium text-danger hover:bg-danger-soft">
            <Trash2 size={18} strokeWidth={1.75} aria-hidden />
            이 약 빼기
          </button>
        )}
        <div className="ml-auto flex gap-2">
          <Button variant="secondary" className="h-11 px-4 text-15" onClick={onCancel}>취소</Button>
          <Button type="submit" className="h-11 px-5 text-15">저장</Button>
        </div>
      </div>
    </form>
  );
}

/** 약 카드 — 바탕 surface, 테두리, 모서리 14. 고치는 중에는 브랜드 테두리 */
export function MedCard({ med, onChange, onRemove, onEditingChange }) {
  const [editing, setEditing] = useState(!!med.isNew);
  const cardRef = useRef(null);
  const editRef = useRef(null);
  const restoreFocus = useRef(false);

  useEffect(() => {
    onEditingChange?.(med.id, editing);
    return () => onEditingChange?.(med.id, false);
  }, [med.id, editing, onEditingChange]);

  useEffect(() => {
    if (med.isNew) cardRef.current?.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }, [med.isNew]);

  useEffect(() => {
    if (!editing && restoreFocus.current) {
      editRef.current?.focus();
      restoreFocus.current = false;
    }
  }, [editing]);

  const close = () => {
    restoreFocus.current = true;
    setEditing(false);
  };
  const cancel = () => (med.isNew ? onRemove() : close());
  const save = (next) => {
    onChange(next);
    close();
  };

  // 흐릿하게 읽혔거나 채워야 할 칸이 있으면 카드 왼쪽에 노란 띠를 둘러요.
  const low = medFields.some(([k]) => med[k].low || isMissing(med, k));
  return (
    <li
      ref={cardRef}
      className={`relative flex scroll-mt-24 flex-col gap-3 pb-4 pl-4 pr-2 pt-3 lg:pl-5 ${
        editing ? 'bg-surface ring-2 ring-inset ring-brand' : low ? 'bg-surface before:absolute before:inset-y-0 before:left-0 before:w-1 before:bg-mark' : 'bg-surface'
      }`}
    >
      {editing ? (
        <MedEdit med={med} onSave={save} onCancel={cancel} onDelete={med.isNew ? undefined : onRemove} />
      ) : (
        <MedView med={med} onEdit={() => setEditing(true)} editRef={editRef} />
      )}
    </li>
  );
}

/** 약 카드 목록 + 빠진 약 추가 버튼. 모바일·데스크톱 같은 모양이고, 값 칸만 폭에 따라 2칸/4칸 */
export function MedList({ meds, onChange, onAdd, onRemove, onEditingChange }) {
  return (
    <section aria-label="약 목록" className="flex flex-col gap-3">
      <ul className="flex flex-col divide-y divide-line overflow-hidden rounded-xl border border-line bg-surface empty:hidden">
        {meds.map((m) => (
          <MedCard key={m.id} med={m} onChange={onChange} onRemove={() => onRemove(m.id)} onEditingChange={onEditingChange} />
        ))}
      </ul>
      <button
        type="button"
        onClick={onAdd}
        className="flex min-h-13 w-full items-center justify-center gap-2 rounded-xl border border-dashed border-edge/50 px-4 py-3 text-15 font-semibold text-brand hover:border-brand/40 hover:bg-surface"
      >
        <Plus size={20} strokeWidth={2} aria-hidden />
        빠진 약 추가하기
      </button>
    </section>
  );
}
