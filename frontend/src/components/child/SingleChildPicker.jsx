import { useId } from 'react';
import { SelectChip } from '../ui/misc.jsx';

/** 아이 한 명 고르기 — 이름 칩을 늘어놓고 하나만 골라요. */
export function SingleChildPicker({ label, items, value, onChange, disabled }) {
  const labelId = useId();
  return (
    <div className="flex flex-col gap-2">
      <p id={labelId} className="text-14 font-semibold">{label}</p>
      <div role="group" aria-labelledby={labelId} className="flex flex-wrap gap-2">
        {items.map((c) => (
          <SelectChip key={c.id} selected={String(c.id) === String(value)} disabled={disabled} onClick={() => onChange(String(c.id))}>
            {c.name}
          </SelectChip>
        ))}
      </div>
    </div>
  );
}
