import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ArrowUp,
  Check,
  Command,
  Mic,
  MoreHorizontal,
  Paperclip,
  RotateCcw,
  ScanLine,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react'
import { useApp } from '../context/AppContext'
import { approveDecision } from '../mock/api'
import { suggestedPrompts } from '../mock/data'
import type { AssistantMessage } from '../types'
import { Avatar } from './Avatar'
import { JuniorEye } from './JuniorEye'
import { MarkdownLite } from './MarkdownLite'

type Action = NonNullable<AssistantMessage['actions']>[number]

export function AssistantPanel() {
  const {
    assistantOpen,
    setAssistantOpen,
    messages,
    thinking,
    sendMessage,
    resetThread,
    notify,
  } = useApp()
  const navigate = useNavigate()
  const [draft, setDraft] = useState('')
  const [handled, setHandled] = useState<string[]>([])
  const scrollRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    if (!scrollRef.current) return
    scrollRef.current.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages, thinking, assistantOpen])

  useEffect(() => {
    if (!assistantOpen) return
    const timer = window.setTimeout(() => inputRef.current?.focus(), 300)
    return () => window.clearTimeout(timer)
  }, [assistantOpen])

  const submit = (text: string) => {
    if (!text.trim()) return
    setDraft('')
    void sendMessage(text)
  }

  const handleAction = async (action: Action) => {
    if (action.route) {
      navigate(action.route)
      return
    }
    if (action.kind === 'explain') {
      void sendMessage(action.label)
      return
    }
    if (action.kind === 'approve') {
      await approveDecision('ASSISTANT')
      setHandled((current) => [...current, action.label])
      notify('Approval staged in the decision queue. Evidence bundle attached.')
    }
  }

  return (
    <aside className={`assistant-panel ${assistantOpen ? 'is-open' : ''}`} aria-label="Junior assistant">
      <header className="assistant-header">
        <div className="assistant-header__identity">
          <span className="assistant-header__eye">
            <JuniorEye size="md" />
          </span>
          <div>
            <div className="assistant-header__name">
              <strong>JUNIOR</strong>
              <span className="live-dot" />
            </div>
            <small>Company intelligence · HAL-9000 class</small>
          </div>
        </div>
        <div className="assistant-header__tools">
          <button className="icon-button icon-button--dark" onClick={resetThread} aria-label="Start a new conversation">
            <RotateCcw size={15} />
          </button>
          <button className="icon-button icon-button--dark" aria-label="Conversation options">
            <MoreHorizontal size={16} />
          </button>
          <button
            className="icon-button icon-button--dark assistant-header__close"
            onClick={() => setAssistantOpen(false)}
            aria-label="Close Junior panel"
          >
            <X size={17} />
          </button>
        </div>
      </header>

      <div className="assistant-context">
        <ScanLine size={14} />
        <span>
          Reading <strong>Portfolio</strong>, <strong>Governance</strong> and <strong>Delivery</strong>
        </span>
        <span className="assistant-context__privacy">
          <ShieldCheck size={12} /> private
        </span>
      </div>

      <div className="assistant-thread" ref={scrollRef}>
        <div className="assistant-day">
          <span>Monday, 30 November</span>
        </div>

        {messages.map((message) =>
          message.from === 'junior' ? (
            <article className="assistant-message" key={message.id}>
              <div className="assistant-message__head">
                <Avatar name="Junior" kind="junior" size="sm" />
                <span className="assistant-message__author">JUNIOR</span>
                <time>{message.time}</time>
              </div>
              <MarkdownLite text={message.text} />
              {message.actions && (
                <div className="assistant-actions">
                  {message.actions.map((action) => {
                    const done = handled.includes(action.label)
                    return (
                      <button
                        key={action.label}
                        className={`assistant-action ${done ? 'is-done' : ''}`}
                        onClick={() => void handleAction(action)}
                        disabled={done}
                      >
                        {done ? <Check size={14} /> : action.kind === 'approve' ? <Sparkles size={14} /> : null}
                        {action.label}
                      </button>
                    )
                  })}
                </div>
              )}
            </article>
          ) : (
            <article className="assistant-message assistant-message--user" key={message.id}>
              <div className="assistant-message__head assistant-message__head--user">
                <time>{message.time}</time>
                <span className="assistant-message__author">YOU</span>
                <Avatar name="Elena Voss" size="sm" />
              </div>
              <div className="assistant-user-bubble">
                <MarkdownLite text={message.text} />
              </div>
            </article>
          ),
        )}

        {thinking && (
          <div className="assistant-thinking" role="status" aria-label="Junior is thinking">
            <JuniorEye size="xs" />
            <span />
            <span />
            <span />
            <em>reading the company context</em>
          </div>
        )}

        {!thinking && messages.filter((message) => message.from === 'user').length === 0 && (
          <div className="assistant-suggestions">
            <p className="assistant-suggestions__label">Or start with</p>
            {suggestedPrompts.map((prompt) => (
              <button key={prompt} onClick={() => submit(prompt)}>
                {prompt}
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="assistant-composer">
        <div className="assistant-composer__box">
          <textarea
            ref={inputRef}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault()
                submit(draft)
              }
            }}
            rows={2}
            placeholder="Ask about value, risk, or delivery…"
            aria-label="Message Junior"
          />
          <div className="assistant-composer__actions">
            <button
              className="composer-icon"
              aria-label="Attach a file"
              onClick={() => notify('Attachments are mocked in this prototype.', 'info')}
            >
              <Paperclip size={15} />
            </button>
            <button
              className="composer-icon"
              aria-label="Use voice"
              onClick={() => notify('Voice mode would open here.', 'info')}
            >
              <Mic size={15} />
            </button>
            <span className="assistant-composer__hint">
              <Command size={10} /> Enter
            </span>
            <button
              className="assistant-send"
              onClick={() => submit(draft)}
              disabled={!draft.trim() || thinking}
              aria-label="Send message"
            >
              <ArrowUp size={16} />
            </button>
          </div>
        </div>
        <p className="assistant-disclaimer">
          Junior acts inside the Northstar operating envelope. Every action is logged and reversible.
        </p>
      </div>
    </aside>
  )
}
