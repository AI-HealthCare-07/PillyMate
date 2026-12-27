import { useChatHistory } from '../state/chat.jsx';
import { useUnsaved } from '../state/unsaved.js';
import { Fragment, useEffect, useId, useRef, useState } from 'react';
import { ArrowUp, ChevronDown, ExternalLink } from 'lucide-react';
import { AppShell, Body, Header } from '../components/ui/layout.jsx';
import { CHAT_KEEP_DAYS, askChat, deleteChat, fetchChat } from '../api/prescriptionFlow.js';
import { Button } from '../components/ui/Button.jsx';
import { AlertDialog } from '../components/ui/AlertDialog.jsx';
import { DialogActions } from '../components/ui/DialogActions.jsx';
import { medKey, useRecords } from '../state/records.jsx';
import { useSelectedChild } from '../state/selectedChild.jsx';
import { GenderMark } from '../components/child/gender.jsx';

/** 건강기록 id('rx305') → 서버 처방 id(305). 예시 기록이면 null */
const prescriptionIdOf = (visitId) => (/^rx\d+$/.test(visitId ?? '') ? Number(visitId.slice(2)) : null);

/**
 * 앞 대화로 함께 보내는 시간. 불러온 어제 대화까지 보내면 지난 증상을 지금 일로 여기거나,
 * 응급 안내를 '앞에서 안내한 대로'로 줄여 버려요.
 */
const CONTEXT_MS = 3 * 60 * 60 * 1000;
const isRecent = (m) => !m.at || Date.now() - Date.parse(m.at) < CONTEXT_MS;

/** 저장된 대화를 첫 안내와 지금 나눈 대화 사이에 넣어요. 불러오는 동안 물어본 것이 저장본에도 있으면 한 번만 보여요. */
function mergeSaved(current, saved) {
  const [hello, ...now] = current;
  const mine = new Set(now.map((m) => `${m.from}|${m.text}`));
  return [hello, ...saved.filter((m) => !(isRecent(m) && mine.has(`${m.from}|${m.text}`))), ...now];
}

const dayOf = (at) => new Date(at).toLocaleDateString('sv-SE', { timeZone: 'Asia/Seoul' });
const dayLabel = (day) => (day === dayOf(Date.now()) ? '오늘' : `${Number(day.slice(5, 7))}월 ${Number(day.slice(8))}일`);

/** 지난 날의 대화가 있을 때만 날짜를 나눠 보여요. 오늘 대화만 있으면 아무것도 넣지 않아요. */
function daysToShow(messages) {
  const labels = new Map();
  let last = dayOf(Date.now());
  for (const m of messages) {
    if (!m.at) continue;
    const day = dayOf(m.at);
    if (day !== last) labels.set(m.id, dayLabel(day));
    last = day;
  }
  return labels;
}

/** 챗봇 프로필 — 로고의 알약 모양 */
function BotAvatar() {
  return (
    <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-lav" aria-hidden>
      <svg width={18} height={18} viewBox="0 0 28 28">
        <g transform="rotate(-38 14 14)">
          <path d="M14 9H9a5 5 0 0 0 0 10h5z" className="fill-brand" />
          <path d="M14 9h5a5 5 0 0 1 0 10h-5z" className="fill-mark stroke-brand" strokeWidth={1.2} />
        </g>
      </svg>
    </span>
  );
}

/**
 * 답 끝의 "(출처: … 「문서 제목」 …)" 줄에서 문서 제목을 원문 링크로 바꿔요. 주소는 서버 sources 그대로 써요.
 * 원문은 공공누리 제4유형이라 글은 고치지 않아요. 주소가 없거나 https가 아니면 글자로 남겨요.
 */
function withSourceLinks(text, sources) {
  const start = text.lastIndexOf('\n(출처: ');
  if (start < 0 || !sources?.length) return text;
  const urlOf = new Map(sources.filter((s) => s.url?.startsWith('https://')).map((s) => [`「${s.title}」`, s.url]));
  const parts = text.slice(start).split(/(「[^」]*」)/);
  return [
    text.slice(0, start),
    ...parts.map((part, i) => {
      const url = urlOf.get(part);
      if (!url) return part;
      return (
        <a key={i} href={url} target="_blank" rel="noopener noreferrer" className="font-medium text-brand underline underline-offset-2 hover:text-brand-hover">
          {part}
          <ExternalLink size={12} className="ml-0.5 inline-block align-[-1px]" aria-hidden />
          <span className="sr-only">(새 창)</span>
        </a>
      );
    }),
  ];
}

