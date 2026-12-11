import { useEffect, useState } from 'react';
import { AlertTriangle, Check, Pencil, Trash2 } from 'lucide-react';
import { Navigate, useLocation } from 'react-router-dom';
import { Button } from '../components/ui/Button.jsx';
import { Field } from '../components/ui/Field.jsx';
import { DateField } from '../components/ui/DateField.jsx';
import { Modal } from '../components/ui/Modal.jsx';
import { AlertDialog } from '../components/ui/AlertDialog.jsx';
import { Avatar, Panel, SectionLabel, SelectChip } from '../components/ui/misc.jsx';
import { GenderBadge, GenderSelect } from '../components/child/gender.jsx';
import { AppShell, Body, Header } from '../components/ui/layout.jsx';
import { findSameChildren, parseBirth, sameIdentity, useSelectedChild } from '../state/selectedChild.jsx';
import { todayKey, useRecords } from '../state/records.jsx';
import { CHILD_AGE_LIMIT, fullAge, hasAllConsents, toChildCreateRequest, useAddChildConsent } from '../components/child/AddChildConsent.jsx';
import { ChildConsentPanel } from '../components/child/ChildConsentPanel.jsx';
import { GuardianCodeForm } from '../components/child/GuardianCodeForm.jsx';

/** S-02 아이 목록 — 줄을 누르면 그 아이가 선택되고, 편집 버튼으로 아이 정보를 고쳐요. */
export function ChildListScreen({ go, back, onTab }) {
  const { childList, childId: selected, selectChild, status, loadError, refreshChildren } = useSelectedChild();
  const addFlow = useAddChildConsent(go);
  // 아이를 삭제하고 돌아오면 무엇이 바뀌었는지 알려 줘요.
  const { state: routeState } = useLocation();
  const [notice, setNotice] = useState(routeState?.notice ?? '');
  // 만 14세 미만 아이를 등록하고 오면 메일로 받은 인증번호를 바로 넣을 수 있게 창을 띄워요. 닫아도 '동의 관리'에서 넣을 수 있어요.
  const [confirmId, setConfirmId] = useState(routeState?.confirmChildId ?? null);
  const confirming = childList.find((c) => c.id === confirmId && c.consent?.guardian_confirm_required);
  // 로그인하면 이 화면으로 와요. 그때 로그인한 보호자의 자녀 목록을 서버에서 다시 받아요.
  useEffect(() => {
    refreshChildren();
  }, [refreshChildren]);
  return (
    <AppShell tab="children" onTab={onTab} header={<Header title="아이" onBack={() => back('home')} />} width="wide">
      <Body className="gap-5">
        <p className="text-15 text-muted lg:max-w-reading">고른 아이의 기록만 보여 드리고, 처방을 올릴 때도 그 아이 정보로 가이드를 만들어요. 체중과 알레르기는 최신으로 유지해 주세요.</p>
        {notice && <p role="status" className="rounded-lg bg-brand-soft px-4 py-3 text-15 font-medium text-brand lg:max-w-reading">{notice}</p>}
        {status === 'loading' && !childList.length && (
          <Panel className="px-5 py-8 text-center text-15 text-muted lg:max-w-reading">아이 목록을 불러오고 있어요.</Panel>
        )}
        {status === 'error' && (
          <Panel role="alert" className="flex flex-col items-center gap-3 border-danger/30 bg-danger-soft px-5 py-8 text-center text-15 lg:max-w-reading">
            <p className="font-medium text-danger">{loadError}</p>
            {loadError === '로그인이 필요해요.' ? (
              <Button variant="secondary" onClick={() => go('login')}>로그인하러 가기</Button>
            ) : (
              <Button variant="secondary" onClick={refreshChildren}>다시 불러오기</Button>
            )}
          </Panel>
        )}
        {status === 'idle' && (
          <Panel className="flex flex-col items-center gap-3 px-5 py-8 text-center text-15 text-muted lg:max-w-reading">
            <p>로그인하면 등록한 아이를 볼 수 있어요.</p>
            <Button variant="secondary" onClick={() => go('login')}>로그인하러 가기</Button>
          </Panel>
        )}
        {status === 'ready' && !childList.length && (
          <Panel className="px-5 py-8 text-center text-15 text-muted lg:max-w-reading">등록된 아이가 없어요. 아이를 추가해 주세요.</Panel>
        )}
        <Panel as="ul" aria-label="아이 목록" className={childList.length ? 'lg:grid lg:grid-cols-2 lg:gap-4 lg:overflow-visible lg:rounded-none lg:border-0 lg:bg-transparent 2xl:grid-cols-3' : 'hidden'}>
          {childList.map((c, j) => {
            const on = c.id === selected;
            return (
              <li
                key={c.id}
                className={`flex items-center transition-colors lg:overflow-hidden lg:rounded-xl lg:border ${j ? 'border-t border-line' : ''} ${on ? 'bg-brand-soft lg:border-brand' : 'bg-surface hover:bg-paper lg:border-line'}`}
              >
                <button
                  type="button"
                  aria-pressed={on}
                  onClick={() => selectChild(c.id)}
                  className="flex min-w-0 flex-1 items-center gap-3.5 self-stretch py-4 pl-4 pr-2 text-left lg:py-5 lg:pl-5"
                >
                  <Avatar name={c.name} gender={c.gender} size={44} />
                  <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                    <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                      <span className={`text-17 font-semibold ${on ? 'text-brand' : ''}`}>{c.name}</span>
                      <GenderBadge gender={c.gender} />
                      {on && (
                        <span className="flex items-center gap-0.5 text-13 font-semibold text-brand">
                          <Check size={16} strokeWidth={2.5} aria-hidden />선택됨
                        </span>
                      )}
                    </span>
                    <span className="text-14 text-muted">{c.age}, {c.weight}</span>
                    <ConsentNotice consent={c.role === 'OWNER' ? c.consent : null} />
                    {c.allergy ? (
                      <span className="mt-1 flex items-start gap-1.5 text-14 font-semibold text-danger">
                        <AlertTriangle size={16} strokeWidth={2} className="mt-[3px] shrink-0" aria-hidden />{c.allergy}
                      </span>
                    ) : (
                      <span className="mt-1 text-14 text-muted">알레르기 없음</span>
                    )}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => go('child-edit', { childId: c.id })}
                  aria-label={`${c.name} 정보 편집`}
                  className="mr-3 flex min-h-11 shrink-0 items-center gap-1 rounded-md border border-line bg-surface px-3 text-14 font-semibold hover:bg-paper lg:mr-4"
                >
                  <Pencil size={15} strokeWidth={2} aria-hidden />편집
                </button>
              </li>
            );
          })}
        </Panel>
        <Button variant="secondary" className="w-full lg:w-auto lg:min-w-[200px] lg:self-start" onClick={addFlow.start}>아이 추가하기</Button>
        {addFlow.modal}
        <Modal
          open={Boolean(confirming)}
          onClose={() => setConfirmId(null)}
          title="법정대리인 확인"
          description={confirming ? `${confirming.name}를(을) 등록했어요. 메일로 받은 인증번호를 넣으면 처방을 올릴 수 있어요.` : ''}
          className="max-w-[480px]"
        >
          {confirming && (
            <div className="flex flex-col gap-3 p-5">
              <GuardianCodeForm
                child={confirming}
                justSent
                onConfirmed={async () => {
                  await refreshChildren();
                  setConfirmId(null);
                  setNotice(`${confirming.name}의 법정대리인 확인을 마쳤어요. 이제 처방을 올릴 수 있어요.`);
                }}
              />
              <p className="text-13 text-muted">지금 하지 않아도 돼요. 나중에 아이 정보 편집의 '동의 관리'에서 입력할 수 있어요.</p>
            </div>
          )}
        </Modal>
      </Body>
    </AppShell>
  );
}

