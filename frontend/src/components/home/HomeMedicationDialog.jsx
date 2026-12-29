import { useEffect, useState } from 'react';
import { MIN_QUERY_LENGTH, searchDrugs } from '../../api/drugs.js';
import { dateParts } from '../../state/records.jsx';
import { useUnsaved } from '../../state/unsaved.js';
import { AlertDialog } from '../ui/AlertDialog.jsx';
import { Button } from '../ui/Button.jsx';
import { DialogActions } from '../ui/DialogActions.jsx';
import { DialogNotice } from '../ui/DialogNotice.jsx';
import { Field } from '../ui/Field.jsx';
import { Modal } from '../ui/Modal.jsx';
import { allergyWarningOf } from './AllergyWarnings.jsx';

const SEARCH_DELAY_MS = 300; // 손을 멈춘 뒤 한 번만 검색해요

/** '12월 27일'. 올해가 아니면 연도도 붙여요. */
function dayLabel(key, today) {
  const { year, month, day } = dateParts(key);
  return `${year === dateParts(today).year ? '' : `${year}년 `}${month}월 ${day}일`;
}

function DrugSearch({ name, picked, onChange, editing, disabled }) {
  const [found, setFound] = useState({ query: '', items: [] });
  const query = name.trim();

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

  return (
    <>
      <Field
        label="약 이름"
        value={name}
        disabled={disabled}
        // 다시 고르기는 바로 검색할 수 있게 이 칸에 초점을 둬요.
        autoFocus={editing}
        data-autofocus={editing || undefined}
        onChange={(e) => onChange(e.target.value, null)}
        placeholder="예: 어린이타이레놀현탁액, 비타민D"
        autoComplete="off"
        helper={picked ? undefined : '목록에서 맞는 약을 고르면 함께 쓰는 약을 더 정확히 확인해요'}
      />
      {picked ? (
        <div className="flex items-start justify-between gap-3 rounded-md bg-brand-soft px-3.5 py-3">
          <p className="min-w-0 break-words text-14">
            <span className="font-semibold">✓ {picked.official_name}</span>
            <span className="block text-13 text-muted">성분: {picked.ingredient}</span>
          </p>
          <button type="button" disabled={disabled} onClick={() => onChange(name, null)} className="min-h-11 shrink-0 text-13 font-medium text-muted underline">
            다시 고르기
          </button>
        </div>
      ) : candidates.length > 0 ? (
        <ul aria-label="약 후보" className="flex max-h-60 flex-col divide-y divide-line overflow-y-auto rounded-md border border-line bg-surface">
          {candidates.map((d) => (
            <li key={d.item_seq}>
              <button
                type="button"
                disabled={disabled}
                onClick={() => onChange(d.name, d)}
                className="flex min-h-11 w-full flex-col justify-center gap-0.5 px-3.5 py-2 text-left hover:bg-sunk"
              >
                <span className="min-w-0 break-words text-15">{d.name}</span>
                <span className="line-clamp-2 break-words text-13 text-muted">{d.ingredient}</span>
              </button>
            </li>
          ))}
        </ul>
      ) : searched ? (
        <p className="text-13 text-muted">
          {editing ? '목록에서 찾지 못했어요. 약 이름의 일부만 적어 보세요.' : '목록에서 찾지 못했어요. 적은 이름 그대로 저장돼요. 이름만으로는 함께 쓰는 약을 확인하지 못할 수 있어요.'}
        </p>
      ) : null}
    </>
  );
}

