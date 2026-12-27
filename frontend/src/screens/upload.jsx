import { useCallback, useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { AlertTriangle, Camera, Check, Circle, EyeOff, FileText, RefreshCw, Upload } from 'lucide-react';
import { Button } from '../components/ui/Button.jsx';
import { Field } from '../components/ui/Field.jsx';
import { DiagnosisPicker, SymptomPicker } from '../components/rx/DiagnosisInput.jsx';
import { cleanDiagnosis } from '../data/diagnosisChoices.js';
import { filePicks, openPick } from '../data/filePicks.js';
import { Avatar, Panel, Segmented } from '../components/ui/misc.jsx';
import { useIsDesktop } from '../components/ui/useIsDesktop.js';
import { AlertDialog } from '../components/ui/AlertDialog.jsx';
import { AppShell, Body, Header } from '../components/ui/layout.jsx';
import { CameraHint } from '../components/rx/CameraHint.jsx';
import { RxPaper } from '../components/rx/RxPaper.jsx';
import { ConsentRequiredCard, isConsentBlocked } from '../components/child/ConsentRequired.jsx';
import { ChildSwitchSheet } from '../components/child/ChildSwitchSheet.jsx';
import { CheckRow } from '../components/child/AddChildConsent.jsx';
import { useUnsaved } from '../state/unsaved.js';
import { useSelectedChild } from '../state/selectedChild.jsx';
import {
  getUploadSourceType, getUploadTypeDraft, getUploadTypeDrafts, saveUploadSourceType, saveUploadTypeDraft, setPrescriptionDraft,
} from './fe2Draft.js';
import {
  ACCEPT_ATTRIBUTE,
  CAMERA_ACCEPT_ATTRIBUTE,
  imageFileProblem,
  isPdfFile,
  PDF_MASK,
  registerPrescription,
} from '../api/prescriptionRegistration.js';
import { DialogActions } from '../components/ui/DialogActions.jsx';

// 서버 OCR은 문서 종류마다 다른 양식으로 읽어요. 약봉투를 처방전으로 보내면 약을 찾지 못해요.
const SOURCE_TYPES = [
  { value: 'PRESCRIPTION', label: '처방전' },
  { value: 'PILL_BAG', label: '약봉투' },
];
const sourceLabel = (value) => SOURCE_TYPES.find((t) => t.value === value)?.label ?? '처방전';

/**
 * 찍기 전 가리기 안내 (REQ-REC-001, NFR-SEC-007). 처방전에는 이름·주민등록번호, 약봉투에는 이름이 적혀 있어요.
 * 가려도 읽기는 그대로예요: 이름·주민등록번호는 약을 읽는 데 쓰지 않아요.
 * 보관 기간은 app/services/prescription_image.py와 같아요(확정하면 바로 삭제, 확정하지 않으면 7일 뒤 삭제).
 * PDF는 손으로 가릴 수 없어서 따로 안내해요 (#226 리뷰).
 */
const maskTarget = (value) => (value === 'PILL_BAG' ? '아이 이름을' : '아이 이름과 주민등록번호를');
/**
 * 가리기 전에 사진 속 환자 이름과 지금 고른 아이를 보호자가 직접 맞춰 봐요(형제자매 처방을 다른 아이에게 올리지 않게).
 * 서버는 이름을 읽어도 결과에 넣지 않아서(NFR-SEC-007) 자동으로 견줄 수 없어요. 확인 표시는 이 화면에만 두고 저장하지 않아요:
 * 아이·사진 종류를 바꾸면 다시 확인해요.
 */
const NAME_CHECK_MSG = (name, type) => `${sourceLabel(type)}의 환자 이름이 ${name}인지 먼저 확인해 주세요.`;
const MASK_KEEP = '약 이름·용량·날짜는 가리지 마세요.';
const PHOTO_RETENTION = '사진은 처방을 확인하면 바로 지워요. 확인하지 않으면 7일 뒤 지워요.';

/**
 * S-03 처방 올리기 — 처방전·약봉투 사진을 골라 서버에서 읽어요.
 * 작성 중인 값은 아이별 → 문서 종류(처방전·약봉투)별로 따로 둬요(fe2Draft uploadDrafts). 아이를 바꾸면 화면이 그 아이의 값으로 바뀌고,
 * 종류를 바꾸면 그 종류의 사진·병명·특이사항이 보여요. 한 종류로 처방을 등록해도 다른 종류의 작성 값은 남아요.
 */
export function UploadScreen(props) {
  const { childId } = useSelectedChild();
  // 아이를 바꾸면 폼을 새로 그려서, 고르는 창은 폼 밖에 둬요.
  const [switching, setSwitching] = useState(false);
  return (
    <>
      <UploadForm key={childId ?? 'none'} {...props} onSwitchChild={() => setSwitching(true)} />
      <ChildSwitchSheet open={switching} onClose={() => setSwitching(false)} go={props.go} />
    </>
  );
}

const hasFiles = (event) => Array.from(event.dataTransfer?.types ?? []).includes('Files');

/**
 * 파일을 끌어다 놓기. dropProps를 놓을 칸에 붙여요.
 * 칸 밖에 놓으면 브라우저가 그 파일을 열면서 화면을 떠나므로(적던 내용이 사라져요), 이 화면에서는 막아요.
 */
function useFileDrop(onFiles) {
  const [dragging, setDragging] = useState(false);
  const depth = useRef(0); // 안쪽 요소를 지날 때마다 enter·leave가 와서 개수로 세요
  useEffect(() => {
    const block = (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      if (event.type === 'drop') {
        depth.current = 0;
        setDragging(false);
      }
    };
    window.addEventListener('dragover', block);
    window.addEventListener('drop', block);
    return () => {
      window.removeEventListener('dragover', block);
      window.removeEventListener('drop', block);
    };
  }, []);
  const dropProps = {
    onDragEnter: (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      depth.current += 1;
      setDragging(true);
    },
    onDragOver: (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = 'copy';
    },
    onDragLeave: (event) => {
      if (!hasFiles(event)) return;
      depth.current = Math.max(0, depth.current - 1);
      if (!depth.current) setDragging(false);
    },
    onDrop: (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      depth.current = 0;
      setDragging(false);
      const files = Array.from(event.dataTransfer.files);
      if (files.length) onFiles(files);
    },
  };
  return { dragging, dropProps };
}

function UploadForm({ go, back, onTab, onSwitchChild }) {
  const desktop = useIsDesktop();
  // 처방은 항상 지금 고른 아이의 약으로 올려요. '아이 바꾸기'를 누르면 이 화면에서 바로 바꿔요.
  const { childId: child, child: childInfo } = useSelectedChild();
  const [sourceType, setSourceTypeState] = useState(() => getUploadSourceType(child));
  // 종류별 작성 값 { PRESCRIPTION: { disease, diseaseUnknown, symptoms, note, file, previewUrl, registeredPrescriptionId }, PILL_BAG: … }
  const [types, setTypes] = useState(() => getUploadTypeDrafts(child));
  const current = types[sourceType];
  const { disease, diseaseUnknown, symptoms, note, file, previewUrl } = current;
  const isPdf = isPdfFile(file);
  const [error, setError] = useState('');
  const [rereadAsk, setRereadAsk] = useState(false);
  // 사진 속 이름이 고른 아이인지 확인했는지. 아이를 바꾸면 폼을 새로 그려서(key) 저절로 처음으로 돌아가요.
  const [nameChecked, setNameChecked] = useState(false);
  const nameCheckRef = useRef(null);
  const fileInput = useRef(null);
  const cameraInput = useRef(null);
  const uploadColumn = useRef(null);
  const [columnFits, setColumnFits] = useState(false);

  // 동의 카드나 긴 파일 이름 때문에 왼쪽 칸이 화면보다 길어지면 끝까지 스크롤할 수 있게 고정을 풀어요.
  useEffect(() => {
    if (!desktop) return undefined;
    const column = uploadColumn.current;
    // 상단바 56px과 위아래 여백 16px씩을 남겨요.
    const measure = () => setColumnFits(column.offsetHeight + 56 + 16 * 2 <= window.innerHeight);
    const observer = new ResizeObserver(measure);
    observer.observe(column);
    window.addEventListener('resize', measure);
    measure();
    return () => {
      observer.disconnect();
      window.removeEventListener('resize', measure);
    };
  }, [desktop]);

  // 바꿀 때마다 그 아이·그 종류의 작성 중 값에 남겨서, 다른 화면에 다녀와도 그대로예요.
  const setSourceType = (value) => {
    if (value !== sourceType) setNameChecked(false);
    setSourceTypeState(value);
    saveUploadSourceType(child, value);
    setError('');
  };
  const patchCurrent = (patch) => {
    saveUploadTypeDraft(child, sourceType, patch);
    setTypes((prev) => ({ ...prev, [sourceType]: { ...prev[sourceType], ...patch } }));
  };
  const setDisease = ({ value, unknown }) => patchCurrent({ disease: value, diseaseUnknown: unknown });
  const setSymptoms = (value) => patchCurrent({ symptoms: value });
  const setNote = (value) => patchCurrent({ note: value });

  const acceptFile = (selected) => {
    if (!selected) return;
    const problem = imageFileProblem(selected);
    if (problem) {
      setError(problem);
      return;
    }
    // 새 사진은 아직 읽지 않은 사진이라 이전 사진으로 만든 '확인 전' 처방 연결을 떼요.
    patchCurrent({ file: selected, previewUrl: URL.createObjectURL(selected), registeredPrescriptionId: null });
    setError('');
  };
  const chooseFile = (event) => {
    const selected = event.target.files?.[0];
    event.target.value = '';
    acceptFile(selected);
  };
  const { dragging, dropProps } = useFileDrop((files) => {
    if (files.length > 1) {
      setError('파일은 한 번에 하나만 올릴 수 있어요.');
      return;
    }
    acceptFile(files[0]);
  });

  // 읽는 중 화면에는 아이 번호와 종류만 넘기고, 사진·병명·특이사항은 그 화면이 작성 값에서 꺼내요.
  const read = () => go('reading', { childId: child, sourceType });
  // 동의가 없으면(건강정보 동의 철회, 법정대리인 확인 인증번호 미입력, 만 14세 이상 아이 본인 동의 없음) 새 처방을 올릴 수 없어요. 서버도 403으로 막아요.
  const consentBlocked = isConsentBlocked(childInfo);
  const startReading = () => {
    if (consentBlocked) return;
    if (!file || !previewUrl) {
      setError(`${sourceLabel(sourceType)} 사진이나 PDF를 먼저 선택해 주세요.`);
      return;
    }
    if (!child) {
      setError('아이를 먼저 선택해 주세요.');
      return;
    }
    if (!nameChecked) {
      setError(NAME_CHECK_MSG(childInfo?.name ?? '고른 아이', sourceType));
      const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      nameCheckRef.current?.scrollIntoView?.({ block: 'center', behavior: reduce ? 'instant' : 'smooth' });
      return;
    }
    // 이미 읽어서 '확인 전' 처방이 생긴 사진이면, 같은 처방이 또 생기지 않게 먼저 물어봐요.
    if (current.registeredPrescriptionId) {
      setRereadAsk(true);
      return;
    }
    read();
  };
  const openRegistered = () => {
    setRereadAsk(false);
    go('confirm', { prescriptionId: current.registeredPrescriptionId });
  };
  // 이름 확인에 체크하기 전에는 누를 수 없어요. 왜 안 눌리는지 버튼 위에 적어 줘요.
  const needsNameCheck = !consentBlocked && !nameChecked;
  const checkName = (v) => { setNameChecked(v); if (v) setError(''); };
  const nameCheckLabel = (
    <span className="text-14 font-medium text-ink">{childInfo?.name ?? '고른 아이'}의 {sourceType === 'PILL_BAG' ? '약봉투가' : '처방전이'} 맞아요</span>
  );
  // 모바일은 이름 확인 칸을 늘 보이는 아래 버튼 위에 둬요. 안내 상자에 두면 사진을 고른 뒤 체크하러 다시 위로 올라가야 해요.
  // 데스크톱은 안내 상자 안에 둬요. 두 칸은 같은 값을 쓰고 화면 너비에 따라 하나만 보여요.
  const readButton = (mobile) => (
    <div className="flex w-full flex-col gap-2">
      {mobile && !consentBlocked && (
        <CheckRow checked={nameChecked} onChange={checkName} className="min-h-11 rounded-md border border-edge/50 bg-surface px-3 py-2">
          {nameCheckLabel}
        </CheckRow>
      )}
      {!mobile && needsNameCheck && <p className="text-center text-13 text-muted">위 &lsquo;1. 이름 확인&rsquo;에 체크하면 읽을 수 있어요.</p>}
      <Button className="w-full" disabled={consentBlocked || needsNameCheck} onClick={startReading}>{consentBlocked ? '동의를 마치면 올릴 수 있어요' : '처방 내용 읽기'}</Button>
    </div>
  );
  // 모바일에서는 사진을 고르기 직전에, 데스크톱에서는 오른쪽 칸 맨 위에서 확인해요.
  const beforePhoto = (
    <Panel tone="raised" className="flex flex-col gap-3.5 p-4 shadow-lift">
      <h2 className="flex items-center gap-2.5 text-17 font-bold">
        <EyeOff size={18} className="shrink-0 text-brand" aria-hidden />
        찍기 전에 두 가지를 해 주세요
      </h2>
      <ol className="flex flex-col gap-3.5 text-14">
        <li ref={nameCheckRef} className="flex scroll-mt-16 items-start gap-2.5">
          <span className="flex size-[22px] shrink-0 items-center justify-center rounded-full bg-brand-soft text-13 font-bold text-brand" aria-hidden>1</span>
          <div className="min-w-0 flex-1 break-words">
            <p className="font-bold">이름 확인</p>
            <p>
              {sourceLabel(sourceType)}의 환자 이름이 <b className="font-semibold">{childInfo?.name ?? '고른 아이'}</b>인지 봐 주세요.
              {!desktop && !consentBlocked && ' 맞으면 화면 아래 칸에 체크해 주세요.'}
            </p>
            {(desktop || consentBlocked) && (
              <CheckRow checked={nameChecked} onChange={checkName} className="mt-2 min-h-12 rounded-lg border border-edge/50 px-3 py-2">
                {nameCheckLabel}
              </CheckRow>
            )}
          </div>
        </li>
        <li className="flex items-start gap-2.5">
          <span className="flex size-[22px] shrink-0 items-center justify-center rounded-full bg-brand-soft text-13 font-bold text-brand" aria-hidden>2</span>
          <div>
            <p className="font-bold">가리고 찍기</p>
            <p>확인한 뒤 {maskTarget(sourceType)} 손이나 종이로 가려 주세요. {MASK_KEEP}</p>
          </div>
        </li>
      </ol>
      <p className="rounded-lg bg-paper px-3 py-2.5 text-13 text-muted">{PHOTO_RETENTION}</p>
    </Panel>
  );
  const picks = filePicks();
  const fileButton = 'inline-flex min-h-12 flex-1 items-center justify-center gap-1.5 rounded-lg bg-quiet px-2 py-2 text-16 font-semibold hover:bg-quiet-hover';
  return (
    <AppShell tab="upload" onTab={onTab} width="wide" header={<Header title="처방 올리기" className="lg:!pt-4" />} actions={{ mobile: readButton(true), desktop: null }} actionsBar={false}>
      <Body className="max-lg:gap-3 lg:grid lg:grid-cols-[360px_minmax(0,1fr)] lg:items-start lg:gap-x-8 xl:grid-cols-[400px_minmax(0,1fr)]">
        <div ref={uploadColumn} className={`flex min-w-0 flex-col gap-3 lg:gap-5 ${columnFits ? 'lg:sticky lg:top-[72px]' : ''}`}>
          <div className="flex flex-col gap-2 lg:gap-2.5">
            {childInfo ? (
              <div className="flex min-h-13 items-center gap-2.5 rounded-xl border border-line bg-quiet pl-3 pr-1">
                <Avatar name={childInfo.name} gender={childInfo.gender} size={32} />
                <div className="min-w-0 flex-1 break-words py-1">
                  <p className="flex flex-wrap items-baseline gap-x-1">
                    <span className="text-14 font-bold">{childInfo.name}의 약</span>
                    <span className="text-13 text-muted">{[childInfo.age, childInfo.weight].filter(Boolean).join(', ')}</span>
                  </p>
                  {childInfo.allergy && (
                    <p className="flex items-start gap-1 text-13 font-semibold text-danger">
                      <AlertTriangle size={14} strokeWidth={2} className="mt-[3px] shrink-0" aria-hidden />
                      <span className="min-w-0">{childInfo.allergy}</span>
                    </p>
                  )}
                </div>
                <button type="button" aria-haspopup="dialog" onClick={onSwitchChild} className="inline-flex min-h-11 shrink-0 items-center rounded-md px-2 text-13 font-semibold text-brand hover:bg-paper">
                  아이 바꾸기
                </button>
              </div>
            ) : (
              <Button variant="secondary" className="w-full" onClick={onSwitchChild}>아이 먼저 고르기</Button>
            )}
            {consentBlocked && <ConsentRequiredCard child={childInfo} go={go} />}
            <Segmented options={SOURCE_TYPES} value={sourceType} onChange={setSourceType} label="문서 종류" />
          </div>
          {!desktop && beforePhoto}
          <div className="flex flex-col gap-2.5">
            <div className="relative" {...dropProps}>
              <Panel tone="raised" className="shadow-lift">
                <h2 className="px-4 pt-4 text-17 font-bold lg:pb-3.5">{sourceLabel(sourceType)} 사진, PDF</h2>
                <div className="flex items-center gap-3.5 px-4 pt-3 lg:flex-col lg:items-stretch lg:gap-0 lg:p-0">
                  <div className="flex shrink-0 lg:h-[340px] lg:items-center lg:justify-center lg:border-y lg:border-line lg:bg-paper lg:p-5">
                    {isPdf ? (
                      <div className="flex h-24 w-[72px] shrink-0 flex-col items-center justify-center gap-1 rounded-md border border-line bg-surface text-brand lg:h-[230px] lg:w-[180px] lg:gap-3">
                        <FileText className="size-8 lg:size-16" strokeWidth={1.5} aria-hidden />
                        <span className="text-13 font-semibold lg:text-16">PDF</span>
                      </div>
                    ) : previewUrl ? (
                      <img src={previewUrl} alt={`선택한 ${sourceLabel(sourceType)} 미리보기`} className="h-24 w-[72px] shrink-0 rounded-md border border-line object-cover lg:h-auto lg:max-h-full lg:w-auto lg:max-w-full lg:object-contain" />
                    ) : (
                      <RxPaper width={72} marks={[[140, 186, 30]]} className="lg:h-auto lg:w-[180px]" />
                    )}
                  </div>
                  <div className="flex min-w-0 flex-1 flex-col gap-0.5 text-13 text-muted lg:px-4 lg:pt-3.5">
                    <p className="break-words text-16 font-bold text-ink">{file ? file.name : `${sourceLabel(sourceType)} 사진이나 PDF를 선택해 주세요`}</p>
                    <p>
                      {file ? `${(file.size / 1024 / 1024).toFixed(2)}MB` : 'JPG, PNG, PDF · 최대 10MB'}
                      {isPdf && ' · PDF는 첫 장만 읽어요.'}
                    </p>
                    <p className="hidden lg:block">{file ? '다른 파일을 여기에 끌어다 놓으면 바뀌어요.' : '여기에 파일을 끌어다 놓아도 돼요.'}</p>
                    {isPdf && <p role="note" className="font-medium text-ink">{PDF_MASK}</p>}
                    <p>{sourceType === 'PILL_BAG' ? '약국에서 받은 약봉투의 글자 면 전체가 나오게 찍어 주세요.' : '병원에서 받은 처방전 전체가 나오게 찍어 주세요.'}</p>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2 px-4 pb-4 pt-3">
                  {desktop ? (
                    <button type="button" className={fileButton} onClick={() => openPick(fileInput.current, { accept: ACCEPT_ATTRIBUTE })}>
                      <Upload size={18} aria-hidden />파일 업로드
                    </button>
                  ) : (
                    <>
                      {/* 버튼이 셋이면 좁은 화면에서 글자가 잘리지 않게 찍기를 한 줄로 둬요 */}
                      <button type="button" className={`${fileButton} ${picks.length > 1 ? 'basis-full' : ''}`} onClick={() => cameraInput.current?.click()}>
                        <Camera size={18} aria-hidden />사진 찍기
                      </button>
                      {picks.map((pick) => (
                        <button key={pick.label} type="button" className={fileButton} onClick={() => openPick(fileInput.current, pick)}>
                          <pick.Icon size={18} aria-hidden />{pick.label}
                        </button>
                      ))}
                    </>
                  )}
                </div>
              </Panel>
              {dragging && (
                <div className="pointer-events-none absolute inset-0 flex items-center justify-center rounded-2xl border-2 border-dashed border-brand bg-brand-soft/95 p-4" aria-hidden>
                  <p className="text-center text-16 font-semibold text-brand">여기에 놓으면 올라가요</p>
                </div>
              )}
            </div>
            <CameraHint chromePath="/upload" />
            <input ref={cameraInput} type="file" accept={CAMERA_ACCEPT_ATTRIBUTE} capture="environment" className="hidden" onChange={chooseFile} aria-label="카메라로 처방전 촬영" />
            <input ref={fileInput} type="file" accept={ACCEPT_ATTRIBUTE} className="hidden" onChange={chooseFile} aria-label="처방전 사진·PDF 선택" />
            {!file && Object.entries(types).some(([type, t]) => type !== sourceType && t.file) && (
              <p className="text-13 text-muted">
                {sourceType === 'PILL_BAG' ? '처방전으로' : '약봉투로'} 고른 파일은 따로 보관돼요. 종류를 다시 바꾸면 그 파일이 보여요.
              </p>
            )}
            {error && <p role="alert" className="text-14 font-medium text-danger">{error}</p>}
          </div>
        </div>
        <div className="flex min-w-0 flex-col gap-4">
          {desktop && beforePhoto}
          <Panel tone="raised" className="flex flex-col gap-4 p-4">
            <h2 className="text-17 font-bold">추가 정보 <span className="font-semibold text-muted">(선택)</span></h2>
            {/* 병명은 빈칸으로 시작해요. 처방전의 질병분류기호는 읽은 뒤 확인 화면에서 참고 정보로 따로 보여 줘요 */}
            <DiagnosisPicker pill label="병명 (아는 경우)" value={disease} unknown={diseaseUnknown} onChange={setDisease} />
            <SymptomPicker
              pill
              label={<>지금 보이는 증상 <span className="text-13 font-medium text-muted">(여러 개 고를 수 있어요)</span></>}
              value={symptoms}
              onChange={setSymptoms}
              className="border-t border-line pt-4"
            />
            <Field label="특이사항" multiline placeholder="예: 어제부터 39도 열이 나요" helper="적어 주시면 가이드에 반영돼요." value={note} onChange={(e) => setNote(e.target.value)} className="border-t border-line pt-4" />
          </Panel>
          <div className="hidden lg:flex lg:border-t lg:border-line lg:pt-6">{readButton(false)}</div>
        </div>
      </Body>
      <AlertDialog onClose={() => setRereadAsk(false)} open={rereadAsk} title="이미 읽은 파일이에요" description="이 파일로 만든 '확인 전' 처방이 있어요. 다시 읽으면 같은 처방이 하나 더 생겨요.">
        <div className="flex flex-col gap-2">
          <DialogActions>
            <Button className="w-full" onClick={openRegistered}>읽은 결과 확인하기</Button>
            <Button variant="secondary" className="w-full" onClick={() => { setRereadAsk(false); read(); }}>그래도 다시 읽기</Button>
          </DialogActions>
          <button type="button" onClick={() => setRereadAsk(false)} className="inline-flex min-h-11 items-center self-center rounded-md px-3 text-14 font-medium text-muted hover:bg-paper hover:text-ink">취소</button>
        </div>
      </AlertDialog>
    </AppShell>
  );
}


const STEPS = [
  { label: '파일 올리기', state: 'done' },
  { label: '글자 읽기', state: 'active' },
  { label: '약 정보 정리하기', state: 'next' },
];

const RETAKE_TIPS = [
  '밝은 곳에서 그림자 없이 찍어 주세요.',
  '처방전이나 약봉투 전체가 화면에 들어오게 해 주세요.',
  '처방 올리기에서 고른 사진 종류(처방전·약봉투)가 맞는지 확인해 주세요.',
];

/**
 * 다시 찍기 알럿 — 신뢰도가 낮거나(60% 미만) OCR이 실패하면 처방이 저장되지 않아요.
 * 버튼을 누르기 전에는 닫히지 않고 뒤 화면도 누를 수 없어요 (Esc·바깥 누르기 무시).
 * 새 사진을 고르면 다시 읽고, '처방 올리기로 돌아가기'를 누르면 처음 화면으로 가요.
 */
function RetakeAlert({ open, message, onPick, onGiveUp }) {
  const [error, setError] = useState('');
  const cameraInput = useRef(null);
  const fileInput = useRef(null);
  const choose = (event) => {
    const selected = event.target.files?.[0];
    event.target.value = '';
    if (!selected) return;
    const problem = imageFileProblem(selected);
    if (problem) {
      setError(problem);
      return;
    }
    setError('');
    onPick(selected);
  };
  return (
    <>
      <AlertDialog onClose={onGiveUp} open={open} title="사진을 다시 찍어 주세요" description={message}>
        <ul className="flex list-disc flex-col gap-1.5 rounded-lg bg-mark-soft py-3 pl-8 pr-4 text-14 text-ink">
          {RETAKE_TIPS.map((tip) => <li key={tip}>{tip}</li>)}
        </ul>
        {error && <p role="alert" className="text-14 font-medium text-danger">{error}</p>}
        <div className="flex flex-col gap-2">
          <Button className="w-full" onClick={() => cameraInput.current?.click()}>
            <Camera size={18} className="mr-1.5" aria-hidden />사진 다시 찍기
          </Button>
          {filePicks().map((pick) => (
            <Button key={pick.label} variant="secondary" className="w-full" onClick={() => openPick(fileInput.current, pick)}>
              <pick.Icon size={18} className="mr-1.5" aria-hidden />{pick.label}
            </Button>
          ))}
          <CameraHint />
          <button type="button" onClick={onGiveUp} className="inline-flex min-h-11 items-center self-center rounded-md px-3 text-14 font-medium text-muted hover:bg-paper hover:text-ink">
            처방 올리기로 돌아가기
          </button>
        </div>
      </AlertDialog>
      {/* 숨긴 input은 다이얼로그 밖에 둬요. 안에 있으면 Tab 가두기가 보이지 않는 칸에서 끊겨요. */}
      <input ref={cameraInput} type="file" accept={CAMERA_ACCEPT_ATTRIBUTE} capture="environment" className="hidden" tabIndex={-1} onChange={choose} aria-label="카메라로 처방전 다시 촬영" />
      <input ref={fileInput} type="file" accept={ACCEPT_ATTRIBUTE} className="hidden" tabIndex={-1} onChange={choose} aria-label="처방전 사진·PDF 다시 선택" />
    </>
  );
}

/** S-03 읽는 중 — POST /prescriptions로 사진을 올리고 OCR 결과를 받아요. */
export function ReadingScreen({ go, back, onTab }) {
  // 처방 올리기에서 넘긴 아이 번호·문서 종류. 사진·병명·특이사항은 그 아이·그 종류의 작성 값에서 꺼내요.
  const { state } = useLocation();
  const childId = state?.childId ?? null;
  const sourceType = state?.sourceType ?? 'PRESCRIPTION';
  const { childList } = useSelectedChild();
  const consentBlocked = isConsentBlocked(childList.find((c) => c.id === childId));
  const [attempt, setAttempt] = useState(0);
  const [retakeMessage, setRetakeMessage] = useState('');
  const [failure, setFailure] = useState('');
  // 개발 모드(StrictMode)에서 효과가 두 번 돌아도 처방 등록 요청은 한 번만 보내요 (두 번 보내면 처방이 두 개 저장돼요).
  const mounted = useRef(true);
  const startedAttempt = useRef(-1);
  const aborter = useRef(null);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  useEffect(() => {
    const current = getUploadTypeDraft(childId, sourceType);
    if (!childId || !current.file) { go('upload', undefined, { replace: true }); return undefined; }
    if (startedAttempt.current === attempt) return undefined;
    // 동의가 빠진 아이의 사진은 보내지 않아요. 이미 보낸 요청은 멈추지 않아요.
    if (consentBlocked) { go('upload', undefined, { replace: true }); return undefined; }
    startedAttempt.current = attempt;
    // 취소하면 브라우저 요청을 멈춰요(abort). 서버가 이미 받은 요청은 계속 처리될 수 있어서, 그 결과는 '확인 전' 기록으로 남아요.
    const controller = new AbortController();
    aborter.current = controller;
    registerPrescription({
      childId,
      sourceType,
      file: current.file,
      disease: current.diseaseUnknown ? '' : cleanDiagnosis(current.disease),
      symptoms: current.symptoms,
      note: current.note.trim(),
      signal: controller.signal,
    })
      .then((data) => {
        // 화면을 떠났어도 이 사진으로 처방이 생겼다는 건 기억해요 — 같은 사진을 다시 읽을 때 물어보려고요(중복 등록 방지).
        if (getUploadTypeDraft(childId, sourceType).file === current.file) {
          saveUploadTypeDraft(childId, sourceType, { registeredPrescriptionId: data.prescription_id });
        }
        if (!mounted.current) return;
        // 처방 내용은 확인 화면이 처방 번호로 서버에서 받아요. 여기서는 가이드 연결용 번호만 남겨요.
        setPrescriptionDraft({ prescriptionId: data.prescription_id, childId });
        go('confirm', { prescriptionId: data.prescription_id }, { replace: true });
      })
      .catch((error) => {
        if (!mounted.current) return;
        if (error.retake) setRetakeMessage(error.message);
        else setFailure(error.message);
      });
    return undefined;
  }, [go, attempt, childId, sourceType, consentBlocked]);

  const retakeWith = useCallback((file) => {
    // 다시 고른 사진을 그 아이·그 종류의 작성 값에 넣어요(처방 올리기로 돌아가도 새 사진이 보여요).
    saveUploadTypeDraft(childId, sourceType, { file, previewUrl: URL.createObjectURL(file), registeredPrescriptionId: null });
    setRetakeMessage('');
    setAttempt((n) => n + 1);
  }, [childId, sourceType]);
  const giveUp = useCallback(() => back('upload'), [back]);
  useUnsaved('진행 중인 처방 읽기', !failure && !retakeMessage);

  const stop = () => {
    aborter.current?.abort();
    back('upload');
  };
  const cancel = (
    <div className="flex w-full flex-col gap-2 lg:w-auto">
      <Button variant="secondary" className="w-full lg:w-auto lg:min-w-[160px]" onClick={stop}>취소</Button>
      {!failure && !retakeMessage && <p className="text-center text-13 text-muted lg:text-left">이미 보낸 파일은 취소해도 '확인 전' 기록에 남을 수 있어요.</p>}
    </div>
  );
  return (
    <AppShell tab="upload" onTab={onTab} showTabs={false} width="reading" header={<Header title="처방 읽는 중" onBack={stop} />} actions={{ mobile: cancel }}>
      <div className="flex flex-1 flex-col items-center gap-8 px-5 pb-8 pt-6 lg:grid lg:grid-cols-[200px_minmax(0,1fr)] lg:items-start lg:gap-12 lg:px-0 lg:pb-12 lg:pt-8" aria-live="polite">
        <RxPaper width={200} marks={[[140, 186, 30], [232, 206, 30]]} scanning={!failure} className="max-w-[56vw] h-auto lg:max-w-none" />
        <div className="flex w-full flex-col gap-6">
          {failure ? (
            <div className="flex flex-col items-center gap-4 text-center lg:items-start lg:text-left">
              <h2 className="text-22 font-bold lg:text-24">처방전을 올리지 못했어요</h2>
              <p role="alert" className="w-full rounded-lg border border-danger/30 bg-danger-soft px-4 py-3 text-15 font-medium text-danger">{failure}</p>
              <Button variant="secondary" onClick={() => back('upload')}>처방 올리기로 돌아가기</Button>
            </div>
          ) : (
            <div className="flex flex-col gap-2 text-center lg:text-left">
              <h2 className="text-22 font-bold lg:text-24">{sourceLabel(sourceType) === '약봉투' ? '약봉투를' : '처방전을'} 읽고 있어요</h2>
              <p className="text-15 text-muted">최대 30초쯤 걸려요. 화면을 닫지 말아 주세요.</p>
            </div>
          )}
          <Panel as="ol" className="w-full" aria-label="진행 단계">
            {STEPS.map((s, j) => (
              <li key={s.label} className={`flex min-h-[56px] items-center gap-3 px-4 py-3 ${j ? 'border-t border-line' : ''}`}>
                {s.state === 'done' && <Check size={22} strokeWidth={2} className="shrink-0 text-ok" aria-hidden />}
                {s.state === 'active' && <RefreshCw size={22} strokeWidth={2} className="shrink-0 animate-spin text-brand [animation-duration:2s]" aria-hidden />}
                {s.state === 'next' && <Circle size={22} strokeWidth={2} className="shrink-0 text-edge" aria-hidden />}
                <span className={`min-w-0 flex-1 text-15 ${s.state === 'active' ? 'font-semibold' : 'font-medium'} ${s.state === 'next' ? 'text-muted' : ''}`}>{s.label}</span>
                <span className={`shrink-0 text-13 ${s.state === 'active' ? 'font-semibold text-brand' : 'text-muted'}`}>
                  {s.state === 'done' ? '끝났어요' : s.state === 'active' ? '읽는 중' : '다음 순서'}
                </span>
              </li>
            ))}
          </Panel>
        </div>
      </div>
      <RetakeAlert open={Boolean(retakeMessage)} message={retakeMessage} onPick={retakeWith} onGiveUp={giveUp} />
    </AppShell>
  );
}
