import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate, useNavigationType } from 'react-router-dom';
import { ChevronDown, ChevronLeft, ChevronRight, Link2, LoaderCircle, UserPlus } from 'lucide-react';
import { clearToken, hasValidToken, saveToken } from '../api/authSession.js';
import { INVITE_PAGE_PATH, hasPendingInvite } from '../api/childShares.js';
import { clearPrescriptionDraft } from './fe2Draft.js';
import { LoginIntro } from '../components/auth/LoginIntro.jsx';
import { PasswordResetForm } from '../components/auth/PasswordResetForm.jsx';
import { Button, IconButton } from '../components/ui/Button.jsx';
import { Field } from '../components/ui/Field.jsx';
import { DateField } from '../components/ui/DateField.jsx';
import { Logo } from '../components/ui/misc.jsx';
import { parseBirth } from '../state/selectedChild.jsx';
import { AppShell, Body, PageHero } from '../components/ui/layout.jsx';
import { BACKUP_RETENTION_NOTICE, LEGAL_REVIEW_NOTICE, SIGNUP_PRIVACY_VERSION, SIGNUP_TERMS_VERSION } from '../data/privacy.js';
import { EMAIL_PATTERN, PASSWORD_HELP, PASSWORD_PATTERN } from '../data/accountRules.js';
import { requestSignupCode, verifySignupCode } from '../api/signupVerification.js';

// 서버가 인증 토큰을 거절할 때 주는 문구(app/services/signup_verification.py) — 이때만 인증 단계로 돌려보내요.
const VERIFICATION_REQUIRED_MESSAGE = '이메일 인증을 다시 해 주세요.';

const API_URL = '/api/v1/auth';

const startKakao = () => window.location.assign(`${API_URL}/kakao/start`);

/** 오늘 날짜 'YYYY-MM-DD'(기기 시간 기준) — 생년월일 달력의 마지막 날 */
function todayText() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

const CARD = 'rounded-2xl border border-line bg-surface shadow-lift';
const NEXT_CARD = `${CARD} flex min-h-13 w-full items-center justify-center gap-2 !rounded-xl px-4 text-15 font-semibold text-brand hover:bg-paper disabled:text-muted`;
const CHOICE_CARD = `${CARD} flex w-full flex-col items-start gap-1.5 p-5 text-left hover:bg-paper`;

/** 로그인, 가입, 카카오 화면의 틀 — 가운데 큰 로고가 있는 올리브 머리와 폭 440px의 카드. onLogo가 있으면 로고를 눌러 첫 화면으로 가요. */
function AuthFrame({ onBack, onLogo, title, description, children }) {
  const logo = <Logo size={44} onDark />;
  return (
    <AppShell
      showTabs={false}
      showTopBar={false}
      heroLogo={false}
      hero={(
        <PageHero className="relative !min-h-[241px] items-center justify-center text-center lg:!min-h-[254px]">
          {onBack && <IconButton icon={ChevronLeft} label="뒤로" onClick={onBack} className="!absolute left-2.5 top-3 !text-on-brand hover:!bg-on-brand/10 lg:-left-2.5" />}
          {onLogo ? <button type="button" aria-label="PillyMate 첫 화면으로" onClick={onLogo} className="rounded-md py-1">{logo}</button> : logo}
          {title && <h1 className="break-keep text-22 font-bold">{title}</h1>}
          {description && <p className="-mt-2 text-15">{description}</p>}
        </PageHero>
      )}
    >
      <Body className="mx-auto w-full max-w-[480px] !gap-3 !pt-0 lg:max-w-[440px]">{children}</Body>
    </AppShell>
  );
}

