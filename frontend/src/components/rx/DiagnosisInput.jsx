/**
 * 병명·증상 입력 (처방 올리기·확인 화면·가이드의 병명 고치기가 같이 써요).
 *
 * - DiagnosisPicker: 자주 쓰는 병명 버튼 + 직접 적기 + '병명을 잘 모르겠어요'. 칸은 빈칸으로 시작해요.
 *   '잘 모르겠어요'를 고르면 칸을 비우고(이전 병명이 남지 않게), 병명을 적거나 버튼을 고르면 그 선택이 풀려요.
 * - SymptomPicker: 증상 버튼(여러 개). 병명과 따로 저장하고, 증상으로 병명을 짐작하지 않아요.
 */
import { useId } from 'react';
import { Field } from '../ui/Field.jsx';
import { SelectChip } from '../ui/misc.jsx';
import { DIAGNOSIS_CHOICES, SYMPTOM_CHOICES, UNKNOWN_DIAGNOSIS_LABEL } from '../../data/diagnosisChoices.js';

/**
 * value: 병명 칸 글자, unknown: '잘 모르겠어요'를 골랐는지.
 * onChange({ value, unknown }) — 두 값을 함께 바꿔요.
 */
const UNKNOWN_NOTE = '병명 없이도 복약 가이드를 만들 수 있어요. 병명을 알게 되면 가이드 화면에서 나중에 추가할 수 있어요.';

export function DiagnosisPicker({
  value = '', unknown = false, onChange, label = '병명', helper, unknownNote = UNKNOWN_NOTE, className = '',
}) {
  const text = value ?? '';
  const pick = (name) => onChange({ value: text.trim() === name ? '' : name, unknown: false });
  return (
    <div className={`flex flex-col gap-2.5 ${className}`}>
      <Field
        label={label}
        placeholder="병명을 고르거나 직접 적어 주세요"
        value={text}
        onChange={(e) => onChange({ value: e.target.value, unknown: false })}
        helper={helper}
        maxLength={200}
      />
      <div className="flex flex-wrap gap-2" role="group" aria-label="자주 쓰는 병명">
        {DIAGNOSIS_CHOICES.map((name) => (
          <SelectChip key={name} selected={!unknown && text.trim() === name} onClick={() => pick(name)}>{name}</SelectChip>
        ))}
        <SelectChip selected={unknown} onClick={() => onChange({ value: '', unknown: !unknown })}>{UNKNOWN_DIAGNOSIS_LABEL}</SelectChip>
      </div>
      {unknown && (
        <p className="text-13 text-muted">{unknownNote}</p>
      )}
    </div>
  );
}

/** value: 고른 증상 배열. onChange(배열). */
export function SymptomPicker({ value = [], onChange, label = '지금 보이는 증상 (여러 개 고를 수 있어요)', className = '' }) {
  const labelId = useId();
  const picked = new Set(value);
  const toggle = (s) => onChange(SYMPTOM_CHOICES.filter((c) => (c === s ? !picked.has(c) : picked.has(c))));
  return (
    <div className={`flex flex-col gap-2.5 ${className}`}>
      <p className="text-14 font-semibold text-ink" id={labelId}>{label}</p>
      <div className="flex flex-wrap gap-2" role="group" aria-labelledby={labelId}>
        {SYMPTOM_CHOICES.map((s) => (
          <SelectChip key={s} selected={picked.has(s)} onClick={() => toggle(s)}>{s}</SelectChip>
        ))}
      </div>
    </div>
  );
}
