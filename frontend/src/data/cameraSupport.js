/**
 * '사진 찍기'(input의 capture)가 카메라 대신 사진첩을 열 수 있는 브라우저인지.
 * capture는 요청일 뿐이라 따를지는 브라우저가 정해요. 삼성 인터넷에서 사진첩이 열린다는 제보가 있었고, 앱 안 브라우저는 앱마다 달라요.
 * 여기 걸려도 카메라가 열릴 수 있어서 버튼은 막지 않고 안내만 보여 줘요.
 */
const SAMSUNG = /SamsungBrowser\//i;
// 카카오톡·네이버·다음·라인·인스타그램·페이스북 앱 안 브라우저와 안드로이드 웹뷰(; wv)
const IN_APP = /KAKAOTALK|NAVER\(inapp|DaumApps|\bLine\/|Instagram|FBAN|FBAV|; wv\)/i;

export function mayOpenAlbumInstead(userAgent = globalThis.navigator?.userAgent ?? '') {
  return SAMSUNG.test(userAgent) || IN_APP.test(userAgent);
}

/**
 * 지금 사이트의 path를 안드로이드 Chrome으로 여는 주소. 삼성 인터넷이 아니면 null.
 * 앱 안 브라우저는 intent 주소를 모르면 오류 화면으로 바뀔 수 있어서 만들지 않아요.
 */
export function chromeOpenUrl(path, userAgent = globalThis.navigator?.userAgent ?? '', { protocol, host } = globalThis.location ?? {}) {
  if (!SAMSUNG.test(userAgent) || IN_APP.test(userAgent) || !host) return null;
  return `intent://${host}${path}#Intent;scheme=${protocol.replace(':', '')};package=com.android.chrome;end`;
}