function MedicationForm({ mode, med, today, warning, saving, onPick, onSave, onClose, onRemove, onDirtyChange }) {
  const [typed, setTyped] = useState(null);
  const [picked, setPicked] = useState(null);
  const [date, setDate] = useState(null);
  const [endDate, setEndDate] = useState(null); // null이면 고치지 않은 것, ''이면 비운 것
  const [askingPast, setAskingPast] = useState(false); // 지난 날로 끝낼지 한 번 더 묻는 중
  const [error, setError] = useState('');
  const name = typed ?? med?.name ?? '';
  const startedOn = date ?? med?.started_on ?? today;
  const dateError = !startedOn ? '날짜를 골라 주세요.' : startedOn > today ? '오늘이나 그 전 날짜를 골라 주세요.' : '';
  const endedOn = endDate ?? med?.ended_on ?? '';
  const endError = endedOn && startedOn && endedOn < startedOn ? '시작한 날과 같거나 그 뒤 날짜를 골라 주세요.' : '';
  const endHelper = !endedOn
    ? '비워 두면 계속 쓰는 약으로 남아요.'
    : endedOn < today
      ? '이미 지난 날이라 저장하면 홈에서 빠지고, 기록 달력에서만 볼 수 있어요.'
      : endedOn === today ? '오늘까지 쓰는 약이에요.' : '이날이 지나면 홈에서 빠져요.';
  const canSave = mode === 'pick' ? !!picked : !dateError && !endError;
  const startChanged = startedOn !== (med?.started_on ?? today);
  const endChanged = endedOn !== (med?.ended_on ?? '');
  const dirty = !!picked || name.trim() !== (med?.name ?? '').trim() || startChanged || endChanged;

  useEffect(() => {
    onDirtyChange(dirty);
  }, [dirty, onDirtyChange]);

  const save = async () => {
    if (mode === 'add' && !name.trim()) {
      setError('약 이름을 적어 주세요.');
      return;
    }
    if (mode === 'detail' && !startChanged && !endChanged) {
      onClose();
      return;
    }
    if (mode === 'detail' && endChanged && endedOn && endedOn < today && !askingPast) {
      setError('');
      setAskingPast(true);
      return;
    }
    setError('');
    try {
      // 바꾼 날짜만 보내서, 다른 보호자가 그사이 고친 날짜를 되돌리지 않아요.
      if (mode === 'detail') await onSave({ ...(startChanged ? { startedOn } : {}), ...(endChanged ? { endedOn: endedOn || null } : {}) });
      else if (mode === 'pick') await onSave({ name: picked.name, itemSeq: picked.item_seq });
      else await onSave({ name: picked?.name ?? name.trim(), itemSeq: picked?.item_seq ?? null, startedOn });
    } catch (e) {
      setError(e.message || '약을 저장하지 못했어요.');
    }
  };

  // 창 위에 창을 띄우지 않고 이 창의 내용만 바꿔요. 돌아가도 고른 날짜가 그대로 남아요.
  if (askingPast) {
    return (
      <div key="past" className="flex flex-col gap-4 p-5">
        <DialogNotice role="alert" title={`${dayLabel(endedOn, today)}까지만 쓴 약으로 저장할까요?`}>
          <p>저장하면 홈에서 빠지고, 알레르기와 함께 쓰는 약을 확인할 때도 빠져요. 저장한 뒤에는 이 날짜를 고칠 수 없어요.</p>
        </DialogNotice>
        {error && <p role="alert" className="text-14 text-danger">{error}</p>}
        <DialogActions>
          {/* 넓은 화면에서는 "저장"과 거의 같은 자리에 나타나서, 더블클릭의 두 번째 클릭은 받지 않아요. */}
          <Button disabled={saving} onClick={(e) => { if (e.detail < 2) save(); }}>{saving ? '저장 중…' : '이대로 저장'}</Button>
          {/* 키보드로 저장을 연달아 눌러도 바로 저장되지 않게 돌아가는 버튼에 초점을 둬요. */}
          <Button variant="secondary" autoFocus disabled={saving} onClick={() => { setError(''); setAskingPast(false); }}>날짜 다시 고르기</Button>
        </DialogActions>
      </div>
    );
  }

  return (
    <div key="form" className="flex flex-col gap-4 p-5">
      {mode === 'add' && (
        <p className="text-14 text-muted">
          처방전 없이 먹이거나 바르는 약(영양제, 상비약, 다른 병원 약)을 적으면 처방 약과 함께 써도 되는지 확인해요.
          저장하면 '필요할 때 쓰는 약'에도 올라와요. 지금 쓰는 처방의 가이드와 Pilly Chat에도 바로 반영돼요.
        </p>
      )}
      {mode === 'pick' && <p className="break-words text-14 font-semibold">{med.name} 대신 목록에서 맞는 약을 골라 주세요.</p>}
      {mode === 'detail' && warning && (
        <DialogNotice tone="danger" title="알레르기 주의">{warning.reason}</DialogNotice>
      )}
      {mode === 'detail' && med.ingredient_known === false && (
        <DialogNotice title="어떤 약인지 확인하지 못했어요">
          <p>목록에서 다시 고르면 함께 쓰는 약과 알레르기를 확인할 수 있어요.</p>
          <button type="button" disabled={saving} onClick={onPick} className="min-h-11 self-start text-14 font-semibold text-brand underline">
            목록에서 다시 고르기
          </button>
        </DialogNotice>
      )}
      {mode !== 'detail' && (
        <DrugSearch
          name={name}
          picked={picked}
          editing={mode === 'pick'}
          disabled={saving}
          onChange={(value, item) => { setTyped(value); setPicked(item); }}
        />
      )}
      {mode !== 'pick' && (
        <Field
          label="사용하기 시작한 날"
          type="date"
          value={startedOn}
          max={today}
          error={dateError}
          disabled={saving}
          onChange={(e) => setDate(e.target.value)}
        />
      )}
      {mode === 'detail' && (
        <Field
          label="마지막으로 쓰는 날"
          labelNote="(선택)"
          type="date"
          value={endedOn}
          min={startedOn}
          max="9999-12-31"
          error={endError}
          helper={endHelper}
          disabled={saving}
          autoFocus={endDate !== null} // 확인에서 돌아왔을 때만 켜져요. 처음 열 때는 늘 null이에요.
          onChange={(e) => setEndDate(e.target.value)}
          action={endedOn ? (
            <button type="button" disabled={saving} onClick={() => setEndDate('')} aria-label="마지막으로 쓰는 날 비우기" className="min-h-11 px-2 text-14 font-medium text-muted underline">
              비우기
            </button>
          ) : null}
        />
      )}
      {error && <p role="alert" className="text-14 text-danger">{error}</p>}
      <DialogActions>
        <Button disabled={saving || !canSave} onClick={save}>{saving ? '저장 중…' : '저장'}</Button>
        <Button variant="secondary" disabled={saving} onClick={onClose}>취소</Button>
      </DialogActions>
      {mode === 'detail' && (
        <button type="button" disabled={saving} onClick={onRemove} className="min-h-11 self-center rounded-md px-3 text-14 font-semibold text-danger underline">
          그만 쓰기 또는 지우기
        </button>
      )}
    </div>
  );
}

