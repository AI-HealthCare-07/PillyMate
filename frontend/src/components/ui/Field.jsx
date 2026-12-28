import { useId } from 'react';

/**
 * Figma: Field — 라벨 14 Medium, 칸 높이 52 / 모서리 10 / 가로 16, 도움말 13. multiline이면 높이 104
 * labelNote: 라벨 옆에 붙는 글자('(선택)'). 칸 이름이 아니라 설명으로 읽혀요.
 * action: 칸 오른쪽에 같은 줄로 붙일 버튼. 도움말·오류는 칸과 버튼 아래에 붙어서, 오류가 떠도 버튼이 칸과 나란해요.
 */
export function Field({ label, labelNote, helper, error, action, multiline = false, className = '', inputClassName = '', ...props }) {
  const id = useId();
  const helpId = `${id}-help`;
  const noteId = `${id}-note`;
  const describedBy = [labelNote && noteId, (helper || error) && helpId].filter(Boolean).join(' ') || undefined;
  const box = 'w-full rounded-md border bg-surface px-4 text-16 text-ink placeholder:text-faint hover:border-edge/70 focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand-soft';
  const border = error ? 'border-danger' : 'border-edge/50';
  const control = multiline ? (
    <textarea id={id} rows={3} aria-describedby={describedBy} className={`${box} ${border} h-[104px] resize-none py-3.5 ${inputClassName}`} {...props} />
  ) : (
    <input id={id} aria-describedby={describedBy} aria-invalid={!!error} className={`${box} ${border} h-13 ${inputClassName}`} {...props} />
  );
  return (
    <div className={`flex flex-col gap-2 ${className}`}>
      <span className="text-14 font-semibold text-ink"><label htmlFor={id}>{label}</label>{labelNote && <span id={noteId} className="font-medium text-muted"> {labelNote}</span>}</span>
      {/* 버튼이 없을 때도 같은 구조로 감싸요. 입력 중에 버튼이 생겨도 칸이 새로 만들어지지 않아 초점과 치던 글자가 남아요. */}
      <div className="flex items-center gap-2">
        <div className="flex min-w-0 flex-1">{control}</div>
        {action && <div className="shrink-0">{action}</div>}
      </div>
      {(error || helper) && (
        <p id={helpId} className={`text-13 ${error ? 'text-danger' : 'text-muted'}`}>{error || helper}</p>
      )}
    </div>
  );
}

/** Field와 같은 모양의 드롭다운. value가 ''이면 placeholder가 보이고, 고른 뒤에는 options 중에서만 바꿀 수 있어요. */
export function SelectField({ label, helper, options, placeholder = '골라 주세요', className = '', ...props }) {
  const id = useId();
  const helpId = `${id}-help`;
  return (
    <div className={`flex flex-col gap-2 ${className}`}>
      <label htmlFor={id} className="text-14 font-semibold text-ink">{label}</label>
      <select
        id={id}
        aria-describedby={helper ? helpId : undefined}
        className={`h-13 w-full rounded-md border border-edge/50 bg-surface px-3 text-16 hover:border-edge/70 focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand-soft ${props.value ? 'text-ink' : 'text-faint'}`}
        {...props}
      >
        <option value="" disabled>{placeholder}</option>
        {options.map((option) => <option key={option} value={option} className="text-ink">{option}</option>)}
      </select>
      {helper && <p id={helpId} className="text-13 text-muted">{helper}</p>}
    </div>
  );
}