/** 목록 줄의 동의 안내 — 처방을 올릴 수 없거나 곧 막힐 때만 보여요. 자세한 관리는 편집 화면의 '동의 관리'에서 해요. */
function ConsentNotice({ consent }) {
  if (!consent) return null;
  let text = '';
  if (!consent.health_agreed) text = '건강정보 동의 철회됨 · 처방을 올릴 수 없어요';
  else if (consent.guardian_confirm_required) {
    text = consent.can_register_prescription ? '법정대리인 확인 필요 · 메일 인증번호' : '메일 인증번호를 입력해 주세요 · 처방을 올릴 수 없어요';
  } else if (consent.child_consent_required && !consent.child_agreed) {
    text = consent.can_register_prescription && consent.grace_until
      ? `아이 본인 동의 필요 · ${Number(consent.grace_until.slice(5, 7))}월 ${Number(consent.grace_until.slice(8, 10))}일까지`
      : '아이 본인 동의 필요 · 처방을 올릴 수 없어요';
  }
  if (!text) return null;
  return <span className="mt-1 self-start rounded-pill bg-mark-soft px-2.5 py-0.5 text-13 font-semibold text-mark-ink">{text}</span>;
}

const ALLERGIES = ['없음', '페니실린', '세팔로스포린', '이부프로펜'];