export function HomeMedicationDialog({ form, medications, today, allergyCheck, onPick, onClose }) {
  const { items, failed, removing, hasDoses, busy, confirm, end, remove, save } = medications;
  const [savingId, setSavingId] = useState(null);
  // 적었거나 고친 내용이 있으면 바깥을 눌러도 닫지 않아요. 휴대폰에서 키보드를 내리려다 내용을 잃기 쉬워요.
  const [dirty, setDirty] = useState(false);
  const med = items?.find((m) => m.home_medication_id === form?.id);
  const missing = form?.id != null && items !== null && !failed && !med;
  const saving = !!form && savingId === form.openId;
  // 창이 닫혀도 dirty는 남아 있어서 form을 함께 봐요.
  useUnsaved('적던 집 약 정보', Boolean(form) && !missing && !saving && dirty);

  // 다른 보호자가 지웠는지는 목록을 제대로 받았을 때만 판단해요.
  useEffect(() => {
    if (missing) onClose();
  }, [missing, onClose]);

  const submit = async (data) => {
    setSavingId(form.openId);
    try {
      if (await save(data, med)) onClose();
    } finally {
      setSavingId((id) => id === form.openId ? null : id);
    }
  };

  return (
    <>
      <Modal
        compact
        open={!!form && !missing}
        title={form?.mode === 'add' ? '쓰는 약 더하기' : form?.mode === 'pick' ? '목록에서 다시 고르기' : med?.name}
        closeDisabled={saving}
        keepOnBackdrop={dirty}
        onClose={onClose}
      >
        {form && (form.mode === 'add' || med) ? (
          <MedicationForm
            key={form.openId}
            mode={form.mode}
            med={med}
            today={today}
            warning={allergyWarningOf(allergyCheck, { homeMedicationId: form.id })}
            saving={saving}
            onPick={() => onPick(med)}
            // 창 위에 창을 띄우지 않고, 이 창을 닫은 뒤 확인 창을 열어요.
            onRemove={() => { onClose(); confirm(med); }}
            onSave={submit}
            onClose={onClose}
            onDirtyChange={setDirty}
          />
        ) : (
          <p role="status" className="p-5 text-14 text-muted">
            {failed ? '집에서 쓰는 약을 불러오지 못했어요. 잠시 뒤 다시 불러올게요.' : '집에서 쓰는 약을 불러오고 있어요.'}
          </p>
        )}
      </Modal>
      <AlertDialog
        onClose={() => confirm(null)}
        closeDisabled={busy}
        open={!!removing}
        title={<span className="break-words">{removing?.name}</span>}
        description={hasDoses || '오늘까지만 쓰나요, 아니면 잘못 적은 약인가요?'}
      >
        <DialogActions>
          <Button disabled={busy} onClick={end}>오늘까지 썼어요</Button>
          {hasDoses
            ? <Button variant="secondary" disabled={busy} onClick={() => confirm(null)}>취소</Button>
            : <Button variant="secondary" className="!text-danger" disabled={busy} onClick={remove}>잘못 적었어요 (지우기)</Button>}
        </DialogActions>
      </AlertDialog>
    </>
  );
}
