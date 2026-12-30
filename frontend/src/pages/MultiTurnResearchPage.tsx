import { useEffect, useMemo, useRef, useState } from 'react'
import { Plus } from 'lucide-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useAuth } from '../context/AuthContext'
import api, { openDocumentPdf } from '../lib/api'
import { rankResearchSuggestions } from '../lib/researchSuggestions'
import DropdownMenu from '../components/DropdownMenu'
import { highlightSearchText } from '../lib/searchHighlight'
import {
  appendResearchMessage,
  branchResearchChat,
  createResearchChat,
  fetchResearchChat,
  fetchResearchChats,
  regenerateResearchAnswer,
  researchChatQueryKey,
  researchChatsQueryKey,
  runResearchMessage,
  searchDocumentLibrary,
  updateResearchChat,
  type LibraryDocument,
  type ResearchChatDetail,
  type ResearchMessage,
  type ResearchPassage,
  type ChatSearchTarget,
} from '../lib/researchChats'

interface Props {
  activeChatId: string | null
  onActiveChatChange: (chatId: string | null) => void
  searchTarget: ChatSearchTarget | null
  onSearchTargetHandled: (requestId: number) => void
}

interface ScopeSelection {
  id: string
  filename: string
  available: boolean
}

function readProvider(): 'online' | 'local' {
  return localStorage.getItem('llm_provider') === 'local' ? 'local' : 'online'
}

function errorText(error: unknown, fallback: string): string {
  if (typeof error === 'object' && error !== null && 'response' in error) {
    const response = (error as { response?: { data?: { detail?: unknown } } }).response
    if (typeof response?.data?.detail === 'string') return response.data.detail
  }
  return fallback
}

