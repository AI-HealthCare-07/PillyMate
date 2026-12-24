import { useEffect, useRef, useState } from 'react';
import { Home, Plus, X } from 'lucide-react';
import { MIN_QUERY_LENGTH, searchDrugs } from '../../api/drugs.js';
import { addHomeMedication, deleteHomeMedication, endHomeMedication, fetchHomeMedications, updateHomeMedication } from '../../api/homeMedications.js';
import { AlertDialog } from '../ui/AlertDialog.jsx';
import { Button } from '../ui/Button.jsx';
import { Field } from '../ui/Field.jsx';
import { AllergyMedBadge } from './AllergyWarnings.jsx';
import { useRetryWhileFailed } from '../../state/useRetryWhileFailed.js';
import { DialogActions } from '../ui/DialogActions.jsx';

const SEARCH_DELAY_MS = 300; // 손을 멈춘 뒤 한 번만 검색해요

/** 'YYYY-MM-DD' → '12월 3일' */
const monthDay = (iso) => {
  const [, m, d] = iso.split('-').map(Number);
  return `${m}월 ${d}일`;
};

/** 약 이름을 적으면 약 검색 후보를 보여 주고, 고르면 품목을 함께 저장해요. 못 찾아도 적은 이름 그대로 저장돼요. */
function AddForm({ today, form, onSave, onCancel }) {
  const panel = useRef(null);
  const editing = form.med;
  const [name, setName] = useState(editing?.name ?? '');
  const [picked, setPicked] = useState(null);
  const [startedOn, setStartedOn] = useState(today);
  const [found, setFound] = useState({ query: '', items: [] });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const query = name.trim();

  useEffect(() => {
    panel.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }, [form]);

  useEffect(() => {
    if (picked || query.length < MIN_QUERY_LENGTH) return undefined;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      searchDrugs(query, { signal: controller.signal })
        .then((items) => setFound({ query, items }))
        .catch(() => {}); // 더 새로운 검색이 시작돼 취소된 것
    }, SEARCH_DELAY_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, picked]);

  const searched = !picked && query.length >= MIN_QUERY_LENGTH && found.query === query;
  const candidates = searched ? found.items : [];

  const save = async () => {
    if (editing && !picked) return;
    if (!query) {
      setError('약 이름을 적어 주세요.');
      return;
    }
    setSaving(true);
    setError('');
    try {
      await onSave({ name: picked?.name ?? query, itemSeq: picked?.item_seq ?? null, startedOn });
    } catch (e) {
      setError(e.message || '약을 저장하지 못했어요.');
      setSaving(false);
    }
  };

  return (
    <div ref={panel} className="flex flex-col gap-3 rounded-xl bg-paper p-3.5">
      {editing && <p className="break-words text-14 font-semibold">{editing.name} 대신 목록에서 맞는 약을 골라 주세요.</p>}
      {!editing && <p className="text-13 text-muted">저장하면 '필요할 때 먹는 약'에도 올라와요.</p>}
      <Field
        label="약 이름"
        value={name}
        onChange={(e) => {
          setName(e.target.value);
          setPicked(null);
        }}
        error={error}
        placeholder="예: 어린이타이레놀현탁액, 비타민D"
        autoComplete="off"
        helper={picked ? undefined : '목록에서 맞는 약을 고르면 함께 쓰는 약을 더 정확히 확인해요'}
      />
      {picked ? (
        <div className="flex items-start justify-between gap-3 rounded-md bg-brand-soft px-3.5 py-3">
          <p className="text-14">
            <span className="font-semibold">✓ {picked.official_name}</span>
            <span className="block text-13 text-muted">성분: {picked.ingredient}</span>
          </p>
          <button type="button" onClick={() => setPicked(null)} className="shrink-0 text-13 font-medium text-muted underline">
            다시 고르기
          </button>
        </div>
      ) : candidates.length > 0 ? (
        <ul aria-label="약 후보" className="flex max-h-60 flex-col divide-y divide-line overflow-y-auto rounded-md border border-line bg-surface">
          {candidates.map((d) => (
            <li key={d.item_seq}>
              <button
                type="button"
                onClick={() => {
                  setPicked(d);
                  setName(d.name);
                }}
                className="flex min-h-11 w-full items-center justify-between gap-3 px-3.5 py-2 text-left hover:bg-sunk"
              >
                <span className="min-w-0 break-words text-15">{d.name}</span>
                <span className="max-w-[40%] shrink-0 break-words text-right text-13 text-muted">{d.ingredient}</span>
              </button>
            </li>
          ))}
        </ul>
      ) : searched ? (
        <p className="text-13 text-muted">
          {editing ? '목록에서 찾지 못했어요. 약 이름의 일부만 적어 보세요.' : '목록에서 찾지 못했어요. 적은 이름 그대로 저장돼요. 이름만으로는 함께 쓰는 약을 확인하지 못할 수 있어요.'}
        </p>
      ) : null}
      {!editing && <Field label="사용하기 시작한 날" type="date" value={startedOn} max={today} onChange={(e) => setStartedOn(e.target.value || today)} />}
      <div className="flex gap-2">
        <Button variant="secondary" className="h-11 flex-1" onClick={onCancel} disabled={saving}>취소</Button>
        <Button className="h-11 flex-1" onClick={save} disabled={saving || Boolean(editing && !picked)}>{saving ? '저장 중…' : '저장'}</Button>
      </div>
    </div>
  );
}

