import { useEffect, useRef, useState } from 'react';
import { requestResetCode, resetPassword, verifyResetCode } from '../../api/passwordReset.js';
import { EMAIL_PATTERN, PASSWORD_HELP, PASSWORD_PATTERN } from '../../data/accountRules.js';
import { Button } from '../ui/Button.jsx';
import { Field } from '../ui/Field.jsx';

const DESCRIPTION = {
  email: '가입한 이메일로 인증번호를 보내 드려요.',
  code: '메일로 받은 번호를 입력하고 확인을 눌러 주세요.',
  password: '새로 쓸 비밀번호를 입력해 주세요.',
};

/**
 * 비밀번호 다시 정하기 — 이메일(email) → 인증번호 확인(code) → 새 비밀번호(password) 순서로 한 단계씩 보여 줘요.
 * onDone(email): 바꾼 뒤 로그인 화면으로 돌아갈 때 그 이메일을 넘겨요.
 */
export function PasswordResetForm({ initialEmail = '', className = '', onDone }) {
  const [step, setStep] = useState('email');
  const [email, setEmail] = useState(initialEmail);
  const [code, setCode] = useState('');
  const [resetToken, setResetToken] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [resendSeconds, setResendSeconds] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const stepBoxRef = useRef(null);
  const target = email.trim();

  useEffect(() => {
    if (resendSeconds <= 0) return undefined;
    const timer = setTimeout(() => setResendSeconds(s => s - 1), 1000);
    return () => clearTimeout(timer);
  }, [resendSeconds]);

  // 단계가 바뀌면 바로 입력할 수 있게 그 단계의 첫 칸으로 옮겨요.
  useEffect(() => {
    if (step !== 'email') stepBoxRef.current?.querySelector('input')?.focus();
  }, [step]);

  function backToEmail() {
    setStep('email');
    setCode('');
    setResetToken('');
    setPassword('');
    setConfirm('');
    setResendSeconds(0);
    setError('');
    setNotice('');
  }

  async function run(problem, action) {
    if (busy) return;
    setNotice('');
    setError(problem);
    if (problem) return;
    setBusy(true);
    try {
      await action();
    } catch (err) {
      // 인증한 지 오래돼 토큰을 쓸 수 없으면 번호부터 다시 받아요.
      if (step === 'password' && err.status === 410) backToEmail();
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const sendCode = () => run(EMAIL_PATTERN.test(target) ? '' : '올바른 이메일을 입력해 주세요.', async () => {
    const result = await requestResetCode(target);
    setCode('');
    setResendSeconds(result?.resend_after_seconds ?? 60);
    setNotice('가입한 이메일이면 인증번호가 도착해요. 메일이 안 보이면 스팸함과 이메일 주소를 확인해 주세요.');
    setStep('code');
  });

  const checkCode = () => run(/^\d{6}$/.test(code) ? '' : '인증번호 6자리를 입력해 주세요.', async () => {
    const result = await verifyResetCode(target, code);
    setResetToken(result.reset_token);
    setStep('password');
  });

  function savePassword() {
    let problem = '';
    if (!PASSWORD_PATTERN.test(password)) problem = `비밀번호는 ${PASSWORD_HELP}`;
    else if (password !== confirm) problem = '새 비밀번호가 서로 달라요. 다시 확인해 주세요.';
    return run(problem, async () => {
      await resetPassword(target, resetToken, password);
      onDone(target);
    });
  }

  function handleSubmit(event) {
    event.preventDefault();
    ({ email: sendCode, code: checkCode, password: savePassword })[step]();
  }

  return (
    <form noValidate className={`${className} flex flex-col gap-6 p-5 lg:p-6`} onSubmit={handleSubmit}>
      <div className="flex flex-col gap-1">
        <h1 className="text-22 font-bold text-brand">비밀번호 다시 정하기</h1>
        <p className="text-15 text-muted">{DESCRIPTION[step]}</p>
      </div>

      <div className="flex flex-col gap-5">
        <Field
          label="이메일"
          type="email"
          autoComplete="email"
          placeholder="parent@example.com"
          helper={step === 'password' ? '인증됨' : undefined}
          value={email}
          disabled={busy || step !== 'email'}
          onChange={e => setEmail(e.target.value)}
          action={step === 'email' ? undefined : (
            <Button type="button" variant="secondary" disabled={busy} className="!px-3 !text-14" onClick={backToEmail}>이메일 바꾸기</Button>
          )}
        />

        {step === 'code' && (
          <div ref={stepBoxRef} className="flex flex-col gap-1">
            <Field
              label="인증번호"
              inputMode="numeric"
              autoComplete="one-time-code"
              placeholder="6자리 숫자"
              maxLength={6}
              value={code}
              disabled={busy}
              onChange={e => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
              action={<Button type="submit" disabled={busy}>확인</Button>}
            />
            <button
              type="button"
              disabled={busy || resendSeconds > 0}
              onClick={sendCode}
              className="min-h-11 self-start rounded-md text-14 font-semibold text-brand hover:underline disabled:text-muted disabled:no-underline"
            >
              {resendSeconds > 0 ? `인증번호 다시 받기 (${resendSeconds}초)` : '인증번호 다시 받기'}
            </button>
          </div>
        )}

        {step === 'password' && (
          <div ref={stepBoxRef} className="flex flex-col gap-5">
            <Field
              label="새 비밀번호"
              type="password"
              autoComplete="new-password"
              helper={PASSWORD_HELP}
              maxLength={64}
              value={password}
              disabled={busy}
              onChange={e => setPassword(e.target.value)}
            />
            <Field
              label="새 비밀번호 확인"
              type="password"
              autoComplete="new-password"
              maxLength={64}
              value={confirm}
              disabled={busy}
              onChange={e => setConfirm(e.target.value)}
            />
          </div>
        )}

        {error && (
          <p role="alert" className="rounded-lg border border-danger/30 bg-danger-soft px-4 py-3 text-14 font-medium text-danger">{error}</p>
        )}
        <p role="status" className="rounded-lg bg-brand-soft px-4 py-3 text-14 font-medium text-brand empty:sr-only">{notice}</p>
      </div>

      {step !== 'code' && (
        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? '처리 중...' : step === 'email' ? '인증번호 받기' : '비밀번호 바꾸기'}
        </Button>
      )}
    </form>
  );
}
