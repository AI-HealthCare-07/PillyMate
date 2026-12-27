import { FileText, ImageIcon } from 'lucide-react';
import { ACCEPT_ATTRIBUTE, CAMERA_ACCEPT_ATTRIBUTE, PDF_TYPE } from '../api/prescriptionRegistration.js';

const ONE = [{ label: '앨범/파일', accept: ACCEPT_ATTRIBUTE, Icon: ImageIcon }];
// 안드로이드 브라우저는 사진과 PDF를 함께 받으면 앨범 대신 '카메라·파일' 창을 열어요. 사진만 받는 버튼을 따로 둬요.
const SPLIT = [
  { label: '앨범', accept: CAMERA_ACCEPT_ATTRIBUTE, Icon: ImageIcon },
  { label: 'PDF', accept: PDF_TYPE, Icon: FileText },
];

/** 저장된 사진·PDF를 고르는 버튼 목록. 안드로이드만 둘로 나누고, 아이폰은 한 창에서 다 고를 수 있어 하나예요. */
export function filePicks(userAgent = globalThis.navigator?.userAgent ?? '') {
  return /Android/i.test(userAgent) ? SPLIT : ONE;
}

/** 숨긴 파일 input 하나를 버튼마다 다른 종류로 열어요. */
export function openPick(input, pick) {
  if (!input) return;
  input.accept = pick.accept;
  input.click();
}
