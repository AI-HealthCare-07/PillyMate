import { TemporaryShareManage, TemporaryShareCreate } from './temporaryShare.jsx';
import { useRecords } from '../state/records.jsx';
import { useCallback, useEffect, useState } from 'react';
import { CheckCircle, Copy, KeyRound, Mail, UserRound, Users } from 'lucide-react';
import QRCode from 'qrcode';
import { AppShell, Body, Header } from '../components/ui/layout.jsx';
import { Button } from '../components/ui/Button.jsx';
import { SelectChip } from '../components/ui/misc.jsx';
import { hasValidToken } from '../api/authSession.js';
import { useSelectedChild } from '../state/selectedChild.jsx';
import {
  MAX_CAREGIVERS, acceptInvite, clearPendingInvite, createInvite, fetchCaregivers, fetchPendingInvites,
  previewInvite, readInviteToken, reissueInvite, removeCaregiver, revokeInvite, setCaregiverChildren,
} from '../api/childShares.js';

const card = 'flex flex-col gap-4 rounded-2xl border border-line bg-surface p-5';

/** '2026-12-09T17:20:00+09:00' → '12월 9일 오후 5:20' */
const formatTime = (iso) =>
  new Intl.DateTimeFormat('ko-KR', { month: 'long', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Seoul' }).format(new Date(iso));

const namesOf = (children) => children.map((c) => c.name).join(', ');

/** 만료까지 남은 시간 'm:ss'. 지났으면 null. 1초마다 다시 계산해요. */
function useTimeLeft(expiresAt) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!expiresAt) return undefined;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [expiresAt]);
  if (!expiresAt) return null;
  const left = Math.floor((new Date(expiresAt).getTime() - now) / 1000);
  if (left <= 0) return null;
  return `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`;
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

/** 아이 고르기 칩 — 1명 이상 */
function ChildPicker({ items, selected, onChange, label }) {
  const toggle = (id) => onChange(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-2">
      {items.map((c) => (
        <SelectChip key={c.id} selected={selected.includes(c.id)} onClick={() => toggle(c.id)}>
          {c.name}
        </SelectChip>
      ))}
    </div>
  );
}

// ================================================================== 주보호자: 초대 만들기·부보호자 관리

