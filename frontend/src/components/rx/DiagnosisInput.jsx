/**
 * 병명·증상 입력 (처방 올리기·확인 화면·가이드의 병명 고치기가 같이 써요).
 *
 * - DiagnosisPicker: 자주 쓰는 병명 버튼 + 직접 적기 + '병명을 잘 모르겠어요'. 칸은 빈칸으로 시작해요.
 *   '잘 모르겠어요'를 고르면 칸을 비우고(이전 병명이 남지 않게), 병명을 적거나 버튼을 고르면 그 선택이 풀려요.
 * - SymptomPicker: 증상 버튼(여러 개). 병명과 따로 저장하고, 증상으로 병명을 짐작하지 않아요.
 */
import { useId } from 'react';
import { Field } from '../ui/Field.jsx';
import { DIAGNOSIS_CHOICES, SYMPTOM_CHOICES, UNKNOWN_DIAGNOSIS_LABEL } from '../../data/diagnosisChoices.js';

/** 칸이 좁으면 '부비동염(축농증)'은 괄호 앞에서, '콧물·코막힘'은 가운뎃점 뒤에서 줄을 바꿔요. */
const breakable = (text) => text.replace(/·/g, '·|').replace(/\(/g, '|(').split('|').flatMap((part, i) => (i ? [<wbr key={i} />, part] : [part]));

/** 기본은 같은 크기로 줄을 맞추고, 처방 올리기에서만 글자 길이에 맞춘 알약 모양으로 보여요. */
function ChoiceTile({ selected, quiet, pill, children, ...props }) {
  const shape = pill ? 'min-h-11 min-w-11 rounded-pill px-4' : 'min-h-12 rounded-lg px-1.5';
  const look = selected
    ? 'border-brand bg-brand-soft font-semibold text-brand ring-1 ring-inset ring-brand'
    : `border-line font-medium hover:border-edge/50 ${quiet ? 'bg-paper text-muted' : 'bg-surface text-ink'}`;
  return (
    <button
      type="button"
      aria-pressed={selected}
      className={`flex items-center justify-center border py-1.5 text-center text-14 leading-snug transition-colors [word-break:keep-all] ${shape} ${look}`}
      {...props}
    >
      <span>{typeof children === 'string' ? breakable(children) : children}</span>
    </button>
  );
}

/**
 * value: 병명 칸 글자, unknown: '잘 모르겠어요'를 골랐는지.
 * onChange({ value, unknown }) — 두 값을 함께 바꿔요.
 */
const UNKNOWN_NOTE = '병명 없이도 복약 가이드를 만들 수 있어요. 병명을 알게 되면 가이드 화면에서 나중에 추가할 수 있어요.';

export function DiagnosisPicker({
  value = '', unknown = false, onChange, label = '병명', helper, unknownNote = UNKNOWN_NOTE, pill = false, className = '',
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
      <p className="text-13 font-medium text-muted" aria-hidden>자주 쓰는 병명</p>
      <div className={pill ? 'flex flex-wrap gap-2' : 'grid grid-cols-3 gap-2 sm:grid-cols-4'} role="group" aria-label="자주 쓰는 병명">
        {DIAGNOSIS_CHOICES.map((name) => (
          <ChoiceTile key={name} pill={pill} selected={!unknown && text.trim() === name} onClick={() => pick(name)}>{name}</ChoiceTile>
        ))}
        <ChoiceTile pill={pill} quiet selected={unknown} onClick={() => onChange({ value: '', unknown: !unknown })}>{UNKNOWN_DIAGNOSIS_LABEL}</ChoiceTile>
      </div>
      {unknown && (
        <p className="text-13 text-muted">{unknownNote}</p>
      )}
    </div>
  );
}

/** value: 고른 증상 배열. onChange(배열). */
export function SymptomPicker({ value = [], onChange, label = '지금 보이는 증상 (여러 개 고를 수 있어요)', pill = false, className = '' }) {
  const labelId = useId();
  const picked = new Set(value);
  const toggle = (s) => onChange(SYMPTOM_CHOICES.filter((c) => (c === s ? !picked.has(c) : picked.has(c))));
  return (
    <div className={`flex flex-col gap-2.5 ${className}`}>
      <p className="text-14 font-semibold text-ink" id={labelId}>{label}</p>
      <div className={pill ? 'flex flex-wrap gap-2' : 'grid grid-cols-4 gap-2'} role="group" aria-labelledby={labelId}>
        {SYMPTOM_CHOICES.map((s) => (
          <ChoiceTile key={s} pill={pill} selected={picked.has(s)} onClick={() => toggle(s)}>{s}</ChoiceTile>
        ))}
      </div>
    </div>
  );
}
