import { useEffect, useRef, useState } from 'react';
import { Check, CheckCircle, Clock, Copy, KeyRound, Pill, RefreshCw, ShieldCheck } from 'lucide-react';
import { Button } from '../components/ui/Button.jsx';
import { AlertDialog } from '../components/ui/AlertDialog.jsx';
import { Modal } from '../components/ui/Modal.jsx';
import { AppShell, Body, PageHero } from '../components/ui/layout.jsx';
import { SingleChildPicker } from '../components/child/SingleChildPicker.jsx';
import { ConnectedPeople, ConnectedPersonRow } from '../components/share/ConnectedPeople.jsx';
import { EfficacyBadge } from '../components/rx/EfficacyBadge.jsx';
import { givenSummary } from '../components/rx/givenSummary.js';
import { careVerb } from '../components/rx/careVerb.js';
import {
  createTemporaryShare,
  fetchTemporaryShares,
  revokeTemporaryShare,
  authenticateTemporaryShare,
  resumeTemporaryShare,
  fetchTemporaryShareDetail,
  updateTemporaryShareDose,
} from '../api/temporaryShares.js';
import { DialogActions } from '../components/ui/DialogActions.jsx';
import { useUnsaved } from '../state/unsaved.js';

/** 이름표가 이미 '님'으로 끝나면('돌봄 선생님') 님을 또 붙이지 않아요. */
const withNim = (label) => (String(label).trim().endsWith('님') ? String(label).trim() : `${label}님`);

/** '2026-12-28' → '12월 28일 (월)' */
const dayLabel = (date) => new Intl.DateTimeFormat('ko-KR', { month: 'long', day: 'numeric', weekday: 'short', timeZone: 'Asia/Seoul' }).format(new Date(`${date}T00:00:00+09:00`));

