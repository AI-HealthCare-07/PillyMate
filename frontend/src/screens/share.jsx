import { useState } from 'react';
import {
  Copy, Share2, QrCode, Pill, Sunrise, Sun, Sunset,
  CheckCircle, Circle, Users, UserRound, Baby, Mail
} from 'lucide-react';
import QRCode from 'qrcode';
import { AppShell, Body, Header } from '../components/ui/layout.jsx';
import { Button } from '../components/ui/Button.jsx';

export function ShareScreen({ back, onTab }) {
  const [link, setLink] = useState('');
  const [qr, setQr] = useState('');
  const [message, setMessage] = useState('');
  const [loading, setLoading] = useState(false);
  const [caregivers, setCaregivers] = useState([]);

  async function createInvite() {
    if (loading) return;
    setLoading(true);
    try {
      const url = window.location.origin + '/share/demo?invite=preview';
      const image = await QRCode.toDataURL(url, {
        width: 240,
        margin: 4
      });
      setLink(url);
      setQr(image);
      setMessage('테스트용 초대 링크를 만들었어요.');
    } catch {
      setMessage('링크를 만들지 못했어요.');
    } finally {
      setLoading(false);
    }
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(link);
      setMessage('초대 링크를 복사했어요.');
    } catch {
      setMessage('주소를 직접 복사해 주세요.');
    }
  }

  return (
    <AppShell tab="home" onTab={onTab}
      header={<Header title="복약 일정 공유"
        onBack={() => back('home')} />}>
      <Body className="gap-5">

        <section className="rounded-2xl bg-brand-soft p-5">
          <Users size={30} className="mb-3 text-brand" />
          <h2 className="text-18 font-bold text-brand">
            아이의 복약 일정을 함께 관리해요
          </h2>
          <p className="mt-2 text-14 text-muted">
            가족과 돌봄 선생님을 초대해 보세요.
          </p>
        </section>

        <section className="flex items-center gap-3 rounded-xl border border-line bg-surface p-4">
          <div className="rounded-full bg-brand-soft p-3">
            <Baby size={24} className="text-brand" />
          </div>
          <div>
            <p className="text-17 font-bold">김지우</p>
            <p className="text-13 text-muted">공유할 아이 (예시)</p>
          </div>
        </section>

        <section className="flex flex-col gap-4 rounded-2xl border border-line bg-surface p-5">
          <h2 className="text-17 font-bold">부보호자 초대</h2>

          <Button onClick={createInvite} disabled={loading}>
            {loading ? '생성 중...' :
              link ? '초대 링크 다시 만들기' : '초대 링크 만들기'}
          </Button>

          {link && (
            <>
              <input readOnly value={link}
                aria-label="초대 링크"
                className="w-full rounded-lg border border-line bg-paper p-3 text-14" />

              <Button onClick={copyLink}>
                <Copy size={18} /> 초대 링크 복사하기
              </Button>

              <Button variant="secondary" onClick={() => {
                setLink('');
                setQr('');
                setMessage('테스트 초대 표시를 지웠어요.');
              }}>
                초대 취소
              </Button>
            </>
          )}

          {message && (
            <p role="status" className="text-14 text-brand">
              {message}
            </p>
          )}
        </section>

        {qr && (
          <section className="flex flex-col items-center gap-4 rounded-2xl border border-line bg-surface p-5">
            <h2 className="text-17 font-bold">
              QR코드로 초대하기
            </h2>

            <img src={qr} alt="테스트 초대 QR코드"
              width="200" height="200" />

            <a href={qr} download="pillymate-invite.png"
              className="w-full rounded-xl border border-brand/30 p-3 text-center font-semibold text-brand">
              QR코드 저장하기
            </a>

            <a href={link} target="_blank" rel="noreferrer"
              className="text-14 font-semibold text-brand underline">
              초대 화면 미리보기
            </a>
          </section>
        )}

        <section className="flex flex-col gap-4 rounded-2xl border border-line bg-surface p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-17 font-bold">
              연결된 부보호자
            </h2>
            <span className="text-14 text-muted">
              {caregivers.length}/5명
            </span>
          </div>

          {caregivers.length === 0 && (
            <p className="py-3 text-center text-14 text-muted">
              연결된 부보호자가 없어요.
            </p>
          )}

          {caregivers.map(person => (
            <div key={person.id}
              className="flex items-center gap-3 border-t border-line pt-3">
              <UserRound size={22} className="text-brand" />
              <span className="flex-1 font-semibold">
                {person.name}
              </span>
              <button type="button"
                className="min-h-11 text-14 text-danger"
                onClick={() => setCaregivers(prev =>
                  prev.filter(item => item.id !== person.id)
                )}>
                연결 해제
              </button>
            </div>
          ))}

          <button type="button"
            disabled={caregivers.length >= 5}
            className="text-13 text-muted underline disabled:opacity-40"
            onClick={() => setCaregivers(prev => [
              ...prev,
              {
                id: crypto.randomUUID(),
                name: '테스트 보호자 ' + (prev.length + 1)
              }
            ])}>
            테스트 부보호자 추가
          </button>
        </section>

        <p className="text-13 text-muted">
          개발용 화면 · 실제 초대 및 복약 정보는 서버 연동 후 제공돼요.
        </p>

      </Body>
    </AppShell>
  );
}

