import { useEffect, useState } from 'react';

const QUERY = '(min-width: 1024px)';

/** 데스크톱 너비(Tailwind lg)인지. 화면 구성이 아예 다른 곳에만 써요(크기만 다르면 lg: 클래스로). */
export function useIsDesktop() {
  const [desktop, setDesktop] = useState(() => window.matchMedia(QUERY).matches);
  useEffect(() => {
    const media = window.matchMedia(QUERY);
    const update = () => {
      // 인쇄할 때는 종이 폭(1024px 미만)으로 바뀌어요. 그때 화면을 바꾸면 인쇄하던 문서가 사라져요.
      if (window.matchMedia('print').matches) return;
      setDesktop(media.matches);
    };
    update();
    media.addEventListener('change', update);
    // 인쇄 창을 연 채 폭을 바꿨으면 그 변화는 건너뛰었으니, 닫은 뒤 다시 확인해요.
    window.addEventListener('afterprint', update);
    return () => {
      media.removeEventListener('change', update);
      window.removeEventListener('afterprint', update);
    };
  }, []);
  return desktop;
}