/** 함께 돌보기의 복약 돌보미 카드 안에서 링크를 만들어요. */
export function TemporaryShareCreate({ children, records, initialChildId }) {
  const [childId, setChildId] = useState(String(initialChildId ?? ''));
  const [label, setLabel] = useState('');
  const [slots, setSlots] = useState(['아침', '점심', '저녁', '자기 전']);
  const [created, setCreated] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  useUnsaved('작성 중인 돌보미 공유', !created && Boolean(label.trim()));
  // PIN은 만든 직후 이 화면에서만 볼 수 있어요.
  useUnsaved('돌보미에게 알려 줄 PIN', Boolean(created?.pin));

  const today = new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Asia/Seoul',
  }).format(new Date());

  const child = children.find(
    (c) => String(c.id) === childId,
  );

  const doses = child
    ? records.dosesOn(child.id, today)
    : [];

  const groups = ['아침', '점심', '저녁', '자기 전']
    .map((slot) => ({
      slot,
      doses: doses.filter((d) => d.slot === slot),
    }))
    .filter((g) => g.doses.length > 0);

  const selectedDoses = doses.filter(
    (d) => slots.includes(d.slot),
  );

  const toggle = (slot) => {
    setSlots((prev) =>
      prev.includes(slot)
        ? prev.filter((s) => s !== slot)
        : [...prev, slot],
    );
  };

  const create = async () => {
    if (busy || !child || !label.trim()) return;

    if (
      !selectedDoses.length ||
      selectedDoses.some((d) => !d.medicationId)
    ) {
      setError('공유할 약 정보를 확인해 주세요.');
      return;
    }

    setBusy(true);
    setError('');
    setMessage('');

    try {
      const result = await createTemporaryShare(child.id, {
        label: label.trim(),
        share_date: today,
        items: selectedDoses.map((d) => ({
          medication_id: Number(d.medicationId),
          slot: d.slot,
        })),
      });

      setCreated(result);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const copy = async (value, name) => {
    try {
      await navigator.clipboard.writeText(value);
      setMessage(`${name} 복사 완료`);
    } catch {
      setMessage('직접 복사해 주세요.');
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h3 className="text-16 font-bold">복약 돌보미 공유</h3>
        <p className="mt-0.5 text-14 text-muted">
          잠깐 아이를 돌봐 주는 분에게 오늘의 복약 정보를 공유해요.
        </p>
      </div>

      {!created ? (
        <>
          <SingleChildPicker
            label="공유할 아이"
            items={children}
            value={childId}
            disabled={busy}
            onChange={(id) => {
              setChildId(id);
              setSlots(['아침', '점심', '저녁', '자기 전']);
              setError('');
            }}
          />

          <label className="flex flex-col gap-2 text-14 font-semibold">
            복약 돌보미 이름표
            <input
              value={label}
              maxLength={50}
              disabled={busy}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="예: 할머니, 돌봄 선생님"
              className="h-12 rounded-lg border border-edge/50 bg-surface px-3.5 text-16 font-normal placeholder:text-faint"
            />
          </label>

          <div>
            <h4 className="text-14 font-semibold">공유할 복약 일정</h4>
            <p className="text-13 text-muted">공유하지 않을 복약 일정은 체크를 해제해 주세요.</p>
          </div>

          {child && groups.length === 0 && (
            <p className="text-14 text-muted">
              오늘 공유할 복약 일정이 없어요.
            </p>
          )}

          {groups.map((g) => (
            <label
              key={g.slot}
              className="flex min-h-11 cursor-pointer items-start gap-3"
            >
              <input
                type="checkbox"
                checked={slots.includes(g.slot)}
                disabled={busy}
                onChange={() => toggle(g.slot)}
                className="mt-0.5 size-5 shrink-0 accent-brand"
              />
              <div className="min-w-0 flex-1">
                <p className="font-semibold text-brand">
                  {g.slot} 약 {g.doses.length}개
                </p>
                {g.doses.map((d) => (
                  <p key={d.key} className="mt-1 text-13 text-muted">
                    {[d.name, d.dose, d.given && '복약 완료'].filter(Boolean).join(', ')}
                  </p>
                ))}
              </div>
            </label>
          ))}

          <div className="flex flex-col gap-2 rounded-xl bg-brand-soft p-4 text-14 text-brand">
            <p className="flex items-center gap-2">
              <Clock size={18} aria-hidden />
              링크 유효기간 오늘 자정까지
            </p>
            <p className="flex items-center gap-2">
              <ShieldCheck size={18} aria-hidden />
              6자리 PIN 인증
            </p>
            <p className="text-13">
              진단명과 처방전 사진은 공유되지 않아요.
            </p>
          </div>

          <Button
            onClick={create}
            disabled={
              busy ||
              !child ||
              !label.trim() ||
              selectedDoses.length === 0
            }
          >
            {busy ? '만드는 중...' : '복약 정보 공유 링크 만들기'}
          </Button>
        </>
      ) : (
        <>
          <div className="rounded-xl bg-brand-soft p-4">
            <p className="font-semibold text-brand">
              {withNim(created.label)}에게 공유할 링크를 만들었어요!
            </p>
          </div>

          <input
            readOnly
            value={created.share_url}
            aria-label="복약 돌보미 공유 링크"
            className="w-full rounded-lg border border-line bg-paper p-3 text-14"
          />

          <Button className="gap-2" onClick={() => copy(created.share_url, '공유 링크')}>
            <Copy size={18} aria-hidden />
            링크 복사하기
          </Button>

          <div className="rounded-xl bg-brand-soft p-4 text-center">
            <p className="flex items-center justify-center gap-1.5 text-14 font-semibold text-brand">
              <KeyRound size={16} aria-hidden />인증 PIN
            </p>
            <p className="mt-2 font-mono text-32 font-bold tracking-widest text-brand">
              {created.pin}
            </p>
            <p className="mt-2 text-13 text-muted">
              PIN은 링크와 따로 알려 주세요.
              이 화면을 벗어나면 다시 확인할 수 없어요.
            </p>
          </div>

          <Button
            variant="secondary"
            onClick={() => copy(created.pin, 'PIN')}
          >
            PIN 복사하기
          </Button>

          <Button
            variant="secondary"
            onClick={() => {
              setCreated(null);
              setLabel('');
              setSlots(['아침', '점심', '저녁', '자기 전']);
              setMessage('');
            }}
          >
            새 공유 링크 만들기
          </Button>
        </>
      )}

      {error && (
        <p role="alert" className="text-14 text-danger">
          {error}
        </p>
      )}
      {message && (
        <p role="status" className="text-14 text-brand">
          {message}
        </p>
      )}
    </div>
  );
}

const SLOTS = ['아침', '점심', '저녁', '자기 전'];

/** 이 링크(돌보미)가 먹였다고 남긴 기록인지 — 돌보미는 이 기록만 취소할 수 있어요. */
const isMine = (d) => d.is_taken && d.checked_by_me === true;

/** 먹인 약들의 누가·언제 (약마다 적지 않고 때마다 한 번) */
const givenOf = (items, options) => givenSummary(
  items.filter((d) => d.is_taken).map((d) => ({ at: d.checked_at, who: d.checked_by_label || '보호자' })),
  items.length,
  options,
);

export function TemporarySharePublic() {
  const [shareId, setShareId] = useState(() =>
    new URLSearchParams(window.location.search).get('share_id')
  );

  useEffect(() => {
    const reload = () => window.location.reload();
    window.addEventListener('hashchange', reload);
    return () => window.removeEventListener('hashchange', reload);
  }, []);
  const [token, setToken] = useState(
    () => window.location.hash.slice(1),
  );
  const [checkingSession, setCheckingSession] = useState(Boolean(token));
  const [blocked, setBlocked] = useState(false);
  const [pin, setPin] = useState('');
  const [detail, setDetail] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!token) return undefined;

    let cancelled = false;

    (async () => {
      try {
        const result = await resumeTemporaryShare(token);
        if (cancelled) return;

        if (result.authenticated) {
          const latest = await fetchTemporaryShareDetail(result.share_id);
          if (cancelled) return;

          setShareId(result.share_id);
          window.history.replaceState(
            window.history.state, '',
            `${window.location.pathname}?share_id=${result.share_id}`,
          );
          setDetail(latest);
          setToken('');
          setPin('');
        }
      } catch (e) {
        if (cancelled) return;
        setError(e.message);
        setBlocked(true);
      } finally {
        if (!cancelled) setCheckingSession(false);
      }
    })();

    return () => { cancelled = true; };
  }, [token]);

  const authenticate = async (event) => {
    event.preventDefault();
    if (busy || pin.length !== 6 || !token) return;

    setBusy(true);
    setError('');

    try {
      const result = await authenticateTemporaryShare(token, pin);
      setShareId(result.share_id);
      window.history.replaceState(
        window.history.state, '',
        `${window.location.pathname}?share_id=${result.share_id}`,
      );
      setToken('');
      setPin('');
      setDetail(await fetchTemporaryShareDetail(result.share_id));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const refresh = async () => {
    if (busy || token) return;
    if (!shareId) {
      setError('보호자에게 새 공유 링크를 받아 주세요.');
      return;
    }
    setBusy(true);
    setError('');

    try {
      setDetail(await fetchTemporaryShareDetail(shareId));
    } catch (e) {
      setDetail(null);
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  // 아래쪽 약에서 저장하지 못했을 때도 안내가 보이게, 안내가 화면 밖이면 그 자리로 옮겨요.
  const errorRef = useRef(null);
  useEffect(() => {
    if (error) errorRef.current?.scrollIntoView({ block: 'nearest' });
  }, [error]);

  // 먹는 때 단위로 한 번에 체크·취소해요. 누르기 전에 창으로 한 번 더 물어요.
  // (window.confirm은 일부 브라우저에서 바로 '취소'로 답해 체크 취소가 안 됐어요.)
  const [asking, setAsking] = useState(null); // { slot, action: 'take' | 'undo' }

  // 같은 해열 성분을 먹인 기록이 있을 때 묻는 창 — { name, resolve }. 공유받지 않은 약일 수 있어 어떤 약인지는 알려 주지 않아요.
  const [overlapAsk, setOverlapAsk] = useState(null);
  const answerOverlap = (ok) => {
    overlapAsk?.resolve(ok);
    setOverlapAsk(null);
  };

  /** 약 하나를 먹였다고 남기기. 겹치면 묻고, 체크하지 않기로 하면 null */
  const takeDose = async (d, slot, seen) => {
    const body = { share_id: Number(shareId), medication_id: d.medication_id, slot, is_taken: true, check_overlap: true };
    for (;;) {
      try {
        return await updateTemporaryShareDose({ ...body, confirm_overlap: [...seen].join('.') || null });
      } catch (e) {
        if (e.detail?.code !== 'SAME_INGREDIENT') throw e;
        const ok = await new Promise((resolve) => setOverlapAsk({ name: d.medication_name, resolve }));
        if (!ok) return null;
        e.detail.confirm_overlap.split('.').forEach((key) => seen.add(key));
      }
    }
  };

  const applySlot = async ({ slot, action }) => {
    if (busy) return;

    setAsking(null);
    setBusy(true);
    setError('');

    const stateKey = (list) => list
      .filter((d) => d.slot === slot)
      .map((d) => `${d.medication_id}:${d.is_taken}`)
      .sort()
      .join();

    try {
      const latest = await fetchTemporaryShareDetail(shareId);

      // 보던 사이 보호자가 체크를 바꿨으면 덮어쓰지 않고 새 기록을 보여 줘요.
      if (stateKey(latest.items) !== stateKey(detail.items)) {
        setDetail(latest);
        setError('그사이 복약 기록이 바뀌었어요. 다시 확인해 주세요.');
        return;
      }

      const taking = action === 'take';
      // 취소는 내가 먹였다고 남긴 약만 해요. 보호자가 남긴 기록은 건드리지 않아요(서버도 막아요).
      const targets = latest.items.filter(
        (d) => d.slot === slot && (taking ? !d.is_taken : isMine(d)),
      );

      let next = latest;
      const seen = new Set(); // 이미 확인한 기록 — 같은 기록으로 약마다 다시 묻지 않아요
      for (const d of targets) {
        next = taking
          ? (await takeDose(d, slot, seen)) ?? next
          : await updateTemporaryShareDose({
            share_id: Number(shareId),
            medication_id: d.medication_id,
            slot,
            is_taken: false,
          });
      }
      setDetail(next);
    } catch (e) {
      setError(e.message);
      if (e.status === 403 && e.message.includes('취소할 수 없어요')) {
        // 그사이 보호자가 같은 약을 체크한 경우예요. 링크는 그대로라 최신 기록만 다시 받아요.
        fetchTemporaryShareDetail(shareId).then(setDetail).catch(() => {});
      } else if ([401, 403, 404, 410].includes(e.status)) {
        setDetail(null);
      } else {
        // 중간에 실패했으면 일부만 바뀌었을 수 있어서 최신 기록을 다시 받아요.
        fetchTemporaryShareDetail(shareId).then(setDetail).catch(() => {});
      }
    } finally {
      setBusy(false);
    }
  };

  const askingItems = asking && detail
    ? detail.items.filter((d) => d.slot === asking.slot && (asking.action === 'take' ? !d.is_taken : isMine(d)))
    : [];
  const askingNames = askingItems.map((d) => d.medication_name).join(', ');
  const askingVerb = careVerb(askingItems);

  const errorText = error && <p ref={errorRef} role="alert" className="text-14 text-danger">{error}</p>;
  const card = 'flex flex-col gap-5 rounded-2xl border border-line bg-surface p-5 shadow-lift lg:p-6';

  return (
    <AppShell
      showTabs={false}
      showTopBar={false}
      hero={detail && !token && !checkingSession ? (
        <PageHero title={`${withNim(detail.label)}, 안녕하세요!`} className="!gap-1">
          <p className="text-14 text-on-brand/85">{dayLabel(detail.share_date)}. 오늘 공유받은 복약 정보를 확인해 주세요.</p>
        </PageHero>
      ) : <PageHero title="복약 돌보미" />}
    >
      <Body className="!gap-4 !pt-0">
      {checkingSession ? (
        <section className={card}>
          <p role="status" className="py-3 text-center text-15 text-muted">
            공유 링크를 확인하고 있어요...
          </p>
        </section>
      ) : token && blocked ? (
        <section className={card}>
          <h2 className="text-18 font-bold">
            공유 링크를 확인해 주세요
          </h2>
          <p className="text-14 text-muted">
            기존에 인증한 브라우저에서 다시 접속하거나 보호자에게 새 링크를 요청해 주세요.
          </p>
          <Button variant="secondary" onClick={() => window.location.reload()}>
            다시 확인하기
          </Button>
          {errorText}
        </section>
      ) : token ? (
        <form onSubmit={authenticate} className={card}>
          <div className="flex items-start gap-3">
            <span className="inline-flex size-11 shrink-0 items-center justify-center rounded-lg bg-brand-soft text-brand">
              <ShieldCheck size={21} aria-hidden />
            </span>
            <div className="min-w-0 flex-1">
              <h2 className="text-18 font-bold">복약 정보가 도착했어요!</h2>
              <p className="mt-0.5 text-14 text-muted">보호자에게 전달받은 6자리 PIN을 입력해 주세요.</p>
            </div>
          </div>

          <div className="flex flex-col gap-3 border-t border-line pt-5">
            <label className="flex flex-col gap-2 text-14 font-semibold">
              인증 PIN
              <input
                type="password"
                inputMode="numeric"
                autoComplete="off"
                maxLength={6}
                value={pin}
                disabled={busy}
                aria-invalid={Boolean(error)}
                onChange={(e) =>
                  setPin(e.target.value.replace(/\D/g, '').slice(0, 6))
                }
                className={`h-14 rounded-lg border bg-surface px-3 text-center text-24 font-normal tracking-widest placeholder:text-faint ${error ? 'border-danger' : 'border-edge/50'}`}
                placeholder="6자리 PIN"
              />
            </label>
            {errorText}
            <Button type="submit" disabled={busy || pin.length !== 6}>
              {busy ? '인증 중...' : '복약 정보 확인하기'}
            </Button>
          </div>
        </form>
      ) : detail ? (
        <>
          <section className={card}>
            <div className="flex flex-col gap-3">
              <h2 className="text-17 font-bold text-brand">
                오늘의 복약 {detail.items.filter((d) => d.is_taken).length}/{detail.items.length} 완료
              </h2>
              <Button variant="secondary" className="gap-2" disabled={busy} onClick={refresh}>
                <RefreshCw size={17} aria-hidden />최신 복약 기록 확인하기
              </Button>
              {errorText}
            </div>

          {SLOTS.map((slot) => {
            const items = detail.items.filter((d) => d.slot === slot);
            if (!items.length) return null;

            const taken = items.filter((d) => d.is_taken).length;
            const verb = careVerb(items);
            const left = items.length - taken;
            const mine = items.filter(isMine).length;

            return (
              <section
                key={slot}
                className="flex flex-col gap-3.5 border-t border-line pt-5"
              >
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-17 font-bold">{slot} 약</h3>
                  <span className="shrink-0 text-13 text-muted">
                    {taken}/{items.length} 완료
                  </span>
                </div>

                <ul className="flex flex-col gap-3">
                  {items.map((item) => (
                    <li
                      key={`${item.medication_id}-${item.slot}`}
                      className="flex items-start gap-2.5"
                    >
                      {/* 끝낸 약은 체크 표시와 '완료' 배지로 보여 줘요(취소선 없이 이름을 그대로 읽게). 누가·언제는 아래에 한 번만 적어요. */}
                      {item.is_taken ? (
                        <Check size={16} strokeWidth={2.5} className="mt-[3px] shrink-0 text-ok" aria-hidden />
                      ) : (
                        <Pill size={16} className="mt-[3px] shrink-0 text-muted" aria-hidden />
                      )}
                      <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-1.5 gap-y-1">
                        <span className="min-w-0 break-words text-15 font-medium">
                          {item.is_taken && <span className="sr-only">완료: </span>}
                          {item.medication_name}
                        </span>
                        {item.is_taken && (
                          <span className="rounded-pill bg-brand-soft px-1.5 text-12 font-semibold text-brand" aria-hidden>완료</span>
                        )}
                        <EfficacyBadge med={item} />
                      </span>
                      {item.dose_per_time != null && (
                        <span className="max-w-[38%] shrink-0 break-words text-right text-14 font-semibold">
                          {Number(item.dose_per_time)}{item.unit ?? ''}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>

                {left === 0 ? (
                  <div className="flex items-start gap-2 text-brand">
                    <CheckCircle size={18} className="mt-px shrink-0" aria-hidden />
                    <p className="flex flex-col gap-0.5">
                      <span className="text-14 font-semibold">{slot} 약을 다 {verb.done}</span>
                      <span className="text-13">{givenOf(items, { bare: true, done: verb.done })}</span>
                    </p>
                  </div>
                ) : (
                  <>
                  {taken > 0 && <p className="-mt-1 text-13 text-muted">{givenOf(items, { done: careVerb(items.filter((d) => d.is_taken)).done })}</p>}
                  <Button
                    className="gap-1.5"
                    disabled={busy}
                    onClick={() => setAsking({ slot, action: 'take' })}
                  >
                    <Check size={18} aria-hidden />
                    {taken > 0 ? `남은 ${left}개 ${careVerb(items.filter((d) => !d.is_taken)).done}` : `${slot} 약 ${verb.done}`}
                  </Button>
                  </>
                )}
                {mine > 0 && (
                  <Button
                    variant="secondary"
                    disabled={busy}
                    onClick={() => setAsking({ slot, action: 'undo' })}
                  >
                    {mine < taken ? '내가 한 체크 취소' : '체크 취소'}
                  </Button>
                )}
              </section>
            );
          })}

          </section>

          <p className="text-center text-13 text-muted">
            복약 기록은 기존 보호자와 공유돼요.
          </p>
        </>
      ) : (
        <section className={card}>
          <p className="text-15">공유받은 복약 정보를 확인해 주세요.</p>
          <Button disabled={busy} onClick={refresh}>
            복약 정보 불러오기
          </Button>
          {errorText}
          <p className="text-13 text-muted">
            인증이 만료되었다면 보호자에게 새 링크를 요청해 주세요.
          </p>
        </section>
      )}
      </Body>

      <AlertDialog
        onClose={() => setAsking(null)}
        closeDisabled={busy}
        open={Boolean(asking)}
        title={asking?.action === 'undo'
          ? `${asking?.slot} 약 체크를 취소할까요?`
          : `${asking?.slot} 약을 ${askingVerb.ask}`}
        description={asking?.action === 'undo'
          ? `약 ${askingItems.length}개(${askingNames})의 먹인 기록을 취소해요. 보호자 화면에도 바로 반영돼요.`
          : `약 ${askingItems.length}개(${askingNames})를 ${askingVerb.said} 기록해요. 보호자 화면에도 바로 보여요.`}
      >
        <DialogActions>
          {asking?.action === 'undo' ? (
            <Button variant="danger" className="w-full" disabled={busy} onClick={() => applySlot(asking)}>
              체크 취소하기
            </Button>
          ) : (
            <Button className="w-full gap-1.5" disabled={busy} onClick={() => applySlot(asking)}>
              <Check size={18} aria-hidden />{askingVerb.done}
            </Button>
          )}
          <Button variant="secondary" className="w-full" disabled={busy} onClick={() => setAsking(null)}>
            {asking?.action === 'undo' ? '그대로 두기' : askingVerb.notYet}
          </Button>
        </DialogActions>
      </AlertDialog>

      <AlertDialog
        onClose={() => answerOverlap(false)}
        open={Boolean(overlapAsk)}
        title="같은 성분을 먹인 기록이 있어요"
        description={`최근 24시간에 ${overlapAsk?.name ?? '이 약'}에 든 것과 같은 해열 성분을 먹인 기록이 있어요. 보호자에게 확인해 주세요.`}
      >
        <DialogActions>
          <Button className="w-full" onClick={() => answerOverlap(true)}>그래도 체크하기</Button>
          <Button variant="secondary" className="w-full" onClick={() => answerOverlap(false)}>이 약은 체크하지 않기</Button>
        </DialogActions>
      </AlertDialog>
    </AppShell>
  );
}



const MAX_SHARES = 5; // 서버 제한과 같아요

/** 복약 돌보미 카드 안의 아이 고르기, 링크 만들기, 연결된 돌보미 목록 */
export function TemporaryShareManage({ items, childId, onPickChild, onCreate }) {
  const [shares, setShares] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  // 해제할지 묻는 중인 돌보미. window.confirm은 일부 브라우저(앱 안 미리보기 등)에서 바로 '취소'로 답해 해제가 안 됐어요.
  const [revoking, setRevoking] = useState(null);
  const [opened, setOpened] = useState(null); // 목록에서 눌러 연 돌보미

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError('');
    setShares([]);

    fetchTemporaryShares(childId)
      .then(data => {
        if (!cancelled) setShares(data);
      })
      .catch(e => {
        if (!cancelled) setError(e.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => { cancelled = true; };
  }, [childId]);

  const active = shares.filter(
    s => !s.revoked_at && new Date(s.expires_at).getTime() > Date.now()
  );

  const revoke = async (share) => {
    if (busy) return;
    setRevoking(null);
    setBusy(true);
    setError('');
    try {
      await revokeTemporaryShare(childId, share.share_id);
      setShares(await fetchTemporaryShares(childId));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const childName = items.find((c) => String(c.id) === String(childId))?.name;

  return (
    <>
      <div className="flex flex-col gap-3 border-t border-line pt-5">
        <SingleChildPicker label="공유할 아이" items={items} value={childId} onChange={onPickChild} disabled={busy} />
        <Button
          disabled={loading || busy || !!error || active.length >= MAX_SHARES}
          onClick={onCreate}
        >
          복약 돌보미 링크 만들기
        </Button>
        {error && (
          <p role="alert" className="text-13 text-danger">{error}</p>
        )}
      </div>

      <ConnectedPeople
        title="연결된 복약 돌보미"
        count={active.length}
        max={MAX_SHARES}
        emptyText={loading ? '불러오는 중이에요.' : error ? '목록을 불러오지 못했어요.' : '연결된 복약 돌보미가 없어요.'}
      >
        {active.map((share) => (
          <ConnectedPersonRow
            key={share.share_id}
            name={share.label}
            status={`연결됨, ${childName}`}
            warning={share.pin_locked ? 'PIN 인증 잠김' : ''}
            disabled={busy}
            onClick={() => setOpened(share)}
          />
        ))}
      </ConnectedPeople>

      <Modal open={Boolean(opened)} onClose={() => setOpened(null)} title={opened?.label ?? ''} description="복약 돌보미">
        <div className="flex flex-col gap-4 p-5">
          <p className="text-15">오늘 {childName}의 복약 정보를 보고, 먹인 기록을 남길 수 있어요.</p>
          {opened?.pin_locked && (
            <p className="text-14 text-danger">PIN 인증이 잠겼어요. 연결을 해제한 뒤 새 링크를 만들어 주세요.</p>
          )}
          <Button
            variant="secondary"
            className="w-full !text-danger"
            onClick={() => {
              setRevoking(opened);
              setOpened(null);
            }}
          >
            연결 해제
          </Button>
        </div>
      </Modal>

      <AlertDialog
        onClose={() => setRevoking(null)}
        closeDisabled={busy}
        open={Boolean(revoking)}
        title={`'${revoking?.label ?? ''}' 연결을 해제할까요?`}
        description="해제하면 보낸 공유 링크로 더 이상 복약 정보를 보거나 기록할 수 없어요. 다시 맡기려면 새 링크를 만들어 주세요."
      >
        <DialogActions>
          <Button variant="danger" className="w-full" disabled={busy} onClick={() => revoke(revoking)}>연결 해제하기</Button>
          <Button variant="secondary" className="w-full" disabled={busy} onClick={() => setRevoking(null)}>그대로 두기</Button>
        </DialogActions>
      </AlertDialog>
    </>
  );
}