/** 저장 전 입력 확인 — 문제가 있는 칸만 메시지를 돌려줘요. */
function validate({ name, birth, weight }) {
  const errors = {};
  if (!name.trim()) errors.name = '아이 이름을 입력해 주세요.';
  const b = parseBirth(birth);
  if (!birth.trim()) errors.birth = '생년월일을 입력하거나 달력에서 골라 주세요.';
  else if (!b) errors.birth = '없는 날짜예요. 연도·월·일을 다시 확인해 주세요.';
  else if (b > new Date()) errors.birth = '오늘 이후 날짜는 입력할 수 없어요.';
  const w = Number(String(weight).replace(/[^\d.]/g, ''));
  if (!String(weight).trim()) errors.weight = '체중을 입력해 주세요.';
  else if (!(w > 0) || w > 150) errors.weight = '16.2처럼 숫자로 입력해 주세요.';
  return errors;
}

/**
 * 아이 추가·편집 공통 폼. 저장하면 onSave(입력값)를 부르고 목록으로 돌아가요.
 * extraValidate는 화면별로 더 확인할 규칙이에요(예: 만 19세 미만 — 아이 추가는 항상, 편집은 생년월일을 바꿨을 때만).
 * findDuplicate(입력값)는 이름·생년월일이 같은 다른 아이들(배열)을 찾아요. 있으면 저장하지 않고 '이미 등록된 아이가 있어요'를 띄워요.
 * 목록이 오래돼 화면에서 못 찾았어도 서버가 409를 주면 같은 안내를 띄워요.
 * '기존 아이 정보 수정하기'는 같은 아이가 딱 한 명일 때만 그 아이 편집으로, 여러 명(예전 중복)이거나 모르면 아이 목록으로 가요.
 */
