import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { ChevronDown } from 'lucide-react';
import { Button } from '../components/ui/Button.jsx';
import { Collapse } from '../components/ui/Collapse.jsx';
import { AppShell, PageHero } from '../components/ui/layout.jsx';
import { CHILD_AGE_LIMIT, CONSENT_VERSION, CheckRow } from '../components/child/AddChildConsent.jsx';
import { acceptChildConsent, previewChildConsent } from '../api/childConsents.js';
import { shareTokenOf } from '../api/medicationRequests.js';
import { PRIVACY_CONTACT_EMAIL } from '../data/privacy.js';

/**
 * 만 14세 이상 아이 본인 동의 — 보호자가 만든 1회용 링크(/child-consent#토큰)로 로그인 없이 열어요.
 * 개인정보 수집·이용과 건강정보(민감정보) 처리를 따로 읽고 따로 체크해요(개인정보 보호법 제22조·제23조).
 * 문구는 보호자 동의(AddChildConsent.jsx)와 같은 내용을 아이가 읽기 쉽게 풀어 쓴 것이에요. 바꾸면 CONSENT_VERSION도 올려 주세요.
 * 만 14세 이상은 본인이 직접 열람·정정·삭제·처리정지·동의 철회를 요구할 수 있어서(제35조~제38조), 그 방법도 함께 알려요
 * (개인정보위 「아동·청소년 개인정보 보호 안내서」 2024.12., 5-1·5-3).
 */
// 거부하면 생기는 일 — 서버 규칙(app/services/child_consents.py)과 같게 적어요. 두 항목에 똑같이 보여요.
const REFUSAL = ['동의하지 않으면', '동의하지 않아도 돼요. 동의하지 않으면 보호자가 새 처방, 건강기록, 집 약을 새로 남길 수 없어요. 이미 등록된 아이는 만 14세 생일부터 30일 동안은 그대로 쓸 수 있어요.', true];

// 세 번째 값이 true인 줄은 '자세히 보기'를 열지 않아도 보여요. 보호자 동의(AddChildConsent.jsx)의 important와 같은 기준이에요
// (개인정보 처리 방법에 관한 고시 제4조 — 민감정보·보유 기간 등 중요한 내용은 알아보기 쉽게 표시).
const ITEMS = [
  {
    key: 'personal',
    title: '내 개인정보 수집과 이용 동의',
    lines: [
      ['모으는 정보', '이름 또는 별명, 생년월일, 체중, 성별', true],
      ['쓰는 곳', '보호자가 내 약을 챙기고, 나이에 맞는 복약 안내를 받는 데 써요. 성별은 프로필 표시와 일부 약의 주의 안내에 써요.'],
      ['저장하는 곳', '이 정보는 호주 시드니에 있는 AWS 서버에 저장해요.', true],
      ['보관 기간', '보호자가 내 정보를 지우거나 회원에서 탈퇴하면 바로 지워요. 고장에 대비해 따로 저장해 둔 파일에는 5일까지 남았다가 저절로 지워져요.', true],
      ['같이 보는 사람', '보호자, 보호자가 초대한 다른 보호자, 투약의뢰서를 받은 어린이집·학교 선생님(의뢰서에 적힌 내용만)'],
      REFUSAL,
    ],
  },
  {
    key: 'health',
    title: '내 건강정보(민감정보) 처리 동의',
    lines: [
      ['처리하는 정보', '알레르기, 특이사항, 처방전(사진과 약 이름·먹는 법·병명·증상·기저질환(과거 병력 포함) 메모), 약 먹은 기록, 보호자가 직접 남긴 건강기록(병원 다녀온 날·내용·약 이름·메모), 집에서 쓰는 약(약 이름·쓴 기간·먹이거나 쓴 시각), 챗봇 대화(질문과 답)', true],
      ['쓰는 곳', '약 먹을 시간 알림, 처방에 맞춘 복약 가이드 만들기, 알레르기 주의 안내, 함께 먹는 약 확인, 챗봇에 물어본 내용 다시 보기'],
      ['맡기는 곳', '처방전 글자 읽기는 네이버클라우드(CLOVA OCR)가 해요. 사진과 기록을 저장하는 일은 AWS(아마존)가 해요.'],
      ['외국에 저장하는 정보', '내 정보(이름 또는 별명·생년월일·체중·성별)와 사진·기록은 호주 시드니에 있는 AWS 서버에 암호화된 통신으로 보내 저장해요. 보관 기간이 지나면 지워요.', true],
      ['외국으로 가는 정보', '복약 가이드와 챗봇 답은 미국 회사 Anthropic(Claude)이 만들어요. 이때 내 나이·체중·알레르기·약·병명·증상·기저질환(과거 병력 포함) 메모·챗봇 질문을 암호화해서 보내요. 챗봇에 물을 때는 집에서 쓰는 약(약 이름·성분·쓰기 시작한 날)도 함께 보내요. 이름과 처방전 사진은 보내지 않아요.', true],
      ['보관 기간', '처방전 사진은 내용을 확인하면 바로(확인하지 않으면 7일 뒤) 지워요. 챗봇 대화는 30일 뒤 자동으로 지우고, 물어본 사람만 볼 수 있어요. 나머지는 내 정보를 지우거나 탈퇴하면 바로 지워요. 지운 글과 기록도 고장에 대비해 따로 저장해 둔 파일에는 5일까지 남았다가 저절로 지워져요.', true],
      REFUSAL,
    ],
  },
];

const CARD = 'rounded-2xl border border-line bg-surface shadow-lift';

