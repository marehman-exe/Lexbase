import api from './api'

export type ChatSort = 'recent' | 'newest' | 'oldest' | 'name'

export interface ResearchChatSummary {
  id: string
  title: string
  pinned: boolean
  scope_document_id: string | null
  scope_document_name: string | null
  scope_available?: boolean
  parent_chat_id: string | null
  parent_message_id: string | null
  parent_title_snapshot: string | null
  first_message: string | null
  created_at: string
  updated_at: string
}

export interface ResearchPassage {
  id: string
  document_id: string
  chunk_id: string | null
  filename: string
  page_number: number
  text: string
  score: number
}

export interface ResearchMessage {
  id: string
  sequence: number
  role: 'user' | 'assistant'
  content: string | null
  standalone_query: string | null
  status: 'pending' | 'processing' | 'complete' | 'failed'
  reply_to_message_id: string | null
  created_at: string
  passages: ResearchPassage[]
  answer_passages: ResearchPassage[]
}

export interface ResearchChatDetail {
  chat: ResearchChatSummary
  messages: ResearchMessage[]
}

export interface ChatSearchResult {
  chat_id: string
  title: string
  message_id: string | null
  passage_id: string | null
  message_role: 'user' | 'assistant' | null
  context_role: 'user' | 'assistant' | null
  standalone_query: string | null
  snippet: string
  context: string
  match_type: 'title' | 'message' | 'passage'
  matched_at: string | null
  updated_at: string | null
}

export interface ChatSearchResponse {
  results: ChatSearchResult[]
}

export interface ChatSearchTarget {
  requestId: number
  chatId: string
  messageId: string | null
  passageId: string | null
  matchType: ChatSearchResult['match_type']
  query: string
}

export interface LibraryDocument {
  id: string
  filename: string
  page_count: number | null
  created_at: string
}

const CHAT_ROOT = '/research/chats'

export const researchChatsQueryKey = (userId: string | undefined, sort?: ChatSort) =>
  sort
    ? ['research-chats', userId, sort] as const
    : ['research-chats', userId] as const

export const researchChatQueryKey = (chatId: string | null) =>
  ['research-chat', chatId] as const

export async function fetchResearchChats(sort: ChatSort): Promise<ResearchChatSummary[]> {
  const { data } = await api.get<ResearchChatSummary[]>(CHAT_ROOT, { params: { sort } })
  return data
}

export async function fetchResearchChat(chatId: string): Promise<ResearchChatDetail> {
  const { data } = await api.get<ResearchChatDetail>(`${CHAT_ROOT}/${chatId}`)
  return data
}

export async function searchResearchChats(query: string): Promise<ChatSearchResponse> {
  const { data } = await api.get<ChatSearchResponse>(`${CHAT_ROOT}/search`, {
    params: { q: query },
  })
  return data
}

export async function createResearchChat(
  firstMessage: string,
  scopeDocumentId: string | null,
): Promise<{ chat: ResearchChatSummary; message: ResearchMessage }> {
  const { data } = await api.post(`${CHAT_ROOT}`, {
    first_message: firstMessage,
    scope_document_id: scopeDocumentId,
  })
  return data
}

export async function appendResearchMessage(
  chatId: string,
  content: string,
): Promise<ResearchMessage> {
  const { data } = await api.post<ResearchMessage>(`${CHAT_ROOT}/${chatId}/messages`, { content })
  return data
}

export async function runResearchMessage(
  chatId: string,
  messageId: string,
  provider: string,
): Promise<ResearchMessage> {
  const { data } = await api.post<ResearchMessage>(
    `${CHAT_ROOT}/${chatId}/messages/${messageId}/run`,
    { provider },
  )
  return data
}

export async function updateResearchChat(
  chatId: string,
  update: { title?: string; pinned?: boolean; scope_document_id?: string | null },
): Promise<ResearchChatSummary> {
  const { data } = await api.patch<ResearchChatSummary>(`${CHAT_ROOT}/${chatId}`, update)
  return data
}

export async function deleteResearchChat(chatId: string): Promise<void> {
  await api.delete(`${CHAT_ROOT}/${chatId}`)
}

export async function searchDocumentLibrary(query: string): Promise<LibraryDocument[]> {
  const { data } = await api.get<LibraryDocument[]>(`${CHAT_ROOT}/library`, {
    params: { q: query },
  })
  return data
}

export async function branchResearchChat(
  chatId: string,
  sourceMessageId: string,
  sourcePassageId?: string,
): Promise<ResearchChatDetail> {
  const { data } = await api.post<ResearchChatDetail>(`${CHAT_ROOT}/${chatId}/branches`, {
    source_message_id: sourceMessageId,
    source_passage_id: sourcePassageId ?? null,
  })
  return data
}

export async function duplicateResearchChat(chatId: string): Promise<ResearchChatDetail> {
  const { data } = await api.post<ResearchChatDetail>(`${CHAT_ROOT}/${chatId}/duplicate`)
  return data
}

export async function regenerateResearchAnswer(
  chatId: string,
  messageId: string,
  provider: string,
): Promise<ResearchMessage> {
  const { data } = await api.post<ResearchMessage>(
    `${CHAT_ROOT}/${chatId}/messages/${messageId}/regenerate`,
    { provider },
  )
  return data
}

export async function exportResearchChat(chatId: string): Promise<Blob> {
  const { data } = await api.get<Blob>(`${CHAT_ROOT}/${chatId}/export`, {
    responseType: 'blob',
  })
  return data
}