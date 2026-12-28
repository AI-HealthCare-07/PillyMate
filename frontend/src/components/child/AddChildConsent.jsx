import { useState } from 'react';
import { BACKUP_RETENTION_NOTICE, LEGAL_REVIEW_NOTICE, privacyContactText } from '../../data/privacy.js';
import { Check, ChevronDown } from 'lucide-react';
import { Button } from '../ui/Button.jsx';
import { Modal } from '../ui/Modal.jsx';
import { Collapse } from '../ui/Collapse.jsx';
import { DialogActions } from '../ui/DialogActions.jsx';

/**
 * 아이 등록 전 보호자 동의.
 * 아이 추가하기 → 이 동의 팝업 → (모두 동의하면) 기존 아이 추가 화면 순서로 열려요.
 * 동의 내용은 아이 추가 화면으로 넘어갈 때 함께 넘겨서, 마지막 저장 때 한 번 더 확인해요.
 */

// 문구 근거: 개인정보 보호법 제22조·제22조의2·제23조, 개인정보위 「아동·청소년 개인정보 보호 안내서」(2024.12.)
// 2-1(법정대리인 동의)·2-2(알기 쉬운 고지)·4-2(파기)·5-1(권리 행사 방법 안내).
// 동의 문구 버전. 문구를 바꾸면 버전도 함께 올려 주세요.
// 문구는 법·시행령 원문과 개인정보위 안내서를 근거로 썼지만, 변호사 등 전문가 검토는 아직 받지 않았어요.
// 등록(POST /children)할 때 consent_version으로 보내고, 서버는 항목(GUARDIAN·PERSONAL·HEALTH)마다 이 버전으로 동의 기록을 남겨요.
// 12/8: 법정대리인 이메일 인증번호 확인·처리 위탁·국외 이전·담당 연락처 문구 (draft-2026-12b)
// 12/8: '미정'·'검토 중' 표시와 Anthropic 보관 기간 줄을 빼고, 연락처가 없을 때 문구를 다듬음 (draft-2026-12c)
// 12/8: 법적 검토를 받지 않은 문구라는 안내 한 줄 추가 (draft-2026-12d)
// 12/21: 처리 항목·보유 기간·함께 보는 사람·철회에 직접 남긴 건강기록 추가 (draft-2026-12e, #220 리뷰)
// 12/22: 같은 네 곳에 집에서 먹이는 약, 처리 목적에 함께 먹는 약 확인 추가 (draft-2026-12f, #228)
// 12/22: 챗봇에 물을 때 Anthropic으로 집에서 쓰는 약도 보낸다고 추가, 바르는 약도 있어 '집에서 먹이는 약'을 '집에서 쓰는 약'으로 (draft-2026-12g)
// 12/23: 저장 위치를 실제 서버가 있는 호주 시드니로 고치고 국외 이전(저장) 안내, 개인정보 동의에도 저장 위치 추가 (draft-2026-12h)
// 12/23: 처리 항목·보유 기간·함께 보는 사람·철회에 챗봇 대화 30일 저장 추가 (draft-2026-12i, #268)
// 12/24: 집에서 쓰는 약을 먹이거나 쓴 시각을 처리 항목에 추가 (draft-2026-12i)
// 12/24: 챗봇 대화(#268)와 집 약 먹인 시각(#269)을 합친 문구 (draft-2026-12j)
// 12/24: 이용 목적에 성별을 쓰는 곳(프로필 표시, 일부 약의 주의 안내) 추가, 성별을 필수로 (draft-2026-12k)
// 12/25: 보유 기간·철회에 백업 보관(최대 5일) 추가 (draft-2026-12l)
// 12/27: 기저질환·과거 병력 메모의 처리 및 국외 이전 안내 추가 (draft-2026-12m, #312)
// 12/27: 아이 본인 동의 화면의 거부 안내를 실제 규칙(건강기록, 집 약, 만 14세 생일부터 30일)에 맞게 고침 (draft-2026-12n)
// 이 값은 아이 추가의 보호자 동의, 건강정보 다시 동의(ChildConsentPanel.jsx), 아이 본인 동의(childConsent.jsx)가 함께 써요.
export const CONSENT_VERSION = 'draft-2026-12n';

