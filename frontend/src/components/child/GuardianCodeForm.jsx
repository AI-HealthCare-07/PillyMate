import { useEffect, useState } from 'react';
import { Button } from '../ui/Button.jsx';
import { confirmGuardianCode, sendGuardianCode } from '../../api/childConsents.js';

const RESEND_SECONDS = 60; // 서버도 1분에 한 번만 다시 보내요(429)

/** 남은 초 → '9:48' */
const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;

/**
 * 만 14세 미만 아이 법정대리인 확인 — 가입 이메일로 받은 6자리 인증번호(OTP)를 넣어요(시행령 제17조의2).
 * 번호는 10분 동안 쓸 수 있고, 5번 틀리면 다시 받아야 해요. 서버 규칙은 app/services/child_consents.py.
 * justSent: 방금 서버가 번호를 보낸 상태(아이 등록 직후)면 true — '다시 받기'를 1분 뒤에 켜요.
 * onConfirmed(state): 맞는 번호를 넣으면 새 동의 상태로 불러요.
 */
export function GuardianCodeForm({ child, justSent = false, onConfirmed }) {
  const [code, setCode] = useState('');
  const [sentTo, setSentTo] = useState('');
  const [expiresAt, setExpiresAt] = useState(justSent ? Date.now() + 10 * 60 * 1000 : null);
  const [resendAt, setResendAt] = useState(justSent ? Date.now() + RESEND_SECONDS * 1000 : 0);
  const [now, setNow] = useState(Date.now());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const left = expiresAt ? Math.max(0, Math.ceil((expiresAt - now) / 1000)) : null;
  const resendWait = Math.max(0, Math.ceil((resendAt - now) / 1000));

  const resend = async () => {
    setBusy(true);
    setError('');
    try {
      const sent = await sendGuardianCode(child.id);
      setSentTo(sent.sent_to);
      setExpiresAt(new Date(sent.expires_at).getTime());
      setResendAt(Date.now() + RESEND_SECONDS * 1000);
      setCode('');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const submit = async (e) => {
    e.preventDefault();
    if (code.length !== 6) {
      setError('메일로 받은 6자리 숫자를 입력해 주세요.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      onConfirmed(await confirmGuardianCode(child.id, code));
    } catch (failure) {
      setError(failure.message);
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-3 rounded-xl border border-line bg-paper p-4">
      <p className="text-14 text-ink">
        {sentTo ? <><b>{sentTo}</b>로</> : '가입한 이메일로'} 보낸 <b>6자리 인증번호</b>를 입력해 주세요.
        만 14세 미만 아이는 법정대리인이 직접 동의했는지 확인해야 해요.
      </p>
      <div className="flex gap-2">
        <input
          value={code}
          onChange={(e) => { setCode(e.target.value.replace(/\D/g, '').slice(0, 6)); setError(''); }}
          inputMode="numeric"
          autoComplete="one-time-code"
          maxLength={6}
          aria-label="인증번호 6자리"
          placeholder="000000"
          className="h-12 min-w-0 flex-1 rounded-md border border-edge/50 bg-surface px-3.5 text-18 tracking-[0.3em] placeholder:text-faint focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand-soft"
        />
        <Button type="submit" disabled={busy || code.length !== 6}>확인</Button>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 text-13 text-muted">
        <span aria-live="polite">
          {left === null ? '메일이 오지 않았으면 다시 받아 주세요.' : left > 0 ? `${clock(left)} 남았어요` : '인증번호가 만료됐어요. 다시 받아 주세요.'}
        </span>
        <button
          type="button"
          disabled={busy || resendWait > 0}
          onClick={resend}
          className="min-h-11 rounded-md px-2 font-semibold text-terra-ink hover:bg-surface disabled:cursor-not-allowed disabled:text-faint"
        >
          {resendWait > 0 ? `다시 받기 (${resendWait}초)` : '인증번호 다시 받기'}
        </button>
      </div>
      {error && <p role="alert" className="rounded-lg border border-danger/30 bg-danger-soft px-3.5 py-3 text-14 font-medium text-danger">{error}</p>}
    </form>
  );
}