function ChildForm({ go, back, onTab, title, initial, onSave, onDelete, extraValidate, findDuplicate, extra = null, healthLocked = false }) {
  const [name, setName] = useState(initial.name);
  // 성별은 선택 항목 — 추가는 미선택(null), 편집은 서버에 저장된 값으로 시작해요.
  const [gender, setGender] = useState(initial.gender ?? null);
  // 날짜 칸(type=date)은 2022-03-14 형식만 받아서, 저장된 2022.03.14를 바꿔 넣어요.
  const [birth, setBirth] = useState(String(initial.birth).replaceAll('.', '-'));
  const [weight, setWeight] = useState(String(initial.weight).replace(/\s*kg$/i, ''));
  const [note, setNote] = useState(initial.note);
  const [errors, setErrors] = useState({});
  const [saveError, setSaveError] = useState('');
  const [saving, setSaving] = useState(false);
  // 이미 등록된 같은 아이들 — 배열이면 안내 팝업을 열어요. 서버 409로만 알았으면 빈 배열이에요.
  const [duplicate, setDuplicate] = useState(null);
  const [allergy, setAllergy] = useState(initial.allergies.length ? initial.allergies : ['없음']);
  const [chips, setChips] = useState(() => [...ALLERGIES, ...initial.allergies.filter((a) => !ALLERGIES.includes(a))]);
  const [adding, setAdding] = useState(false);
  const [custom, setCustom] = useState('');
  const closeCustom = () => {
    setAdding(false);
    setCustom('');
  };
  // 직접 입력한 알레르기를 칩으로 추가하고 바로 선택해요. 이미 있는 이름이면 그 칩을 선택만 해요.
  const addCustom = () => {
    const name = custom.trim();
    if (!name) return;
    if (!chips.includes(name)) setChips((prev) => [...prev, name]);
    setAllergy((prev) => (prev.includes(name) ? prev : [...prev.filter((x) => x !== '없음'), name]));
    closeCustom();
  };
  const toggle = (a) =>
    setAllergy((prev) => (a === '없음' ? ['없음'] : prev.includes(a) ? prev.filter((x) => x !== a) : [...prev.filter((x) => x !== '없음'), a]));
  // onSave는 서버 저장(아이 추가)처럼 비동기일 수 있어요. 실패하면 서버 문구를 폼 아래에 보여 줘요.
  const submit = async () => {
    if (saving) return;
    const values = { name, gender, birth, weight, allergies: allergy, note };
    const found = validate(values);
    if (!found.birth && extraValidate) Object.assign(found, extraValidate(values));
    setErrors(found);
    if (Object.keys(found).length) return;
    const same = findDuplicate?.(values) ?? [];
    if (same.length) {
      setDuplicate(same);
      return;
    }
    setSaving(true);
    setSaveError('');
    try {
      await onSave(values);
    } catch (error) {
      setSaving(false);
      if (error.status === 409) {
        setDuplicate(findDuplicate?.(values) ?? []);
        return;
      }
      setSaveError(error.message || '저장하지 못했어요. 잠시 후 다시 시도해 주세요.');
    }
  };
  // 같은 아이가 딱 한 명이면 그 아이 편집으로 가요. 여러 명이거나 어느 아이인지 모르면(서버 409만 받음) 아이 목록에서 고르게 해요.
  const openExisting = () => {
    const only = duplicate?.length === 1 ? duplicate[0] : null;
    setDuplicate(null);
    if (only) go('child-edit', { childId: only.id }, { replace: true });
    else go('children', undefined, { replace: true });
  };
  // 저장하지 않은 입력이 있는지 — 처음 값과 비교해요. 있으면 뒤로가기 전에 물어보고, 새로고침·창 닫기는 브라우저가 물어봐요.
  const initialAllergy = initial.allergies.length ? initial.allergies : ['없음'];
  const dirty =
    !saving &&
    (name !== initial.name ||
      (gender ?? null) !== (initial.gender ?? null) ||
      birth !== String(initial.birth).replaceAll('.', '-') ||
      weight !== String(initial.weight).replace(/\s*kg$/i, '') ||
      note !== initial.note ||
      [...allergy].sort().join(',') !== [...initialAllergy].sort().join(','));
  const [leaveAsk, setLeaveAsk] = useState(false);
  const goBack = () => (dirty ? setLeaveAsk(true) : back('children'));
  useEffect(() => {
    if (!dirty) return undefined;
    const warn = (e) => {
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);
  const save = (
    <Button className="w-full lg:w-auto lg:min-w-[160px]" onClick={submit} disabled={saving}>
      {saving ? '저장하는 중' : '저장하기'}
    </Button>
  );
  return (
    <AppShell tab="children" onTab={onTab} showTabs={false} header={<Header title={title} onBack={goBack} />} actions={{ mobile: save }} width="reading">
      <Body className="gap-7 lg:gap-8">
        <div className="flex flex-col gap-5 lg:grid lg:grid-cols-2 lg:items-start lg:gap-4">
        <Field label="아이 이름 (성 포함)" value={name} onChange={(e) => setName(e.target.value)} placeholder="예: 김지우" helper="처방전이나 약봉투에 적힌 이름과 동일하게 입력해 주세요." maxLength={20} error={errors.name} />
        <GenderSelect value={gender} onChange={setGender} />
        {/* 날짜 칸(YYYY / MM / DD + 달력)이 들어가도록 생년월일 쪽을 조금 넓게. 360px보다 좁은 화면은 한 줄에 하나씩 */}
        <div className="grid grid-cols-1 items-start gap-3 min-[360px]:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          {/* 연·월·일을 직접 입력하거나 오른쪽 달력 아이콘으로 골라요. 값은 기존처럼 'YYYY-MM-DD'예요. */}
          <DateField label="생년월일" value={birth} onChange={setBirth} min="2000-01-01" max={todayKey()} error={errors.birth} />
          <div className="relative">
            <Field label="체중" value={weight} onChange={(e) => setWeight(e.target.value)} placeholder="16.2" inputMode="decimal" inputClassName="pr-11" error={errors.weight} />
            <span className="pointer-events-none absolute right-4 top-[46px] text-15 text-muted" aria-hidden>kg</span>
          </div>
        </div>
        </div>
        {healthLocked ? (
          // 건강정보 동의를 철회한 동안에는 서버가 알레르기·특이사항을 받지 않아요(403). 칸을 숨기고 이유를 알려 줘요.
          <p className="rounded-lg border border-line bg-paper px-4 py-3 text-14 text-muted">
            건강정보 동의를 철회해서 알레르기·특이사항은 저장하지 않아요. 아래 동의 관리에서 다시 동의하면 입력할 수 있어요.
          </p>
        ) : (
        <>
        <fieldset className="flex flex-col gap-3 border-t border-line pt-6">
          <legend className="contents"><SectionLabel className="!font-semibold !text-ink">알레르기</SectionLabel></legend>
          <div className="flex flex-wrap gap-2">
            {chips.map((a) => (
              <SelectChip key={a} selected={allergy.includes(a)} onClick={() => toggle(a)}>{a}</SelectChip>
            ))}
            {!adding && <SelectChip add onClick={() => setAdding(true)}>직접 입력</SelectChip>}
          </div>
          {adding && (
            <div className="flex gap-2">
              <input
                autoFocus
                value={custom}
                onChange={(e) => setCustom(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); addCustom(); }
                  if (e.key === 'Escape') closeCustom();
                }}
                maxLength={20}
                aria-label="알레르기 직접 입력"
                placeholder="예: 땅콩, 계란"
                className="h-11 min-w-0 flex-1 rounded-md border border-edge/50 bg-surface px-3.5 text-16 placeholder:text-faint focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand-soft"
              />
              <button type="button" onClick={addCustom} disabled={!custom.trim()} className="min-h-11 shrink-0 rounded-md bg-brand px-4 text-14 font-semibold text-on-brand hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-40">
                확인
              </button>
              <button type="button" onClick={closeCustom} className="min-h-11 shrink-0 rounded-md border border-line bg-surface px-3.5 text-14 font-semibold hover:bg-paper">
                취소
              </button>
            </div>
          )}
        </fieldset>
        </>
        )}
        {saveError && <p role="alert" className="rounded-lg border border-danger/30 bg-danger-soft px-4 py-3 text-14 font-medium text-danger">{saveError}</p>}
        {!healthLocked && (
          <Field className="border-t border-line pt-6" label="특이사항" multiline value={note} onChange={(e) => setNote(e.target.value)} placeholder="예: 시럽을 잘 안 먹어요, 열성 경련이 있었어요" helper="가이드를 만들 때 함께 고려해요." />
        )}
        {extra}
        {onDelete && (
          <div className="mt-2 flex flex-col gap-1 border-t border-line pt-6">
            <button
              type="button"
              onClick={onDelete}
              className="-ml-1 inline-flex min-h-11 items-center justify-center gap-1.5 self-start rounded-md px-1 text-15 font-semibold text-danger hover:underline"
            >
              <Trash2 size={18} strokeWidth={1.75} aria-hidden />이 아이 삭제하기
            </button>
            <p className="text-13 text-muted">삭제하면 이 아이의 복약 기록과 건강 기록이 모두 사라지고 되돌릴 수 없어요.</p>
          </div>
        )}
      </Body>
      <AlertDialog
        open={Boolean(duplicate)}
        title="이미 등록된 아이가 있어요"
        description={
          duplicate?.length === 1
            ? `${duplicate[0].name}(${duplicate[0].birth}) 아이가 이미 등록되어 있어요. 같은 아이라면 기존 정보를 고쳐 주세요.`
            : duplicate?.length > 1
              ? `${duplicate[0].name}(${duplicate[0].birth}) 아이가 이미 ${duplicate.length}명 등록되어 있어요. 아이 목록에서 고칠 아이를 골라 주세요.`
              : '이름과 생년월일이 같은 아이가 이미 등록되어 있어요. 같은 아이라면 기존 정보를 고쳐 주세요.'
        }
      >
        <div className="flex flex-col gap-2">
          <Button className="w-full" onClick={openExisting}>기존 아이 정보 수정하기</Button>
          <Button variant="secondary" className="w-full" onClick={() => setDuplicate(null)}>취소</Button>
        </div>
      </AlertDialog>
      <AlertDialog
        open={leaveAsk}
        title="저장하지 않은 내용이 있어요"
        description="지금 나가면 고친 아이 정보가 저장되지 않아요."
      >
        <div className="flex flex-col gap-2">
          <Button className="w-full" onClick={() => setLeaveAsk(false)}>계속 작성하기</Button>
          <Button variant="secondary" className="w-full" onClick={() => { setLeaveAsk(false); back('children'); }}>저장하지 않고 나가기</Button>
        </div>
      </AlertDialog>
    </AppShell>
  );
}