export function ShareDemoScreen() {
  const [step, setStep] = useState(() =>
    new URLSearchParams(window.location.search).has('invite')
      ? 'invite' : 'schedule'
  );

  if (step === 'schedule') {
    return <SharedMedicationPreview />;
  }

  return (
    <main style={{
      minHeight: '100dvh',
      background: '#FAF8F1',
      color: '#30352B'
    }}>
      <div className="mx-auto flex max-w-lg flex-col gap-5 p-5 pt-8">

        <header className="flex items-center gap-2 text-brand">
          <Pill size={28} />
          <h1 className="text-28 font-bold">PillyMate</h1>
        </header>

        <section className="flex flex-col items-center gap-4 rounded-2xl bg-brand-soft p-7 text-center">
          {step === 'accepted'
            ? <CheckCircle size={48} className="text-brand" />
            : <Mail size={48} className="text-brand" />}

          <h2 className="text-24 font-bold text-brand">
            {step === 'accepted'
              ? '초대 수락 완료!'
              : '공동 양육자로 초대받았어요!'}
          </h2>

          <p className="text-15 text-muted">
            아이의 복약 일정을 함께 관리해 보세요.
          </p>
        </section>

        <section className="flex flex-col gap-4 rounded-2xl border border-line bg-surface p-5">
          <h2 className="text-17 font-bold">
            함께할 수 있는 기능
          </h2>

          {[
            '아이의 복약 일정 확인',
            '약별 복약 완료 체크',
            '복약 기록 공유'
          ].map(item => (
            <div key={item} className="flex items-center gap-3">
              <CheckCircle size={20} className="text-brand" />
              <span className="text-15">{item}</span>
            </div>
          ))}
        </section>

        {step === 'invite' && (
          <>
            <Button onClick={() => setStep('confirm')}>
              로그인하고 초대 수락하기
            </Button>
            <p className="text-center text-14 text-muted">
              초대를 수락하려면 로그인이 필요해요.
            </p>
          </>
        )}

        {step === 'confirm' && (
          <>
            <p className="rounded-xl bg-brand-soft p-4 text-14 text-brand">
              테스트용 로그인 완료 상태입니다.
              실제 로그인은 연동 예정이에요.
            </p>
            <Button onClick={() => setStep('accepted')}>
              초대 수락하기
            </Button>
          </>
        )}

        {step === 'accepted' && (
          <Button onClick={() => setStep('schedule')}>
            복약 일정 확인하기
          </Button>
        )}

        <p className="text-center text-13 text-muted">
          개발용 미리보기 · 실제 계정 연결은 이루어지지 않아요.
        </p>

      </div>
    </main>
  );
}

