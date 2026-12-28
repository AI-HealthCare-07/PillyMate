import { useEffect, useRef } from 'react';

/** 안내나 오류가 새로 생기면(key가 바뀌면) 보이는 곳까지 옮겨요. key가 비어 있으면 그대로 둬요. 돌려준 ref를 안내에 붙여요. */
export function useReveal(key) {
  const ref = useRef(null);
  useEffect(() => { if (key) ref.current?.scrollIntoView({ block: 'nearest' }); }, [key]);
  return ref;
}
