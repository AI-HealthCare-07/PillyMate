/**
 * 펼치고 접는 영역 — 높이를 0 ↔ 내용 높이로 부드럽게(약 240ms) 바꿔요.
 * grid-rows 0fr ↔ 1fr 전환이라 내용 높이를 재지 않아도 되고, 펼친 뒤 내용이 늘거나 줄어도 그대로 따라가요.
 * 안쪽은 relative + overflow-hidden이라, 접혀 있을 때 sr-only 같은 absolute 요소도 잘려서 스크롤 범위를 늘리지 않아요.
 * 접혀 있으면 inert라 Tab 이동·화면 읽기에서 빠져요.
 */
export function Collapse({ open, id, className = '', innerClassName = '', children, ...props }) {
  return (
    <div
      id={id}
      inert={open ? undefined : ''}
      className={`grid transition-[grid-template-rows] duration-[240ms] ease-[cubic-bezier(0.2,0.8,0.2,1)] ${open ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]'} ${className}`}
      {...props}
    >
      <div className={`relative min-h-0 overflow-hidden transition-opacity duration-200 ${open ? 'opacity-100' : 'opacity-0'} ${innerClassName}`}>{children}</div>
    </div>
  );
}
