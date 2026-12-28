import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { guardianIdOf } from '../api/authSession.js';
import { forgetChildDrafts } from '../screens/fe2Draft.js';
import { createChild, deleteChild, fetchChildren, hasLoginToken, updateChild as patchChild } from '../api/children.js';
import { saysNoAllergy } from '../data/allergyEntry.js';
import { canRegisterPrescription } from '../data/consents.js';

const LEGACY_STORAGE_KEY = 'pillymate.selectedChildId';
const SelectedChildContext = createContext(null);

/**
 * 마지막으로 고른 아이는 보호자(계정)마다 따로 기억해요: pillymate.selectedChildId.{보호자 번호}.
 * 예전 키(계정 구분 없음)는 같은 계정의 값일 수 있어서 처음 한 번만 후보로 쓰고 지워요.
 * 후보 id는 서버에서 받은 내 아이 목록에 있을 때만 써요(다른 계정의 아이가 골라지지 않아요).
 */
const storageKey = () => {
  const guardianId = guardianIdOf();
  return guardianId ? `${LEGACY_STORAGE_KEY}.${guardianId}` : null;
};

function readStored() {
  try {
    const key = storageKey();
    // 이 탭에서 고른 아이가 먼저예요. 다른 탭에서 바꿔도 새로고침 뒤에 그대로예요.
    return (key && (sessionStorage.getItem(key) || localStorage.getItem(key))) || localStorage.getItem(LEGACY_STORAGE_KEY);
  } catch {
    return null;
  }
}

/** 고른 아이를 이 계정 몫으로 기억해요. 목록 Provider 밖(초대 수락 화면)에서는 이것만 불러도 다음 화면이 그 아이로 열려요. */
export function rememberChild(id) {
  try {
    localStorage.removeItem(LEGACY_STORAGE_KEY);
    const key = storageKey();
    if (!key) return;
    for (const storage of [sessionStorage, localStorage]) {
      if (id) storage.setItem(key, id);
      else storage.removeItem(key);
    }
  } catch {
    // 저장이 막힌 브라우저에서는 이번 방문 동안만 유지돼요.
  }
}

/** '2022.03.14', '2022-03-14', '20220314' 모두 받아서 Date로 바꿔요. 날짜가 아니면 null. */
export function parseBirth(text) {
  const m = String(text ?? '').replace(/\s/g, '').match(/^(\d{4})[.\-/]?(\d{1,2})[.\-/]?(\d{1,2})\.?$/);
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const date = new Date(y, mo - 1, d);
  return date.getFullYear() === y && date.getMonth() === mo - 1 && date.getDate() === d ? date : null;
}

// 같은 아이인지 볼 때 쓰는 값 — 이름은 공백을 모두 빼고 영문 대소문자를 구분하지 않아요(서버 children.child_name_key와 같게).
const nameKey = (name) => String(name ?? '').normalize('NFC').replace(/\s+/g, '').toLowerCase();
const birthKey = (text) => {
  const b = parseBirth(text);
  return b ? `${b.getFullYear()}-${b.getMonth() + 1}-${b.getDate()}` : null;
};

/** 이름·생년월일이 같은지 (체중·성별·알레르기는 보지 않아요). birth는 2022.03.14·2022-03-14 모두 받아요. */
export function sameIdentity(a, b) {
  return nameKey(a.name) === nameKey(b.name) && birthKey(a.birth) === birthKey(b.birth);
}

/**
 * 같은 보호자의 아이 목록에서 이름·생년월일이 같은 아이들. excludeId(편집 중인 아이 자신)는 빼요. 없으면 [].
 * 이 기능 전에 등록된 중복이 있으면 여러 명일 수 있어요.
 */
export function findSameChildren(list, values, excludeId = null) {
  if (!nameKey(values.name) || !birthKey(values.birth)) return [];
  return list.filter((c) => c.id !== excludeId && sameIdentity(c, values));
}

