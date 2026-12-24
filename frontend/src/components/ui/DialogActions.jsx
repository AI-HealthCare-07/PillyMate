/** 모달, 확인 창의 패널에 붙여요. 안의 버튼은 높이 48px, 보조 버튼은 테두리 없는 연한 웜 그레이예요. */
export const DIALOG_PANEL =
  '[&_[data-variant]]:h-12 [&_[data-variant=secondary]]:border-0 [&_[data-variant=secondary]]:bg-quiet [&_[data-variant=secondary]:hover]:bg-quiet-hover';

/**
 * 모달, 확인 창의 선택 버튼. 글자가 모두 한 줄에 들어가면 가로로 놓고 먼저 적은 버튼(주 버튼)이 오른쪽이에요.
 * 한 줄에 안 들어가면 세로로 쌓이고 주 버튼이 위예요. 진한 색 버튼은 주 버튼 하나만 써요.
 */
export function DialogActions({ className = '', children }) {
  return (
    <div
      className={`flex flex-row-reverse flex-wrap gap-2 [&>button]:h-12 [&>button]:min-w-fit [&>button]:flex-1 [&>button]:break-keep [&>button]:px-3 ${className}`}
    >
      {children}
    </div>
  );
}