export function ShareScreen({ back, onTab }) {
  const { childList } = useSelectedChild();
  const records = useRecords();
  const [temporaryChildId, setTemporaryChildId] = useState('');
  const [temporaryCreating, setTemporaryCreating] = useState(false);
  // 공유받은 아이(CAREGIVER)는 다시 공유할 수 없어요. 내가 등록한 아이만 골라요.
  const myChildren = childList.filter((c) => c.role === 'OWNER');
  const [selected, setSelected] = useState([]);
  const [invite, setInvite] = useState(null); // 방금 만든 초대 { invite_id, invite_url, pin, expires_at, children, qr }
  const [pending, setPending] = useState([]);
  const [caregivers, setCaregivers] = useState([]);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  // 처음에는 모든 아이를 골라 둬요 (보통 한 가족의 아이를 함께 보니까요).
  useEffect(() => {
    setSelected((prev) => (prev.length ? prev : myChildren.map((c) => c.id)));
  }, [myChildren.length]);

  const reload = useCallback(async () => {
    try {
      const [p, c] = await Promise.all([fetchPendingInvites(), fetchCaregivers()]);
      setPending(p);
      setCaregivers(c);
    } catch (e) {
      setError(e.message);
    }
  }, []);
  useEffect(() => { reload(); }, [reload]);

  const run = async (job) => {
    if (busy) return;
    setBusy(true);
    setError('');
    setMessage('');
    try {
      await job();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  // 링크가 있으면 '링크 바꾸기': 이전 링크·PIN을 취소하고 새로 받아요(만료됐어도). 없으면 새로 만들어요.
  const makeInvite = () => run(async () => {
    const created = invite ? await reissueInvite(invite.invite_id, selected) : await createInvite(selected);
    const qr = await QRCode.toDataURL(created.invite_url, { width: 240, margin: 4 });
    setInvite({ ...created, qr });
    if (invite) setMessage('새 링크와 PIN으로 바꿨어요. 이전 링크와 PIN은 이제 쓸 수 없어요.');
    await reload();
  });

  const cancelInvite = (inviteId) => run(async () => {
    await revokeInvite(inviteId);
    if (invite?.invite_id === inviteId) setInvite(null);
    setMessage('초대를 취소했어요. 그 링크로는 이제 수락할 수 없어요.');
    await reload();
  });

  const copy = async (text, what) => {
    setMessage((await copyText(text)) ? `${what}를 복사했어요.` : `${what}를 직접 복사해 주세요.`);
  };

  const full = caregivers.length >= MAX_CAREGIVERS;
  const timeLeft = useTimeLeft(invite?.expires_at);

  return (
    <AppShell tab="home" onTab={onTab} header={<Header title="복약 일정 공유" onBack={() => back('home')} />}>
      <Body className="gap-5">
        <section className="rounded-2xl bg-brand-soft p-5">
          <Users size={30} className="mb-3 text-brand" aria-hidden />
          <h2 className="text-18 font-bold text-brand">함께 돌보는 보호자</h2>
          <p className="mt-2 text-14 text-muted">아이를 함께 돌보는 사람에게 필요한 정보를 공유해 보세요.</p>
        </section>

        <section className="grid gap-3 sm:grid-cols-2">
          <div className="rounded-2xl border border-line bg-surface p-5">
            <span className="text-24" aria-hidden>👨‍👩‍👧</span>
            <h2 className="mt-2 text-17 font-bold text-brand">부보호자</h2>
            <p className="mt-1 text-13 text-muted">부모님, 조부모님 등</p>
            <p className="mt-3 text-14">로그인 후 복약 일정과 기록을 함께 관리해요.</p>
            <p className="mt-3 text-13 font-semibold text-brand">초대 링크 + 인증 PIN</p>
          </div>
          <div className="rounded-2xl border border-line bg-surface p-5">
            <span className="text-24" aria-hidden>📋</span>
            <h2 className="mt-2 text-17 font-bold text-brand">복약 돌보미</h2>
            <p className="mt-1 text-13 text-muted">돌봄 선생님, 베이비시터 등</p>
            <p className="mt-3 text-14">공유 링크로 그날의 복약 정보를 확인하고, 먹인 기록을 남길 수 있어요.</p>
            <p className="mt-3 text-13 font-semibold text-brand">복약 정보 공유 링크</p>
          </div>
        </section>

        {myChildren.length === 0 ? (
          <p className="rounded-2xl border border-line bg-surface px-5 py-8 text-center text-15 text-muted">
            공유할 아이가 없어요. 내가 등록한 아이만 공유할 수 있어요.
          </p>
        ) : (
          <section className={card}>
            <h2 className="text-17 font-bold">부보호자 초대</h2>
            <div className="flex flex-col gap-2">
              <p className="text-14 font-semibold">보여 줄 아이</p>
              <ChildPicker items={myChildren} selected={selected} onChange={setSelected} label="보여 줄 아이 고르기" />
            </div>

            <Button onClick={makeInvite} disabled={busy || selected.length === 0 || full}>
              {busy ? '만드는 중...' : invite ? '링크·PIN 바꾸기' : '초대 링크 만들기'}
            </Button>
            {invite && <p className="text-13 text-muted">바꾸면 이전 링크와 PIN은 바로 쓸 수 없어요.</p>}
            {full && <p className="text-14 text-muted">부보호자는 {MAX_CAREGIVERS}명까지 연결할 수 있어요. 새로 초대하려면 먼저 연결을 해제해 주세요.</p>}

            {invite && !timeLeft && (
              <p role="status" className="rounded-xl bg-paper p-4 text-14 text-muted">
                10분이 지나 이 링크와 PIN은 만료됐어요. <b className="text-ink">링크·PIN 바꾸기</b>를 눌러 새로 받아 주세요.
              </p>
            )}

            {invite && timeLeft && (
              <div className="flex flex-col gap-4 border-t border-line pt-4">
                <p className="text-14 text-muted">
                  {namesOf(invite.children)} · <span className="font-semibold text-brand" aria-live="off">{timeLeft}</span> 남음 (10분, 1번만)
                </p>

                <input readOnly value={invite.invite_url} aria-label="초대 링크" className="w-full rounded-lg border border-line bg-paper p-3 text-14" />
                <Button onClick={() => copy(invite.invite_url, '초대 링크')}>
                  <Copy size={18} aria-hidden /> 초대 링크 복사하기
                </Button>

                <div className="flex flex-col items-center gap-2 rounded-xl bg-brand-soft p-4 text-center">
                  <p className="flex items-center gap-1.5 text-14 font-semibold text-brand">
                    <KeyRound size={16} aria-hidden /> 인증 PIN
                  </p>
                  <p className="font-mono text-32 font-bold tracking-[0.3em] text-brand" aria-label={`인증 PIN ${invite.pin.split('').join(' ')}`}>
                    {invite.pin}
                  </p>
                  <p className="text-13 text-muted">
                    PIN은 링크와 따로 (전화·문자로) 알려 주세요. 이 화면을 벗어나면 다시 볼 수 없어요.
                  </p>
                  <button type="button" className="min-h-11 text-14 font-semibold text-brand underline" onClick={() => copy(invite.pin, 'PIN')}>
                    PIN 복사하기
                  </button>
                </div>

                <div className="flex flex-col items-center gap-3">
                  <img src={invite.qr} alt="초대 QR코드 (PIN은 들어 있지 않아요)" width="200" height="200" />
                  <a href={invite.qr} download="pillymate-invite.png" className="w-full rounded-xl border border-brand/30 p-3 text-center font-semibold text-brand">
                    QR코드 저장하기
                  </a>
                </div>

                <Button variant="secondary" onClick={() => cancelInvite(invite.invite_id)} disabled={busy}>
                  이 초대 취소
                </Button>
              </div>
            )}
          </section>
        )}

        {(message || error) && (
          <p role={error ? 'alert' : 'status'} className={`text-14 ${error ? 'text-danger' : 'text-brand'}`}>{error || message}</p>
        )}

        {pending.filter((p) => p.invite_id !== invite?.invite_id).length > 0 && (
          <section className={card}>
            <h2 className="text-17 font-bold">아직 수락되지 않은 초대</h2>
            {pending.filter((p) => p.invite_id !== invite?.invite_id).map((p) => (
              <div key={p.invite_id} className="flex items-center gap-3 border-t border-line pt-3">
                <div className="min-w-0 flex-1">
                  <p className="text-15 font-semibold">{namesOf(p.children)}</p>
                  <p className="text-13 text-muted">{formatTime(p.expires_at)}까지</p>
                </div>
                <button type="button" className="min-h-11 text-14 text-danger" onClick={() => cancelInvite(p.invite_id)} disabled={busy}>
                  취소
                </button>
              </div>
            ))}
          </section>
        )}

        <section className={card}>
          <div className="flex items-center justify-between">
            <h2 className="text-17 font-bold">연결된 부보호자</h2>
            <span className="text-14 text-muted">{caregivers.length}/{MAX_CAREGIVERS}명</span>
          </div>
          {caregivers.length === 0 && <p className="py-3 text-center text-14 text-muted">연결된 부보호자가 없어요.</p>}
          {caregivers.map((person) => (
            <CaregiverRow key={person.guardian_id} person={person} myChildren={myChildren} busy={busy} run={run} reload={reload} setMessage={setMessage} />
          ))}
        </section>
        {myChildren.length > 0 && (
          <section className={card}>
            <h2 className="text-17 font-bold text-brand">
              복약 돌보미
            </h2>

            {temporaryCreating ? (
              <>
                <Button
                  variant="secondary"
                  onClick={() => setTemporaryCreating(false)}
                >
                  관리 화면으로 돌아가기
                </Button>
                <TemporaryShareCreate
                  children={myChildren}
                  records={records}
                />
              </>
            ) : (
              <>
                <label className="text-14 font-semibold">
                  공유할 아이
                  <select
                    value={temporaryChildId || myChildren[0]?.id || ''}
                    onChange={(e) => setTemporaryChildId(e.target.value)}
                    className="mt-2 min-h-11 w-full rounded-xl border border-line bg-surface p-3"
                  >
                    {myChildren.map((child) => (
                      <option key={child.id} value={child.id}>
                        {child.name}
                      </option>
                    ))}
                  </select>
                </label>

                <TemporaryShareManage
                  childName={myChildren.find(c => String(c.id) === String(temporaryChildId || myChildren[0]?.id))?.name}
                  childId={temporaryChildId || myChildren[0]?.id}
                  onCreate={() => setTemporaryCreating(true)}
                />
              </>
            )}
          </section>
        )}
      </Body>
    </AppShell>
  );
}

/** 부보호자 한 명 — 보여 주는 아이, 아이 바꾸기, 연결 해제(한 번 더 눌러 확인) */
function CaregiverRow({ person, myChildren, busy, run, reload, setMessage }) {
  const [editing, setEditing] = useState(false);
  const [picked, setPicked] = useState(person.children.map((c) => String(c.child_id)));
  const [confirmRemove, setConfirmRemove] = useState(false);

  const save = () => run(async () => {
    await setCaregiverChildren(person.guardian_id, picked);
    setEditing(false);
    setMessage(`${person.name} 님에게 보여 줄 아이를 바꿨어요.`);
    await reload();
  });
  const remove = () => run(async () => {
    await removeCaregiver(person.guardian_id);
    setMessage(`${person.name} 님과 연결을 해제했어요.`);
    await reload();
  });

  return (
    <div className="flex flex-col gap-3 border-t border-line pt-3">
      <div className="flex items-center gap-3">
        <UserRound size={22} className="text-brand" aria-hidden />
        <div className="min-w-0 flex-1">
          <p className="font-semibold">{person.name}</p>
          <p className="text-13 text-muted">{namesOf(person.children)}</p>
        </div>
        <button type="button" className="min-h-11 px-1 text-14 text-brand" aria-label={`${person.name} 님에게 보여 줄 아이 바꾸기`} aria-expanded={editing} onClick={() => setEditing((v) => !v)}>
          {editing ? '닫기' : '볼 아이 바꾸기'}
        </button>
        <button
          type="button"
          className="min-h-11 px-1 text-14 text-danger"
          aria-label={confirmRemove ? `${person.name} 님 연결 해제 확인` : `${person.name} 님 연결 해제`}
          onClick={() => (confirmRemove ? remove() : setConfirmRemove(true))}
          onBlur={() => setConfirmRemove(false)}
          disabled={busy}
        >
          {confirmRemove ? '한 번 더 누르면 해제' : '연결 해제'}
        </button>
      </div>
      {editing && (
        <div className="flex flex-col gap-3 rounded-xl bg-paper p-3">
          <ChildPicker items={myChildren} selected={picked} onChange={setPicked} label={`${person.name} 님에게 보여 줄 아이`} />
          <Button className="h-11" onClick={save} disabled={busy || picked.length === 0}>저장</Button>
          {picked.length === 0 && <p className="text-13 text-muted">모두 빼려면 연결 해제를 눌러 주세요.</p>}
        </div>
      )}
    </div>
  );
}

// ================================================================== 링크를 받은 사람: 로그인 → PIN 입력 → 수락

/**
 * /invite#토큰 — 아이 목록 Provider 밖에서 그려요(로그인 전에 열면 목록 요청이 401이 되어 로그인 화면으로 튕기지 않게).
 * 로그인하지 않았으면 토큰을 이 탭에 저장해 두고 로그인 화면으로 가요. 로그인하면 이 화면으로 돌아와요(auth.jsx).
 */
export function InviteScreen() {
  const [token] = useState(readInviteToken);
  const loggedIn = hasValidToken();
  const [info, setInfo] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [pin, setPin] = useState('');
  const [error, setError] = useState('');
  // 이 링크로는 더 할 수 없는 상태 (PIN 5번 틀림·만료, 이미 공유받음·5명 초과, 내 링크). 입력을 막고 나가기 버튼을 보여요.
  const [finished, setFinished] = useState(false);
  const [saving, setSaving] = useState(false);
  const [done, setDone] = useState(null);

  // 이 화면에서 다른 초대 링크를 열면 주소의 '#' 뒤만 바뀌어 화면이 새로 그려지지 않아요. 새로 불러와 새 토큰을 읽어요.
  useEffect(() => {
    const onHash = () => window.location.hash && window.location.reload();
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  useEffect(() => {
    if (!token) {
      setLoadError('초대 링크를 찾을 수 없어요. 보호자에게 링크를 다시 받아 주세요.');
      return undefined;
    }
    if (!loggedIn) return undefined;
    let alive = true;
    previewInvite(token)
      .then((data) => alive && setInfo(data))
      .catch((e) => {
        if (!alive) return;
        if (e.status === 401) window.location.replace('/login?reason=expired');
        else {
          if (e.status === 404 || e.status === 410) clearPendingInvite();
          setLoadError(e.message);
        }
      });
    return () => { alive = false; };
  }, [token, loggedIn]);

  const submit = async () => {
    if (saving || pin.length !== 6) return;
    setSaving(true);
    setError('');
    try {
      const result = await acceptInvite(token, pin);
      clearPendingInvite();
      setDone(result);
    } catch (e) {
      if (e.status === 401) {
        window.location.replace('/login?reason=expired');
        return;
      }
      setError(e.message);
      setPin('');
      // PIN이 틀린 400만 다시 넣어 볼 수 있어요. 나머지(410 잠김·만료, 409 이미 공유받음·5명 초과, 400 내 링크)는
      // 다시 해도 같아서 저장해 둔 초대를 지워요. 남겨 두면 이 탭에서 로그인할 때마다 초대 화면으로 와요 (#130 리뷰).
      const wrongPin = e.status === 400 && e.message.startsWith('PIN');
      if (!wrongPin) {
        setFinished(true);
        clearPendingInvite();
      }
    } finally {
      setSaving(false);
    }
  };

  const shell = (content) => (
    <AppShell tab="home" onTab={() => {}} showTabs={false} showTopBar={false} header={<Header title="PillyMate 공유 초대" />}>
      <div className="flex min-w-0 flex-col gap-5 px-5 pb-10 pt-1 lg:px-0 lg:pt-4">{content}</div>
    </AppShell>
  );

  // 오류·잠김 화면에도 앱으로 돌아갈 길이 있어야 해요. 이 화면은 탭·위 막대가 없어서 버튼으로 둬요 (#130 리뷰).
  const leave = () => {
    clearPendingInvite();
    window.location.replace(loggedIn ? '/children' : '/login');
  };
  const leaveButton = (
    <Button variant="secondary" onClick={leave}>
      PillyMate로 가기
    </Button>
  );

  const banner = (Icon, title, sub) => (
    <section className="flex flex-col items-center gap-3 rounded-2xl bg-brand-soft p-7 text-center">
      <Icon size={44} className="text-brand" aria-hidden />
      <h2 className="text-22 font-bold text-brand">{title}</h2>
      {sub && <p className="text-15 text-muted">{sub}</p>}
    </section>
  );

  // 원래 초대 화면(목업)에 있던 '함께할 수 있는 기능' 안내 — 아이 이름 없이 무엇을 하게 되는지만 보여 줘요.
  const features = (
    <section className={card}>
      <h2 className="text-17 font-bold">함께할 수 있는 기능</h2>
      {['아이의 복약 일정 확인', '약별 복약 완료 체크', '복약 기록 공유'].map((item) => (
        <div key={item} className="flex items-center gap-3">
          <CheckCircle size={20} className="text-brand" aria-hidden />
          <span className="text-15">{item}</span>
        </div>
      ))}
    </section>
  );

  if (loadError) {
    return shell(
      <>
        <p role="alert" className="rounded-2xl border border-line bg-surface px-5 py-8 text-center text-15 text-muted">{loadError}</p>
        {leaveButton}
      </>,
    );
  }

  if (done) {
    return shell(
      <>
        {banner(CheckCircle, '초대 수락 완료!', `${done.inviter_name} 님이 공유한 ${namesOf(done.children)}의 복약 일정을 함께 볼 수 있어요.`)}
        <Button onClick={() => window.location.replace('/children')}>복약 일정 보러 가기</Button>
      </>,
    );
  }

  if (!loggedIn) {
    return shell(
      <>
        {banner(Mail, '공동 양육자로 초대받았어요!', '아이의 복약 일정을 함께 관리해 보세요.')}
        {features}
        <Button onClick={() => window.location.assign('/login')}>로그인하고 초대 수락하기</Button>
        <p className="text-center text-14 text-muted">계정이 없으면 로그인 화면에서 회원가입할 수 있어요. 로그인하면 이 화면으로 돌아와요.</p>
      </>,
    );
  }

  if (!info) return shell(<p role="status" className="py-10 text-center text-15 text-muted">초대 내용을 불러오고 있어요.</p>);

  return shell(
    <>
      {/* 아이 이름은 PIN까지 맞혀 수락한 뒤에만 보여 줘요 (링크만 가진 사람에게 보이지 않게). 여기서는 보낸 사람만. */}
      {banner(Mail, '공동 양육자로 초대받았어요!', `${info.inviter_name} 님이 보낸 초대예요. 아이의 복약 일정을 함께 관리해 보세요.`)}
      {features}

      <section className={card}>
        <label htmlFor="invite-pin" className="text-17 font-bold">인증 PIN 6자리</label>
        <p className="text-14 text-muted">초대한 보호자에게 따로 받은 숫자 6자리를 넣어 주세요.</p>
        <input
          id="invite-pin"
          inputMode="numeric"
          autoComplete="one-time-code"
          maxLength={6}
          value={pin}
          disabled={finished}
          onChange={(e) => setPin(e.target.value.replace(/\D/g, '').slice(0, 6))}
          onKeyDown={(e) => e.key === 'Enter' && submit()}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? 'invite-pin-error' : undefined}
          className="h-14 w-full rounded-lg border border-line bg-paper text-center font-mono text-24 tracking-[0.4em]"
          placeholder="000000"
        />
        {error && <p id="invite-pin-error" role="alert" className="text-14 text-danger">{error}</p>}
      </section>

      {finished ? (
        leaveButton
      ) : (
        <Button onClick={submit} disabled={saving || pin.length !== 6}>
          {saving ? '확인 중...' : '초대 수락하기'}
        </Button>
      )}
      <p className="text-center text-13 text-muted">{formatTime(info.expires_at)}까지 쓸 수 있는 1회용 초대예요.</p>
    </>,
  );
}