/**
 * 홈: 처방전 없이 집에서 함께 쓰는 약(영양제·상비약·다른 병원 약)을 적어요.
 * 적은 약은 '함께 먹는 약 확인'에 들어가요. 바뀌면 onChange로 알려 확인 카드를 다시 불러요.
 */
export function HomeMedications({ childId, today, version, form, onOpen, onClose, onChange, allergyCheck }) {
  const [items, setItems] = useState(null);
  const [hasDoses, setHasDoses] = useState('');
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState(null); // 지우거나 그만 먹일 약
  const [error, setError] = useState('');
  const [stale, setStale] = useState(false); // 마지막으로 받기에 실패했어요
  const retry = useRetryWhileFailed(stale);

  // 다른 보호자가 적거나 지웠으면 다시 받아요. 적고 있는 칸은 그대로 둬요.
  useEffect(() => {
    if (!childId) return undefined;
    let cancelled = false;
    fetchHomeMedications(childId)
      .then((rows) => {
        if (cancelled) return;
        setStale(false);
        setItems(rows);
      })
      .catch(() => {
        if (cancelled) return;
        setItems((prev) => prev ?? []);
        setStale(true);
      });
    return () => { cancelled = true; };
  }, [childId, today, version, retry]);

  const reload = async () => {
    onChange();
    try {
      setItems(await fetchHomeMedications(childId));
      setStale(false);
    } catch {
      setStale(true);
    }
  };

  const save = async (data) => {
    if (form.med) await updateHomeMedication(childId, form.med.home_medication_id, data);
    else await addHomeMedication(childId, data);
    onClose();
    await reload();
  };

  const act = async (kind) => {
    setBusy(true);
    setError('');
    try {
      if (kind === 'end') await endHomeMedication(childId, removing.home_medication_id, today);
      else {
        await deleteHomeMedication(childId, removing.home_medication_id);
        // 지운 약의 '다시 고르기' 칸이 열려 있으면 닫아요.
        if (form?.med?.home_medication_id === removing.home_medication_id) onClose();
      }
      setRemoving(null);
      await reload();
    } catch (e) {
      if (e.code === 'HOME_MEDICATION_HAS_DOSES') {
        setHasDoses(e.detail.message);
      } else {
        setRemoving(null);
        setError(e.message || '저장하지 못했어요.');
      }
    } finally {
      setBusy(false);
    }
  };

  if (items === null && !form) return null;
  const active = (items ?? []).filter((m) => m.active);

  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-line bg-surface p-4 shadow-lift xl:p-5" aria-labelledby="home-meds-title">
      <div className="flex items-center gap-3.5">
        <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-sunk text-ink" aria-hidden>
          <Home size={22} strokeWidth={1.75} />
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <h2 id="home-meds-title" className="text-16 font-bold">집에서 함께 쓰는 약</h2>
          <p className="text-13 text-muted">처방전 없이 먹이거나 바르는 약(영양제·상비약·다른 병원 약)을 적으면 처방 약과 함께 써도 되는지 확인해요. 지금 쓰는 처방의 가이드와 Pilly Chat에도 바로 반영돼요.</p>
        </div>
      </div>

      {active.length > 0 && (
        <ul className="flex flex-col gap-2">
          {active.map((m) => (
            <li key={m.home_medication_id} className="flex items-center gap-3 rounded-xl bg-paper px-3.5 py-2.5">
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="break-words text-15 font-semibold">{m.name}</span>
                <span className="text-13 text-muted">{monthDay(m.started_on)}부터 {m.ended_on === today ? '오늘까지' : '사용 중'}</span>
                <AllergyMedBadge check={allergyCheck} homeMedicationId={m.home_medication_id} />
                {m.ingredient_known === false && (
                  <button type="button" onClick={() => onOpen(m)} className="min-h-11 self-start text-14 font-semibold text-brand underline">
                    목록에서 다시 고르기
                  </button>
                )}
              </span>
              <button
                type="button"
                onClick={() => { setHasDoses(''); setRemoving(m); }}
                aria-label={`${m.name} 그만 쓰기 또는 지우기`}
                className="flex size-11 shrink-0 items-center justify-center rounded-md text-muted hover:bg-sunk"
              >
                <X size={18} aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && <p role="alert" className="text-13 text-danger">{error}</p>}

      {form ? (
        <AddForm key={form.med?.home_medication_id ?? 'add'} today={today} form={form} onSave={save} onCancel={onClose} />
      ) : (
        <Button variant="secondary" className="h-11" onClick={() => onOpen()}>
          <Plus size={18} aria-hidden className="mr-1.5" />
          쓰는 약 더하기
        </Button>
      )}

      <AlertDialog
        onClose={() => setRemoving(null)}
        closeDisabled={busy}
        open={!!removing}
        title={removing ? `${removing.name}` : ''}
        description={hasDoses || '오늘까지만 쓰나요, 아니면 잘못 적은 약인가요?'}
      >
        <DialogActions>
          <Button disabled={busy} onClick={() => act('end')}>오늘까지 썼어요</Button>
          {hasDoses
            ? <Button variant="secondary" disabled={busy} onClick={() => setRemoving(null)}>취소</Button>
            : <Button variant="secondary" className="!text-danger" disabled={busy} onClick={() => act('delete')}>잘못 적었어요 (지우기)</Button>}
        </DialogActions>
      </AlertDialog>
    </section>
  );
}