/**
 * S-02 아이 추가 — 보호자 동의 팝업에서 세 가지 필수 동의를 마친 뒤에만 열려요.
 * 동의는 이 화면으로 넘어올 때 받은 값(location.state.consent)을 써요. 주소로 바로 들어오면 아이 목록으로 돌려보내요.
 */
export function ChildAddScreen(props) {
  const { state } = useLocation();
  const { addChild, childList } = useSelectedChild();
  const consent = state?.consent;
  if (!hasAllConsents(consent)) return <Navigate to="/children" replace />;
  const save = async (values) => {
    // 마지막 저장 때도 필수 동의를 한 번 더 확인해요. API로 보낼 본문(명세 3번)의 consent_agreed가 true여야 해요.
    const request = toChildCreateRequest(values, consent);
    if (!hasAllConsents(consent) || request.consent_agreed !== true) {
      props.go('children', undefined, { replace: true });
      return;
    }
    // POST /api/v1/children — 성공했을 때만 목록에 넣어요. 실패하면 폼이 서버 문구를 보여 줘요. 동의 시각은 서버가 남겨요.
    const added = await addChild(request);
    // 만 14세 미만이면 서버가 가입 이메일로 인증번호를 보내요. 목록 화면에서 번호를 넣는 창을 바로 띄워요.
    const next = added.consent?.guardian_confirm_required ? { confirmChildId: added.id } : undefined;
    // 등록을 마치면 이 화면을 기록에서 바꿔치기해서, 받은 동의도 함께 사라져요.
    props.go('children', next, { replace: true });
  };
  // 등록을 취소하면 이번 동의를 지우고 돌아가요. 앞으로 가기로 다시 들어와도 동의 팝업부터 다시 받아요.
  const cancel = (fallback) => {
    window.history.replaceState({ ...window.history.state, usr: null }, '');
    props.back(fallback);
  };
  return (
    <ChildForm
      {...props}
      back={cancel}
      title="아이 추가"
      initial={{ name: '', gender: null, birth: '', weight: '', allergies: [], note: '' }}
      onSave={save}
      extraValidate={validateNewChildAge}
      findDuplicate={(values) => findSameChildren(childList, values)}
    />
  );
}

