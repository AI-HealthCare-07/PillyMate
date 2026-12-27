import { useEffect, useState } from 'react';

/** 실패한 조회를 다시 하기까지 — records.jsx의 RETRY_MS와 같은 간격이에요. */
const RETRY_MS = 30_000;

/**
 * failed인 동안 일정 간격으로 값이 바뀌어요. 조회 effect의 의존값에 넣으면 성공할 때까지 다시 받아요.
 * 버전 토큰이 바뀔 때만 받으면, 한 번 실패한 칸은 다음 변경까지 옛 값으로 남아요.
 */
export function useRetryWhileFailed(failed) {
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!failed) return undefined;
    const timer = setTimeout(() => setAttempt((n) => n + 1), RETRY_MS);
    return () => clearTimeout(timer);
  }, [failed, attempt]);
  return attempt;
}
