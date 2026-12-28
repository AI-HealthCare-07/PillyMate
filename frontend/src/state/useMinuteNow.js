import { useEffect, useState } from 'react';

/** 다음 분의 0초까지 남은 시간. 타이머가 조금 일찍 울려도 앞 분으로 읽지 않게 50ms를 더해요. */
export const msToNextMinute = (ms) => 60_000 - (ms % 60_000) + 50;

/**
 * 지금 시각. 분이 바뀌는 순간 다시 그려서 18:53 알림이 18:53에 생겨요.
 * 앱이 뒤에 있는 동안에는 타이머가 멈출 수 있어서, 돌아오면 바로 다시 봐요.
 */
export function useMinuteNow() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    let timer;
    const tick = () => {
      clearTimeout(timer);
      setNow(new Date());
      timer = setTimeout(tick, msToNextMinute(Date.now()));
    };
    const onVisible = () => { if (document.visibilityState === 'visible') tick(); };
    timer = setTimeout(tick, msToNextMinute(Date.now()));
    document.addEventListener('visibilitychange', onVisible);
    window.addEventListener('focus', tick);
    window.addEventListener('pageshow', tick);
    return () => {
      clearTimeout(timer);
      document.removeEventListener('visibilitychange', onVisible);
      window.removeEventListener('focus', tick);
      window.removeEventListener('pageshow', tick);
    };
  }, []);
  return now;
}
