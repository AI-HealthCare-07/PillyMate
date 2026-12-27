import { useEffect, useRef, useState } from 'react';
import { TOKEN_KEY, clearToken, hasValidToken } from '../api/authSession.js';
import { INVITE_PAGE_PATH, hasPendingInvite } from '../api/childShares.js';
import { clearPrescriptionDraft } from './fe2Draft.js';
import { LoginIntro } from '../components/auth/LoginIntro.jsx';
import { Button } from '../components/ui/Button.jsx';
import { Field } from '../components/ui/Field.jsx';
import { DateField } from '../components/ui/DateField.jsx';
import { Logo } from '../components/ui/misc.jsx';
import { parseBirth } from '../state/selectedChild.jsx';
import { AppShell, Header } from '../components/ui/layout.jsx';
import { BACKUP_RETENTION_NOTICE, LEGAL_REVIEW_NOTICE, SIGNUP_PRIVACY_VERSION, SIGNUP_TERMS_VERSION } from '../data/privacy.js';
import { requestSignupCode, verifySignupCode } from '../api/signupVerification.js';

// 서버와 같이 영문·숫자·기호만 받아요(app/dtos/auth.py).
const EMAIL_PATTERN = /^[!-?A-~]+@[!-?A-~]+\.[!-?A-~]+$/;
// 서버가 인증 토큰을 거절할 때 주는 문구(app/services/signup_verification.py) — 이때만 인증 단계로 돌려보내요.
const VERIFICATION_REQUIRED_MESSAGE = '이메일 인증을 다시 해 주세요.';

const API_URL = '/api/v1/auth';

const startKakao = () => window.location.assign(`${API_URL}/kakao/start`);

/** 오늘 날짜 'YYYY-MM-DD'(기기 시간 기준) — 생년월일 달력의 마지막 날 */
function todayText() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

