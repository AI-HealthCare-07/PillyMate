import { useCallback, useEffect, useId, useState } from 'react';
import { AlertTriangle, Info } from 'lucide-react';
import { fetchAllergyWarnings } from '../../api/allergyWarnings.js';
import { guardianIdOf } from '../../api/authSession.js';
import { medKey } from '../../state/records.jsx';
import { useRetryWhileFailed } from '../../state/useRetryWhileFailed.js';
import { AlertDialog } from '../ui/AlertDialog.jsx';
import { usePresence } from '../ui/usePresence.js';

/**
 * 지금 쓰는 약의 알레르기 확인. 판정은 서버가 가이드와 같은 규칙으로 해요(화면에서 짐작하지 않아요).
 * 약 목록은 이 결과를 기다리지 않고 먼저 보여요. childId가 null이면(알레르기 없음·불러오는 중) 묻지 않아요.
 */
export function useAllergyWarnings(childId, refreshKey) {
  const [state, setState] = useState({ childId: null, result: null, failed: false, retrying: false });
  const [tries, setTries] = useState(0);
  const mine = state.childId === childId ? state : { result: null, failed: false, retrying: false };
  const autoRetry = useRetryWhileFailed(mine.failed);

  useEffect(() => {
    let cancelled = false;
    if (!childId) return undefined;
    // 같은 아이를 다시 확인하는 동안에는 보이던 결과를 그대로 둬요. 비우면 다른 보호자가 바꿀 때마다 경고가 깜빡여요.
    fetchAllergyWarnings(childId)
      .then((result) => { if (!cancelled) setState({ childId, result, failed: false, retrying: false }); })
      .catch(() => { if (!cancelled) setState({ childId, result: null, failed: true, retrying: false }); });
    return () => { cancelled = true; };
  }, [childId, refreshKey, tries, autoRetry]);

  const retry = useCallback(() => {
    setState((prev) => ({ ...prev, retrying: true }));
    setTries((n) => n + 1);
  }, []);
  return { result: mine.result, failed: mine.failed, retrying: mine.retrying, retry };
}

/** 이 약의 알레르기 경고. 처방 약 번호를 모르는 약은 이름으로 찾아요. 없으면 null */
export function allergyWarningOf(check, { medicationId, homeMedicationId, name }) {
  const warnings = (check?.result?.warnings ?? []).filter((w) => w.level === 'warning');
  if (homeMedicationId) return warnings.find((w) => w.home_medication_id === homeMedicationId) ?? null;
  const prescribed = warnings.filter((w) => w.source === 'prescription');
  if (medicationId) return prescribed.find((w) => w.medication_id === medicationId) ?? null;
  return (name && prescribed.find((w) => medKey(w.name) === medKey(name))) || null;
}

/** 약 이름 옆 '알레르기 주의' 배지 */
export function AllergyMedBadge({ check, ...med }) {
  const warning = allergyWarningOf(check, med);
  if (!warning) return null;
  return (
    <span
      title={warning.reason}
      className="inline-flex w-fit items-center gap-1 rounded-pill border border-danger/30 bg-danger-soft px-2 py-px text-12 font-semibold text-danger"
    >
      <AlertTriangle size={12} strokeWidth={2.25} className="shrink-0" aria-hidden />
      알레르기 주의
    </span>
  );
}

const uniqueNames = (rows) => [...new Set(rows.map((w) => w.name))].join(', ');

/** 확인을 받지 못했다는 한 줄과 다시 확인 버튼 — 알레르기와 함께 먹는 약 확인이 같이 써요.
 * 다시 확인하는 동안에도 남겨 둬요. 사라지면 '문제없음'처럼 보여요. */
export function CheckFailedRow({ children, retrying, onRetry }) {
  return (
    <div role="status" className="flex items-center gap-2 rounded-xl border border-line bg-surface px-4 py-2 text-14">
      <Info size={16} aria-hidden className="shrink-0 text-muted" />
      <span className="min-w-0 flex-1">{children}</span>
      <button type="button" aria-disabled={retrying} onClick={retrying ? undefined : onRetry} className={`min-h-11 shrink-0 rounded-md px-2 font-semibold ${retrying ? 'text-muted' : 'hover:bg-paper'}`}>{retrying ? '다시 확인하는 중…' : '다시 확인'}</button>
    </div>
  );
}

