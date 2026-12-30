import type { ReactNode } from 'react'

export function highlightSearchText(text: string, query: string): ReactNode {
  const terms = [...new Set(query.match(/[\p{L}\p{N}]+/gu) ?? [])]
    .map(term => term.slice(0, 60))
    .filter(Boolean)
    .sort((left, right) => right.length - left.length)
  if (!terms.length) return text

  const pattern = new RegExp(`(${terms.map(term => term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'giu')
  const termSet = new Set(terms.map(term => term.toLocaleLowerCase()))
  return text.split(pattern).map((part, index) => (
    termSet.has(part.toLocaleLowerCase())
      ? <mark key={index} className="chat-search-highlight">{part}</mark>
      : part
  ))
}
