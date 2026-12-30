interface RecentSearch {
  query: string
  timestamp: Date
}

interface RankedSuggestions {
  questions: string[]
  trendDriven: boolean
}

const DAY_MS = 24 * 60 * 60 * 1000
const HISTORY_WINDOW_MS = 7 * DAY_MS
const STOP_WORDS = new Set([
  'a', 'about', 'after', 'and', 'are', 'as', 'at', 'be', 'before', 'but',
  'by', 'can', 'did', 'do', 'does', 'for', 'from', 'how', 'in', 'into',
  'is', 'it', 'me', 'of', 'on', 'or', 'the', 'their', 'this', 'to', 'was',
  'were', 'what', 'when', 'where', 'which', 'who', 'why', 'with',
])

function normalize(value: string): string {
  return value.normalize('NFKC').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()
}

function questionFamily(value: string): string {
  return normalize(value).replace(/\bcrp\s+\d{1,5}\s+\d{2,4}\b/g, 'crp citation')
}

function stem(term: string): string {
  if (term.endsWith('ation') && term.length > 6) return term.slice(0, -3)
  if (term.endsWith('ment') && term.length > 7) return stem(term.slice(0, -4))
  if (term.endsWith('ing') && term.length > 5) return term.slice(0, -3)
  if (term.endsWith('ed') && term.length > 4) return term.slice(0, -2)
  if (term.endsWith('es') && term.length > 4) return stem(term.slice(0, -2))
  if (term.endsWith('s') && term.length > 4) return stem(term.slice(0, -1))
  if (term.endsWith('e') && term.length > 4) return term.slice(0, -1)
  return term
}

function getTerms(value: string): Set<string> {
  return new Set(
    normalize(value)
      .split(/\s+/)
      .filter(term => term && !STOP_WORDS.has(term) && (term.length >= 3 || /^\d{2,}$/.test(term)))
      .map(stem),
  )
}

function getRotation(searches: RecentSearch[], candidateCount: number): number {
  if (!searches.length || candidateCount < 2) return 0

  let hash = 2166136261
  const chronological = [...searches].sort(
    (a, b) => a.timestamp.getTime() - b.timestamp.getTime(),
  )
  for (const search of chronological) {
    for (const character of normalize(search.query)) {
      hash = Math.imul(hash ^ character.charCodeAt(0), 16777619)
    }
    hash = Math.imul(hash ^ 0, 16777619)
  }

  return (hash >>> 0) % candidateCount
}

export function rankResearchSuggestions(
  candidates: string[],
  recentSearches: RecentSearch[],
  limit = 5,
  now = Date.now(),
): RankedSuggestions {
  const cutoff = now - HISTORY_WINDOW_MS
  const searches = recentSearches.filter(search => {
    const timestamp = search.timestamp.getTime()
    return Number.isFinite(timestamp) && timestamp >= cutoff && timestamp <= now
      && normalize(search.query).length > 0
  })

  const seen = new Set<string>()
  const uniqueCandidates = candidates.filter(candidate => {
    const key = questionFamily(candidate)
    if (!key || seen.has(key)) return false
    seen.add(key)
    return true
  })

  const searchedQuestions = new Set(searches.map(search => questionFamily(search.query)))
  const freshCandidates = uniqueCandidates.filter(
    candidate => !searchedQuestions.has(questionFamily(candidate)),
  )
  if (uniqueCandidates.length === 0) {
    return { questions: [], trendDriven: false }
  }
  const candidatesToRank = freshCandidates.length > 0 ? freshCandidates : uniqueCandidates

  const trendWeights = new Map<string, number>()
  for (const search of searches) {
    const ageDays = Math.max(0, (now - search.timestamp.getTime()) / DAY_MS)
    const recencyWeight = Math.exp(-ageDays / 3)
    for (const term of getTerms(search.query)) {
      trendWeights.set(term, (trendWeights.get(term) ?? 0) + recencyWeight)
    }
  }

  const candidateTerms = candidatesToRank.map(getTerms)
  const documentFrequency = new Map<string, number>()
  for (const terms of candidateTerms) {
    for (const term of terms) {
      documentFrequency.set(term, (documentFrequency.get(term) ?? 0) + 1)
    }
  }

  const idf = (term: string) =>
    Math.log((candidatesToRank.length + 1) / ((documentFrequency.get(term) ?? 0) + 1))
  const rotation = getRotation(searches, candidatesToRank.length)
  const ranked = candidatesToRank.map((question, index) => {
    const terms = candidateTerms[index]
    let matchedWeight = 0
    let totalWeight = 0
    for (const term of terms) {
      const specificity = idf(term)
      totalWeight += specificity
      matchedWeight += (trendWeights.get(term) ?? 0) * specificity
    }

    return {
      question,
      index,
      score: totalWeight > 0 ? matchedWeight / Math.sqrt(totalWeight) : 0,
      tieBreak: (index - rotation + candidatesToRank.length) % candidatesToRank.length,
    }
  })

  ranked.sort((a, b) => b.score - a.score || a.tieBreak - b.tieBreak)
  return {
    questions: ranked.slice(0, limit).map(result => result.question),
    trendDriven: freshCandidates.length > 0 && ranked[0]?.score > 0,
  }
}
