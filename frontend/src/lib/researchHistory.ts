import api from './api'
import type { GenerateResponse } from '../types/auth'

export interface ChatHistoryRecord {
  id: string
  query_text: string
  search_resp: Record<string, unknown> | null
  generate_resp: GenerateResponse | null
  created_at: string
}

export const researchHistoryQueryKey = (userId: string | undefined) =>
  ['chat-history', userId] as const

export async function fetchResearchHistory(): Promise<ChatHistoryRecord[]> {
  const { data } = await api.get<ChatHistoryRecord[]>('/chat-history')
  return data
}