function downloadText(filename: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

function answerWithCitations(
  answer: string,
  passages: ResearchPassage[],
  onPassage: (passage: ResearchPassage) => void,
  searchQuery?: string,
) {
  return answer.split(/(\[\d+\])/).map((part, index) => {
    const match = part.match(/^\[(\d+)\]$/)
    if (!match) {
      return (
        <span key={index}>
          {searchQuery ? highlightSearchText(part, searchQuery) : part}
        </span>
      )
    }
    const passage = passages[Number(match[1]) - 1]
    return passage ? (
      <button
        key={index}
        type="button"
        className="mx-0.5 rounded px-1 font-semibold"
        style={{ background: 'var(--color-selected)', color: 'var(--color-accent)' }}
        onClick={() => onPassage(passage)}
        aria-label={`Open citation ${match[1]}, ${passage.filename}, page ${passage.page_number}`}
      >
        [{match[1]}]
      </button>
    ) : <span key={index}>{part}</span>
  })
}

export default function MultiTurnResearchPage({
  activeChatId,
  onActiveChatChange,
  searchTarget,
  onSearchTargetHandled,
}: Props) {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const canGenerate = user?.role === 'lawyer' || user?.role === 'associate'
  const [composer, setComposer] = useState('')
  const [draftScope, setDraftScope] = useState<ScopeSelection | null>(null)
  const [provider, setProvider] = useState<'online' | 'local'>(readProvider)
  const [isSending, setIsSending] = useState(false)
  const [busyMessageId, setBusyMessageId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [libraryOpen, setLibraryOpen] = useState(false)
  const [libraryQuery, setLibraryQuery] = useState('')
  const [expandedPassageId, setExpandedPassageId] = useState<string | null>(null)
  const [highlightedSearch, setHighlightedSearch] = useState<ChatSearchTarget | null>(null)
  const composerRef = useRef<HTMLTextAreaElement>(null)
  const librarySearchRef = useRef<HTMLInputElement>(null)
  const libraryTriggerRef = useRef<HTMLButtonElement>(null)
  const wasLibraryOpen = useRef(false)

  const { data: detail, isLoading: isChatLoading, isError: isChatError } =
    useQuery<ResearchChatDetail>({
      queryKey: researchChatQueryKey(activeChatId),
      queryFn: () => fetchResearchChat(activeChatId!),
      enabled: Boolean(activeChatId),
      staleTime: 0,
    })

  const {
    data: libraryDocuments = [],
    isLoading: isLibraryLoading,
    isError: isLibraryError,
  } = useQuery<LibraryDocument[]>({
    queryKey: ['research-chat-library', libraryQuery],
    queryFn: () => searchDocumentLibrary(libraryQuery),
    enabled: libraryOpen,
    staleTime: 30_000,
  })

  const { data: suggestionCandidates = [], isLoading: suggestionsLoading, isError: suggestionsError } =
    useQuery<string[]>({
      queryKey: ['suggestions', user?.firmId],
      queryFn: async () => {
        const { data } = await api.get<{ query_text: string }[]>('/suggestions')
        return data.map(item => item.query_text)
      },
      enabled: Boolean(user?.firmId && user.role !== 'super_admin'),
      staleTime: 60_000,
    })

  const { data: recentChats = [] } = useQuery({
    queryKey: researchChatsQueryKey(user?.userId, 'recent'),
    queryFn: () => fetchResearchChats('recent'),
    enabled: Boolean(user?.userId && user.role !== 'super_admin'),
    staleTime: 30_000,
  })

  const recentSearches = useMemo(() => {
    const searches = recentChats
      .filter(chat => chat.first_message)
      .map(chat => ({ query: chat.first_message!, timestamp: new Date(chat.updated_at) }))
    for (const message of detail?.messages ?? []) {
      if (message.role === 'user' && message.content) {
        searches.push({ query: message.content, timestamp: new Date(message.created_at) })
      }
    }
    return searches
  }, [recentChats, detail?.messages])

  const { questions: suggestions } = useMemo(
    () => rankResearchSuggestions(suggestionCandidates, recentSearches, 4),
    [suggestionCandidates, recentSearches],
  )

  const scope = activeChatId
    ? detail?.chat.id === activeChatId
      && detail.chat.scope_document_id
      && detail.chat.scope_document_name
      ? {
          id: detail.chat.scope_document_id,
          filename: detail.chat.scope_document_name,
          available: detail.chat.scope_available !== false,
        }
      : null
    : draftScope

  useEffect(() => {
    if (libraryOpen) librarySearchRef.current?.focus()
    else if (wasLibraryOpen.current) libraryTriggerRef.current?.focus()
    wasLibraryOpen.current = libraryOpen
  }, [libraryOpen])

  useEffect(() => {
    if (!libraryOpen) return
    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setLibraryOpen(false)
    }
    window.addEventListener('keydown', handleEscape)
    return () => window.removeEventListener('keydown', handleEscape)
  }, [libraryOpen])

  useEffect(() => {
    if (!activeChatId || !detail?.messages.length) return
    document.getElementById('research-chat-bottom')?.scrollIntoView({ block: 'end' })
  }, [activeChatId, detail?.messages.length])

  useEffect(() => {
    if (!searchTarget || detail?.chat.id !== searchTarget.chatId) return

    let highlightFrame: number | undefined
    let handledFrame: number | undefined
    const targetElement = searchTarget.matchType === 'title'
      ? document.getElementById('research-chat-title')
      : searchTarget.passageId
        ? document.getElementById(`research-passage-${searchTarget.passageId}`)
          ?? (searchTarget.messageId
            ? document.getElementById(`research-message-${searchTarget.messageId}`)
            : null)
        : searchTarget.messageId
          ? document.getElementById(`research-message-${searchTarget.messageId}`)
          : null

    if (targetElement) {
      targetElement.scrollIntoView({ behavior: 'smooth', block: 'center' })
      highlightFrame = window.requestAnimationFrame(() => {
        setHighlightedSearch(searchTarget)
        handledFrame = window.requestAnimationFrame(() => {
          onSearchTargetHandled(searchTarget.requestId)
        })
      })
    }
    return () => {
      if (handledFrame !== undefined) window.cancelAnimationFrame(handledFrame)
      if (highlightFrame !== undefined) window.cancelAnimationFrame(highlightFrame)
    }
  }, [detail?.chat.id, detail?.messages.length, onSearchTargetHandled, searchTarget])

  useEffect(() => {
    if (!highlightedSearch) return
    const requestId = highlightedSearch.requestId
    const timer = window.setTimeout(() => {
      setHighlightedSearch(current => current?.requestId === requestId ? null : current)
    }, 3000)
    return () => window.clearTimeout(timer)
  }, [highlightedSearch])

  function setProviderPreference(next: 'online' | 'local') {
    setProvider(next)
    localStorage.setItem('llm_provider', next)
  }

  async function setDocumentScope(next: ScopeSelection | null) {
    setError(null)
    if (!activeChatId) {
      setDraftScope(next)
      return
    }
    try {
      const updated = await updateResearchChat(activeChatId, {
        scope_document_id: next?.id ?? null,
      })
      queryClient.setQueryData<ResearchChatDetail>(
        researchChatQueryKey(activeChatId),
        previous => previous ? { ...previous, chat: { ...previous.chat, ...updated, scope_available: true } } : previous,
      )
      await queryClient.invalidateQueries({ queryKey: researchChatsQueryKey(user?.userId) })
    } catch (scopeError) {
      setError(errorText(scopeError, 'The document scope could not be changed.'))
    }
  }

  function setDetailMessage(chatId: string, message: ResearchMessage) {
    queryClient.setQueryData<ResearchChatDetail>(researchChatQueryKey(chatId), previous => {
      if (!previous) return previous
      const messages = previous.messages.filter(item => item.id !== message.id)
      messages.push(message)
      messages.sort((left, right) => left.sequence - right.sequence)
      return { ...previous, messages }
    })
  }

  async function submitQuestion(value = composer) {
    const content = value.trim()
    if (!content || isSending || (scope && !scope.available)) return
    setError(null)
    setIsSending(true)
    let chatId = activeChatId
    let userMessage: ResearchMessage
    try {
      if (chatId) {
        userMessage = await appendResearchMessage(chatId, content)
        setDetailMessage(chatId, userMessage)
      } else {
        const created = await createResearchChat(content, scope?.id ?? null)
        chatId = created.chat.id
        userMessage = created.message
        queryClient.setQueryData<ResearchChatDetail>(researchChatQueryKey(chatId), {
          chat: created.chat,
          messages: [userMessage],
        })
        onActiveChatChange(chatId)
      }
      setComposer('')
      try {
        const assistantMessage = await runResearchMessage(chatId, userMessage.id, provider)
        setDetailMessage(chatId, assistantMessage)
        await queryClient.invalidateQueries({ queryKey: researchChatQueryKey(chatId) })
        await queryClient.invalidateQueries({ queryKey: researchChatsQueryKey(user?.userId) })
      } catch (runError) {
        await queryClient.invalidateQueries({ queryKey: researchChatQueryKey(chatId) })
        setError(errorText(runError, 'The research turn could not be completed. Retry it from the conversation.'))
      }
    } catch (saveError) {
      setError(errorText(saveError, 'Your question could not be saved. Please try again.'))
    } finally {
      setIsSending(false)
      composerRef.current?.focus()
    }
  }

  async function retryMessage(message: ResearchMessage) {
    if (!activeChatId || busyMessageId) return
    setError(null)
    setBusyMessageId(message.id)
    try {
      const response = await runResearchMessage(activeChatId, message.id, provider)
      setDetailMessage(activeChatId, response)
      await queryClient.invalidateQueries({ queryKey: researchChatQueryKey(activeChatId) })
      await queryClient.invalidateQueries({ queryKey: researchChatsQueryKey(user?.userId) })
    } catch (retryError) {
      setError(errorText(retryError, 'The response could not be retried.'))
    } finally {
      setBusyMessageId(null)
    }
  }

  async function regenerate(message: ResearchMessage) {
    if (!activeChatId || busyMessageId) return
    setError(null)
    setBusyMessageId(message.id)
    try {
      const response = await regenerateResearchAnswer(activeChatId, message.id, provider)
      setDetailMessage(activeChatId, response)
      await queryClient.invalidateQueries({ queryKey: researchChatQueryKey(activeChatId) })
    } catch (regenerateError) {
      setError(errorText(regenerateError, 'The response could not be regenerated.'))
    } finally {
      setBusyMessageId(null)
    }
  }

  async function branchFrom(message: ResearchMessage, passageId?: string) {
    if (!activeChatId) return
    setError(null)
    try {
      const branch = await branchResearchChat(activeChatId, message.id, passageId)
      queryClient.setQueryData(researchChatQueryKey(branch.chat.id), branch)
      await queryClient.invalidateQueries({ queryKey: researchChatsQueryKey(user?.userId) })
      onActiveChatChange(branch.chat.id)
    } catch (branchError) {
      setError(errorText(branchError, 'A new branch could not be created.'))
    }
  }

  async function copyText(value: string) {
    try {
      await navigator.clipboard.writeText(value)
    } catch {
      setError('Clipboard access was blocked. Copy the text manually instead.')
    }
  }

  async function openPassage(passage: ResearchPassage) {
    try {
      await openDocumentPdf(passage.document_id, passage.page_number)
    } catch (openError) {
      setError(errorText(openError, 'The source PDF could not be opened.'))
    }
  }

  const messages = detail?.messages ?? []
  const isConversation = Boolean(activeChatId)

  return (
    <div className={`research-page ${isConversation ? 'has-search' : ''}`}>
      {!isConversation && (
        <header className="research-page-header">
          <h1 className="research-greeting">What would you like to research?</h1>
          <p className="mt-2 text-sm" style={{ color: 'var(--color-muted)' }}>
            Search the documents available to your firm. Each follow-up retrieves fresh passages.
          </p>
          {canGenerate && (
            <div className="mt-4 flex justify-center gap-1" aria-label="Answer provider">
              {(['online', 'local'] as const).map(option => (
                <button
                  key={option}
                  type="button"
                  aria-pressed={provider === option}
                  onClick={() => setProviderPreference(option)}
                  className="rounded-full border px-3 py-1.5 text-xs font-medium capitalize"
                  style={{
                    borderColor: 'var(--color-border)',
                    background: provider === option ? 'var(--color-accent)' : 'var(--color-sidebar)',
                    color: provider === option ? 'var(--color-text-inverse)' : 'var(--color-muted)',
                  }}
                >
                  {option}
                </button>
              ))}
            </div>
          )}
          {suggestionsLoading && (
            <p className="mt-4 text-xs" role="status" style={{ color: 'var(--color-muted)' }}>
              Finding questions from your documents…
            </p>
          )}
          {suggestionsError && (
            <p className="mt-4 text-xs" role="alert" style={{ color: 'var(--color-muted)' }}>
              Document question suggestions are temporarily unavailable.
            </p>
          )}
          {suggestions.length > 0 && (
            <div className="mt-5 flex flex-wrap justify-center gap-2">
              {suggestions.map(question => (
                <button
                  key={question}
                  type="button"
                  onClick={() => void submitQuestion(question)}
                  className="rounded-full border px-3 py-1.5 text-xs"
                  style={{
                    borderColor: 'var(--color-border)',
                    background: 'var(--color-sidebar)',
                    color: 'var(--color-text)',
                  }}
                >
                  {question}
                </button>
              ))}
            </div>
          )}
        </header>
      )}

      {isConversation && (
        <section className="research-results" aria-label="Research conversation">
          <div className="mx-auto w-full max-w-3xl space-y-5">
            {detail?.chat && (
              <h1
                id="research-chat-title"
                className={`text-lg font-semibold${highlightedSearch?.matchType === 'title' ? ' research-search-target' : ''}`}
                style={{ color: 'var(--color-text)' }}
              >
                {highlightedSearch?.matchType === 'title'
                  ? highlightSearchText(detail.chat.title, highlightedSearch.query)
                  : detail.chat.title}
              </h1>
            )}
            {isChatLoading && (
              <p className="text-sm" role="status" style={{ color: 'var(--color-muted)' }}>
                Loading conversation…
              </p>
            )}
            {isChatError && (
              <p className="text-sm" role="alert" style={{ color: 'var(--color-danger)' }}>
                This research chat could not be loaded.
              </p>
            )}
            {detail?.chat.parent_title_snapshot && (
              <p className="rounded-lg border px-3 py-2 text-xs"
                 style={{ borderColor: 'var(--color-border)', color: 'var(--color-muted)' }}>
                Branched from {detail.chat.parent_title_snapshot}
              </p>
            )}
            {detail?.chat.scope_document_id && (
              <p className="flex items-center gap-2 rounded-lg border px-3 py-2 text-xs"
                 style={{ borderColor: 'var(--color-border)', color: 'var(--color-muted)' }}>
                Searching only: <strong style={{ color: 'var(--color-text)' }}>{detail.chat.scope_document_name}</strong>
                {detail.chat.scope_available === false && <span style={{ color: 'var(--color-danger)' }}>Document unavailable</span>}
              </p>
            )}
            {messages.map(message => {
              if (message.role === 'user') {
                const pendingResponse = message.status !== 'complete'
                  || !messages.some(item => item.role === 'assistant' && item.reply_to_message_id === message.id)
                const highlighted = highlightedSearch?.messageId === message.id
                  && !highlightedSearch.passageId
                return (
                  <article
                    key={message.id}
                    id={`research-message-${message.id}`}
                    className="flex justify-end"
                  >
                    <div className={`max-w-[88%] rounded-xl border px-4 py-3${highlighted ? ' research-search-target' : ''}`}
                         style={{ borderColor: 'var(--color-border)', background: 'var(--color-sidebar)' }}>
                      <p className="whitespace-pre-wrap text-sm" style={{ color: 'var(--color-text)' }}>
                        {highlighted
                          ? highlightSearchText(message.content ?? '', highlightedSearch.query)
                          : message.content}
                      </p>
                      {pendingResponse && (
                        <div className="mt-2 flex items-center gap-3 text-xs" style={{ color: 'var(--color-muted)' }}>
                          {busyMessageId === message.id || isSending ? 'Researching…' : 'Response not completed.'}
                          {!isSending && (
                            <button type="button" className="underline" onClick={() => void retryMessage(message)}>
                              Retry
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  </article>
                )
              }

              const relatedQuestion = messages.find(item => item.id === message.reply_to_message_id)
              const lastAssistant = messages.filter(item => item.role === 'assistant').at(-1)?.id === message.id
              const highlighted = highlightedSearch?.messageId === message.id
                && !highlightedSearch.passageId
              return (
                <article
                  key={message.id}
                  id={`research-message-${message.id}`}
                  className="space-y-3"
                >
                  <div className={`research-answer rounded-xl p-4 sm:p-5${highlighted ? ' research-search-target' : ''}`}>
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="text-xs font-semibold uppercase tracking-wide"
                           style={{ color: 'var(--color-muted)' }}>LexBase research</p>
                        {message.standalone_query && relatedQuestion?.content !== message.standalone_query && (
                          <p className="mt-1 text-xs" style={{ color: 'var(--color-muted)' }}>
                            Search: {message.standalone_query}
                          </p>
                        )}
                      </div>
                      <DropdownMenu
                        ariaLabel="Response actions"
                        triggerClassName="h-8 w-8 justify-center px-0"
                        align="end"
                        trigger={<span aria-hidden="true">···</span>}
                        items={[
                          { label: 'Copy', onSelect: () => void copyText(message.content ?? '') },
                          ...(canGenerate ? [{
                            label: 'Regenerate',
                            disabled: busyMessageId === message.id,
                            onSelect: () => void regenerate(message),
                          }] : []),
                          { label: 'Branch to new chat', onSelect: () => void branchFrom(message) },
                          { label: 'Export response', onSelect: () => downloadText(
                              `lexbase-answer-${message.id}.txt`,
                              `${message.content ?? 'No answer available.'}\n\n${message.passages.map(p => `${p.filename}, p.${p.page_number}: ${p.text}`).join('\n\n')}`,
                          ) },
                        ]}
                      />
                    </div>
                    {message.content ? (
                      <p className="mt-3 whitespace-pre-wrap text-base leading-7"
                         style={{ color: 'var(--color-text)' }}>
                        {answerWithCitations(message.content, message.answer_passages, passage => {
                          document.getElementById(`research-passage-${passage.id}`)
                            ?.scrollIntoView({ behavior: 'smooth', block: 'center' })
                        }, highlighted ? highlightedSearch?.query : undefined)}
                      </p>
                    ) : canGenerate ? (
                      <p className="mt-3 text-sm" style={{ color: 'var(--color-muted)' }}>
                        No sufficiently relevant document evidence was found to answer this question.
                      </p>
                    ) : (
                      <p className="mt-3 text-sm" style={{ color: 'var(--color-muted)' }}>
                        Passages are shown below. AI-generated answers are unavailable for the Paralegal role.
                      </p>
                    )}
                  </div>
                  {message.passages.length > 0 && (
                    <div className="space-y-3">
                      <h3 className="text-xs font-semibold uppercase tracking-wide"
                          style={{ color: 'var(--color-muted)' }}>
                        Retrieved passages ({message.passages.length})
                      </h3>
                      {message.passages.map((passage, index) => {
                        const passageHighlighted = highlightedSearch?.passageId === passage.id
                        return (
                        <article
                          key={passage.id}
                          id={`research-passage-${passage.id}`}
                          className={`rounded-lg border p-4${passageHighlighted ? ' research-search-target' : ''}`}
                          style={{ borderColor: 'var(--color-border)', background: 'var(--color-main)' }}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <button type="button" className="text-left text-sm font-semibold"
                              style={{ color: 'var(--color-accent)' }}
                              onClick={() => void openPassage(passage)}>
                              {passage.filename} · page {passage.page_number}
                            </button>
                            <DropdownMenu
                              ariaLabel={`Passage ${index + 1} actions`}
                              triggerClassName="h-7 w-7 justify-center px-0"
                              align="end"
                              trigger={<span aria-hidden="true">···</span>}
                              items={[
                                { label: 'Open PDF page', onSelect: () => void openPassage(passage) },
                                { label: 'Copy with citation', onSelect: () => void copyText(
                                    `${passage.filename}, p.${passage.page_number}: ${passage.text}`,
                                ) },
                                { label: 'Ask in new chat', onSelect: () => void branchFrom(message, passage.id) },
                                { label: 'Search only this document', onSelect: () => void setDocumentScope({
                                    id: passage.document_id,
                                    filename: passage.filename,
                                    available: true,
                                }) },
                              ]}
                            />
                          </div>
                          <p className={`mt-3 whitespace-pre-wrap text-sm leading-6 ${expandedPassageId === passage.id ? '' : 'line-clamp-5'}`}
                             style={{ color: 'var(--color-text)' }}>
                            {passageHighlighted
                              ? highlightSearchText(passage.text, highlightedSearch?.query ?? '')
                              : passage.text}
                          </p>
                          <button type="button" className="mt-2 text-xs font-medium"
                            style={{ color: 'var(--color-accent)' }}
                            onClick={() => setExpandedPassageId(
                              expandedPassageId === passage.id ? null : passage.id,
                            )}>
                            {expandedPassageId === passage.id ? 'Show less' : 'Show full passage'}
                          </button>
                        </article>
                        )
                      })}
                    </div>
                  )}
                  {lastAssistant && !canGenerate && message.passages.length === 0 && (
                    <p className="text-sm" style={{ color: 'var(--color-muted)' }}>
                      No relevant document passages were found.
                    </p>
                  )}
                </article>
              )
            })}
            {isSending && (
              <p className="text-sm" role="status" style={{ color: 'var(--color-muted)' }}>
                Searching documents and preparing the response…
              </p>
            )}
            <div id="research-chat-bottom" aria-hidden="true" className="h-2" />
          </div>
        </section>
      )}

      {error && (
        <p className="mx-auto mb-2 w-full max-w-3xl px-4 text-sm"
           role="alert" style={{ color: 'var(--color-danger)' }}>
          {error}
        </p>
      )}

      <form
        className="research-composer"
        onSubmit={event => {
          event.preventDefault()
          void submitQuestion()
        }}
      >
        {scope && (
          <div className="mb-2 flex items-center gap-2 text-xs">
            <span className="rounded-full border px-2.5 py-1"
                  style={{ borderColor: scope.available ? 'var(--color-border)' : 'var(--color-danger)', color: scope.available ? 'var(--color-text)' : 'var(--color-danger)' }}>
              {scope.available ? 'Searching only' : 'Unavailable'}: {scope.filename}
            </span>
            <button type="button" className="text-xs underline"
              onClick={() => void setDocumentScope(null)}>
              Remove · search all documents
            </button>
          </div>
        )}
        {canGenerate && isConversation && (
          <div className="research-composer-controls flex items-center justify-between">
            <span className="text-xs" style={{ color: 'var(--color-muted)' }}>Answer provider</span>
            <div className="flex gap-1">
              {(['online', 'local'] as const).map(option => (
                <button
                  key={option}
                  type="button"
                  aria-pressed={provider === option}
                  onClick={() => setProviderPreference(option)}
                  className="rounded-full border px-2.5 py-1 text-[11px] capitalize"
                  style={{
                    borderColor: 'var(--color-border)',
                    background: provider === option ? 'var(--color-selected)' : 'var(--color-main)',
                    color: 'var(--color-text)',
                  }}
                >
                  {option}
                </button>
              ))}
            </div>
          </div>
        )}
        <div className="flex items-end gap-2 rounded-xl border p-2"
             style={{ borderColor: 'var(--color-border)', background: 'var(--color-main)' }}>
          <DropdownMenu
            ariaLabel="Add document scope"
            triggerClassName="h-9 w-9 shrink-0 justify-center px-0 text-lg"
            onTriggerRef={element => { libraryTriggerRef.current = element }}
            trigger={<Plus size={18} strokeWidth={1.75} aria-hidden="true" />}
            items={[{ label: 'Choose from library', onSelect: () => setLibraryOpen(true) }]}
          />
          <textarea
            ref={composerRef}
            value={composer}
            rows={1}
            maxLength={500}
            aria-label="Research question"
            placeholder="Ask a legal research question…"
            className="min-h-10 max-h-36 min-w-0 flex-1 resize-y border-0 bg-transparent px-2 py-2 text-sm focus:outline-none"
            style={{ color: 'var(--color-text)', outline: 'none' }}
            onChange={event => setComposer(event.target.value)}
            onKeyDown={event => {
              if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault()
                void submitQuestion()
              }
            }}
          />
          <button type="submit" disabled={!composer.trim() || isSending || Boolean(scope && !scope.available)}
            className="shrink-0 rounded-lg px-4 py-2 text-sm font-semibold disabled:opacity-50"
            style={{ background: 'var(--color-accent)', color: 'var(--color-accent-foreground)' }}>
            {isSending ? 'Searching…' : 'Send'}
          </button>
        </div>
        <p className="mt-2 text-center text-[11px]" style={{ color: 'var(--color-muted)' }}>
          {canGenerate
            ? 'Answers use newly retrieved document passages for each turn. Verify citations against the source.'
            : 'Research passages only. Previous answers are not used as source evidence.'}
        </p>
      </form>

      {libraryOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
             onKeyDown={event => {
               if (event.key !== 'Tab') return
               const focusable = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(
                 'button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])',
               )).filter(element => element.getClientRects().length > 0)
               const first = focusable[0]
               const last = focusable[focusable.length - 1]
               if (!first || !last) return
               if (event.shiftKey && document.activeElement === first) {
                 event.preventDefault()
                 last.focus()
               } else if (!event.shiftKey && document.activeElement === last) {
                 event.preventDefault()
                 first.focus()
               }
             }}
             onMouseDown={event => {
               if (event.target === event.currentTarget) setLibraryOpen(false)
             }}>
          <section role="dialog" aria-modal="true" aria-labelledby="library-title"
                   className="flex max-h-[80dvh] w-full max-w-xl flex-col rounded-xl border p-4"
                   style={{ borderColor: 'var(--color-border)', background: 'var(--color-main)' }}>
            <div className="flex items-center justify-between gap-3">
              <h2 id="library-title" className="text-base font-semibold">Choose from library</h2>
              <button type="button" className="rounded px-2 py-1 text-sm"
                      aria-label="Close document library"
                      onClick={() => setLibraryOpen(false)}>Close</button>
            </div>
            <p className="mt-1 text-xs" style={{ color: 'var(--color-muted)' }}>
              Choose one ready document to limit retrieval for this chat.
            </p>
            <input
              ref={librarySearchRef}
              type="search"
              value={libraryQuery}
              aria-label="Search ready documents"
              placeholder="Search document names"
              className="mt-4 w-full rounded-lg border px-3 py-2 text-sm"
              onChange={event => setLibraryQuery(event.target.value)}
            />
            <div className="mt-3 min-h-0 flex-1 overflow-y-auto">
              {isLibraryLoading ? (
                <p className="py-4 text-sm" role="status" style={{ color: 'var(--color-muted)' }}>
                  Searching ready documents…
                </p>
              ) : isLibraryError ? (
                <p className="py-4 text-sm" role="alert" style={{ color: 'var(--color-danger)' }}>
                  The document library could not be searched. Try again.
                </p>
              ) : libraryDocuments.length ? (
                <ul className="divide-y" style={{ borderColor: 'var(--color-border)' }}>
                  {libraryDocuments.map(document => (
                    <li key={document.id}>
                      <button
                        type="button"
                        className="flex w-full items-center justify-between gap-3 px-2 py-3 text-left hover:bg-[var(--color-sidebar)]"
                        onClick={() => {
                          void setDocumentScope({
                            id: document.id,
                            filename: document.filename,
                            available: true,
                          })
                          setLibraryOpen(false)
                        }}
                      >
                        <span className="min-w-0 truncate text-sm">{document.filename}</span>
                        <span className="shrink-0 text-xs" style={{ color: 'var(--color-muted)' }}>
                          {document.page_count === null ? 'Ready' : `${document.page_count} pages`}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="py-4 text-sm" style={{ color: 'var(--color-muted)' }}>
                  No ready documents match that search.
                </p>
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  )
}