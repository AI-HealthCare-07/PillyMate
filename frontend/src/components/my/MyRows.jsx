import { ChevronRight } from 'lucide-react';
import { useSelectedChild } from '../../state/selectedChild.jsx';
import { Button } from '../ui/Button.jsx';
import { Avatar, Panel } from '../ui/misc.jsx';

export const row = 'flex min-h-13 w-full items-center gap-3 px-4 py-3 text-left text-15 font-medium';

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
    <section className="flex flex-col gap-2">
      <h2 className="flex items-center gap-2 text-17 font-bold">
        <Avatar name={child.name} gender={child.gender} size={32} />
        <span className="min-w-0 break-words">{child.name}</span>
      </h2>
      <Panel className="divide-y divide-line">{children}</Panel>
    </section>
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
