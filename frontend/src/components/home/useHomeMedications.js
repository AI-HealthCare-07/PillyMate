import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { addHomeMedication, deleteHomeMedication, endHomeMedication, fetchHomeMedications, updateHomeMedication } from '../../api/homeMedications.js';
import { useRetryWhileFailed } from '../../state/useRetryWhileFailed.js';

const initial = (childId) => ({
  childId, items: null, failed: false, removingId: null, hasDoses: '', busy: false, error: '',
});

/** 카드가 다른 단으로 옮겨져도 목록과 지우기 확인 창은 홈에 그대로 둬요. */
export function useHomeMedications({ childId, today, version, onChange }) {
  const [state, setState] = useState(() => initial(childId));
  const mine = state.childId === childId ? state : initial(childId);
  const retry = useRetryWhileFailed(mine.failed);
  const [refresh, setRefresh] = useState(0);
  const session = useRef(null);

  // 다른 아이를 봤다가 돌아와도 전에 시작한 저장 결과를 받지 않아요.
  useLayoutEffect(() => {
    session.current = { childId };
    setState((prev) => prev.childId === childId ? prev : initial(childId));
    return () => { session.current = null; };
  }, [childId]);

  useEffect(() => {
    if (!childId) return undefined;
    const current = session.current;
    let cancelled = false;
    fetchHomeMedications(childId)
      .then((items) => {
        if (cancelled || current !== session.current) return;
        setState((prev) => ({ ...prev, items, failed: false }));
      })
      .catch(() => {
        if (cancelled || current !== session.current) return;
        setState((prev) => ({ ...prev, failed: true }));
      });
    return () => { cancelled = true; };
  }, [childId, today, version, retry, refresh]);

  const reload = () => {
    setRefresh((n) => n + 1);
    onChange();
  };

  const save = async (data, med) => {
    const current = session.current;
    let saved;
    try {
      if (med) saved = await updateHomeMedication(childId, med.home_medication_id, data);
      else await addHomeMedication(childId, data);
    } catch (e) {
      if (current !== session.current) return false;
      setRefresh((n) => n + 1);
      throw e;
    }
    if (current !== session.current) return false;
    // 다시 받기 전에 그 칩을 또 열어도 방금 저장한 값이 보이게 해요.
    if (saved) setState((prev) => ({ ...prev, items: prev.items?.map((m) => (m.home_medication_id === saved.home_medication_id ? saved : m)) ?? null }));
    reload();
    return true;
  };

  const removing = mine.items?.find((m) => m.home_medication_id === mine.removingId);
  const confirm = (med) => setState((prev) => ({ ...prev, removingId: med?.home_medication_id ?? null, hasDoses: '' }));
  const act = async (kind) => {
    const current = session.current;
    setState((prev) => ({ ...prev, busy: true, error: '' }));
    try {
      if (kind === 'end') await endHomeMedication(childId, removing.home_medication_id, today);
      else await deleteHomeMedication(childId, removing.home_medication_id);
      if (current !== session.current) return;
      setState((prev) => ({ ...prev, removingId: null, busy: false }));
      reload();
    } catch (e) {
      if (current !== session.current) return;
      if (e.code === 'HOME_MEDICATION_HAS_DOSES') {
        setState((prev) => ({ ...prev, hasDoses: e.detail.message, busy: false }));
      } else {
        setState((prev) => ({ ...prev, removingId: null, error: e.message || '저장하지 못했어요.', busy: false }));
        setRefresh((n) => n + 1);
      }
    }
  };

  return { ...mine, save, confirm, removing, remove: () => act('delete'), end: () => act('end') };
}