// 자녀 등록 연령 — API 명세 v2.0 0절(12/4 결정, NFR-SEC-006): 만 19세 미만만 등록. 서버 app/services/children.py와 같은 값.
export const CHILD_AGE_LIMIT = 19;

/**
 * 필수 동의 3가지 (API 명세 USER-003).
 * important: true인 줄은 '자세히 보기'를 열지 않아도 제목 아래에 굵게 보여요
 * (개인정보 처리 방법에 관한 고시 제4조 — 민감정보·보유 기간 등 중요한 내용은 알아보기 쉽게 표시).
 * 실제 데이터 모델(API 명세 3번)에 있는 항목만 적어요.
 */
// 권리 행사 안내 — 담당 이메일(VITE_PRIVACY_CONTACT_EMAIL)을 넣으면 그 주소를 함께 보여 줘요.
const RIGHTS_LINE = {
  label: '권리 행사',
  text: `아이 정보 편집 화면에서 정보를 고치거나 지우고, 건강정보 동의를 철회할 수 있어요. ${privacyContactText()} 만 14세 이상 아이는 본인이 직접 요청할 수 있어요.`,
};

export const CONSENT_ITEMS = [
  {
    key: 'guardian',
    title: '법정대리인 확인 및 자녀 등록 동의',
    detail: [
      { label: '확인 내용', text: `등록하려는 아이(만 ${CHILD_AGE_LIMIT}세 미만)의 부모 또는 법정대리인임을 보호자 본인이 확인해요.` },
      { label: '등록 목적', text: '보호자가 아이 정보를 등록하고, 아이의 처방·복약 일정과 복약 가이드를 대신 관리하기 위해서예요.' },
      {
        label: '확인 방법',
        important: true,
        text: '만 14세 미만 아이는 등록하면 가입한 이메일로 동의 내용과 인증번호를 보내 드려요. 그 번호를 앱에 입력해야 법정대리인 확인이 끝나고, 그 전에는 처방을 올릴 수 없어요. 만 14세 이상 아이는 아이 본인에게 따로 동의를 받아요.',
      },
      { label: '동의 거부', text: '동의하지 않을 수 있어요. 동의하지 않으면 아이를 등록할 수 없어요.' },
    ],
  },
  {
    key: 'personalInfo',
    title: '자녀 개인정보 수집·이용 동의',
    detail: [
      { label: '수집 항목', text: '이름 또는 별명, 생년월일, 체중, 성별' },
      { label: '이용 목적', text: `아이 구분, 나이에 맞는 복약 안내, 만 ${CHILD_AGE_LIMIT}세 미만 등록 기준 확인. 성별은 프로필 표시와 일부 약의 주의 안내에 써요. 체중은 참고용으로만 쓰고 약 용량을 계산하지 않아요.` },
      { label: '저장 위치', important: true, text: '이 정보는 호주 시드니의 AWS 서버에 저장해요.' },
      { label: '보유 기간', important: true, text: `아이 정보를 삭제하거나 회원 탈퇴하면 바로 지워요. ${BACKUP_RETENTION_NOTICE}` },
      RIGHTS_LINE,
      { label: '함께 보는 사람', text: '보호자가 초대한 부보호자는 이 아이의 정보를 볼 수 있어요. 투약의뢰서 링크를 받은 어린이집·유치원 선생님은 의뢰서에 적힌 아이 이름·나이와 그때 적은 어린이집·반을 볼 수 있어요.' },
      { label: '동의 거부', text: '동의하지 않을 수 있어요. 동의하지 않으면 아이를 등록할 수 없고, 처방 올리기·복약 가이드·복약 일정을 쓸 수 없어요.' },
    ],
  },
  {
    key: 'healthInfo',
    title: '자녀 건강정보(민감정보) 처리 동의',
    detail: [
      { label: '구분', text: '위 개인정보 수집·이용 동의와 따로 받는 민감정보(건강정보) 처리 동의예요.' },
      { label: '처리 항목', important: true, text: '알레르기, 특이사항, 처방전(사진과 약 이름·용법·병명·증상·기저질환(과거 병력 포함) 메모 등 처방 내용), 복약 기록, 보호자가 직접 남긴 건강기록(다녀온 날·병원·내용·약 이름·메모), 집에서 쓰는 약(약 이름·쓴 기간·먹이거나 쓴 시각), 챗봇 대화(질문과 답)' },
      { label: '처리 목적', text: '복약 일정 관리, 처방 내용에 맞춘 복약 가이드 작성, 알레르기 주의 안내, 함께 먹는 약 확인, 챗봇에 물어본 내용 다시 보기' },
      {
        label: '처리 위탁',
        text: '처방전 사진의 글자 인식은 네이버클라우드(CLOVA OCR)에 맡겨요. 사진과 기록을 저장하는 일은 AWS(Amazon Web Services)에 맡겨요.',
      },
      {
        label: '국외 이전(저장)',
        important: true,
        text: '사진과 기록을 저장하는 AWS 서버는 호주 시드니에 있어요. 아이 정보(이름 또는 별명·생년월일·체중·성별)와 위 건강정보를 등록하거나 남길 때마다 암호화된 통신으로 보내 저장하고, 아래 보유 기간이 지나면 지워요. 원하지 않으면 동의하지 않거나, 등록한 뒤에는 아이 정보를 삭제하면 돼요.',
      },
      {
        label: '국외 이전(가이드·챗봇)',
        text: '복약 가이드와 챗봇 답변은 미국 Anthropic(Claude API)이 만들어요. 가이드를 만들거나 챗봇에 물을 때마다 아이 나이(개월)·체중·알레르기·처방 약과 용법·병명·증상·기저질환(과거 병력 포함) 메모·챗봇 질문을 암호화된 통신으로 보내요. 챗봇에 물을 때는 집에서 쓰는 약(약 이름·성분·쓰기 시작한 날)도 함께 보내요. 아이 이름과 처방전 사진은 보내지 않아요. 원하지 않으면 건강정보 동의를 철회하면 돼요.',
      },
      { label: '보유 기간', important: true, text: '처방전 원본 사진은 처방 내용을 확인하면 바로, 확인하지 않으면 7일 뒤 삭제해요.' },
      { label: '보유 기간', important: true, text: '챗봇 대화는 30일 뒤 자동으로 지우고, 그 전에도 챗봇 화면에서 직접 지울 수 있어요. 위기 상담 안내(109)가 필요한 대화는 저장하지 않아요. 지운 대화도 백업에는 최대 5일 남아요.' },
      { label: '보유 기간', text: `그 밖의 건강정보(처방 내용·복약 가이드·복약 기록·직접 남긴 건강기록·집에서 쓰는 약)도 아이 정보를 삭제하거나 회원 탈퇴하면 바로 지워요. ${BACKUP_RETENTION_NOTICE} 처방만 지워도 이미 보낸 투약의뢰서는 아이 정보를 지울 때까지 남아요.` },
      { label: '함께 보는 사람', text: '보호자가 초대한 부보호자는 처방 내용·복약 가이드·복약 일정·직접 남긴 건강기록을 볼 수 있고(처방전 원본 사진은 볼 수 없어요), 집에서 쓰는 약은 보고 고칠 수 있어요. 챗봇 대화는 물어본 사람만 볼 수 있어요. 투약의뢰서 링크를 받은 선생님은 의뢰서에 적힌 약·알레르기 정보를 볼 수 있어요.' },
      RIGHTS_LINE,
      { label: '동의 철회', text: '등록한 뒤에도 아이 정보 편집 화면에서 언제든 철회할 수 있어요. 철회하면 처방·복약 가이드·복약 기록·직접 남긴 건강기록·집에서 쓰는 약·챗봇 대화·투약의뢰서·알레르기·특이사항을 바로 지워요. 백업에는 최대 5일 남아요.' },
      { label: '동의 거부', text: '동의하지 않을 수 있어요. 동의하지 않으면 아이를 등록할 수 없고, 처방 올리기·복약 가이드·복약 일정을 쓸 수 없어요.' },
    ],
  },
];