/** 만 나이 — 돌 전이면 개월 수로 */
function ageOf(birth, today = new Date()) {
  let months = (today.getFullYear() - birth.getFullYear()) * 12 + today.getMonth() - birth.getMonth();
  if (today.getDate() < birth.getDate()) months -= 1;
  return months < 12 ? `${Math.max(months, 0)}개월` : `만 ${Math.floor(months / 12)}세`;
}

const kgOf = (text) => {
  const n = Number(String(text ?? '').replace(/[^\d.]/g, ''));
  return n > 0 ? n : null;
};

/**
 * 편집 폼 값 → 자녀 수정 요청 본문(PATCH /children/{id}). 지금 정보와 달라진 항목만 넣어요.
 * 생년월일을 그대로 두면 보내지 않아서, 등록 뒤 만 19세가 된 아이도 체중·알레르기는 고칠 수 있어요.
 * 비운 체중·알레르기·특이사항은 null로 보내 서버에서도 비워요.
 */
export function toChildUpdateRequest({ name, gender, birth, weight, allergies, note }, current) {
  const body = {};
  const nextName = String(name ?? '').trim();
  if (nextName !== current.name) body.name = nextName;
  // 성별: 바꿨을 때만 보내요. 필수 항목이라 비우지는 않아요.
  if (gender && gender !== current.gender) body.gender = gender;
  const nextBirth = String(birth ?? '').trim();
  if (nextBirth !== current.birth.replaceAll('.', '-')) body.birth_date = nextBirth;
  const nextWeight = kgOf(weight);
  if (nextWeight !== kgOf(current.weight)) body.weight_kg = nextWeight;
  const nextAllergies = (allergies ?? []).filter((a) => a !== '없음').join(', ') || null;
  if (nextAllergies !== (current.allergies.join(', ') || null)) body.allergies = nextAllergies;
  const nextNote = String(note ?? '').trim() || null;
  if (nextNote !== (current.note.trim() || null)) body.notes = nextNote;
  return body;
}

/** 서버 자녀(명세 3·4번 응답) → 화면에서 쓰는 아이 정보. id는 화면 전체가 문자열로 다뤄서 바꿔 둬요. */
function fromServerChild(c) {
  const b = parseBirth(c.birth_date);
  const pad = (n) => String(n).padStart(2, '0');
  // 예전에 '없어요'라고 적어 저장한 것은 알레르기 이름이 아니라 빼요.
  const list = (c.allergies ?? '').split(',').map((a) => a.trim()).filter((a) => a && !saysNoAllergy(a));
  return {
    id: String(c.child_id),
    name: c.name,
    // 'MALE' | 'FEMALE' | null(성별이 필수가 되기 전에 고르지 않고 등록한 아이)
    gender: c.gender === 'MALE' || c.gender === 'FEMALE' ? c.gender : null,
    birth: `${b.getFullYear()}.${pad(b.getMonth() + 1)}.${pad(b.getDate())}`,
    age: ageOf(b),
    weight: c.weight_kg === null || c.weight_kg === undefined ? '' : `${c.weight_kg}kg`,
    allergies: list,
    allergy: list.length ? `${list.join(', ')} 알레르기` : null,
    note: c.notes ?? '',
    // OWNER(내가 등록) | CAREGIVER(공유받음). 동의 관리는 주보호자(OWNER)만 해요.
    role: c.role === 'CAREGIVER' ? 'CAREGIVER' : 'OWNER',
    // 서버 동의 상태 { health_agreed, child_consent_required, child_agreed, grace_until, can_register_prescription }.
    // 예전 서버라 없으면 null — 처방 올리기를 막지 않아요(서버가 다시 확인해요).
    // can_register_prescription은 필요한 동의가 모두 끝났는지까지 본 값이에요(data/consents.js).
    consent: c.consent ? { ...c.consent, can_register_prescription: canRegisterPrescription(c.consent) } : null,
  };
}

/**
 * 아이 목록과 지금 보는 아이. 상단 아이 칩이나 '아이 바꾸기'에서 고르면 기록·처방 올리기·메뉴가 모두 이 아이 기준으로 바뀌어요.
 * 목록은 로그인한 보호자의 자녀를 서버(GET /children)에서 받아 와요. 아이 추가는 POST /children,
 * 수정은 PATCH /children/{id}, 삭제는 DELETE /children/{id}로 서버에 저장해서 새로고침·재로그인 뒤에도 그대로예요.
 * 새로고침해도 유지되도록 브라우저에는 고른 아이 id만 저장해요. 아이 정보(의료 정보)는 브라우저 저장소에 남기지 않아요.
 */