/** 아이 추가 연령 — 만 19세 미만만 등록해요(API 명세 v2.0 3번). */
function validateNewChildAge({ birth }) {
  const age = fullAge(parseBirth(birth));
  return age !== null && age >= CHILD_AGE_LIMIT ? { birth: `만 ${CHILD_AGE_LIMIT}세 미만 자녀만 등록할 수 있어요.` } : {};
}

/**
 * S-02 아이 정보 편집 — 목록의 편집 버튼에서 넘겨준 아이를 고쳐요.
 * 저장은 PATCH /api/v1/children/{id}, 삭제는 DELETE /api/v1/children/{id}. 서버에서 성공했을 때만 화면에 반영해요.
 */
export function ChildEditScreen(props) {
  const { state } = useLocation();
  const { childList, childId, updateChild, removeChild, refreshChildren } = useSelectedChild();
  const { forgetChild, forgetHealth } = useRecords();
  const [confirming, setConfirming] = useState(false);
  const [consentNotice, setConsentNotice] = useState('');
  const child = childList.find((c) => c.id === (state?.childId ?? childId));
  if (!child) return <Navigate to="/children" replace />;
  const remove = async () => {
    // 서버에서 지운 뒤에만 이번 방문의 복약 체크·기록·알림 설정을 지우고 목록에서 빼요. 실패하면 팝업에 문구가 남아요.
    const rest = childList.filter((c) => c.id !== child.id);
    const nextChild = childId === child.id ? rest[0] ?? null : null;
    await removeChild(child.id);
    forgetChild(child.id);
    // 보고 있던 아이를 지웠으면 지금 누구를 보고 있는지 알려 줘요(조용히 바뀌지 않게).
    const notice = childId === child.id
      ? nextChild ? `${child.name}의 정보를 삭제했어요. 지금은 ${nextChild.name}의 기록을 보고 있어요.` : `${child.name}의 정보를 삭제했어요. 등록된 아이가 없어요.`
      : `${child.name}의 정보를 삭제했어요.`;
    props.go('children', { notice }, { replace: true });
  };
  // 등록 뒤 시간이 지나 만 19세가 된 아이도 다른 항목은 고칠 수 있게, 생년월일을 바꿨을 때만 나이를 확인해요.
  const validateEditedAge = (values) =>
    String(values.birth).trim() === child.birth.replaceAll('.', '-') ? {} : validateNewChildAge(values);
  return (
    <>
      <ChildForm
        // 건강정보 동의를 철회하면 서버가 알레르기·특이사항을 지워요. 폼을 새 값으로 다시 그려서 지운 값을 다시 저장하지 않게 해요.
        key={`${child.id}-${child.consent?.health_agreed ?? ''}`}
        {...props}
        title={`${child.name} 정보 편집`}
        initial={child}
        onSave={async (values) => {
          await updateChild(child.id, values);
          props.back('children');
        }}
        onDelete={() => setConfirming(true)}
        extraValidate={validateEditedAge}
        healthLocked={child.consent?.health_agreed === false}
        // 이름·생년월일을 바꿀 때만 다른 아이와 겹치는지 봐요. 이미 등록된 중복 아이도 체중·알레르기는 고칠 수 있어요.
        findDuplicate={(values) => (sameIdentity(values, child) ? [] : findSameChildren(childList, values, child.id))}
        extra={
          <ChildConsentPanel
            child={child}
            onChanged={refreshChildren}
            onHealthWithdrawn={() => forgetHealth(child.id)}
            notice={consentNotice}
            setNotice={setConsentNotice}
          />
        }
      />
      <DeleteChildModal open={confirming} name={child.name} onClose={() => setConfirming(false)} onConfirm={remove} />
    </>
  );
}