/** S-01 로그인 및 회원가입 */
export function LoginScreen({ go }) {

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
          sessionStorage.setItem(TOKEN_KEY, data.access_token);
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

      const passwordPattern =
        /^(?=.*[A-Z])(?=.*[a-z])(?=.*[0-9])(?=.*[^a-zA-Z0-9]).{8,}$/;

      const phonePattern =
        /^(010-\d{4}-\d{4}|010\d{8}|\+8210\d{8})$/;

      if (email.trim().length > 40) {
        return '이메일은 40자 이하로 입력해 주세요.';
      }

      if (!passwordPattern.test(password)) {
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

  // 4. 로그인 / 회원가입 화면 전환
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
        setMessage('회원가입이 완료되었습니다. 로그인해 주세요.');
      } else {
        if (!data.access_token) {
          throw new Error('로그인 토큰을 받지 못했습니다.');
        }

        sessionStorage.setItem(TOKEN_KEY, data.access_token);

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

      sessionStorage.setItem(TOKEN_KEY, data.access_token);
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

  // 6. 모바일 / 데스크톱 버튼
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
          form="auth-form"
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


        {!kakaoMode && (
          <>
        <div className="flex items-center gap-3 py-2">
          <div className="h-px flex-1 bg-gray-200" />
          <span className="text-14 text-muted">또는</span>
          <div className="h-px flex-1 bg-gray-200" />
        </div>

        <button
          type="button"
          disabled={loading || verifyBusy}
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
          {isSignup ? '카카오로 시작하기' : '카카오 로그인'}
        </button>

          </>
        )}

        {kakaoMode && (
          <Button
            type="button"
            variant="secondary"
            className="w-full"
            disabled={loading || verifyBusy}
            onClick={() => window.location.replace('/login')}
          >
            카카오 인증 취소
          </Button>
        )}

        {!isSignup && !kakaoMode && (
          <Button
            type="button"
            variant="secondary"
            className="w-full"
            disabled={loading}
            onClick={changeMode}
          >
            처음이에요, 가입할게요
          </Button>
        )}

        {!isSignup && !kakaoMode && (import.meta.env.DEV || import.meta.env.VITE_DEMO_LOGIN === 'true') && (
          <Button type="button" variant="secondary" className="w-full" disabled={loading} onClick={handleDemoLogin}>
            데모로 둘러보기
          </Button>
        )}
      </>
    );
  }

  const actions = {
    mobile: renderButtons(),
    desktop: null,
  };



  // 카카오 인증 결과 및 가입 방식 선택
  if (kakaoChecking || kakaoMode === 'choose') {
    return (
      <AppShell showTabs={false} showTopBar={false}>
        <div className="mx-auto flex w-full max-w-md flex-col gap-5 px-5 py-12">
          <Logo size={28} />

          {kakaoChecking ? (
            <p className="text-16">카카오 인증을 확인하고 있어요...</p>
          ) : (
            <>
              <h1 className="text-28 font-bold">
                카카오 인증이 완료되었어요!
              </h1>

              <p className="text-16 text-muted">
                기존 PillyMate 계정이 있으신가요?
              </p>

              <Button
                type="button"
                className="w-full"
                onClick={() => {
                  setError('');
                  setMessage('기존 이메일과 비밀번호를 입력해 주세요.');
                  setKakaoMode('link');
                  setIsSignup(false);
                }}
              >
                기존 계정 연결하기
              </Button>

              <button
                type="button"
                className="w-full rounded-xl px-4 py-3 font-semibold"
                style={{ backgroundColor: '#FEE500', color: '#191919' }}
                onClick={() => {
                  setError('');
                  setKakaoMode('signup');
                  setShowConsent(true);
                }}
              >
                새로운 회원으로 가입하기
              </button>

              <Button
                type="button"
                variant="secondary"
                className="w-full"
                onClick={() => window.location.replace('/login')}
              >
                로그인 화면으로 돌아가기
              </Button>
            </>
          )}
        </div>
      </AppShell>
    );
  }

  // 회원가입 전 필수 약관 동의 화면
  if (showConsent) {
    return (
      <AppShell
        showTabs={false}
        showTopBar={false}
        header={
          <Header
            title=""
            onBack={() => {
              setShowConsent(false);
              if (kakaoMode === 'signup') setKakaoMode('choose');
              setTermsAgreed(false);
              setPrivacyAgreed(false);
            }}
          />
        }
      >
        <div className="flex flex-1 flex-col gap-6 px-5 pb-10 pt-2 lg:px-0 lg:pb-14 lg:pt-4">
          <Logo size={28} />

          <div className="flex flex-col gap-2">
            <h1 className="text-28 font-bold">
              서비스 이용 동의
            </h1>

            <p className="text-15 text-muted">
              PillyMate를 이용하기 위해 필수 약관에 동의해 주세요.
            </p>
          </div>

          <label className="flex min-h-14 cursor-pointer items-center gap-3 rounded-xl border border-brand/30 bg-brand-soft px-4 py-3">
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

          <div className="flex flex-col gap-4 rounded-xl border border-line bg-surface p-4">
            <label className="flex min-h-11 cursor-pointer items-center gap-3">
              <input
                type="checkbox"
                className="size-5 shrink-0 accent-brand"
                checked={termsAgreed}
                onChange={e => setTermsAgreed(e.target.checked)}
              />
              <span className="text-15 font-medium">[필수] 서비스 이용약관 동의</span>
            </label>

            <details className="text-14 text-muted">
              <summary className="flex min-h-11 cursor-pointer items-center font-medium text-terra-ink">
                서비스 이용약관 안내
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

            <details className="text-14 text-muted">
              <summary className="flex min-h-11 cursor-pointer items-center font-medium text-terra-ink">
                개인정보 수집·이용 내용 보기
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

          <div className="flex flex-col gap-2">
            <Button
              type="button"
              className="w-full"
              disabled={!allAgreed}
              onClick={continueSignup}
            >
              동의하고 계속하기
            </Button>

            <Button
              type="button"
              variant="secondary"
              className="w-full"
              onClick={() => {
                setShowConsent(false);
                setKakaoMode('');
                setTermsAgreed(false);
                setPrivacyAgreed(false);
              }}
            >
              로그인으로 돌아가기
            </Button>
          </div>
        </div>
      </AppShell>
    );
  }

  // 7. 화면 표시
  return (
    <AppShell
      showTabs={false}
      showTopBar={false}
      actions={actions}
      width="wide"
      header={isSignup ? <Header title="" onBack={changeMode} /> : undefined}
    >
      <div className="flex flex-1 flex-col lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(0,440px)] lg:items-start lg:gap-16 lg:py-12 xl:gap-24">
        <section className={`flex flex-col px-5 ${isSignup ? 'gap-8 pt-10' : 'gap-4 pt-6'} lg:sticky lg:top-12 lg:min-h-[min(640px,calc(100dvh-96px))] lg:justify-between lg:rounded-2xl lg:bg-brand-soft lg:p-12`}>
          <Logo size={36} />

          <div className="flex flex-col gap-3 lg:max-w-[440px] lg:gap-4">
            {isSignup ? (
              <>
                <h1 className="text-28 font-bold lg:text-32 lg:text-brand">
                  회원가입
                </h1>

                <p className="text-15 text-muted lg:text-16 lg:text-ok">
                  PillyMate와 함께 아이의 복약을 관리해 보세요.
                </p>
              </>
            ) : (
              <LoginIntro />
            )}
          </div>
        </section>

        <form
          id="auth-form"
          noValidate
          className={`flex flex-1 flex-col gap-8 px-5 ${isSignup ? 'pb-8 pt-8' : 'pb-2 pt-6'} lg:self-center lg:px-0 lg:py-12`}
          onSubmit={handleSubmit}
        >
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
                        onClick={changeVerifiedEmail}
                      >
                        이메일 바꾸기
                      </Button>
                    ) : (
                      <Button
                        type="button"
                        variant="secondary"
                        disabled={loading || verifyBusy || resendSeconds > 0}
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
                helper={
                  isSignup
                    ? '8자 이상, 대문자·소문자·숫자·특수문자를 포함해 주세요.'
                    : '8자 이상 입력해 주세요.'
                }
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

                <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 sm:items-start sm:gap-3">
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

          <div className="hidden flex-col gap-2 lg:flex">
            {renderButtons()}
          </div>
        </form>
      </div>
    </AppShell>
  );
}
