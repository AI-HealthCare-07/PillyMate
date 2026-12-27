import { chromeOpenUrl, mayOpenAlbumInstead } from '../../data/cameraSupport.js';
import { filePicks } from '../../data/filePicks.js';

/**
 * 카메라 대신 사진첩이 열릴 수 있는 브라우저에서만 보이는 안내. 찍기 버튼 가까이에 둬요.
 * chromePath를 주면 삼성 인터넷에서 그 화면을 Chrome으로 여는 버튼도 보여요.
 * 로그인과 작성 중인 값은 이 탭에만 있어서 Chrome으로 옮겨지지 않아요. 누르기 전에 알려 줘요.
 */
export function CameraHint({ chromePath = null }) {
  if (!mayOpenAlbumInstead()) return null;
  const chromeUrl = chromePath ? chromeOpenUrl(chromePath) : null;
  return (
    <div className="flex flex-col items-start gap-2">
      <p className="text-13 text-muted">
        카메라 대신 사진첩이 열리면, 휴대폰 카메라로 먼저 찍은 뒤 &lsquo;{filePicks()[0].label}&rsquo;에서 그 사진을 골라 주세요.
      </p>
      {chromeUrl && (
        <>
          <a href={chromeUrl} className="inline-flex min-h-11 items-center rounded-md border border-line bg-surface px-3 py-2.5 text-14 font-medium text-ink hover:bg-paper">
            Chrome으로 열기
          </a>
          <p className="text-13 text-muted">Chrome에서 다시 로그인해야 하고, 여기서 고른 사진과 적은 내용은 옮겨지지 않아요.</p>
        </>
      )}
    </div>
  );
}