/** 세 가지 필수 동의를 모두 했는지 — 팝업 버튼, 등록 화면 진입, 마지막 저장에서 같은 기준을 써요. */
export function hasAllConsents(consent) {
  return Boolean(consent) && CONSENT_ITEMS.every(({ key }) => consent[key] === true);
}

/** 만 나이(세). 날짜가 아니면 null. */
export function fullAge(birthDate, today = new Date()) {
  if (!(birthDate instanceof Date)) return null;
  let age = today.getFullYear() - birthDate.getFullYear();
  if (today.getMonth() < birthDate.getMonth() || (today.getMonth() === birthDate.getMonth() && today.getDate() < birthDate.getDate())) age -= 1;
  return age;
}

/**
 * 자녀 등록 요청 본문 — API 명세 3번 `POST /children`과 같은 필드만 만들어요.
 * - consent_agreed: 필수 동의 3가지를 모두 했을 때만 true
 * - consent_version: 동의한 문구 버전. 서버가 항목별 동의 기록(child_consent)에 남겨요. 동의 시각은 서버가 정해요.
 * 이 값을 그대로 POST /api/v1/children 본문으로 보내요 (state/selectedChild.jsx의 addChild).
 */
export function toChildCreateRequest({ name, gender, birth, weight, allergies, note }, consent) {
  const weightKg = Number(String(weight ?? '').replace(/[^\d.]/g, ''));
  const allergyList = (allergies ?? []).filter((a) => a !== '없음');
  return {
    name: String(name ?? '').trim(),
    birth_date: String(birth ?? '').trim(),
    consent_agreed: hasAllConsents(consent),
    consent_version: consent?.version ?? CONSENT_VERSION,
    gender,
    ...(weightKg > 0 ? { weight_kg: weightKg } : {}),
    ...(allergyList.length ? { allergies: allergyList.join(', ') } : {}),
    ...(String(note ?? '').trim() ? { notes: String(note).trim() } : {}),
  };
}

