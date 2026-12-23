import { createContext, useContext, useState, useCallback } from 'react';
import { useUnsaved } from './unsaved.js';

const ChatContext = createContext(null);

export function ChatProvider({ children }) {
  const [conversations, setConversations] = useState({});

  const update = useCallback((key, field, value, initial) => {
    setConversations((prev) => {
      const current = prev[key] ?? {
        messages: initial,
        waiting: false,
      };
      return {
        ...prev,
        [key]: {
          ...current,
          [field]: typeof value === 'function'
            ? value(current[field])
            : value,
        },
      };
    });
  }, []);

  // 대화는 메모리에만 있어 새로고침하면 모든 아이, 모든 처방의 대화가 사라져요.
  useUnsaved('Pilly Chat 대화', Object.values(conversations).some((c) => c.messages?.some((m) => m.from === 'me')));

  return (
    <ChatContext.Provider value={{ conversations, update }}>
      {children}
    </ChatContext.Provider>
  );
}

export function useChatHistory(key, greeting) {
  const { conversations, update } = useContext(ChatContext);
  const initial = greeting();
  const current = conversations[key] ?? {
    messages: initial,
    waiting: false,
  };

  return {
    messages: current.messages,
    waiting: current.waiting,
    setMessages: (value) => update(key, 'messages', value, initial),
    setWaiting: (value) => update(key, 'waiting', value, initial),
  };
}
