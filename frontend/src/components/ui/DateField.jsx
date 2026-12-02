import { useEffect, useId, useRef, useState } from 'react';
import { CalendarDays } from 'lucide-react';

/**
 * 날짜 입력 — 한 칸 안에 YYYY / MM / DD를 따로 입력하고, 오른쪽 달력 아이콘으로도 고를 수 있어요.
 * 모양(높이 52, 모서리 10, 가로 16, 바탕·테두리)은 Field 입력칸과 같아요.
 *
 * value·onChange는 기존 날짜 칸(type=date)과 같은 'YYYY-MM-DD' 문자열이에요.
 * - 다 입력하면 'YYYY-MM-DD'(월·일은 두 자리로)를, 비우면 ''를 보내요.
 * - 입력 중인 불완전한 날짜는 '2022-3-'처럼 날짜로 읽히지 않는 값으로 보내서, 저장할 때 폼 검사가 걸러요.
 * 잘못된 날짜(2월 30일, 오늘 이후 등)는 다른 날짜로 바꾸지 않고, 칸을 벗어날 때 안내 문구만 보여 줘요.
 */
export function DateField({ label, value, onChange, min, max, error, helper, className = '' }) {
  const id = useId();
  const helpId = `${id}-help`;
  const refs = { y: useRef(null), m: useRef(null), d: useRef(null) };
  const picker = useRef(null);
  const [parts, setParts] = useState(() => split(value));
  // 칸 이동(포커스)과 입력이 같은 순간에 일어나도 마지막 값을 쓰도록 최신 값을 따로 들고 있어요.
  const latest = useRef(parts);
  const [touchedError, setTouchedError] = useState('');
  // 바깥에서 값이 바뀌면(편집 화면 초기값 등) 칸을 맞춰요. 이 컴포넌트가 보낸 값이면 그대로 둬요.
  const sent = useRef(value);
  useEffect(() => {
    if (value !== sent.current) {
      sent.current = value;
      latest.current = split(value);
      setParts(latest.current);
    }
  }, [value]);

  const emit = (next) => {
    latest.current = next;
    setParts(next);
    setTouchedError('');
    const out = join(next);
    sent.current = out;
    onChange?.(out);
  };

  const focus = (key, where = 'all') => {
    const el = refs[key].current;
    if (!el) return;
    el.focus();
    if (where === 'end') el.setSelectionRange(el.value.length, el.value.length);
    else el.select();
  };

  const NEXT = { y: 'm', m: 'd', d: null };
  const PREV = { y: null, m: 'y', d: 'm' };
  const MAX = { y: 4, m: 2, d: 2 };

  const onInput = (key) => (e) => {
    const typed = e.target.value;
    const now = latest.current;
    // 칸 전체가 선택된 상태(자동으로 넘어온 칸)에서 구분 기호만 치면 무시해요 — 앞 칸을 끝내려고 친 기호라서,
    // 이 칸의 원래 값을 건너뛰지 않고 그대로 두고 이 칸에서 계속 입력하게 해요.
    if (/^[^\d]+$/.test(typed)) {
      const el = e.target;
      requestAnimationFrame(() => el.select());
      return;
    }
    // 지금 값 뒤에 구분 기호(/ . - 띄어쓰기)만 덧붙였으면 다음 칸으로 넘어가요.
    // 구분 기호로 끝나는 날짜를 붙여넣은 경우('2020. 7. 4.')는 숫자가 달라지므로 아래에서 칸마다 채워요.
    if (/[./\-\s]$/.test(typed) && NEXT[key] && now[key] && typed.replace(/[./\-\s]+$/, '') === now[key]) {
      focus(NEXT[key]);
      return;
    }
    // 글자를 넣을 때만 다음 칸으로 가요. 지우거나(delete…) 가운데를 고칠 때는 그대로 둬요.
    const inserting = !String(e.nativeEvent?.inputType ?? '').startsWith('delete');
    const atEnd = e.target.selectionStart === typed.length;
    let rest = typed.replace(/\D/g, '');
    const next = { ...now };
    let last = key;
    if (inserting && /\d[^\d]+\d/.test(typed)) {
      // 구분 기호가 든 날짜를 한 번에 넣으면(붙여넣기 '2020.1.15', '2020. 7. 4.' 등) 기호를 기준으로 나눠 칸마다 채워요.
      // 숫자만 이어 붙이면 '2020115'처럼 월·일 경계가 사라져 다른 날짜(2020/11/5)가 되기 때문이에요.
      // 칸에 값이 있는 채로 끝에 붙여넣었으면('2019' + '2020. 7. 4.') 원래 값은 빼고 붙여넣은 날짜만 써요.
      const first = typed.match(/\d+/)?.[0] ?? '';
      const pasted = now[key] && first.length > MAX[key] && typed.startsWith(now[key]) && /\d[^\d]+\d/.test(typed.slice(now[key].length))
        ? typed.slice(now[key].length)
        : typed;
      const groups = pasted.split(/\D+/).filter(Boolean);
      for (let k = key, i = 0; k && i < groups.length; k = NEXT[k], i += 1) {
        next[k] = groups[i].slice(0, MAX[k]);
        last = k;
      }
      // 마지막 칸 앞의 월·일 한 자리는 바로 두 자리로 맞춰요(마지막 칸은 칸을 떠날 때 맞춰요).
      for (const k of ['m', 'd']) if (k !== last && /^[1-9]$/.test(next[k])) next[k] = `0${next[k]}`;
    } else if (inserting && rest.length > MAX[key]) {
      // 한 번에 여러 숫자가 들어오면(붙여넣기 '20200230' 등) 넘치는 숫자를 다음 칸에 이어서 채워요.
      for (let k = key; k && rest; k = NEXT[k]) {
        next[k] = rest.slice(0, MAX[k]);
        rest = rest.slice(MAX[k]);
        last = k;
      }
    } else {
      next[key] = rest.slice(0, MAX[key]);
    }
    emit(next);
    if (!inserting || !atEnd) return;
    if (NEXT[last] && isComplete(last, next[last])) focus(NEXT[last]);
    else if (last !== key) focus(last, 'end');
  };

  const onKeyDown = (key) => (e) => {
    const el = e.currentTarget;
    const start = el.selectionStart === 0 && el.selectionEnd === 0;
    const end = el.selectionStart === el.value.length;
    if (e.key === 'Backspace' && !el.value && PREV[key]) {
      e.preventDefault();
      focus(PREV[key], 'end');
    } else if (e.key === 'ArrowLeft' && start && PREV[key]) {
      e.preventDefault();
      focus(PREV[key], 'end');
    } else if (e.key === 'ArrowRight' && end && NEXT[key]) {
      e.preventDefault();
      focus(NEXT[key]);
    }
  };

  // 월·일을 한 자리로 입력하고 칸을 떠나면 두 자리로 정리해요(3 → 03). 0은 그대로 둬서 검사에 걸리게 해요.
  const onSegmentBlur = (key) => () => {
    const now = latest.current;
    if (key !== 'y' && /^[1-9]$/.test(now[key])) emit({ ...now, [key]: `0${now[key]}` });
  };

  // 날짜 칸 전체를 벗어나면(입력 완료) 검사해요. 입력 도중에는 안내하지 않아요.
  const onGroupBlur = (e) => {
    if (e.currentTarget.contains(e.relatedTarget)) return;
    setTouchedError(check(latest.current, { min, max }));
  };

  const openPicker = () => {
    const el = picker.current;
    if (!el) return;
    try {
      el.showPicker();
    } catch {
      // showPicker를 지원하지 않는 브라우저는 날짜 칸을 직접 눌러 열어요.
      el.focus();
      el.click();
    }
  };

  const shown = error || touchedError;
  const complete = join(parts);
  const pickerValue = /^\d{4}-\d{2}-\d{2}$/.test(complete) && !check(parts, {}) ? complete : '';
  const segment = (key, placeholder, label, width) => (
    <input
      ref={refs[key]}
      value={parts[key]}
      onChange={onInput(key)}
      onKeyDown={onKeyDown(key)}
      onBlur={onSegmentBlur(key)}
      onFocus={(e) => e.target.select()}
      inputMode="numeric"
      pattern="[0-9]*"
      autoComplete="off"

      placeholder={placeholder}
      aria-label={`${label} ${label === '연도' ? '4자리' : '2자리'}`}
      aria-invalid={!!shown}
      aria-describedby={shown || helper ? helpId : undefined}
      className={`h-full min-w-0 bg-transparent text-center text-16 tabular-nums text-ink placeholder:text-faint focus:outline-none ${width}`}
    />
  );

  return (
    <div className={`flex flex-col gap-2 ${className}`}>
      <span id={`${id}-label`} className="text-14 font-semibold text-ink">{label}</span>
      <div
        role="group"
        aria-labelledby={`${id}-label`}
        onBlur={onGroupBlur}
        className={`relative flex h-13 w-full items-center rounded-md border bg-surface pl-3 pr-0.5 transition-colors hover:border-edge/70 focus-within:border-brand focus-within:ring-2 focus-within:ring-brand-soft ${shown ? 'border-danger' : 'border-edge/50'}`}
      >
        {/* 숫자 칸은 높이 전체를 눌러 고를 수 있어요. */}
        {segment('y', 'YYYY', '연도', 'w-[2.9em] shrink-0')}
        <span className="text-15 text-faint" aria-hidden>/</span>
        {segment('m', 'MM', '월', 'w-[1.95em] shrink-0')}
        <span className="text-15 text-faint" aria-hidden>/</span>
        {segment('d', 'DD', '일', 'w-[1.95em] shrink-0')}
        <span className="flex-1" />
        <button
          type="button"
          onClick={openPicker}
          aria-label={`${label} 달력에서 고르기`}
          className="relative flex h-11 w-10 shrink-0 items-center justify-center rounded-md text-muted hover:bg-paper hover:text-ink"
        >
          <CalendarDays size={20} strokeWidth={1.75} aria-hidden />
        </button>
        {/* 달력은 브라우저 기본 날짜 선택기를 써요(연·월을 빠르게 바꾸는 머리 메뉴 포함). 화면에는 보이지 않아요. */}
        <input
          ref={picker}
          type="date"
          tabIndex={-1}
          aria-hidden
          value={pickerValue}
          min={min}
          max={max}
          onChange={(e) => {
            if (e.target.value) emit(split(e.target.value));
          }}
          className="pointer-events-none absolute bottom-0 right-0.5 h-11 w-10 opacity-0"
        />
      </div>
      {(shown || helper) && (
        <p id={helpId} className={`text-13 ${shown ? 'text-danger' : 'text-muted'}`} role={shown ? 'alert' : undefined}>
          {shown || helper}
        </p>
      )}
    </div>
  );
}