/** 말풍선 — 챗봇은 왼쪽 흰 바탕, 보호자는 오른쪽 브랜드 바탕. 최대 폭 80%, 모서리 14(꼬리 쪽 4) */
function Bubble({ from, warn, children }) {
  if (from === 'me') {
    return (
      <li className="flex justify-end">
        <p className="max-w-[80%] whitespace-pre-line break-words rounded-xl rounded-br-[4px] bg-brand px-4 py-2.5 text-15 text-on-brand lg:max-w-[70%] lg:text-16">{children}</p>
      </li>
    );
  }
  return (
    <li className="flex items-start gap-2">
      <BotAvatar />
      <div className="flex min-w-0 max-w-[85%] flex-col gap-1.5 lg:max-w-[80%]">
        <p className={`whitespace-pre-line break-words rounded-xl rounded-tl-[4px] border bg-surface px-4 py-3 text-15 lg:text-16 ${warn ? 'border-danger' : 'border-line'}`}>{children}</p>
        {warn && <p className="pl-1 text-13 font-semibold text-danger">의사·약사와 꼭 상의해 주세요</p>}
      </div>
    </li>
  );
}

function Typing() {
  return (
    <li className="flex items-start gap-2" aria-label="답변을 쓰고 있어요">
      <BotAvatar />
      <span className="flex gap-1 rounded-xl rounded-tl-[4px] border border-line bg-surface px-4 py-3.5" aria-hidden>
        {[0, 150, 300].map((d) => (
          <span key={d} className="size-1.5 animate-bounce rounded-full bg-lav-plum" style={{ animationDelay: `${d}ms` }} />
        ))}
      </span>
    </li>
  );
}

/** 입력창 — 높이 52, 모서리 22, 보내기 버튼 40 */
function Composer({ onSend, disabled }) {
  const [text, setText] = useState('');
  const inputId = useId();
  const submit = (e) => {
    e.preventDefault();
    const t = text.trim();
    if (!t || disabled) return;
    onSend(t);
    setText('');
  };
  const empty = !text.trim();
  useUnsaved('Pilly Chat에 쓰던 글', !empty);
  return (
    <form onSubmit={submit} className="flex w-full items-center gap-2 rounded-pill border border-edge/50 bg-surface py-1 pl-5 pr-1 focus-within:border-brand focus-within:ring-2 focus-within:ring-brand-soft">
      <label htmlFor={inputId} className="sr-only">Pilly Chat에게 물어보기</label>
      <input
        id={inputId}
        value={text}
        onChange={(e) => setText(e.target.value)}
        disabled={disabled}
        placeholder={disabled ? '현재 질문할 수 없어요' : '약에 대해 물어보세요'}
        autoComplete="off"
        className="h-11 min-w-0 flex-1 bg-transparent text-16 placeholder:text-faint focus:outline-none"
      />
      <button
        type="submit"
        aria-label="보내기"
        disabled={empty || disabled}
        className={`flex size-11 shrink-0 items-center justify-center rounded-full transition-colors ${empty || disabled ? 'bg-sunk text-faint' : 'bg-brand text-on-brand hover:bg-brand-hover'}`}
      >
        <ArrowUp size={20} strokeWidth={2.25} aria-hidden />
      </button>
    </form>
  );
}

/**
 * 챗봇 — 지금 고른 아이의 가장 최근 가이드(서버 처방)를 바탕으로 복약 질문에 답해요.
 * POST /prescriptions/{id}/chat. 대화는 서버가 30일 동안 저장하고, 화면을 열 때 내가 물어본 것만 불러와요.
 * 답을 만들 때 볼 앞 대화는 화면이 history로 골라 보내요(CONTEXT_MS).
 * 서버 가이드가 없으면 처방전 등록 안내를 보여 줘요.
 */
export function ChatScreen({ onTab }) {
  const { child } = useSelectedChild();
  const { guidesOf, courseOf, courseStatus } = useRecords();
  const guides = child ? guidesOf(child.id) : [];
  // 서버에 올린 처방의 가이드 중 가장 최근 것을 골라요. 그 처방의 기간이 끝났으면 아직 먹이는 처방을 찾고, 없으면 그대로 써요.
  const serverGuides = guides.filter((g) => prescriptionIdOf(g.visitId));
  // 복용 기간이 끝난 처방인지 (일정이 없는 필요시 약 처방은 끝났다고 보지 않아요)
  const isEnded = (g) => Boolean(courseOf(g.visitId)) && courseStatus(g.visitId, g.date).ended;
  const latest = serverGuides[0] ?? null;
  const guide = latest && isEnded(latest)
    ? serverGuides.find((g) => courseStatus(g.visitId, g.date).active) ?? latest
    : latest;
  const ended = Boolean(guide) && isEnded(guide);
  const prescriptionId = prescriptionIdOf(guide?.visitId);
  const childName = child?.name ?? '자녀';
  const context = guide?.title ?? '복약 가이드';

  // 현재 처방 가이드의 실제 약품 이름으로 추천 질문 생성
  const drugNames = [...new Set(
    (guide?.howTo ?? [])
      .map((m) => typeof m.name === 'string' ? medKey(m.name) : '')
      .filter(Boolean)
  )].slice(0, 3);

  const suggestions = [
    ...(ended ? [] : drugNames).map((name) => `${name} 사용법을 알려주세요.`),
    '처방받은 약의 부작용은 무엇인가요?',
    '처방받은 약은 어떻게 보관하나요?',
  ];

  return (
    <ChatConversation
      key={JSON.stringify([child?.id ?? null, prescriptionId])}
      onTab={onTab}
      child={child}
      childName={childName}
      context={context}
      prescriptionId={prescriptionId}
      ended={ended}
      suggestions={suggestions}
    />
  );
}