/** 약 줄에 배지가 붙지 않는 안내 — 확인 실패, 확인하지 못한 약과 알레르기. 모바일은 먹이기 전에 보이게 약 카드 위에 둬요. */
export function AllergyUncheckedNotice({ check }) {
  if (check.failed) {
    return <CheckFailedRow retrying={check.retrying} onRetry={check.retry}>지금 쓰는 약의 알레르기를 확인하지 못했어요.</CheckFailedRow>;
  }
  if (!check.result) return null;
  const unchecked = check.result.warnings.filter((w) => w.level === 'unchecked');
  const unknown = check.result.unchecked_allergies;
  if (!unchecked.length && !unknown.length) return null;
  return (
    <section role="status" aria-label="알레르기 확인" className="flex flex-col gap-1.5 rounded-xl border border-line bg-surface px-4 py-3">
      {unknown.length > 0 && <NoteLine>앱이 확인하지 못한 알레르기예요: {unknown.join(', ')}. 약사에게 꼭 알려 주세요.</NoteLine>}
      {unchecked.length > 0 && (
        <NoteLine>알레르기를 확인하지 못한 약이 있어요: {uniqueNames(unchecked)}. 문제가 없다는 뜻이 아니니 약사에게 꼭 알려 주세요.</NoteLine>
      )}
    </section>
  );
}

/** 홈 카드 — 알레르기에 걸리는 약과 이유. 걸린 약이 없으면 보이지 않아요. */
export function AllergyWarningCard({ check }) {
  const titleId = useId();
  const hits = hitsOf(check);
  if (!hits.length) return null;
  return (
    <section role="alert" aria-labelledby={titleId} className="flex flex-col gap-3 rounded-2xl border border-danger/40 bg-danger-soft p-4 xl:p-5">
      <h2 id={titleId} className="flex items-center gap-2 text-16 font-bold text-danger">
        <AlertTriangle size={20} strokeWidth={2} className="shrink-0" aria-hidden />
        알레르기를 확인해야 하는 약이 있어요
      </h2>
      <ul className="flex flex-col gap-2">
        {hits.map((w) => (
          <li key={`${w.source}${w.medication_id ?? w.home_medication_id}`} className="flex flex-col gap-0.5 rounded-xl bg-surface px-3.5 py-3 ring-1 ring-inset ring-line">
            <span className="break-words text-15 font-bold">{w.name}{w.source === 'home' && <span className="font-medium text-muted"> (집에서 쓰는 약)</span>}</span>
            <span className="text-14">{w.reason}</span>
          </li>
        ))}
      </ul>
      <p className="text-14 font-semibold">먹이거나 바르기 전에 처방한 의사나 약사에게 꼭 확인해 주세요.</p>
    </section>
  );
}

const hitsOf = (check) => (check.result?.warnings ?? []).filter((w) => w.level === 'warning');
const confirmed = new Set(); // 앱을 새로 열 때까지만 기억해요. 안전 안내라 '다시 보지 않기'는 없어요.

/**
 * 알레르기에 걸리는 약이 있으면 홈에서 먼저 막고 알려요. 오른쪽 위 X를 눌러야만 닫혀요.
 * 날짜나 걸린 약이 바뀌면 다시 알려요. hold는 다른 창이 열려 있는 동안 기다리게 해요.
 * children은 이 창이 사라진 뒤에 보여 줄 다음 안내예요.
 */
export function AllergyWarningModal({ check, childId, today, hold, children }) {
  const [, setClosed] = useState(null);
  const hits = hitsOf(check);
  const key = JSON.stringify([guardianIdOf(), childId, today, hits.map((w) => `${w.source}:${w.medication_id ?? w.home_medication_id}`).sort()]);
  const open = hits.length > 0 && !hold && !confirmed.has(key);
  const [mounted] = usePresence(open);
  if (!open && !mounted) return children;
  return (
    <AlertDialog
      open={open}
      onClose={() => { confirmed.add(key); setClosed(key); }}
      title={(
        <span className="flex items-start gap-2 text-danger">
          <AlertTriangle size={22} strokeWidth={2} className="mt-1 shrink-0" aria-hidden />
          알레르기를 확인해야 하는 약이 있어요
        </span>
      )}
      description={<span className="font-semibold text-ink">먹이거나 바르기 전에 처방한 의사나 약사에게 꼭 확인해 주세요.</span>}
    >
      {/* 저절로 열리는 창이라 X에 초점 테두리가 보이지 않게 목록에 먼저 초점을 둬요. Shift+Tab으로 창 밖에 나가지는 못하게 해요. */}
      <ul data-autofocus tabIndex={-1} onKeyDown={(e) => { if (e.key === 'Tab' && e.shiftKey) e.preventDefault(); }} className="flex flex-col gap-2 !outline-none">
        {hits.map((w) => (
          <li key={`${w.source}${w.medication_id ?? w.home_medication_id}`} className="flex flex-col gap-0.5 rounded-xl bg-danger-soft px-4 py-3">
            <span className="break-words text-16 font-bold">{w.name}{w.source === 'home' && <span className="text-14 font-medium text-muted"> (집에서 쓰는 약)</span>}</span>
            <span className="text-14">{w.reason}</span>
          </li>
        ))}
      </ul>
    </AlertDialog>
  );
}

function NoteLine({ children }) {
  return (
    <p className="flex items-start gap-2 text-14">
      <Info size={16} aria-hidden className="mt-0.5 shrink-0 text-muted" />
      <span className="min-w-0 break-words">{children}</span>
    </p>
  );
}
