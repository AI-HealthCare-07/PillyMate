import { UserRound } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Copy, ShieldCheck, Clock } from 'lucide-react';
import { Button } from '../components/ui/Button.jsx';
import {
  createTemporaryShare,
  fetchTemporaryShares,
  revokeTemporaryShare,
  authenticateTemporaryShare,
  resumeTemporaryShare,
  fetchTemporaryShareDetail,
  updateTemporaryShareDose,
} from '../api/temporaryShares.js';

export function TemporaryShareCreate({ children, records, initialChildId }) {
  const [childId, setChildId] = useState(String(initialChildId ?? ''));
  const [label, setLabel] = useState('');
  const [slots, setSlots] = useState(['아침', '점심', '저녁', '자기 전']);
  const [created, setCreated] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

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
    <section className="flex flex-col gap-4 rounded-2xl border border-line bg-surface p-5">
      <h2 className="text-17 font-bold text-brand">
        복약 돌보미 공유
      </h2>

      <p className="text-14 text-muted">
        잠깐 아이를 돌봐 주는 분에게 오늘의 복약 정보를 공유해요.
      </p>

      {!created ? (
        <>
          <label className="flex flex-col gap-2 text-14 font-semibold">
            공유할 아이
            <select
              value={childId}
              disabled={busy}
              onChange={(e) => {
                setChildId(e.target.value);
                setSlots(['아침', '점심', '저녁', '자기 전']);
                setError('');
              }}
              className="min-h-11 rounded-lg border border-line bg-surface p-3"
            >
              <option value="">아이를 선택해 주세요</option>
              {children.map((c) => (
                <option key={c.id} value={String(c.id)}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-2 text-14 font-semibold">
            복약 돌보미 이름표
            <input
              value={label}
              maxLength={50}
              disabled={busy}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="예: 할머니, 돌봄 선생님"
              className="min-h-11 rounded-lg border border-line bg-surface p-3"
            />
          </label>

          <h3 className="text-15 font-semibold">
            공유할 복약 일정
          </h3>
          <p className="text-13 text-muted">
            공유하지 않을 복약 일정은 체크를 해제해 주세요.
          </p>

          {child && groups.length === 0 && (
            <p className="text-14 text-muted">
              오늘 공유할 복약 일정이 없어요.
            </p>
          )}

          {groups.map((g) => (
            <label
              key={g.slot}
              className="flex min-h-11 items-start gap-3 rounded-xl border border-line p-4"
            >
              <input
                type="checkbox"
                checked={slots.includes(g.slot)}
                disabled={busy}
                onChange={() => toggle(g.slot)}
                className="mt-1 h-5 w-5 accent-brand"
              />
              <div className="min-w-0 flex-1">
                <p className="font-semibold text-brand">
                  {g.slot} · 약 {g.doses.length}개
                </p>
                {g.doses.map((d) => (
                  <p key={d.key} className="mt-1 text-13 text-muted">
                    {d.name} · {d.dose}
                    {d.given ? ' · 복약 완료' : ''}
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
              {created.label}님에게 공유할 링크를 만들었어요!
            </p>
          </div>

          <input
            readOnly
            value={created.share_url}
            aria-label="복약 돌보미 공유 링크"
            className="w-full rounded-lg border border-line bg-paper p-3 text-14"
          />

          <Button onClick={() => copy(created.share_url, '공유 링크')}>
            <Copy size={18} aria-hidden />
            링크 복사하기
          </Button>

          <div className="rounded-xl bg-brand-soft p-4 text-center">
            <p className="text-14 font-semibold text-brand">
              인증 PIN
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
    </section>
  );
}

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

  const toggle = async (item) => {
    if (busy) return;

    setBusy(true);
    setError('');

    try {
      const latest = await fetchTemporaryShareDetail(shareId);
      setDetail(latest);

      const current = latest.items.find(
        (d) => d.medication_id === item.medication_id
          && d.slot === item.slot,
      );

      if (!current || current.is_taken !== item.is_taken) {
        setError('복약 기록이 변경되었어요. 다시 확인해 주세요.');
        return;
      }

      if (
        current.is_taken &&
        !window.confirm('기존 복약 완료 기록을 취소할까요?')
      ) return;

      setDetail(await updateTemporaryShareDose({
        share_id: Number(shareId),
        medication_id: current.medication_id,
        slot: current.slot,
        is_taken: !current.is_taken,
      }));
    } catch (e) {
      setError(e.message);
      if ([401, 403, 404, 410].includes(e.status)) {
        setDetail(null);
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col gap-5 bg-paper p-5">
      <h1 className="text-center text-24 font-bold text-brand">
        PillyMate
      </h1>

      {checkingSession ? (
        <p role="status" className="text-center text-14 text-muted">
          공유 링크를 확인하고 있어요...
        </p>
      ) : token && blocked ? (
        <section className="flex flex-col gap-4 rounded-2xl border border-line bg-surface p-5">
          <h2 className="text-20 font-bold text-brand">
            공유 링크를 확인해 주세요
          </h2>
          <p className="text-14 text-muted">
            기존에 인증한 브라우저에서 다시 접속하거나 보호자에게 새 링크를 요청해 주세요.
          </p>
          <Button variant="secondary" onClick={() => window.location.reload()}>
            다시 확인하기
          </Button>
        </section>
      ) : token ? (
        <form
          onSubmit={authenticate}
          className="flex flex-col gap-5 rounded-2xl border border-line bg-surface p-5"
        >
          <ShieldCheck
            size={48}
            className="mx-auto text-brand"
            aria-hidden
          />

          <h2 className="text-center text-20 font-bold text-brand">
            복약 정보가 도착했어요!
          </h2>

          <p className="text-center text-14 text-muted">
            보호자에게 전달받은 6자리 PIN을 입력해 주세요.
          </p>

          <label className="flex flex-col gap-2">
            인증 PIN
            <input
              type="password"
              inputMode="numeric"
              autoComplete="off"
              maxLength={6}
              value={pin}
              disabled={busy}
              onChange={(e) =>
                setPin(e.target.value.replace(/\D/g, '').slice(0, 6))
              }
              className="min-h-11 rounded-xl border border-line p-3 text-center text-24 tracking-widest"
              placeholder="6자리 PIN"
            />
          </label>

          <button
            type="submit"
            disabled={busy || pin.length !== 6}
            className="min-h-11 rounded-xl bg-brand p-3 font-semibold text-white disabled:opacity-50"
          >
            {busy ? '인증 중...' : '복약 정보 확인하기'}
          </button>
        </form>
      ) : detail ? (
        <>
          <p className="text-13 text-muted">
            {detail.share_date}
          </p>

          <h2 className="text-24 font-bold text-brand">
            {detail.label}님, 안녕하세요!
          </h2>

          <p className="text-14">
            오늘 공유받은 복약 정보를 확인해 주세요.
          </p>

          <div className="rounded-xl bg-brand-soft p-4 font-semibold text-brand">
            오늘의 복약 ·
            {' '}{detail.items.filter((d) => d.is_taken).length}
            /{detail.items.length} 완료
          </div>

          <Button
            variant="secondary"
            disabled={busy}
            onClick={refresh}
          >
            최신 복약 기록 확인하기
          </Button>

          {['아침', '점심', '저녁', '자기 전'].map((slot) => {
            const items = detail.items.filter(
              (d) => d.slot === slot,
            );

            if (!items.length) return null;

            return (
              <section
                key={slot}
                className="flex flex-col gap-3 rounded-2xl border border-line bg-surface p-5"
              >
                <h3 className="text-17 font-bold text-brand">
                  {slot}
                </h3>

                {items.map((item) => (
                  <div
                    key={`${item.medication_id}-${item.slot}`}
                    className="flex flex-col gap-3 border-t border-line pt-3"
                  >
                    <p className="font-semibold">
                      {item.medication_name}
                    </p>

                    <p className="text-14 text-muted">
                      1회 복용량 · {
                        item.dose_per_time == null
                          ? '정보 없음'
                          : `${Number(item.dose_per_time)} ${item.unit ?? ''}`
                      }
                    </p>

                    {item.is_taken && (
                      <div className="rounded-lg bg-brand-soft p-3 text-14 text-brand">
                        ✓ 복약 완료
                        <p>
                          {item.checked_by_label || '보호자'}
                          {item.checked_at && (
                            ` · ${new Date(item.checked_at).toLocaleTimeString('ko-KR', {
                              timeZone: 'Asia/Seoul',
                              hour: '2-digit',
                              minute: '2-digit',
                            })}`
                          )}
                        </p>
                      </div>
                    )}

                    <Button
                      variant={item.is_taken ? 'secondary' : 'primary'}
                      disabled={busy}
                      onClick={() => toggle(item)}
                    >
                      {item.is_taken ? '체크 취소' : '✓ 먹였어요'}
                    </Button>
                  </div>
                ))}
              </section>
            );
          })}

          <p className="text-center text-13 text-muted">
            복약 기록은 기존 보호자와 공유돼요.
          </p>
        </>
      ) : (
        <div className="flex flex-col gap-4 rounded-2xl bg-surface p-5">
          <p>공유받은 복약 정보를 확인해 주세요.</p>
          <Button disabled={busy} onClick={refresh}>
            복약 정보 불러오기
          </Button>
          <p className="text-13 text-muted">
            인증이 만료되었다면 보호자에게 새 링크를 요청해 주세요.
          </p>
        </div>
      )}

      {error && (
        <p role="alert" className="text-14 text-danger">
          {error}
        </p>
      )}
    </main>
  );
}



export function TemporaryShareManage({ childId, childName, onCreate }) {
  const [shares, setShares] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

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
    if (!window.confirm(`${share.label}님의 연결을 해제할까요?`)) return;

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

  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-17 font-bold">연결된 복약 돌보미</h2>
        <span className="text-13 text-muted">{active.length}/5명</span>
      </div>

      {loading && (
        <p className="py-3 text-center text-14 text-muted">
          불러오는 중이에요.
        </p>
      )}

      {!loading && !error && active.length === 0 && (
        <p className="py-3 text-center text-14 text-muted">
          연결된 복약 돌보미가 없어요.
        </p>
      )}

      {active.map(share => (
        <div
          key={share.share_id}
          className="flex items-center gap-3 border-t border-line py-3"
        >
          <UserRound size={22} className="shrink-0 text-brand" />
          <div className="min-w-0 flex-1">
            <p className="text-14 font-semibold">{share.label}</p>
            <p className="text-13 text-muted">{childName}</p>
            {share.pin_locked && (
              <p className="mt-1 text-13 text-danger">
                PIN 인증 잠김 · 연결 해제 후 새 링크를 만들어 주세요.
              </p>
            )}
          </div>
          <button
            type="button"
            disabled={busy}
            onClick={() => revoke(share)}
            className="min-h-11 shrink-0 px-1 text-14 text-red-700"
          >
            연결 해제
          </button>
        </div>
      ))}

      {error && (
        <p role="alert" className="text-13 text-red-700">{error}</p>
      )}

      <Button
        variant="secondary"
        disabled={loading || busy || !!error || active.length >= 5}
        onClick={onCreate}
      >
        + 복약 돌보미 링크 만들기
      </Button>
    </section>
  );
}
