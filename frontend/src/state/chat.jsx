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
