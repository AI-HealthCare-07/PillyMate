import { useState } from 'react';
import { TOKEN_KEY, clearToken, hasValidToken } from '../api/authSession.js';
import { INVITE_PAGE_PATH, hasPendingInvite } from '../api/childShares.js';
import { clearPrescriptionDraft } from './fe2Draft.js';
import { Button } from '../components/ui/Button.jsx';
import { Field } from '../components/ui/Field.jsx';
import { DateField } from '../components/ui/DateField.jsx';
import { Logo } from '../components/ui/misc.jsx';
import { parseBirth } from '../state/selectedChild.jsx';
import { AppShell, Header } from '../components/ui/layout.jsx';
import { LEGAL_REVIEW_NOTICE } from '../data/privacy.js';

const API_URL = '/api/v1/auth';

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
    const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

    if (!emailPattern.test(email.trim())) {
      return '올바른 이메일을 입력해 주세요.';
    }

    if (password.length < 8) {
      return '비밀번호는 8자 이상이어야 합니다.';
    }

    if (isSignup) {
      if (!allAgreed) {
        return '필수 약관에 동의해 주세요.';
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

      if (age < 14) {
        return '가입 가능한 연령인지 확인해 주세요.';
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

    if (isSignup) {
      setIsSignup(false);
      setShowConsent(false);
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

    const endpoint = isSignup ? 'signup' : 'login';

    const requestData = isSignup
      ? {
          email: email.trim(),
          password: password,
          name: name.trim(),
          gender: gender || null,
          birth_date: birthDate,
          phone_number: phoneNumber.trim(),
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

        throw new Error(errorMessage);
      }

      // 회원가입 또는 로그인 성공 처리
      if (isSignup) {
        setIsSignup(false);
        setPassword('');
        setTermsAgreed(false);
        setPrivacyAgreed(false);
        setMessage('회원가입이 완료되었습니다. 로그인해 주세요.');
      } else {
        if (!data.access_token) {
          throw new Error('로그인 토큰을 받지 못했습니다.');
        }

        sessionStorage.setItem(TOKEN_KEY, data.access_token);

        // 이전 계정(또는 만료 전)의 화면 메모리 — 처방 올리기 사진·병명, 아이 목록, 기록 캐시 — 가
        // 새 계정에 보이지 않도록, 임시 데이터를 지우고 앱을 새로 불러와 아이 화면으로 가요.
        clearPrescriptionDraft();
        // 부보호자 초대 링크를 열고 로그인하러 왔으면 초대 화면으로 돌아가요(토큰은 그 화면이 이 탭에 저장해 둠).
        window.location.replace(hasPendingInvite() ? INVITE_PAGE_PATH : '/children');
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

  // 6. 모바일 / 데스크톱 버튼
  function renderButtons() {
    return (
      <>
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
              : '로그인'}
        </Button>

        {!isSignup && (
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
      </>
    );
  }

  const actions = {
    mobile: renderButtons(),
    desktop: null,
  };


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
                  생년월일, 휴대폰 번호, 성별(선택)
                </p>
                <p>
                  이용 목적: 회원 식별, 연령 확인,
                  계정 관리
                </p>
                <p>
                  보유 기간: 회원 탈퇴 시까지
                  (법령상 보존 의무가 있는 경우 제외)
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
        <section className="flex flex-col gap-8 px-5 pt-10 lg:sticky lg:top-12 lg:min-h-[min(640px,calc(100dvh-96px))] lg:justify-between lg:rounded-2xl lg:bg-brand-soft lg:p-12">
          <Logo size={28} />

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
              <>
                <h1 className="text-28 font-bold lg:text-32 lg:text-brand">
                  처방전 한 장이면<br />
                  아이 약 먹이는 법이<br />
                  정리돼요
                </h1>

                <p className="text-15 text-muted lg:text-16 lg:text-ok">
                  사진을 올리면 약 이름과 양을 읽고,
                  보호자가 확인한 내용으로 복약 가이드를 만들어요.
                </p>
              </>
            )}
          </div>
        </section>

        <form
          id="auth-form"
          noValidate
          className="flex flex-1 flex-col gap-8 px-5 pb-8 pt-8 lg:self-center lg:px-0 lg:py-12"
          onSubmit={handleSubmit}
        >
          <div className="flex flex-col gap-5">

            <div className="flex items-end gap-2">
              <div className="min-w-0 flex-1">
                <Field
                  label="이메일"
                  type="email"
                  autoComplete="email"
                  placeholder="parent@example.com"
                  value={email}
                  disabled={loading}
                  onChange={e => setEmail(e.target.value)}
                />
              </div>

              {isSignup && (
                <Button
                  type="button"
                  variant="secondary"
                  className="shrink-0"
                  disabled={loading}
                  onClick={() => {
                    setError('이메일 중복 확인 API 연동 준비 중입니다.');
                  }}
                >
                  중복 확인
                </Button>
              )}
            </div>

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