function ChatConversation({ onTab, child, childName, context, prescriptionId, ended, suggestions }) {
  const greeting = () =>
    prescriptionId
      ? [{ id: 'hello', from: 'bot', text: `${childName}의 ${ended ? '복용 기간이 끝난 ' : ''}${context} 처방에 대해 궁금한 걸 물어보세요. 먹이는 법, 보관, 부작용 같은 걸 알려 드릴게요.` }]
      : [{ id: 'hello', from: 'bot', text: child?.role === 'CAREGIVER'
          // 처방 등록과 가이드 만들기는 주보호자만 할 수 있어요
          ? '아직 등록된 복약 가이드가 없어요. 주보호자가 처방전을 등록하고 복약 가이드를 만들면 물어볼 수 있어요.'
          : '아직 등록된 복약 가이드가 없어요. 처방전을 등록하고 복약 가이드를 생성한 후 이용해 주세요.' }];
  const conversationKey = JSON.stringify([child?.id ?? null, prescriptionId]);
  const { messages, setMessages, waiting, setWaiting, loaded, setLoaded, clearChild } =
    useChatHistory(conversationKey, greeting);
  const [loadFailed, setLoadFailed] = useState(false);
  const [askingDelete, setAskingDelete] = useState(false);

  const loadSaved = async () => {
    setLoadFailed(false);
    try {
      const saved = await fetchChat(prescriptionId);
      if (saved.length) setMessages((m) => mergeSaved(m, saved));
      setLoaded(true);
    } catch {
      setLoadFailed(true);
    }
  };
  // 화면을 새로고침해도 대화가 이어지게 처음 한 번 불러와요. 불러오는 동안에도 물어볼 수 있어요.
  const loading = useRef(false);
  useEffect(() => {
    if (!prescriptionId || loaded || loading.current) return;
    loading.current = true;
    loadSaved().finally(() => { loading.current = false; });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prescriptionId, loaded]);
  const endRef = useRef(null);

  // 새 말풍선이 생겼을 때만 아래로 내려요. 첫 안내만 있을 때는 messages가 다시 그릴 때마다 새 배열이라,
  // messages로 보면 복약 기록을 다시 받을 때마다 읽던 자리에서 내려가요.
  const messageCount = messages.length;
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end', behavior: 'smooth' });
  }, [messageCount, waiting]);

  const send = async (text) => {
    if (!prescriptionId || waiting) return;
    const before = messages.filter((m) => !m.error && m.id !== 'hello' && isRecent(m));
    setMessages((m) => [...m, { id: crypto.randomUUID(), from: 'me', text, at: new Date().toISOString() }]);
    setWaiting(true);
    try {
      const res = await askChat(prescriptionId, text, before);
      setMessages((m) => [...m, { id: crypto.randomUUID(), from: 'bot', text: res.reply, sources: res.sources, warn: res.needs_professional, at: new Date().toISOString() }]);
    } catch (error) {
      setMessages((m) => [...m, { id: crypto.randomUUID(), from: 'bot', text: error.message, error: true }]);
    } finally {
      setWaiting(false);
    }
  };

  const days = daysToShow(messages);
  const composer = <Composer onSend={send} disabled={waiting || !prescriptionId} />;

  return (
    <AppShell tab="chat" onTab={onTab} width="reading" header={<Header title="Pilly Chat에게 물어봐요" />} actions={{ mobile: composer }}>
      <Body className="gap-5 pt-1 lg:gap-6">
        {prescriptionId ? (
          <ChatNotice talked={messages.some((m) => m.from === 'me')} onDelete={() => setAskingDelete(true)} deleteDisabled={waiting}>
            {childName}
            <GenderMark gender={child?.gender} size={12} className="mx-0.5 inline-block align-[-1px]" />의 {ended && '복용 기간이 끝난 '}{context} 처방
          </ChatNotice>
        ) : (
          <p className="text-13 text-muted">
            {childName}
            <GenderMark gender={child?.gender} size={12} className="mx-0.5 inline-block align-[-1px]" />의 등록된 복약 가이드가 없어요.
          </p>
        )}
        {loadFailed && (
          <p role="status" className="text-13 text-muted">
            지난 대화를 불러오지 못했어요.{' '}
            <button type="button" onClick={loadSaved} className="min-h-11 font-semibold text-ink underline underline-offset-2">다시 불러오기</button>
          </p>
        )}

        <ol className="flex flex-col gap-4" aria-label="대화" aria-live="polite">
          {messages.map((m) => (
            <Fragment key={m.id}>
              {days.has(m.id) && <li className="py-1 text-center text-13 text-muted">{days.get(m.id)}</li>}
              <Bubble from={m.from} warn={m.warn}>{withSourceLinks(m.text, m.sources)}</Bubble>
            </Fragment>
          ))}
          {waiting && <Typing />}
        </ol>

        {!waiting && prescriptionId && (
          <div className="flex flex-wrap gap-2 pl-10" role="group" aria-label="추천 질문">
            {suggestions.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => send(q)}
                className="min-h-11 rounded-pill border border-line bg-surface px-4 py-2 text-left text-14 font-medium text-ink hover:border-edge/50 hover:bg-paper"
              >
                {q}
              </button>
            ))}
          </div>
        )}
        <div ref={endRef} />
      </Body>
      <DeleteChatDialog
        open={askingDelete}
        onClose={() => setAskingDelete(false)}
        child={child}
        childName={childName}
        onDeleted={() => clearChild(child.id)}
      />
    </AppShell>
  );
}