/** S-01 로그인 및 회원가입. 처음 온 사람은 첫 화면(LoginIntro)부터 봐요. 주소는 모두 /login이에요. */
export function LoginScreen() {
  const navigate = useNavigate();
  const navigationType = useNavigationType();
  const location = useLocation();
  // 로그인이 풀렸거나, 카카오에서 돌아왔거나, 로그인해야 하는 화면, 초대에서 왔으면 첫 화면을 건너뛰어요.
  const [direct] = useState(() => {
    const params = new URLSearchParams(location.search);
    return params.has('reason') || params.has('kakao') || Boolean(location.state?.from) || hasPendingInvite();
  });
  const view = location.state?.view ?? (direct ? 'login' : 'start');

  // 1. 화면 상태 관리
  const [isSignup, setIsSignup] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const [kakaoMode, setKakaoMode] = useState('');
  const [kakaoChecking, setKakaoChecking] = useState(() => {
    const result = new URLSearchParams(window.location.search).get('kakao');
    return result === 'linked' || result === 'signup_required';
  });
  const kakaoChecked = useRef(false);

  useEffect(() => {
    if (kakaoChecked.current) return;
    kakaoChecked.current = true;

    const result = new URLSearchParams(window.location.search).get('kakao');

    if (!result) return;

    if (result === 'cancelled' || result === 'failed') {
      setError(result === 'cancelled'
        ? '카카오 로그인이 취소되었어요.'
        : '카카오 인증에 실패했어요. 다시 시도해 주세요.');
      return;
    }

    if (result !== 'linked' && result !== 'signup_required') return;

    async function exchangeKakao() {
      try {
        const response = await fetch(`${API_URL}/kakao/exchange`, {
          method: 'POST',
          credentials: 'include',
        });

        const data = await response.json();

        if (!response.ok) {
          throw new Error(typeof data.detail === 'string'
            ? data.detail
            : '카카오 인증을 다시 진행해 주세요.');
        }

        if (data.status === 'authenticated' && data.access_token) {
          saveToken(data.access_token);
          clearPrescriptionDraft();
          window.location.replace(hasPendingInvite() ? INVITE_PAGE_PATH : '/home');
        } else if (data.status === 'signup_required') {
          setKakaoMode('choose');
        } else {
          throw new Error('카카오 인증 결과를 확인할 수 없어요.');
        }
      } catch (err) {
        setError(err.message);
      } finally {
        setKakaoChecking(false);
      }
    }

    exchangeKakao();
  }, []);

  // 로그인이 만료돼 이 화면으로 온 경우(?reason=expired) 이유를 알려 줘요.
  const [message, setMessage] = useState(() => {
    // 이 화면에 왔는데 남아 있는 토큰이 만료된 것이면 지워요(다시 지워도 같은 결과라 두 번 실행돼도 괜찮아요).
    if (!hasValidToken()) clearToken();
    const reason = new URLSearchParams(window.location.search).get('reason');
    if (reason === 'withdrawn') return '회원 탈퇴가 완료됐어요. 계정과 아이 기록을 모두 지웠어요.';
    return reason === 'expired' ? '로그인이 만료됐어요. 다시 로그인해 주세요.' : '';
  });

  // 2. 입력값 관리
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [gender, setGender] = useState('');
  const [birthDate, setBirthDate] = useState('');
  const [phoneNumber, setPhoneNumber] = useState('');
  const [showConsent, setShowConsent] = useState(false);
  const [termsAgreed, setTermsAgreed] = useState(false);
  const [privacyAgreed, setPrivacyAgreed] = useState(false);
  const allAgreed = termsAgreed && privacyAgreed;

  // 이메일 인증 — 번호를 보낸 뒤(codeSent), 번호 확인이 끝나면 토큰(verificationToken)을 상태에만 둬요.
  const [codeSent, setCodeSent] = useState(false);
  const [code, setCode] = useState('');
  const [verificationToken, setVerificationToken] = useState('');
  const [resendSeconds, setResendSeconds] = useState(0);
  const [verifyBusy, setVerifyBusy] = useState(false);
  const [emailError, setEmailError] = useState('');
  const [emailNotice, setEmailNotice] = useState('');

  // 요청이 끝났을 때 '지금 입력칸 이메일'과 비교하려고 최신 값을 ref에도 둬요.
  const emailRef = useRef(email);
  emailRef.current = email;
  // Field는 ref를 받지 않아서, 칸을 감싼 div의 ref로 안의 input에 포커스를 줘요.
  const emailBoxRef = useRef(null);
  const codeBoxRef = useRef(null);
  const passwordBoxRef = useRef(null);
  const [focusRequest, setFocusRequest] = useState({ target: '', n: 0 });
  const requestFocus = target => setFocusRequest(r => ({ target, n: r.n + 1 }));
  useEffect(() => {
    const box = { email: emailBoxRef, code: codeBoxRef, password: passwordBoxRef }[focusRequest.target];
    box?.current?.querySelector('input')?.focus();
  }, [focusRequest]);

  // 다시 받기 대기 시간 — 1초마다 줄이고, 화면을 떠나거나 0이 되면 타이머를 지워요.
  useEffect(() => {
    if (resendSeconds <= 0) return undefined;
    const timer = setTimeout(() => setResendSeconds(s => s - 1), 1000);
    return () => clearTimeout(timer);
  }, [resendSeconds]);

  // 이메일 바꾸기 — 인증을 풀고 이메일 칸으로 돌아가요.
  function changeVerifiedEmail() {
    resetEmailVerification();
    requestFocus('email');
  }

  function resetEmailVerification() {
    setCodeSent(false);
    setCode('');
    setVerificationToken('');
    setResendSeconds(0);
    setEmailError('');
    setEmailNotice('');
  }

  // 이메일을 고치면 이전 주소로 보낸 번호·확인 상태를 버려요(다른 주소에 확인되지 않게).
  function handleEmailChange(value) {
    setEmail(value);
    if (emailError) setEmailError('');
    if (codeSent || verificationToken) resetEmailVerification();
  }

  async function handleSendCode() {
    if (verifyBusy || loading || resendSeconds > 0) return;
    setError('');
    setEmailError('');
    setEmailNotice('');
    const trimmed = email.trim();
    if (!EMAIL_PATTERN.test(trimmed)) {
      setEmailError('올바른 이메일을 입력해 주세요.');
      return;
    }
    if (trimmed.length > 40) {
      setEmailError('이메일은 40자 이하로 입력해 주세요.');
      return;
    }
    setVerifyBusy(true);
    try {
      const result = await requestSignupCode(trimmed);
      if (emailRef.current.trim() !== trimmed) return;
      setCodeSent(true);
      setCode('');
      setResendSeconds(result.resend_after_seconds ?? 60);
      setEmailNotice('인증번호를 보냈어요. 메일을 확인해 주세요.');
      requestFocus('code');
    } catch (err) {
      if (emailRef.current.trim() === trimmed) {
        setEmailError(err.message);
        requestFocus('email');
      }
    } finally {
      setVerifyBusy(false);
    }
  }

  async function handleVerifyCode() {
    if (verifyBusy || loading) return;
    setError('');
    setEmailError('');
    setEmailNotice('');
    if (!/^\d{6}$/.test(code)) {
      setEmailError('인증번호 6자리를 입력해 주세요.');
      return;
    }
    const trimmed = email.trim();
    setVerifyBusy(true);
    try {
      const result = await verifySignupCode(trimmed, code);
      if (emailRef.current.trim() !== trimmed) return;
      setVerificationToken(result.verification_token);
      setCodeSent(false);
      setCode('');
      setResendSeconds(0);
      requestFocus('password');
    } catch (err) {
      if (emailRef.current.trim() === trimmed) {
        setEmailError(err.message);
        requestFocus('code');
      }
    } finally {
      setVerifyBusy(false);
    }
  }

  // 생년월일 기준 만 나이 계산 — 없는 날짜(2월 30일 등)·입력 중인 값·오늘 이후 날짜는 null
  function calculateAge(value) {
    if (!value) return null;

    const today = new Date();
    const birthday = parseBirth(value);

    if (!birthday || birthday > today) {
      return null;
    }

    let age = today.getFullYear() - birthday.getFullYear();

    if (
      today.getMonth() < birthday.getMonth() ||
      (
        today.getMonth() === birthday.getMonth() &&
        today.getDate() < birthday.getDate()
      )
    ) {
      age -= 1;
    }

    return age;
  }

  const age = calculateAge(birthDate);


  // 3. 입력값 검증
  function validate() {
    if (!EMAIL_PATTERN.test(email.trim())) {
      return '올바른 이메일을 입력해 주세요.';
    }

    if (password.length < 8) {
      return '비밀번호는 8자 이상이어야 합니다.';
    }

    if (isSignup) {
      if (!allAgreed) {
        return '필수 약관에 동의해 주세요.';
      }

      if (!verificationToken) {
        return '이메일 인증을 먼저 해 주세요.';
      }

      const phonePattern =
        /^(010-\d{4}-\d{4}|010\d{8}|\+8210\d{8})$/;

      if (email.trim().length > 40) {
        return '이메일은 40자 이하로 입력해 주세요.';
      }

      if (!PASSWORD_PATTERN.test(password)) {
        return '비밀번호에 대문자, 소문자, 숫자, 특수문자를 포함해 주세요.';
      }

      if (!name.trim() || name.trim().length > 20) {
        return '이름을 1~20자로 입력해 주세요.';
      }

      if (!birthDate) {
        return '생년월일을 입력해 주세요.';
      }



      if (!/^\d{4}-\d{2}-\d{2}$/.test(birthDate)) {
        return '생년월일의 연도 4자리, 월, 일을 모두 입력해 주세요.';
      }

      if (!parseBirth(birthDate)) {
        return '없는 날짜예요. 생년월일의 연도·월·일을 다시 확인해 주세요.';
      }

      if (age === null) {
        return '오늘 이후 날짜는 생년월일로 입력할 수 없어요.';
      }

      if (age < 19) {
        return '만 19세 이상만 가입할 수 있어요.';
      }



      if (!phonePattern.test(phoneNumber.trim())) {
        return '올바른 휴대폰 번호를 입력해 주세요.';
      }
    }

    return '';
  }

  // 4. 첫 화면 / 로그인 / 회원가입 화면 전환
  function openView(next) {
    setError('');
    navigate('/login', { replace: next === view, state: { view: next } });
  }

  function openStart() {
    setMessage('');
    openView('start');
  }

  // 브라우저 뒤로 가기로 돌아오면 가입을 멈추고 그 화면(첫 화면이나 로그인)을 보여 줘요.
  useEffect(() => {
    if (navigationType !== 'POP') return;
    setShowConsent(false);
    setIsSignup(false);
    // 가입하며 적던 비밀번호, 동의, 이메일 인증이 로그인 칸에 남지 않게 비워요.
    setPassword('');
    setTermsAgreed(false);
    setPrivacyAgreed(false);
    resetEmailVerification();
    setKakaoMode(mode => (mode === 'signup' ? 'choose' : mode));
  }, [location.key, navigationType]);

  // 카카오 인증을 쓰지 않고 로그인 화면으로 가요. 카카오로 이어 적던 값이 남지 않게 새로 불러와요.
  function leaveKakao() {
    window.history.replaceState({ usr: { view: 'login' }, key: 'login', idx: 0 }, '', '/login');
    window.location.reload();
  }

  function changeMode() {
    setError('');
    setMessage('');
    setPassword('');
    setTermsAgreed(false);
    setPrivacyAgreed(false);
    resetEmailVerification();

    if (isSignup) {
      setIsSignup(false);
      setShowConsent(false);
      // 카카오 가입 중 뒤로 가면 가입 방식 선택 화면으로 (signup으로 남으면 로그인이 /kakao/signup으로 가요)
      if (kakaoMode === 'signup') setKakaoMode('choose');
    } else {
      setShowConsent(true);
    }
  }

  function continueSignup() {
    if (!allAgreed) return;
    setShowConsent(false);
    setIsSignup(true);
  }

  // 5. 로그인 및 회원가입 요청
  async function handleSubmit(event) {
    event.preventDefault();

    if (loading) return;

    setError('');
    setMessage('');

    const validationError = validate();

    if (validationError) {
      setError(validationError);
      return;
    }

    setLoading(true);

    const endpoint = kakaoMode === 'signup'
      ? 'kakao/signup'
      : kakaoMode === 'link'
        ? 'kakao/link'
        : isSignup ? 'signup' : 'login';

    const requestData = isSignup
      ? {
          email: email.trim(),
          password: password,
          name: name.trim(),
          gender: gender || null,
          birth_date: birthDate,
          phone_number: phoneNumber.trim(),
          email_verification_token: verificationToken,
          agreements: {
            terms_version: SIGNUP_TERMS_VERSION,
            privacy_version: SIGNUP_PRIVACY_VERSION,
          },
        }
      : {
          email: email.trim(),
          password: password,
        };

    try {
      // API 요청 후 응답 기다리기
      const response = await fetch(`${API_URL}/${endpoint}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify(requestData),
      });

      // 응답 데이터 읽기
      let data;

      try {
        data = await response.json();
      } catch {
        throw new Error('서버 응답을 확인할 수 없습니다.');
      }

      // 서버 오류 확인
      if (!response.ok) {
        const detail = data.detail;

        const errorMessage =
          typeof detail === 'string'
            ? detail
            : Array.isArray(detail)
              ? detail.map(item => item.msg).join(' / ')
              : '요청 처리에 실패했습니다.';

        // 인증 토큰이 거절되면(만료·이미 사용 등) 인증 단계로 돌려요. 비밀번호·나이 오류도 422라서 문구로만 판단해요.
        if (isSignup && detail === VERIFICATION_REQUIRED_MESSAGE) {
          resetEmailVerification();
          setEmailError(VERIFICATION_REQUIRED_MESSAGE);
          requestFocus('email');
          return;
        }

        throw new Error(errorMessage);
      }

      // 회원가입 또는 로그인 성공 처리
      if (isSignup && kakaoMode !== 'signup') {
        setIsSignup(false);
        setPassword('');
        setTermsAgreed(false);
        setPrivacyAgreed(false);
        resetEmailVerification();
        openView('login');
        setMessage('회원가입이 완료되었습니다. 로그인해 주세요.');
      } else {
        if (!data.access_token) {
          throw new Error('로그인 토큰을 받지 못했습니다.');
        }

        saveToken(data.access_token);

        // 이전 계정(또는 만료 전)의 화면 메모리 — 처방 올리기 사진·병명, 아이 목록, 기록 캐시 — 가
        // 새 계정에 보이지 않도록, 임시 데이터를 지우고 앱을 새로 불러와 홈으로 가요.
        clearPrescriptionDraft();
        // 부보호자 초대 링크를 열고 로그인하러 왔으면 초대 화면으로 돌아가요(토큰은 그 화면이 이 탭에 저장해 둠).
        window.location.replace(hasPendingInvite() ? INVITE_PAGE_PATH : '/home');
      }

    } catch (err) {
      setError(
        err instanceof TypeError
          ? '서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.'
          : err.message
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleDemoLogin() {
    if (loading) return;
    setError('');
    setMessage('');
    setLoading(true);

    try {
      const response = await fetch(`${API_URL}/demo-login`, { method: 'POST', credentials: 'include' });
      const data = await response.json().catch(() => null);
      if (!data) throw new Error('서버 응답을 확인할 수 없습니다.');
      if (!response.ok) {
        throw new Error(typeof data.detail === 'string' ? data.detail : '데모 로그인에 실패했어요.');
      }
      if (!data.access_token) throw new Error('로그인 토큰을 받지 못했습니다.');

      saveToken(data.access_token);
      clearPrescriptionDraft();
      // 공용 데모 계정이 다른 사람의 초대를 받지 않도록 항상 홈으로 가요.
      window.location.replace('/home');
    } catch (err) {
      setError(err instanceof TypeError
        ? '서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.'
        : err.message);
    } finally {
      setLoading(false);
    }
  }

  // 6. 카드 안의 버튼
  function renderButtons() {
    return (
      <>
        {kakaoMode === 'link' && (
          <p className="text-14 text-muted">
            연결하면 카카오 회원번호를 저장해서, 다음부터 카카오로 바로 로그인할 수 있어요.
          </p>
        )}
        <Button
          type="submit"
          className="w-full"
          disabled={loading}
        >
          {loading
            ? '처리 중...'
            : isSignup
              ? '회원가입'
              : kakaoMode === 'link'
                ? '카카오 계정 연결하기'
                : '로그인'}
        </Button>

        {!isSignup && (
          <button type="button" disabled={loading} onClick={() => { setMessage(''); openView('reset'); }} className="min-h-11 self-center rounded-md px-2 text-14 font-semibold text-brand hover:underline">
            비밀번호를 잊으셨나요?
          </button>
        )}


        {/* 회원가입에는 카카오 버튼을 두지 않아요. 카카오로 처음 온 사람은 로그인의 카카오 버튼에서 가입으로 이어져요. */}
        {!isSignup && !kakaoMode && (
          <>
            <div className="flex items-center gap-3 py-2">
              <div className="h-px flex-1 bg-line" />
              <span className="text-14 text-muted">또는</span>
              <div className="h-px flex-1 bg-line" />
            </div>
            <button
              type="button"
              disabled={loading}
              onClick={startKakao}
              className="flex min-h-12 w-full items-center justify-center gap-2 rounded-xl px-4 py-3 text-16 font-semibold disabled:opacity-50"
              style={{ backgroundColor: '#FEE500', color: '#191919' }}
            >
              <svg
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="currentColor"
                aria-hidden="true"
              >
                <path d="M12 3C5.9 3 1 6.8 1 11.5c0 3 2 5.6 5 7.1l-1 3.4c-.1.4.3.7.6.5l4.2-2.8c.7.1 1.5.2 2.2.2 6.1 0 11-3.8 11-8.4S18.1 3 12 3Z" />
              </svg>
              카카오 로그인
            </button>
            <p className="mt-2 flex flex-wrap items-center justify-center gap-x-1 text-14 text-muted">
              처음이신가요?
              <button type="button" disabled={loading} onClick={changeMode} className="min-h-11 rounded-md px-2 font-semibold text-brand hover:underline">회원가입</button>
            </p>
          </>
        )}

        {kakaoMode && (
          <Button
            type="button"
            variant="secondary"
            className="w-full"
            disabled={loading || verifyBusy}
            onClick={leaveKakao}
          >
            카카오 인증 취소
          </Button>
        )}
      </>
    );
  }

  // 카카오 인증 결과 및 가입 방식 선택
  if (kakaoChecking || kakaoMode === 'choose') {
    return kakaoChecking ? (
      <AuthFrame>
        <div role="status" className={`${CARD} flex flex-col items-center gap-5 px-5 py-14 text-16 font-medium`}>
          <LoaderCircle size={32} strokeWidth={2} className="text-brand motion-safe:animate-spin" aria-hidden />
          카카오 인증을 확인하고 있어요...
        </div>
      </AuthFrame>
    ) : (
      <AuthFrame title="카카오 인증이 완료되었어요!" description="기존 PillyMate 계정이 있으신가요?">
        <button
          type="button"
          className={CHOICE_CARD}
          onClick={() => {
            setError('');
            setMessage('기존 이메일과 비밀번호를 입력해 주세요.');
            setKakaoMode('link');
            setIsSignup(false);
            navigate('/login', { replace: true, state: { view: 'login' } });
          }}
        >
          <span className="mb-1 flex size-11 items-center justify-center rounded-pill bg-sunk text-brand" aria-hidden><Link2 size={22} /></span>
          <span className="text-18 font-bold">기존 계정 연결하기</span>
          <span className="text-15 text-muted">이메일로 가입한 적이 있어요. 연결하면 다음부터 카카오로 바로 로그인해요.</span>
        </button>
        <button
          type="button"
          className={CHOICE_CARD}
          onClick={() => {
            setError('');
            setKakaoMode('signup');
            setShowConsent(true);
          }}
        >
          <span className="mb-1 flex size-11 items-center justify-center rounded-pill bg-sunk text-brand" aria-hidden><UserPlus size={22} /></span>
          <span className="text-18 font-bold">새로운 회원으로 가입하기</span>
          <span className="text-15 text-muted">PillyMate가 처음이에요. 약관에 동의하고 정보를 입력해요.</span>
        </button>
        <button type="button" className={NEXT_CARD} onClick={leaveKakao}>로그인 화면으로 돌아가기</button>
      </AuthFrame>
    );
  }

  // 회원가입 전 필수 약관 동의 화면
  if (showConsent) {
    return (
      <AuthFrame
        onBack={() => {
          setShowConsent(false);
          if (kakaoMode === 'signup') setKakaoMode('choose');
          setTermsAgreed(false);
          setPrivacyAgreed(false);
        }}
      >
        <div className={`${CARD} flex flex-col gap-5 p-5 lg:p-6`}>
          <div className="flex flex-col gap-1">
            <h1 className="text-22 font-bold text-brand">
              서비스 이용 동의
            </h1>

            <p className="text-15 text-muted">
              PillyMate를 이용하기 위해 필수 약관에 동의해 주세요.
            </p>
          </div>

          <label className="flex min-h-14 cursor-pointer items-center gap-3 rounded-xl border border-line px-4 py-3">
            <input
              type="checkbox"
              className="size-5 shrink-0 accent-brand"
              checked={allAgreed}
              onChange={e => {
                setTermsAgreed(e.target.checked);
                setPrivacyAgreed(e.target.checked);
              }}
            />
            <span className="text-16 font-bold text-brand">전체 동의하기</span>
          </label>

          <div className="flex flex-col gap-2 rounded-xl border border-line p-4">
            <label className="flex min-h-11 cursor-pointer items-center gap-3">
              <input
                type="checkbox"
                className="size-5 shrink-0 accent-brand"
                checked={termsAgreed}
                onChange={e => setTermsAgreed(e.target.checked)}
              />
              <span className="text-15 font-medium">[필수] 서비스 이용약관 동의</span>
            </label>

            <details className="group text-14 text-muted">
              <summary className="flex min-h-11 cursor-pointer list-none items-center gap-1 font-medium text-terra-ink [&::-webkit-details-marker]:hidden">
                서비스 이용약관 안내
                <ChevronDown size={16} className="shrink-0 transition-transform group-open:rotate-180" aria-hidden />
              </summary>
              <p className="mt-1 rounded-lg bg-paper p-3 leading-relaxed">
                PillyMate는 처방전과 복약 정보를 관리하는
                서비스입니다. 복약 가이드는 참고용이며
                의료진의 진료나 처방을 대신하지 않습니다.
              </p>
            </details>

            <label className="flex min-h-11 cursor-pointer items-center gap-3 border-t border-line pt-4">
              <input
                type="checkbox"
                className="size-5 shrink-0 accent-brand"
                checked={privacyAgreed}
                onChange={e => setPrivacyAgreed(e.target.checked)}
              />
              <span className="text-15 font-medium">[필수] 개인정보 수집·이용 동의</span>
            </label>

            <details className="group text-14 text-muted">
              <summary className="flex min-h-11 cursor-pointer list-none items-center gap-1 font-medium text-terra-ink [&::-webkit-details-marker]:hidden">
                개인정보 수집·이용 내용 보기
                <ChevronDown size={16} className="shrink-0 transition-transform group-open:rotate-180" aria-hidden />
              </summary>

              <div className="mt-1 flex flex-col gap-3 rounded-lg bg-paper p-3 leading-relaxed">
                <p>
                  수집 항목: 이메일, 비밀번호, 이름,
                  생년월일, 휴대폰 번호, 성별(선택),
                  카카오 회원번호(카카오 로그인 이용 시),
                  챗봇 대화(챗봇 이용 시)
                </p>
                <p>
                  이용 목적: 회원 식별, 연령 확인,
                  계정 관리, 챗봇 답변과 지난 대화 다시 보기
                </p>
                <p>
                  저장 위치: 호주 시드니의 AWS 서버
                </p>
                <p>
                  보유 기간: 회원 탈퇴 시까지
                  (법령상 보존 의무가 있는 경우 제외).
                  챗봇 대화는 30일 뒤 자동으로 지워요.
                  지운 정보도 {BACKUP_RETENTION_NOTICE}
                </p>
                <p>
                  동의를 거부할 수 있으나,
                  필수 정보 수집에 동의하지 않으면
                  회원가입이 제한됩니다.
                </p>
                <p className="text-12 text-faint">{LEGAL_REVIEW_NOTICE}</p>
              </div>
            </details>
          </div>

          <Button
            type="button"
            className="w-full"
            disabled={!allAgreed}
            onClick={continueSignup}
          >
            동의하고 계속하기
          </Button>
        </div>

        <button
          type="button"
          className={NEXT_CARD}
          onClick={() => {
            if (kakaoMode) {
              leaveKakao();
              return;
            }
            setShowConsent(false);
            setTermsAgreed(false);
            setPrivacyAgreed(false);
            openView('login');
          }}
        >
          로그인으로 돌아가기
        </button>
      </AuthFrame>
    );
  }

  if (view === 'start' && !isSignup && !kakaoMode) {
    return <LoginIntro onLogin={() => openView('login')} onSignup={changeMode} />;
  }

  // 비밀번호 다시 정하기. 카카오 계정을 연결하던 중이면 끝난 뒤 그 연결 화면으로 돌아가요.
  if (view === 'reset' && !isSignup) {
    return (
      <AuthFrame onBack={() => navigate('/login', { replace: true, state: { view: 'login' } })}>
        <PasswordResetForm
          initialEmail={email.trim()}
          className={CARD}
          onDone={(changedEmail) => {
            setEmail(changedEmail);
            setPassword('');
            setMessage('비밀번호를 바꿨어요. 새 비밀번호로 로그인해 주세요.');
            navigate('/login', { replace: true, state: { view: 'login' } });
          }}
        />
      </AuthFrame>
    );
  }

  // 7. 화면 표시
  const demo = !isSignup && !kakaoMode && (import.meta.env.DEV || import.meta.env.VITE_DEMO_LOGIN === 'true');
  return (
    <AuthFrame onBack={isSignup ? changeMode : undefined} onLogo={isSignup || kakaoMode ? undefined : openStart}>
        <form
          noValidate
          className={`${CARD} flex flex-col gap-6 p-5 lg:p-6`}
          onSubmit={handleSubmit}
        >
          <div className="flex flex-col gap-1">
            <h1 className="text-22 font-bold text-brand">{isSignup ? '회원가입' : kakaoMode === 'link' ? '카카오 계정 연결' : '로그인'}</h1>
            {isSignup && <p className="text-15 text-muted">PillyMate와 함께 아이의 복약을 관리해 보세요.</p>}
          </div>

          <div className="flex flex-col gap-5">

            <div className="flex flex-col gap-2">
              <div ref={emailBoxRef}>
                <Field
                  label="이메일"
                  type="email"
                  autoComplete="email"
                  placeholder="parent@example.com"
                  value={email}
                  error={isSignup ? emailError : ''}
                  disabled={loading || (isSignup && (!!verificationToken || verifyBusy))}
                  onChange={e => handleEmailChange(e.target.value)}
                  action={
                    !isSignup ? undefined : verificationToken ? (
                      <Button
                        type="button"
                        variant="secondary"
                        disabled={loading}
                        className="!px-3 !text-14 max-[359px]:!px-2 max-[359px]:!text-13"
                        onClick={changeVerifiedEmail}
                      >
                        이메일 바꾸기
                      </Button>
                    ) : (
                      <Button
                        type="button"
                        variant="secondary"
                        disabled={loading || verifyBusy || resendSeconds > 0}
                        className="!px-3 !text-14 max-[359px]:!px-2 max-[359px]:!text-13"
                        onClick={handleSendCode}
                      >
                        {!codeSent
                          ? '인증번호 받기'
                          : resendSeconds > 0
                            ? `다시 받기 (${resendSeconds}초)`
                            : '다시 받기'}
                      </Button>
                    )
                  }
                />
              </div>

              {isSignup && !verificationToken && codeSent && (
                <div ref={codeBoxRef}>
                  <Field
                    label="인증번호"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    placeholder="6자리 숫자"
                    maxLength={6}
                    value={code}
                    disabled={loading || verifyBusy}
                    onChange={e => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                    onKeyDown={e => {
                      // 가입 form 안이라 Enter가 가입 요청을 보내지 않게, 번호 확인만 해요.
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        handleVerifyCode();
                      }
                    }}
                    action={
                      <Button
                        type="button"
                        disabled={loading || verifyBusy}
                        onClick={handleVerifyCode}
                      >
                        확인
                      </Button>
                    }
                  />
                </div>
              )}

              {isSignup && (
                <p role="status" aria-live="polite" className="text-13 text-muted empty:sr-only">
                  {verificationToken ? '인증됨' : codeSent ? emailNotice : ''}
                </p>
              )}
            </div>

            <div ref={passwordBoxRef}>
              <Field
                label="비밀번호"
                type="password"
                autoComplete={
                  isSignup ? 'new-password' : 'current-password'
                }
                placeholder={isSignup ? '비밀번호' : '8자 이상 입력해 주세요.'}
                helper={isSignup ? PASSWORD_HELP : undefined}
                value={password}
                disabled={loading}
                onChange={e => setPassword(e.target.value)}
              />
            </div>

            {isSignup && (
              <div className="flex flex-col gap-5 border-t border-line pt-5">
                <Field
                  label="이름"
                  placeholder="이름을 입력해 주세요"
                  value={name}
                  maxLength={20}
                  disabled={loading}
                  onChange={e => setName(e.target.value)}
                />

                <fieldset className="flex flex-col">
                  <legend className="mb-2 text-14 font-semibold text-ink">
                    성별 <span className="font-normal text-muted">(선택)</span>
                  </legend>

                  <div className="flex gap-2">
                    <Button
                      variant={
                        gender === 'MALE' ? 'primary' : 'secondary'
                      }
                      className="flex-1"
                      disabled={loading}
                      aria-pressed={gender === 'MALE'}
                      onClick={() => setGender(g => (g === 'MALE' ? '' : 'MALE'))}
                    >
                      남성
                    </Button>

                    <Button
                      variant={
                        gender === 'FEMALE' ? 'primary' : 'secondary'
                      }
                      className="flex-1"
                      disabled={loading}
                      aria-pressed={gender === 'FEMALE'}
                      onClick={() => setGender(g => (g === 'FEMALE' ? '' : 'FEMALE'))}
                    >
                      여성
                    </Button>
                  </div>
                </fieldset>

                <div className="flex flex-col gap-5">
                  {/* 아이 추가 화면과 같은 날짜 칸(YYYY / MM / DD 직접 입력 + 달력). 보호자라 아이 나이 제한(2000년 이후·만 19세 미만)은 쓰지 않아요. */}
                  <fieldset disabled={loading} className="min-w-0">
                    <DateField
                      label="생년월일"
                      value={birthDate}
                      onChange={setBirthDate}
                      min="1900-01-01"
                      max={todayText()}
                    />
                  </fieldset>

                  <Field
                    label="휴대폰 번호"
                    type="tel"
                    autoComplete="tel"
                    placeholder="010-1234-5678"
                    value={phoneNumber}
                    disabled={loading}
                    onChange={e => setPhoneNumber(e.target.value)}
                  />
                </div>
              </div>
            )}

            {error && (
              <p role="alert" className="rounded-lg border border-danger/30 bg-danger-soft px-4 py-3 text-14 font-medium text-danger">
                {error}
              </p>
            )}

            {message && (
              <p role="status" className="rounded-lg bg-brand-soft px-4 py-3 text-14 font-medium text-brand">
                {message}
              </p>
            )}

          </div>

          <div className="flex flex-col gap-2">
            {renderButtons()}
          </div>
        </form>
        {demo && (
          <button type="button" className={NEXT_CARD} disabled={loading} onClick={handleDemoLogin}>
            데모로 둘러보기 <ChevronRight size={18} aria-hidden />
          </button>
        )}
    </AuthFrame>
  );
}
