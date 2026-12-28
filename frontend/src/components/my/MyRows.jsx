import { ChevronRight } from 'lucide-react';
import { useSelectedChild } from '../../state/selectedChild.jsx';
import { Button } from '../ui/Button.jsx';
import { Avatar } from '../ui/misc.jsx';

export const row = 'flex min-h-13 w-full items-center gap-3 px-4 py-3 text-left text-15 font-medium';

/** 목록의 둘째 줄부터 위에 긋는 구분선. 카드 가장자리에 닿지 않아요. */
export const insetDivider = '[&>*+*]:relative [&>*+*]:before:pointer-events-none [&>*+*]:before:absolute [&>*+*]:before:inset-x-4 [&>*+*]:before:top-0 [&>*+*]:before:h-px [&>*+*]:before:bg-line';

/** MY의 카드 — 제목 아래로 줄이 이어져요. 줄 사이 구분선은 카드 가장자리에 닿지 않아요. lift: 머리에 걸치는 카드 */
export function MyCard({ title, lift = false, className = '', children, ...props }) {
  return (
    <section className={`overflow-hidden rounded-2xl border border-line bg-surface ${lift ? 'shadow-lift' : 'shadow-card'} ${className}`} {...props}>
      <h2 className="flex min-h-[54px] items-center gap-2 px-4 py-2.5 text-16 font-bold">{title}</h2>
      <div className="[&>*]:relative [&>*]:before:pointer-events-none [&>*]:before:absolute [&>*]:before:inset-x-4 [&>*]:before:top-0 [&>*]:before:h-px [&>*]:before:bg-line">{children}</div>
    </section>
  );
}

/** value: 오른쪽에 붙는 짧은 요약. 한 줄이라 요약이 있거나 없거나 줄 높이가 같아요. */
export function MyAction({ icon: Icon, value, onClick, children }) {
  return (
    <button type="button" onClick={onClick} className={`${row} hover:bg-paper`}>
      {Icon && <Icon size={20} strokeWidth={1.75} className="shrink-0 text-brand" aria-hidden />}
      {value === undefined ? children : <span className="shrink-0">{children}</span>}
      {value && <span className="ml-auto min-w-0 truncate text-14 font-normal text-muted">{value}</span>}
      <ChevronRight size={18} className={`shrink-0 text-faint ${value ? '' : 'ml-auto'}`} aria-hidden />
    </button>
  );
}

export function ChildPanel({ child, children }) {
  return (
    <MyCard
      lift
      title={<><Avatar name={child.name} gender={child.gender} size={32} /><span className="min-w-0 break-words">{child.name}</span></>}
    >
      {children}
    </MyCard>
  );
}

export function ChildListStatus() {
  const { status, loadError, refreshChildren } = useSelectedChild();
  if (status === 'error') {
    return (
      <div className="flex flex-col items-start gap-2 p-4">
        <p role="alert" className="text-15 text-danger">{loadError}</p>
        <Button variant="secondary" className="h-11" onClick={refreshChildren}>다시 불러오기</Button>
      </div>
    );
  }
  return <p className="p-4 text-15 text-muted">아이 목록을 불러오고 있어요.</p>;
}