export function SelectedChildProvider({ children: content }) {
  const [childList, setChildList] = useState([]);
  const [childId, setChildId] = useState(readStored);
  // idle: 아직 안 불러옴(로그인 전) · loading · ready · error
  const [status, setStatus] = useState('idle');
  const [loadError, setLoadError] = useState('');
  // 앱 시작과 MY 진입이 겹치면 같은 요청이 동시에 나가요. 진행 중인 요청이 있으면 그걸 같이 기다려요.
  const inflight = useRef(null);

  const selectChild = useCallback((id) => {
    setChildId(id);
    rememberChild(id);
  }, []);

  /** 서버에서 받은 목록을 화면에 반영해요. 보던 아이가 목록에 없으면 첫 아이로 바꿔요. */
  const applyList = useCallback((rows) => {
    const list = rows.map(fromServerChild);
    setChildList(list);
    setChildId((current) => {
      const next = list.some((c) => c.id === current) ? current : (list[0]?.id ?? null);
      rememberChild(next);
      return next;
    });
    setLoadError('');
    setStatus('ready');
    return list;
  }, []);

  /**
   * 서버에서 내 자녀 목록을 다시 받아요. 앱을 열 때(로그인 직후 포함)와 MY에 들어올 때 불러요.
   * quiet: 다른 보호자가 바꾼 것을 받을 때 — 불러오는 중·실패 표시로 바꾸지 않아 화면이 깜빡이지 않아요.
   * 이 호출이 새로 받아 반영했으면 true.
   */
  const refreshChildren = useCallback(async ({ quiet = false } = {}) => {
    if (!hasLoginToken()) {
      setChildList([]);
      setStatus('idle');
      return false;
    }
    if (inflight.current) {
      await inflight.current.catch(() => {}); // 실패 처리는 먼저 보낸 쪽이 해요.
      return false; // 먼저 보낸 요청은 바뀌기 전 값일 수 있어요.
    }
    if (!quiet) {
      setStatus('loading');
      setLoadError('');
    }
    inflight.current = fetchChildren();
    try {
      applyList(await inflight.current);
      return true;
    } catch (error) {
      // 목록을 비우지 않아요 — 실패를 '아이 없음'으로 보이면 보호자가 아이를 다시 등록할 수 있어요.
      // 직전 목록(있으면)을 그대로 두고 status='error'로 알려서 화면이 '다시 불러오기'를 보여 줘요.
      if (!quiet) {
        setLoadError(error.message);
        setStatus('error');
      }
      return false;
    } finally {
      inflight.current = null;
    }
  }, [applyList]);

  /**
   * 지금 시점의 목록을 꼭 새로 받아 돌려줘요. 푸시를 눌렀을 때 그 아이가 아직 내 목록에 있는지 볼 때 써요.
   * 진행 중인 요청은 바뀌기 전 값일 수 있어 끝나기를 기다린 뒤 다시 보내요. 못 받으면 null이에요.
   */
  const loadLatestChildren = useCallback(async () => {
    while (inflight.current) await inflight.current.catch(() => {});
    if (!hasLoginToken()) return null;
    inflight.current = fetchChildren();
    try {
      return applyList(await inflight.current);
    } catch (error) {
      // 푸시로 새로 연 앱은 이 요청이 첫 목록이에요. 실패로 알려야 홈에 '다시 불러오기'가 나와요. 받아 둔 목록이 있으면 그대로 둬요.
      setLoadError(error.message);
      setStatus((current) => (current === 'ready' ? current : 'error'));
      return null;
    } finally {
      inflight.current = null;
    }
  }, [applyList]);

  useEffect(() => {
    refreshChildren();
  }, [refreshChildren]);

  // 다른 탭·기기에서 아이를 추가·수정·삭제했을 수 있어서, 이 탭으로 돌아오면 목록을 다시 받아요(요청 1건).
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === 'visible' && hasLoginToken()) refreshChildren();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, [refreshChildren]);

  // 불러오기에 실패한 상태면 네트워크가 돌아왔을 때 다시 받아요(탭 복귀 때는 위 리스너가 이미 다시 받아서 겹치지 않게 해요).
  useEffect(() => {
    if (status !== 'error') return undefined;
    const retry = () => refreshChildren();
    window.addEventListener('online', retry);
    return () => window.removeEventListener('online', retry);
  }, [status, refreshChildren]);

  /** 서버가 '없는 아이'(404)라고 하면 이미 지워졌거나 내 아이가 아니에요. 목록을 다시 받아 화면을 맞춰요. */
  const syncIfMissing = useCallback(
    (error) => {
      if (error?.status === 404) refreshChildren();
      throw error;
    },
    [refreshChildren],
  );

  /**
   * 서버에서 아이를 삭제하고(처방·가이드·원본 사진까지 함께), 성공했을 때만 목록에서 지워요.
   * 지금 보던 아이였다면 남은 첫 아이로 바꿔요. 실패하면 서버 문구를 담은 오류를 던져요.
   */
  const removeChild = useCallback(
    async (id) => {
      await deleteChild(id).catch(syncIfMissing);
      // 서버에서 지운 뒤에만 그 아이의 임시 데이터(처방 올리기 작성 값·사진, 확정 전 고친 값, 가이드 연결 번호)를 지워요.
      // 삭제 요청이 실패하면 위에서 오류가 나서 여기까지 오지 않아요(임시 데이터도 그대로).
      forgetChildDrafts(id);
      const rest = childList.filter((c) => c.id !== id);
      setChildList(rest);
      if (childId === id) selectChild(rest[0]?.id ?? null);
    },
    [childList, childId, selectChild, syncIfMissing],
  );

  /**
   * 서버에 아이를 등록하고, 성공하면 목록 끝에 넣어 바로 그 아이를 골라요.
   * request는 toChildCreateRequest() 결과(명세 3번 본문). 실패하면 서버 문구를 담은 오류를 던져요.
   */
  const addChild = useCallback(
    async (request) => {
      const child = fromServerChild(await createChild(request));
      setChildList((prev) => [...prev, child]);
      selectChild(child.id);
      return child;
    },
    [selectChild],
  );

  /**
   * 편집 폼 값으로 서버의 아이 정보를 고치고, 서버가 돌려준 값으로 목록을 바꿔요. 바뀐 항목이 없으면 요청하지 않아요.
   * 실패하면 서버 문구를 담은 오류를 던져요(폼 아래에 보여요).
   */
  const updateChild = useCallback(
    async (id, values) => {
      const current = childList.find((c) => c.id === id);
      if (!current) throw new Error('아이 정보를 찾을 수 없어요.');
      const body = toChildUpdateRequest(values, current);
      if (!Object.keys(body).length) return current;
      const updated = fromServerChild(await patchChild(id, body).catch(syncIfMissing));
      setChildList((prev) => prev.map((c) => (c.id === id ? updated : c)));
      return updated;
    },
    [childList, syncIfMissing],
  );

  const value = useMemo(
    () => ({
      childList,
      canAddChild: status === 'ready' && (!childList.length || childList.some((c) => c.role === 'OWNER')),
      childId,
      child: childList.find((c) => c.id === childId) ?? null,
      status,
      loadError,
      refreshChildren,
      loadLatestChildren,
      selectChild,
      addChild,
      updateChild,
      removeChild,
    }),
    [childList, childId, status, loadError, refreshChildren, loadLatestChildren, selectChild, addChild, updateChild, removeChild],
  );
  return <SelectedChildContext.Provider value={value}>{content}</SelectedChildContext.Provider>;
}

export function useSelectedChild() {
  const ctx = useContext(SelectedChildContext);
  if (!ctx) throw new Error('useSelectedChild는 SelectedChildProvider 안에서만 쓸 수 있어요.');
  return ctx;
}
