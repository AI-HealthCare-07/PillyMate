/**
 * 처방 등록 흐름(처방 올리기 → 읽는 중 → 확인 → 가이드 만들기)에서 화면끼리 넘기는 임시 데이터. 모두 메모리에만 있어요.
 * 새로고침·로그아웃(앱을 새로 불러와요) 때 사라지고, 의료 정보·사진을 브라우저 저장소에 남기지 않아요.
 * 서버에 저장된 처방 내용(병원·날짜·병명·약)은 여기 두지 않고, 확인 화면이 처방 번호로 상세 API에서 받아요.
 *
 * 1. draft — 가이드 연결용 처방 번호·아이 번호 두 값만. 가이드 만드는 중·실패 화면(guide.jsx, 가이드 담당)이
 *    이동 상태 없이 이 값으로 처방을 찾아요(확정 직후, 홈·건강기록의 '가이드 만들기', '처방 내용 다시 보기').
 * 2. uploadDrafts — 처방 올리기에서 고른 사진. **아이별 → 문서 종류별**로 따로 둬요.
 *    사진을 읽어 '확인 전' 처방이 생기면 그 처방 번호(registeredPrescriptionId)를 붙여 같은 사진을 다시 읽을 때 물어봐요(중복 등록 방지).
 * 3. confirmEdits — 확인 화면에서 확정 전에 고친 약·병명·증상·기저질환·날짜(처방 번호별). 확정 전 임시 저장 API가 없어서 여기 둬요.
 * 4. retakeCarry — 다시 찍을 때 바로 다음 사진 한 번에만 이어 줄 병명·증상·기저질환.
 *
 * 처방을 확정·삭제하거나 아이를 삭제하면 forgetPrescriptionDrafts / forgetChildDrafts로 그 처방·아이의 값을 함께 지워요.
 */
import { addUnsavedSource, notifyUnsaved } from '../state/unsaved.js';

const TYPES = ['PRESCRIPTION', 'PILL_BAG'];

let draft = null;
const uploadDrafts = new Map();
const confirmEdits = new Map();
let retakeCarry = null;

/* ── 사진 미리보기 주소(object URL) — 어디서도 쓰지 않을 때만 해제해요 ── */
function previewInUse(url) {
  for (const d of uploadDrafts.values()) {
    if (Object.values(d.types).some((t) => t?.previewUrl === url)) return true;
  }
  return false;
}
function releasePreview(url) {
  if (url && url.startsWith('blob:') && !previewInUse(url)) URL.revokeObjectURL(url);
}

/* ── 가이드 연결용 처방 번호·아이 번호 ── */
export function setPrescriptionDraft(next) {
  draft = next?.prescriptionId ? { prescriptionId: next.prescriptionId, childId: next.childId ? String(next.childId) : null } : null;
}
export function getPrescriptionDraft() { return draft; }
export function clearPrescriptionDraft() { draft = null; }

/**
 * 확정했지만 가이드가 없는 처방의 가이드를 만들러 가요(홈·건강기록). 실제 처방 번호로 기존 가이드 흐름
 * (가이드 만드는 중 → 가이드 화면 / 실패 화면, guide.jsx)을 그대로 써요.
 */
export function startGuideFor({ prescriptionId, childId }, go) {
  setPrescriptionDraft({ prescriptionId, childId });
  go('guide-loading');
}

/* ── 처방 올리기 작성 중 값 (아이별 → 문서 종류별) ── */
const emptyType = () => ({ file: null, previewUrl: '', registeredPrescriptionId: null });

/** 그 아이가 마지막으로 고른 문서 종류. 없으면 처방전. */
export function getUploadSourceType(childId) {
  return (childId && uploadDrafts.get(String(childId))?.sourceType) || 'PRESCRIPTION';
}
export function saveUploadSourceType(childId, sourceType) {
  if (!childId) return;
  const key = String(childId);
  const before = uploadDrafts.get(key) ?? { sourceType: 'PRESCRIPTION', types: {} };
  uploadDrafts.set(key, { ...before, sourceType });
}

/** 그 아이·그 문서 종류로 고른 사진. 없으면 빈 값. */
export function getUploadTypeDraft(childId, sourceType) {
  return { ...emptyType(), ...(childId ? uploadDrafts.get(String(childId))?.types[sourceType] : null) };
}
/** 모든 종류의 작성 중 값 { PRESCRIPTION: {...}, PILL_BAG: {...} } — 다른 종류에 고른 사진이 있는지 안내할 때 써요. */
export function getUploadTypeDrafts(childId) {
  return Object.fromEntries(TYPES.map((t) => [t, getUploadTypeDraft(childId, t)]));
}

/** 그 아이·그 문서 종류의 작성 중 값을 바꿔요. patch에 없는 값은 그대로 둬요. */
export function saveUploadTypeDraft(childId, sourceType, patch) {
  if (!childId) return;
  const key = String(childId);
  const before = uploadDrafts.get(key) ?? { sourceType: 'PRESCRIPTION', types: {} };
  const old = before.types[sourceType];
  uploadDrafts.set(key, { ...before, types: { ...before.types, [sourceType]: { ...emptyType(), ...old, ...patch } } });
  if (old?.previewUrl && 'previewUrl' in patch && old.previewUrl !== patch.previewUrl) releasePreview(old.previewUrl);
  notifyUnsaved();
}