function SharedMedicationPreview() {
  const [taken, setTaken] = useState([]);

  const slots = [
    { id: 'morning', name: '아침', time: '08:00', Icon: Sunrise },
    { id: 'lunch', name: '점심', time: '12:30', Icon: Sun },
    { id: 'evening', name: '저녁', time: '18:30', Icon: Sunset },
  ];

  const medications = [
    { id: 'a', name: '처방약 A', dose: '1포' },
    { id: 'b', name: '처방약 B', dose: '5mL' },
  ];

  const today = new Intl.DateTimeFormat('ko-KR', {
    month: 'long',
    day: 'numeric',
    weekday: 'long',
    timeZone: 'Asia/Seoul',
  }).format(new Date());

  function toggleDose(key) {
    setTaken(prev =>
      prev.includes(key)
        ? prev.filter(item => item !== key)
        : [...prev, key]
    );
  }

  return (
    <main style={{
      minHeight: '100dvh',
      background: '#FAF8F1',
      color: '#30352B'
    }}>
      <div style={{
        maxWidth: 480,
        margin: '0 auto',
        padding: '24px 20px 36px',
        display: 'flex',
        flexDirection: 'column',
        gap: 18
      }}>
        <header style={{
          display: 'flex',
          alignItems: 'center',
          gap: 10,
          color: '#65754D'
        }}>
          <Pill size={28} />
          <h1 style={{ fontSize: 26, fontWeight: 800 }}>
            PillyMate
          </h1>
        </header>

        <section style={{
          background: '#E8EDDF',
          borderRadius: 20,
          padding: 22
        }}>
          <p style={{ fontSize: 14, color: '#68745C' }}>
            보호자가 공유한 복약 일정
          </p>
          <h2 style={{
            fontSize: 25,
            fontWeight: 800,
            color: '#435537',
            margin: '8px 0'
          }}>
            지우의 복약 일정
          </h2>
          <p style={{ fontSize: 15 }}>{today}</p>
        </section>

        <p style={{ fontSize: 13, color: '#68745C' }}>
          개발용 예시 일정 · 실제 복약 기록이 아닙니다.
        </p>

        {slots.map(({ id, name, time, Icon }) => (
          <section key={id} style={{
            background: '#FFFFFF',
            borderRadius: 20,
            padding: 20,
            border: '1px solid #EAEAE4'
          }}>
            <div style={{
              display: 'flex',
              alignItems: 'center',
              gap: 10,
              paddingBottom: 15,
              borderBottom: '1px solid #EAEAE4'
            }}>
              <Icon size={25} color="#B68D43" />
              <h2 style={{ fontSize: 20, fontWeight: 700 }}>
                {name}
              </h2>
              <span style={{
                marginLeft: 'auto',
                color: '#777777',
                fontSize: 16
              }}>
                {time}
              </span>
            </div>

            {medications.map(med => {
              const key = id + '-' + med.id;
              const completed = taken.includes(key);

              return (
                <div key={key} style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 12,
                  paddingTop: 18
                }}>
                  <div style={{ minWidth: 0 }}>
                    <p style={{
                      fontSize: 17,
                      fontWeight: 700,
                      overflowWrap: 'anywhere'
                    }}>
                      {med.name}
                    </p>
                    <p style={{
                      fontSize: 14,
                      color: '#777777',
                      marginTop: 4
                    }}>
                      1회 {med.dose}
                    </p>
                  </div>

                  <button
                    type="button"
                    aria-pressed={completed}
                    aria-label={name + ' ' + med.name + ' ' +
                      (completed ? '복약 완료 취소' : '먹였어요')}
                    onClick={() => toggleDose(key)}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      gap: 6,
                      minHeight: 48,
                      minWidth: 112,
                      padding: '12px 14px',
                      border: 0,
                      borderRadius: 12,
                      background: completed ? '#E8EDDF' : '#65754D',
                      color: completed ? '#536B40' : '#FFFFFF',
                      fontSize: 15,
                      fontWeight: 700,
                      cursor: 'pointer'
                    }}
                  >
                    {completed
                      ? <CheckCircle size={17} />
                      : <Circle size={17} />}
                    {completed ? '복약 완료' : '먹였어요'}
                  </button>
                </div>
              );
            })}
          </section>
        ))}

        <p style={{
          textAlign: 'center',
          color: '#777777',
          fontSize: 13,
          lineHeight: 1.7
        }}>
          아이에게 약을 먹인 후 버튼을 눌러주세요.
        </p>
      </div>
    </main>
  );
}
