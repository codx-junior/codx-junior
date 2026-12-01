import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import type { AssistantMessage } from '../types'
import { initialAssistantMessages } from '../mock/data'
import { sendJuniorMessage } from '../mock/api'

export type ToastTone = 'success' | 'info' | 'warning'

interface Toast {
  id: string
  message: string
  tone: ToastTone
}

interface AppContextValue {
  assistantOpen: boolean
  setAssistantOpen: (open: boolean) => void
  messages: AssistantMessage[]
  thinking: boolean
  sendMessage: (text: string) => Promise<void>
  resetThread: () => void
  openWithPrompt: (text?: string) => void
  toasts: Toast[]
  notify: (message: string, tone?: ToastTone) => void
  dismissToast: (id: string) => void
}

const AppContext = createContext<AppContextValue | null>(null)

const clock = () =>
  new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit' }).format(new Date())

const makeId = () => `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`

export function AppProvider({ children }: { children: ReactNode }) {
  const [assistantOpen, setAssistantOpen] = useState(() => window.innerWidth >= 1440)
  const [messages, setMessages] = useState<AssistantMessage[]>(initialAssistantMessages)
  const [thinking, setThinking] = useState(false)
  const [toasts, setToasts] = useState<Toast[]>([])
  const thinkingRef = useRef(false)

  const dismissToast = useCallback((id: string) => {
    setToasts((current) => current.filter((toast) => toast.id !== id))
  }, [])

  const notify = useCallback(
    (message: string, tone: ToastTone = 'success') => {
      const id = makeId()
      setToasts((current) => [...current, { id, message, tone }])
      window.setTimeout(() => dismissToast(id), 4200)
    },
    [dismissToast],
  )

  const sendMessage = useCallback(async (text: string) => {
    const value = text.trim()
    if (!value || thinkingRef.current) return
    thinkingRef.current = true
    setThinking(true)
    setMessages((current) => [
      ...current,
      { id: makeId(), from: 'user', text: value, time: clock() },
    ])
    try {
      const reply = await sendJuniorMessage(value)
      setMessages((current) => [
        ...current,
        {
          id: makeId(),
          from: 'junior',
          text: reply.text,
          time: clock(),
          actions: reply.actions,
        },
      ])
    } finally {
      thinkingRef.current = false
      setThinking(false)
    }
  }, [])

  const resetThread = useCallback(() => {
    setMessages(initialAssistantMessages)
    setThinking(false)
    thinkingRef.current = false
  }, [])

  const openWithPrompt = useCallback(
    (text?: string) => {
      setAssistantOpen(true)
      if (text) void sendMessage(text)
    },
    [sendMessage],
  )

  const value = useMemo(
    () => ({
      assistantOpen,
      setAssistantOpen,
      messages,
      thinking,
      sendMessage,
      resetThread,
      openWithPrompt,
      toasts,
      notify,
      dismissToast,
    }),
    [assistantOpen, messages, thinking, sendMessage, resetThread, openWithPrompt, toasts, notify, dismissToast],
  )

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>
}

export function useApp() {
  const context = useContext(AppContext)
  if (!context) throw new Error('useApp must be used inside AppProvider')
  return context
}
