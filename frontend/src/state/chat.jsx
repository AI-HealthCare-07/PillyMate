import { createContext, useContext, useState, useCallback } from 'react';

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

  /** 이 아이의 대화를 화면에서 모두 비워요(서버에서 지운 뒤). 열쇠는 JSON [아이 번호, 처방 번호]예요. */
  const clearChild = useCallback((childId) => {
    setConversations((prev) => Object.fromEntries(
      Object.entries(prev).filter(([key]) => JSON.parse(key)[0] !== childId),
    ));
  }, []);

  return (
    <ChatContext.Provider value={{ conversations, update, clearChild }}>
      {children}
    </ChatContext.Provider>
  );
}

export function useChatHistory(key, greeting) {
  const { conversations, update, clearChild } = useContext(ChatContext);
  const initial = greeting();
  const current = conversations[key] ?? {
    messages: initial,
    waiting: false,
  };

  return {
    messages: current.messages,
    waiting: current.waiting,
    // 서버에 저장된 대화를 받았는지
    loaded: Boolean(current.loaded),
    setLoaded: (value) => update(key, 'loaded', value, initial),
    clearChild,
    setMessages: (value) => update(key, 'messages', value, initial),
    setWaiting: (value) => update(key, 'waiting', value, initial),
  };
}
