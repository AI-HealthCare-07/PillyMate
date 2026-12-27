/**
 * 화면의 A4 문서를 휴대폰 안에서 PDF 한 장으로 만들어요. 문서 내용은 서버나 다른 곳으로 보내지 않아요.
 * 휴대폰은 인쇄 창이 안 열리거나(홈 화면에 추가한 앱) 'PDF로 저장'이 없어서, 인쇄 대신 파일을 바로 만들어요.
 */
const A4_PX = { width: 794, height: 1123 };
const A4_PT = { width: 595.28, height: 841.89 };
const SHARP = 2; // 화면의 두 배로 그려 인쇄해도 글자가 읽혀요

const isApple = ({ userAgent = '', maxTouchPoints = 0 }) =>
  /iPhone|iPad|iPod/i.test(userAgent) || (/Macintosh/i.test(userAgent) && maxTouchPoints > 1); // iPad는 Mac으로 알려요
export const isPhone = (nav = globalThis.navigator ?? {}) => isApple(nav) || /Android/i.test(nav.userAgent ?? '');

/** JPEG 한 장을 A4 한 쪽에 담은 PDF. 약이 많아 A4보다 길면 한 장에 들어가게 줄여요(인쇄와 같아요). */
export function jpegToPdf(jpeg, width, height) {
  const scale = Math.min(A4_PT.width / width, A4_PT.height / height);
  const [w, h] = [width * scale, height * scale].map((n) => n.toFixed(2));
  const draw = `q ${w} 0 0 ${h} ${((A4_PT.width - w) / 2).toFixed(2)} ${(A4_PT.height - h).toFixed(2)} cm /Page Do Q`;
  const encoder = new TextEncoder();
  const parts = [];
  const offsets = [];
  let size = 0;
  const add = (data) => {
    const bytes = typeof data === 'string' ? encoder.encode(data) : data;
    parts.push(bytes);
    size += bytes.length;
  };
  const object = (...body) => {
    offsets.push(size);
    add(`${offsets.length} 0 obj\n`);
    body.forEach(add);
    add('\nendobj\n');
  };
  add('%PDF-1.4\n');
  object('<< /Type /Catalog /Pages 2 0 R >>');
  object('<< /Type /Pages /Kids [3 0 R] /Count 1 >>');
  object(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${A4_PT.width} ${A4_PT.height}] /Resources << /XObject << /Page 4 0 R >> >> /Contents 5 0 R >>`);
  object(
    `<< /Type /XObject /Subtype /Image /Width ${width} /Height ${height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.length} >>\nstream\n`,
    jpeg,
    '\nendstream',
  );
  object(`<< /Length ${draw.length} >>\nstream\n${draw}\nendstream`);
  const xref = size;
  add(`xref\n0 ${offsets.length + 1}\n0000000000 65535 f \n${offsets.map((o) => `${String(o).padStart(10, '0')} 00000 n \n`).join('')}`);
  add(`trailer\n<< /Size ${offsets.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`);
  return new Blob(parts, { type: 'application/pdf' });
}

/** 문서 요소 → PDF 파일. 화면의 확대 비율과 상관없이 원래 크기로 그리려고 화면 밖에 복사해 써요. */
export async function pageToPdf(page, fileName) {
  const { default: html2canvas } = await import('html2canvas');
  await document.fonts?.ready;
  const box = document.createElement('div');
  box.setAttribute('aria-hidden', 'true');
  box.style.cssText = `position:fixed;left:-10000px;top:0;width:${A4_PX.width}px`;
  box.append(page.cloneNode(true));
  // html2canvas는 img로 글자 높이를 재는데, 앱의 기본 스타일(img가 block)이면 글자가 아래로 밀려요.
  const style = document.createElement('style');
  style.textContent = 'body > div > img[src^="data:image/gif"] { display: inline !important }';
  document.head.append(style);
  document.body.append(box);
  try {
    const canvas = await html2canvas(box.firstChild, { scale: SHARP, backgroundColor: '#ffffff', logging: false });
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.92));
    if (!blob) throw new Error('문서를 그림으로 바꾸지 못했어요.');
    const pdf = jpegToPdf(new Uint8Array(await blob.arrayBuffer()), canvas.width, canvas.height);
    return new File([pdf], fileName, { type: 'application/pdf' });
  } finally {
    box.remove();
    style.remove();
  }
}

/**
 * 만든 파일을 내보내요. 아이폰은 공유 창('파일에 저장'·카카오톡 등), 안드로이드는 다운로드 폴더.
 * 결과: 'shared' | 'downloaded' | 'cancelled' | 'tap'(시간이 지나 브라우저가 막음 → 버튼을 한 번 더 눌러야 해요)
 */
export async function savePdf(file, nav = globalThis.navigator) {
  if (isApple(nav) && nav.canShare?.({ files: [file] })) {
    try {
      await nav.share({ files: [file] });
      return 'shared';
    } catch (e) {
      if (e?.name === 'AbortError') return 'cancelled';
      if (e?.name === 'NotAllowedError') return 'tap';
      throw e;
    }
  }
  const url = URL.createObjectURL(file);
  const link = document.createElement('a');
  link.href = url;
  link.download = file.name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
  return 'downloaded';
}