const empty = () => Object.fromEntries(CONSENT_ITEMS.map(({ key }) => [key, false]));

/**
 * 아이 추가하기 버튼에 붙여 쓰는 흐름.
 * const { start, modal } = useAddChildConsent(go); → 버튼 onClick={start}, 화면 어딘가에 {modal}.
 * 팝업을 열 때마다 동의를 처음부터 다시 받아요.
 */
export function useAddChildConsent(go) {
  const [open, setOpen] = useState(false);
  const [session, setSession] = useState(0);
  const start = () => {
    setSession((n) => n + 1);
    setOpen(true);
  };
  const close = () => setOpen(false);
  const proceed = (checked) => {
    if (!hasAllConsents(checked)) return;
    setOpen(false);
    // agreedAt은 화면에서 동의한 시각(참고용)이에요. 공식 동의 시각은 등록 때 서버가 기록해요.
    go('child-add', { consent: { ...checked, version: CONSENT_VERSION, agreedAt: new Date().toISOString() } });
  };
  const modal = <ConsentModal key={session} open={open} onClose={close} onAgree={proceed} />;
  return { start, modal };
}

function ConsentModal({ open, onClose, onAgree }) {
  const [checked, setChecked] = useState(empty);
  const [expanded, setExpanded] = useState(null);
  const all = hasAllConsents(checked);
  const setAll = (on) => setChecked(Object.fromEntries(CONSENT_ITEMS.map(({ key }) => [key, on])));

  return (
    <Modal open={open} onClose={onClose} title="아이 등록 전 동의" description="세 가지 모두 동의해야 등록할 수 있어요" className="max-w-[480px]">
      <div className="flex flex-col gap-4 p-5">
        <CheckRow checked={all} onChange={setAll} className="min-h-14 rounded-xl border border-brand/30 bg-brand-soft px-4 py-3.5">
          <span className="text-16 font-bold text-brand">전체 동의하기</span>
        </CheckRow>

        <ul className="flex flex-col" aria-label="필수 동의 항목">
          {CONSENT_ITEMS.map((item, j) => {
            const isOpen = expanded === item.key;
            const detailId = `consent-detail-${item.key}`;
            return (
              <li key={item.key} className={j ? 'border-t border-line' : ''}>
                <div className="flex items-center gap-2 py-1">
                  <CheckRow
                    checked={checked[item.key]}
                    onChange={(on) => setChecked((prev) => ({ ...prev, [item.key]: on }))}
                    className="min-w-0 flex-1 py-2.5 pl-3.5"
                  >
                    <span className="text-15">
                      <span className="mr-1 font-semibold text-brand">[필수]</span>
                      <span className="break-keep">{item.title}</span>
                    </span>
                  </CheckRow>
                  <button
                    type="button"
                    aria-expanded={isOpen}
                    aria-controls={detailId}
                    onClick={() => setExpanded(isOpen ? null : item.key)}
                    className="flex min-h-11 shrink-0 items-center gap-0.5 rounded-md px-2 text-13 font-semibold text-terra-ink hover:bg-paper"
                  >
                    자세히 보기
                    <ChevronDown size={15} className={`transition-transform duration-[240ms] ease-[cubic-bezier(0.2,0.8,0.2,1)] ${isOpen ? 'rotate-180' : ''}`} aria-hidden />
                  </button>
                </div>
                {item.detail.some((line) => line.important) && (
                  <ul className="-mt-1 mb-2 ml-[50px] flex flex-col gap-1 text-13 font-semibold text-ink" aria-label={`${item.title} 중요 내용`}>
                    {item.detail.filter((line) => line.important).map((line) => (
                      <li key={line.text} className="break-keep">
                        <span className="text-brand">{line.label}</span>
                        <span className="mx-1 text-faint" aria-hidden>·</span>
                        {line.text}
                      </li>
                    ))}
                  </ul>
                )}
                <Collapse open={isOpen} id={detailId}>
                  <div className="mb-3 ml-3.5 rounded-lg bg-paper px-3.5 py-3">
                    {/* 중요한 줄은 위에 굵게 이미 보여서, 펼친 내용에는 나머지만 보여요(같은 줄이 두 번 나오지 않게) */}
                    <ul className="flex list-disc flex-col gap-1.5 pl-4 text-13 text-muted">
                      {item.detail.filter((line) => !line.important).map((line) => (
                        <li key={line.text} className="break-keep">
                          <span className="font-semibold text-ink">{line.label}</span>
                          <span className="mx-1 text-faint" aria-hidden>·</span>
                          {line.text}
                        </li>
                      ))}
                    </ul>
                  </div>
                </Collapse>
              </li>
            );
          })}
        </ul>

        <p className="text-12 text-faint">{LEGAL_REVIEW_NOTICE}</p>

        <DialogActions className="border-t border-line pt-4 sm:[&>button]:flex-none sm:[&>button]:px-5">
          <Button disabled={!all} onClick={() => onAgree(checked)}>동의하고 계속하기</Button>
          <Button variant="secondary" onClick={onClose}>취소</Button>
        </DialogActions>
      </div>
    </Modal>
  );
}

/** 체크박스 한 줄 — 실제 checkbox 입력은 숨기고, 같은 모양의 상자를 그려요. 회원 탈퇴 동의에서도 써요. */
export function CheckRow({ checked, onChange, className = '', children }) {
  return (
    <label className={`flex cursor-pointer items-center gap-3 ${className}`}>
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="peer sr-only" />
      <span
        className={`flex size-6 shrink-0 items-center justify-center rounded-[6px] border-2 transition-colors peer-focus-visible:ring-2 peer-focus-visible:ring-brand/40 ${checked ? 'border-brand bg-brand text-on-brand' : 'border-edge bg-surface text-transparent'}`}
        aria-hidden
      >
        <Check size={15} strokeWidth={3} />
      </span>
      {children}
    </label>
  );
}
