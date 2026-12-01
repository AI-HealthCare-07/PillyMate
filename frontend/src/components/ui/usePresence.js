import { useEffect, useRef, useState } from 'react';

/** 닫힘 애니메이션 시간(ms). tailwind.config.js의 fade-out·sheet-out·pop-out과 같아요. */
export const EXIT_MS = 180;

/**
 * 모달·다이얼로그를 닫을 때 사라지는 움직임이 끝날 때까지 잠깐 더 그려 두는 훅.
 * 반환: [mounted(그릴지), closing(사라지는 중인지)]
 * 움직임 줄이기 설정을 켠 사용자는 기다리지 않고 바로 닫혀요.
 */
export function usePresence(open, ms = EXIT_MS) {
  const [mounted, setMounted] = useState(open);
  const timer = useRef(null);
  useEffect(() => {
    clearTimeout(timer.current);
    if (open) {
      setMounted(true);
      return undefined;
    }
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (reduce) setMounted(false);
    else timer.current = setTimeout(() => setMounted(false), ms);
    return () => clearTimeout(timer.current);
  }, [open, ms]);
  return [open || mounted, !open && mounted];
}

/** 닫히는 동안에도 마지막으로 열려 있던 내용을 그대로 보여 주려고, 열려 있을 때의 값을 기억해요. */
export function useLastOpen(open, value) {
  const last = useRef(value);
  if (open) last.current = value;
  return open ? value : last.current;
}