/**
 * 아이 삭제 재확인 — 되돌릴 수 없다는 점을 알리고, 아이 이름을 그대로 입력해야 삭제 버튼이 켜져요.
 */
function DeleteChildModal({ open, name, onClose, onConfirm }) {
  const [typed, setTyped] = useState('');
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState('');
  const matches = typed.trim() === name;
  const close = () => {
    if (deleting) return;
    setTyped('');
    setError('');
    onClose();
  };
  // onConfirm은 서버 삭제를 기다려요. 성공하면 화면이 아이 목록으로 바뀌고, 실패하면 서버 문구를 보여 줘요.
  const confirm = async () => {
    if (!matches || deleting) return;
    setDeleting(true);
    setError('');
    try {
      await onConfirm();
    } catch (failure) {
      setError(failure.message || '삭제하지 못했어요. 잠시 후 다시 시도해 주세요.');
      setDeleting(false);
    }
  };
  return (
    <Modal open={open} onClose={close} title={`${name} 삭제`} className="max-w-[440px]">
      <form
        className="flex flex-col gap-5 p-5"
        onSubmit={(e) => {
          e.preventDefault();
          confirm();
        }}
      >
        <div role="alert" className="flex gap-3 rounded-lg border border-danger/30 bg-danger-soft px-4 py-3.5">
          <AlertTriangle size={20} strokeWidth={2} className="mt-0.5 shrink-0 text-danger" aria-hidden />
          <div className="flex flex-col gap-1">
            <p className="text-15 font-bold text-danger">삭제하면 복구할 수 없어요</p>
            <p className="text-14 text-ink">
              {name}의 프로필과 복약 기록, 건강 기록, 복약 가이드가 모두 영구적으로 지워져요. 삭제한 뒤에는 다시 되살릴 수 없어요.
            </p>
          </div>
        </div>
        <Field
          label={<>확인을 위해 아이 이름 <strong className="font-bold text-ink">{name}</strong>을(를) 입력해 주세요</>}
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          placeholder="아이 이름 입력"
          data-autofocus
          autoComplete="off"
          helper={matches ? '이름이 확인됐어요.' : '이름이 정확히 같아야 삭제할 수 있어요.'}
        />
        {error && <p role="alert" className="rounded-lg border border-danger/30 bg-danger-soft px-4 py-3 text-14 font-medium text-danger">{error}</p>}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button variant="secondary" onClick={close} disabled={deleting}>취소</Button>
          <button
            type="submit"
            disabled={!matches || deleting}
            className="inline-flex h-13 items-center justify-center rounded-lg bg-danger px-5 text-16 font-semibold text-on-brand transition-colors hover:bg-danger-hover disabled:cursor-not-allowed disabled:bg-sunk disabled:text-muted"
          >
            {deleting ? '삭제하는 중' : '영구 삭제하기'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