/** 그 아이·그 문서 종류의 작성 중 값을 지워요(그 종류로 처방 확정을 마쳤을 때). 다른 종류 값은 그대로예요. */
export function clearUploadTypeDraft(childId, sourceType) {
  if (!childId) return;
  const entry = uploadDrafts.get(String(childId));
  const old = entry?.types[sourceType];
  if (!old) return;
  const { [sourceType]: _removed, ...rest } = entry.types;
  uploadDrafts.set(String(childId), { ...entry, types: rest });
  releasePreview(old.previewUrl);
  notifyUnsaved();
}

/** 이 처방을 만든 사진의 작성 값 위치 — { childId, sourceType, entry }. 없으면 null. */
export function findUploadByPrescription(prescriptionId) {
  if (!prescriptionId) return null;
  for (const [childId, d] of uploadDrafts) {
    for (const [sourceType, entry] of Object.entries(d.types)) {
      if (entry?.registeredPrescriptionId != null && String(entry.registeredPrescriptionId) === String(prescriptionId)) return { childId, sourceType, entry };
    }
  }
  return null;
}

/* ── 확인 화면에서 확정 전에 고친 값 (처방 번호별) ── */
export const getConfirmEdits = (prescriptionId) => (prescriptionId ? confirmEdits.get(String(prescriptionId)) ?? null : null);
/** edits: { meds, disease, diseaseUnknown, symptoms, note, codesAnswer, pickedDate }. childId는 아이를 지울 때 함께 지우려고 같이 둬요. */
export function saveConfirmEdits(prescriptionId, childId, edits) {
  if (prescriptionId) confirmEdits.set(String(prescriptionId), { ...edits, childId: childId ? String(childId) : null });
  notifyUnsaved();
}
export function clearConfirmEdits(prescriptionId) {
  if (prescriptionId) confirmEdits.delete(String(prescriptionId));
  notifyUnsaved();
}

/* ── 다시 찍을 때 이어 줄 값 (한 번만) ──
 * 확인 화면에서 적은 병명·증상·기저질환을 바로 다음 사진에만 이어 줘요. 처방 올리기 화면에는 이 칸이 없어서,
 * 오래 두면 보이지 않는 값이 다른 처방에 섞여요. 그래서 다른 화면으로 가거나 아이·문서 종류를 바꾸면 지워요. */
/** values: { disease, diseaseUnknown, symptoms, note }. 적은 값이 없으면 남기지 않아요. */
export function setRetakeCarry(childId, sourceType, values) {
  const filled = childId && (values.disease || values.diseaseUnknown || values.symptoms.length || values.note);
  retakeCarry = filled ? { childId: String(childId), sourceType, values } : null;
  notifyUnsaved();
}
export function clearRetakeCarry() {
  if (!retakeCarry) return;
  retakeCarry = null;
  notifyUnsaved();
}
/** 처방 올리기에서 고른 아이·문서 종류가 다르면 지워요. */
export function dropOtherRetakeCarry(childId, sourceType) {
  if (retakeCarry && (retakeCarry.childId !== String(childId) || retakeCarry.sourceType !== sourceType)) clearRetakeCarry();
}
/** 새 사진을 읽어 생긴 처방의 확인 화면에 값을 옮기고 지워요. */
export function moveRetakeCarry(prescriptionId, childId, sourceType) {
  dropOtherRetakeCarry(childId, sourceType);
  if (!retakeCarry) return;
  saveConfirmEdits(prescriptionId, childId, retakeCarry.values);
  clearRetakeCarry();
}

/* ── 정리 ── */

/**
 * 처방을 확정·삭제했을 때 그 처방의 임시 데이터를 지워요. 서버 요청이 성공한 뒤에만 불러요.
 * 그 사진을 고른 종류의 값만 지우고, 다른 종류의 사진은 그대로예요.
 */
export function forgetPrescriptionDrafts(prescriptionId) {
  if (!prescriptionId) return;
  clearConfirmEdits(prescriptionId);
  if (draft && String(draft.prescriptionId) === String(prescriptionId)) draft = null;
  const found = findUploadByPrescription(prescriptionId);
  if (found) clearUploadTypeDraft(found.childId, found.sourceType);
}

/** 아이를 삭제했을 때 그 아이의 작성 값·고친 값·가이드 연결 값을 모두 지워요. 서버 삭제가 성공한 뒤에만 불러요. */
export function forgetChildDrafts(childId) {
  if (!childId) return;
  const key = String(childId);
  const before = uploadDrafts.get(key);
  uploadDrafts.delete(key);
  for (const entry of Object.values(before?.types ?? {})) releasePreview(entry?.previewUrl);
  for (const [id, edits] of confirmEdits) if (edits.childId === key) confirmEdits.delete(id);
  if (draft?.childId === key) draft = null;
  if (retakeCarry?.childId === key) retakeCarry = null;
  notifyUnsaved();
}

/* ── 새로고침하면 사라지는 값 ── */
addUnsavedSource(() => ([...uploadDrafts.values()].some((d) => Object.values(d.types).some((t) => t?.file))
  ? '처방 올리기에 고른 사진' : null), { keptOnMove: true });
const EDITS_LABEL = '처방 확인 화면에서 고친 내용';
addUnsavedSource(() => (confirmEdits.size ? EDITS_LABEL : null), { keptOnMove: true });
// 다시 찍기로 이어 줄 값은 처방 등록 화면을 벗어나면 지워요(App의 useForgetRetakeCarry).
addUnsavedSource(() => (retakeCarry ? EDITS_LABEL : null));