/** 동의 항목 하나 — 중요한 줄은 늘 보이고 나머지는 접어 둬요. 접힌 채로도 체크할 수 있어요. */
function ConsentItem({ item, checked, onChange }) {
  const [open, setOpen] = useState(false);
  const titleId = `child-consent-${item.key}`;
  const detailId = `${titleId}-detail`;
  return (
    <section className="flex flex-col border-t border-line py-4 lg:py-5" aria-labelledby={titleId}>
      <div className="flex items-center gap-2">
        <h3 id={titleId} className="min-w-0 flex-1 break-keep text-16 font-semibold">
          <span className="mr-1 text-brand">[필수]</span>{item.title}
        </h3>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={detailId}
          aria-describedby={titleId}
          onClick={() => setOpen((v) => !v)}
          className="inline-flex min-h-11 shrink-0 items-center gap-1 rounded-md px-1.5 text-13 font-semibold text-terra-ink hover:bg-paper"
        >
          자세히 보기
          <ChevronDown size={14} strokeWidth={2} className={`transition-transform ${open ? 'rotate-180' : ''}`} aria-hidden />
        </button>
      </div>
      <ul aria-label={`${item.title} 중요 내용`} className="flex list-disc flex-col gap-1.5 pb-1 pl-5 pt-1 text-14 text-ink">
        {item.lines.filter(([, , important]) => important).map(([label, text]) => (
          <li key={label} className="break-keep"><b className="font-semibold text-brand">{label}:</b> {text}</li>
        ))}
      </ul>
      <Collapse open={open} id={detailId}>
        <ul className="flex list-disc flex-col gap-1.5 pb-1 pl-5 pt-1 text-14 text-muted">
          {item.lines.filter(([, , important]) => !important).map(([label, text]) => (
            <li key={label} className="break-keep"><span className="font-semibold text-ink">{label}:</span> {text}</li>
          ))}
        </ul>
      </Collapse>
      <CheckRow checked={checked} onChange={onChange} className="mt-2 rounded-xl bg-paper px-3.5 py-3">
        <span className="text-15 font-medium">위 내용을 읽었고 동의해요</span>
      </CheckRow>
    </section>
  );
}

export function ChildConsentScreen() {
  const token = shareTokenOf(useLocation().hash);
  const [info, setInfo] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [checked, setChecked] = useState({ personal: false, health: false });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);

  useEffect(() => {
    if (!token) {
      setLoadError('링크를 찾을 수 없어요. 보호자에게 링크를 다시 받아 주세요.');
      return undefined;
    }
    let alive = true;
    previewChildConsent(token)
      .then((data) => alive && setInfo(data))
      .catch((e) => alive && setLoadError(e.message));
    return () => { alive = false; };
  }, [token]);

  const shell = (children) => (
    <AppShell tab="home" onTab={() => {}} showTabs={false} showTopBar={false} width="reading" hero={<PageHero title="본인 동의" className="lg:!pt-14" />}>
      <div className="flex min-w-0 flex-col px-4 pb-10 lg:px-0">{children}</div>
    </AppShell>
  );
  if (loadError) return shell(<p role="alert" className={`${CARD} px-5 py-8 text-center text-15 text-muted`}>{loadError}</p>);
  if (!info) return shell(<p role="status" className={`${CARD} px-5 py-8 text-center text-15 text-muted`}>동의 내용을 불러오고 있어요.</p>);
  if (done) {
    return shell(
      <div role="status" className={`flex flex-col gap-2 px-5 py-8 text-center ${CARD}`}>
        <p className="text-18 font-bold text-brand">동의를 마쳤어요</p>
        <p className="text-15 text-muted">이제 이 창을 닫아도 돼요. {info.guardian_name} 님의 화면에도 동의했다고 보여요.</p>
      </div>,
    );
  }

  const all = checked.personal && checked.health;
  const submit = async () => {
    setSaving(true);
    setError('');
    try {
      await acceptChildConsent(token, CONSENT_VERSION, checked);
      setDone(true);
    } catch (e) {
      setError(e.message);
      setSaving(false);
    }
  };

  return shell(
    <div className={`flex flex-col px-[18px] pb-5 pt-5 lg:p-6 ${CARD}`}>
      <div className="flex flex-col gap-2 pb-5">
        <h2 className="text-20 font-bold">{info.child_name} 님, 동의를 부탁해요</h2>
        <p className="text-15 text-muted">
          {info.guardian_name} 님이 PillyMate에서 {info.child_name} 님의 약을 챙기고 있어요. 만 14세 이상(만 {CHILD_AGE_LIMIT}세 미만)은
          법에 따라 본인이 직접 동의해야 해요. 두 가지를 하나씩 읽고 체크해 주세요.
        </p>
      </div>
      {ITEMS.map((item) => (
        <ConsentItem key={item.key} item={item} checked={checked[item.key]} onChange={(on) => setChecked((c) => ({ ...c, [item.key]: on }))} />
      ))}
      <p className="border-t border-line pt-4 text-13 text-muted">
        동의한 뒤에도 <b className="text-ink">내 정보를 보여 달라고, 고치거나 지워 달라고, 쓰지 말라고, 동의를 거둬 가겠다고</b> 언제든 요청할 수 있어요.
        보호자에게 말하거나 PillyMate 개인정보 담당자에게 직접 요청하면 10일 안에 처리해요.
        {PRIVACY_CONTACT_EMAIL && <><br />담당 이메일: <b className="text-ink">{PRIVACY_CONTACT_EMAIL}</b></>}
      </p>
      {error && <p role="alert" className="mt-3 rounded-lg border border-danger/30 bg-danger-soft px-4 py-3 text-14 font-medium text-danger">{error}</p>}
      <Button className="mt-3 w-full" disabled={!all || saving} onClick={submit}>{saving ? '보내는 중…' : '동의하기'}</Button>
    </div>,
  );
}
