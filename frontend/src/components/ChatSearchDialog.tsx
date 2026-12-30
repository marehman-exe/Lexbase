import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { createPortal } from 'react-dom'
import { LoaderCircle, Search, X } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import {
  searchResearchChats,
  type ChatSearchResult,
} from '../lib/researchChats'
import { highlightSearchText } from '../lib/searchHighlight'

interface Props {
  open: boolean
  onClose: () => void
  onSelectResult: (result: ChatSearchResult, query: string) => void
}

function searchErrorMessage(error: unknown): string {
  if (typeof error === 'object' && error !== null && 'response' in error) {
    const response = (error as { response?: { data?: { detail?: unknown } } }).response
    if (typeof response?.data?.detail === 'string') return response.data.detail
  }
  return 'Chat search is unavailable. Check your connection and try again.'
}

function formatTimestamp(value: string | null): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date)
}

export default function ChatSearchDialog({ open, onClose, onSelectResult }: Props) {
  const { user } = useAuth()
  const [searchText, setSearchText] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')
  const dialogRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const resultRefs = useRef<Array<HTMLButtonElement | null>>([])
  const previousFocus = useRef<HTMLElement | null>(null)
  const normalizedQuery = searchText.trim()

  const { data, isError, error, isFetching } = useQuery({
    queryKey: ['research-chat-search', user?.userId, debouncedQuery],
    queryFn: () => searchResearchChats(debouncedQuery),
    enabled: open && Boolean(debouncedQuery),
    staleTime: 15_000,
    retry: false,
  })

  useEffect(() => {
    if (!open) return
    const timer = window.setTimeout(() => setDebouncedQuery(normalizedQuery), 250)
    return () => window.clearTimeout(timer)
  }, [normalizedQuery, open])

  useEffect(() => {
    if (!open) return
    previousFocus.current = document.activeElement instanceof HTMLElement
      ? document.activeElement
      : null
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    window.requestAnimationFrame(() => inputRef.current?.focus())
    return () => {
      document.body.style.overflow = previousOverflow
      window.requestAnimationFrame(() => {
        const element = previousFocus.current
        const rect = element?.getBoundingClientRect()
        const visible = element?.isConnected
          && rect
          && rect.width > 0
          && rect.height > 0
          && rect.right > 0
          && rect.left < window.innerWidth
          && getComputedStyle(element).visibility !== 'hidden'
        if (visible) element.focus()
        else document.querySelector<HTMLButtonElement>(
          '.mobile-app-header [aria-label="Open navigation"]',
        )?.focus()
      })
    }
  }, [open])

  if (!open) return null

  const results = normalizedQuery === debouncedQuery ? data?.results ?? [] : []
  const waitingForDebounce = Boolean(normalizedQuery && normalizedQuery !== debouncedQuery)
  const searching = waitingForDebounce || isFetching

  function handleKeyDown(event: React.KeyboardEvent<HTMLDivElement>) {
    if (event.key === 'Escape') {
      event.preventDefault()
      event.stopPropagation()
      onClose()
      return
    }
    if (event.key === 'Enter' && event.target === inputRef.current) {
      event.preventDefault()
      setDebouncedQuery(normalizedQuery)
      return
    }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      const direction = event.key === 'ArrowDown' ? 1 : -1
      const currentIndex = resultRefs.current.findIndex(element => element === event.target)
      if (event.target === inputRef.current && direction > 0 && results.length) {
        event.preventDefault()
        resultRefs.current[0]?.focus()
      } else if (currentIndex >= 0) {
        event.preventDefault()
        const nextIndex = currentIndex + direction
        if (direction < 0 && nextIndex < 0) inputRef.current?.focus()
        else resultRefs.current[(nextIndex + results.length) % results.length]?.focus()
      }
      return
    }
    if (event.key === 'Tab' && dialogRef.current) {
      const focusable = Array.from(dialogRef.current.querySelectorAll<HTMLElement>(
        'button:not([disabled]), input:not([disabled])',
      ))
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last?.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first?.focus()
      }
    }
  }

  function matchLabel(result: ChatSearchResult): string {
    if (result.match_type === 'title') return 'Chat title'
    if (result.match_type === 'passage') return 'Source passage'
    return result.message_role === 'user' ? 'Research question' : 'Answer'
  }

  return createPortal(
    <div
      className="chat-search-backdrop"
      onMouseDown={event => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div
        ref={dialogRef}
        id="chat-search-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="chat-search-title"
        aria-describedby="chat-search-description"
        className="chat-search-dialog"
        onKeyDown={handleKeyDown}
      >
        <header className="chat-search-header">
          <div className="min-w-0">
            <h2 id="chat-search-title">Search inside Chats</h2>
            <p id="chat-search-description">
              Find previous research conversations, questions, answers, and specific information inside your chats.
            </p>
          </div>
          <button
            type="button"
            className="chat-search-close"
            aria-label="Close chat search"
            onClick={onClose}
          >
            <X size={18} strokeWidth={1.75} aria-hidden="true" />
          </button>
        </header>

        <form
          className="chat-search-form"
          role="search"
          onSubmit={event => {
            event.preventDefault()
            setDebouncedQuery(normalizedQuery)
          }}
        >
          <Search size={18} strokeWidth={1.75} aria-hidden="true" />
          <input
            ref={inputRef}
            type="search"
            value={searchText}
            maxLength={200}
            aria-label="Search chats"
            placeholder="Search titles, questions, answers, and passages"
            onChange={event => setSearchText(event.target.value)}
          />
          {searchText && (
            <button
              type="button"
              className="chat-search-clear"
              aria-label="Clear search"
              onClick={() => {
                setSearchText('')
                setDebouncedQuery('')
                inputRef.current?.focus()
              }}
            >
              <X size={16} strokeWidth={1.75} aria-hidden="true" />
            </button>
          )}
        </form>

        <div className="chat-search-results" aria-live="polite">
          {searching ? (
            <p className="chat-search-state" role="status">
              <LoaderCircle size={16} className="animate-spin" aria-hidden="true" />
              Searching your chats…
            </p>
          ) : !normalizedQuery ? (
            <p className="chat-search-state">
              Search chat titles, questions, answers, and cited passages.
            </p>
          ) : isError ? (
            <p className="chat-search-state is-error" role="alert">
              {searchErrorMessage(error)}
            </p>
          ) : results.length === 0 ? (
            <p className="chat-search-state">No matching chats or messages found.</p>
          ) : (
            <ul className="chat-search-list">
              {results.map((result, index) => (
                <li key={`${result.chat_id}:${result.message_id ?? 'title'}:${result.passage_id ?? ''}`}>
                  <button
                    ref={element => { resultRefs.current[index] = element }}
                    type="button"
                    className="chat-search-result"
                    aria-label={`Open ${result.title}, ${matchLabel(result)}`}
                    onClick={() => onSelectResult(result, normalizedQuery)}
                  >
                    <span className="chat-search-result-heading">
                      <span className="chat-search-result-title">
                        {highlightSearchText(result.title, normalizedQuery)}
                      </span>
                      <time dateTime={result.matched_at ?? result.updated_at ?? undefined}>
                        {formatTimestamp(result.matched_at ?? result.updated_at)}
                      </time>
                    </span>
                    <span className="chat-search-result-kind">{matchLabel(result)}</span>
                    {result.snippet && (
                      <span className="chat-search-result-snippet">
                        {highlightSearchText(result.snippet, normalizedQuery)}
                      </span>
                    )}
                    {result.standalone_query
                      && !result.snippet.toLocaleLowerCase().includes(result.standalone_query.toLocaleLowerCase())
                      && (
                        <span className="chat-search-result-context">
                          Search query: {highlightSearchText(result.standalone_query, normalizedQuery)}
                        </span>
                      )}
                    {result.context && (
                      <span className="chat-search-result-context">
                        {result.context_role === 'user' ? 'Question context: ' : 'Answer context: '}
                        {highlightSearchText(result.context, normalizedQuery)}
                      </span>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>,
    document.body,
  )
}
