/**
 * 처방 등록 흐름(처방 올리기 → 읽는 중 → 확인 → 가이드 만들기)에서 화면끼리 넘기는 임시 데이터. 모두 메모리에만 있어요.
 * 새로고침·로그아웃(앱을 새로 불러와요) 때 사라지고, 의료 정보·사진을 브라우저 저장소에 남기지 않아요.
 * 서버에 저장된 처방 정보는 이 파일이 아니라 서버(처방 상세 API·records)에서 받아요.
 *
 * 1. draft — 지금 진행 중인 처방 한 건: 처방 번호, 아이, 문서 종류, 사진 미리보기, 서버가 읽은 내용(ocr·ocrMeds), 가이드 id.
 *    upload(읽는 중)·confirm·guide(가이드 만드는 중·가이드 화면, 가이드 담당 파일)가 함께 써요.
 * 2. uploadDrafts — 처방 올리기에서 작성 중인 값. **아이별**, 사진은 **문서 종류별**로 따로 둬요.
 *    upload가 쓰고, 확정을 마치거나(confirm) 아이를 지우면(selectedChild) 정리해요.
 * 두 데이터가 같은 사진 미리보기 주소(object URL)를 함께 쓰므로, 어느 쪽에서도 쓰지 않을 때만 해제하려고 한 파일에 둬요.
 */
let draft = null;
const uploadDrafts = new Map();

/** 미리보기 주소(object URL)를 아직 어딘가에서 쓰는지 — 쓰는 곳이 없을 때만 해제해요. */
function previewInUse(url) {
  if (!url) return false;
  if (draft?.previewUrl === url) return true;
  for (const d of uploadDrafts.values()) {
    if (Object.values(d.photos).some((p) => p?.previewUrl === url)) return true;
  }
  return false;
}
function releasePreview(url) {
  if (url && url.startsWith('blob:') && !previewInUse(url)) URL.revokeObjectURL(url);
}

export function setPrescriptionDraft(next) {
  const old = draft?.previewUrl;
  draft = next;
  if (old && old !== next?.previewUrl) releasePreview(old);
}
export function getPrescriptionDraft() { return draft; }

/**
 * 확정했지만 가이드가 없는 처방의 가이드를 만들러 가요(홈·건강기록). 실제 처방 번호로 기존 가이드 흐름
 * (가이드 만드는 중 → 가이드 화면 / 실패 화면, guide.jsx)을 그대로 써요. 가이드 id는 g{건강기록 id} = grx{처방 번호}.
 */
export function startGuideFor({ prescriptionId, childId }, go) {
  setPrescriptionDraft({ prescriptionId, childId: String(childId), guideId: `grx${prescriptionId}` });
  go('guide-loading');
}
export function clearPrescriptionDraft() {
  const old = draft?.previewUrl;
  draft = null;
  releasePreview(old);
}

/* ── 처방 올리기 작성 중 값 (아이별) ── */
const emptyUpload = () => ({ sourceType: 'PRESCRIPTION', disease: '', note: '', photos: {} });

/** 그 아이의 작성 중 값. 없으면 빈 값. photos: { PRESCRIPTION: { file, previewUrl }, PILL_BAG: … } */
export function getUploadDraft(childId) {
  return (childId && uploadDrafts.get(String(childId))) || emptyUpload();
}

/** 그 아이의 작성 중 값을 바꿔요. patch에 없는 값은 그대로 둬요. */
export function saveUploadDraft(childId, patch) {
  if (!childId) return;
  const key = String(childId);
  const before = uploadDrafts.get(key) ?? emptyUpload();
  const next = { ...before, ...patch, photos: { ...before.photos, ...(patch.photos ?? {}) } };
  uploadDrafts.set(key, next);
  for (const [type, photo] of Object.entries(before.photos)) {
    if (photo?.previewUrl && next.photos[type]?.previewUrl !== photo.previewUrl) releasePreview(photo.previewUrl);
  }
}

/** 그 아이의 작성 중 값을 지워요(처방 확정을 마쳤거나 아이를 삭제했을 때). */
export function clearUploadDraft(childId) {
  if (!childId) return;
  const key = String(childId);
  const before = uploadDrafts.get(key);
  uploadDrafts.delete(key);
  for (const photo of Object.values(before?.photos ?? {})) releasePreview(photo?.previewUrl);
}