/** 'YYYY-MM-DD' → { y, m, d }. 형식이 다르면 빈 칸 */
function split(value) {
  const m = String(value ?? '').match(/^(\d{0,4})-(\d{0,2})-(\d{0,2})$/);
  return m ? { y: m[1], m: m[2], d: m[3] } : { y: '', m: '', d: '' };
}

/** { y, m, d } → onChange 값. 비었으면 '', 다 채웠으면 월·일을 두 자리로, 아니면 날짜로 읽히지 않는 값 */
function join({ y, m, d }) {
  if (!y && !m && !d) return '';
  if (y.length === 4 && m && d) return `${y}-${m.padStart(2, '0')}-${d.padStart(2, '0')}`;
  return `${y}-${m}-${d}`;
}

/** 칸이 다 찼는지 — 월은 2~9로 시작하면 한 자리로 끝(3월), 일은 4~9로 시작하면 한 자리로 끝 */
function isComplete(key, digits) {
  if (key === 'y') return digits.length === 4;
  if (digits.length === 2) return true;
  return key === 'm' ? Number(digits) > 1 : Number(digits) > 3;
}

/** 입력 완료 때 안내 문구. 문제가 없거나 아무것도 안 썼으면 '' (필수 여부는 폼이 저장할 때 확인해요) */
function check({ y, m, d }, { min, max }) {
  if (!y && !m && !d) return '';
  if (y.length !== 4 || !m || !d) return '연도 4자리, 월, 일을 모두 입력해 주세요.';
  const [year, month, day] = [Number(y), Number(m), Number(d)];
  if (month < 1 || month > 12) return '월은 1~12 사이로 입력해 주세요.';
  // 달마다 마지막 날이 달라요(윤년 2월 29일 포함).
  const last = new Date(year, month, 0).getDate();
  if (day < 1 || day > last) return `${month}월은 ${last}일까지 있어요. 날짜를 다시 확인해 주세요.`;
  const key = `${y}-${m.padStart(2, '0')}-${d.padStart(2, '0')}`;
  if (max && key > max) return '오늘 이후 날짜는 입력할 수 없어요.';
  if (min && key < min) return `${min.slice(0, 4)}년 ${Number(min.slice(5, 7))}월 ${Number(min.slice(8))}일 이후 날짜만 입력할 수 있어요.`;
  return '';
}