/**
 * 챗봇 안내. 대화를 시작하기 전에는 펼쳐 두고, 시작하면 한 줄로 접어요(직접 펴거나 접으면 그대로 둬요).
 * 아이 등록 때 동의 화면(국외 이전)을 보지 않는 부보호자도 처음 묻기 전에 질문이 어디로 가는지 알 수 있어야 해서 처음부터 접지 않아요.
 * AI라는 것과 진단을 대신하지 않는다는 말, 대화 지우기는 접어도 보여요. children은 '○○의 △△ 처방'이에요.
 */
function ChatNotice({ children, talked, onDelete, deleteDisabled }) {
  const [picked, setPicked] = useState(null);
  const detailId = useId();
  const open = picked ?? !talked;
  return (
    <div className="-mb-2 flex flex-col text-13 text-muted">
      <p>
        {open ? <>{children}을 바탕으로 AI가 답해요. 참고용이고, 진단이나 처방을 대신하지 않아요.</> : 'AI가 답해요. 진단이나 처방을 대신하지 않아요.'}
      </p>
      <div id={detailId} hidden={!open} className="mt-1">
        <p>질문과 처방 정보는 미국 Anthropic에 보내요. 이름이나 연락처는 적지 말아 주세요.</p>
        <p className="mt-1">대화는 {CHAT_KEEP_DAYS}일 동안 저장되고 나만 볼 수 있어요.</p>
      </div>
      <div className="flex flex-wrap items-center gap-x-4">
        <button
          type="button"
          aria-expanded={open}
          aria-controls={detailId}
          onClick={() => setPicked(!open)}
          className="inline-flex min-h-11 items-center gap-1 font-semibold text-ink hover:text-brand"
        >
          {open ? '안내 접기' : '안내 보기'}
          <ChevronDown size={15} className={open ? 'rotate-180' : ''} aria-hidden />
        </button>
        <button
          type="button"
          onClick={onDelete}
          disabled={deleteDisabled}
          className="inline-flex min-h-11 items-center font-semibold text-ink underline underline-offset-2 hover:text-brand disabled:text-faint"
        >
          대화 모두 지우기
        </button>
      </div>
    </div>
  );
}

/** 대화 모두 지우기 확인 — 되돌릴 수 없어서 한 번 더 물어봐요. */
function DeleteChatDialog({ open, onClose, child, childName, onDeleted }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const close = () => {
    setError('');
    onClose();
  };
  const remove = async () => {
    setBusy(true);
    setError('');
    try {
      await deleteChat(child.id);
      onDeleted();
      close();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <AlertDialog
      onClose={close}
      closeDisabled={busy}
      open={open}
      title="대화를 모두 지울까요?"
      description={`${childName}에 대해 내가 물어본 대화를 모두 지워요. 지난 처방에서 물어본 대화도 함께 지워지고, 되돌릴 수 없어요.`}
    >
      <div className="flex flex-col gap-2">
        {error && <p role="alert" className="text-14 font-medium text-danger">{error}</p>}
        <DialogActions>
          <Button variant="danger" onClick={remove} disabled={busy}>{busy ? '지우는 중…' : '모두 지우기'}</Button>
          <Button variant="secondary" onClick={close} disabled={busy}>그대로 두기</Button>
        </DialogActions>
      </div>
    </AlertDialog>
  );
}
