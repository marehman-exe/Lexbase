// WelcomePage.tsx — full redesign per spec
// Copy lives in CONTENT object at the top. Components below are typed and self-contained.

import { useState, useEffect, useRef, useCallback } from 'react'
import { useTheme } from '../hooks/useTheme'
import DropdownMenu from '../components/DropdownMenu'

// ─────────────────────────────────────────────────────────────────────────────
// CONTENT — single source of truth for all copy
// ─────────────────────────────────────────────────────────────────────────────
const CONTENT = {
  nav: {
    links: [
      { label: 'How it works', href: '#how' },
      { label: 'Features',     href: '#features' },
      { label: 'Privacy',      href: '#privacy' },
      { label: 'FAQ',          href: '#faq' },
    ],
  },
  hero: {
    eyebrow: 'Firm-scoped · Self-hostable · Source-cited',
    h1a: 'Find the passage.',
    h1b: 'Trace it to its source.',
    body: 'LexBase searches your firm\'s PDF documents, ranks relevant passages, and links results to their source pages. Review citations and surrounding context before relying on an answer.',
    cta1: 'Sign in to LexBase',
    cta2: 'See how it works',
    ctaNote: 'Your firm administrator creates and manages user accounts.',
    disclaimer: 'A research aid, not legal advice. Always verify against the source document.',
  },
  trust: [
    { icon: 'lock',    heading: 'Firm-scoped access',      body: 'Protected document access is scoped to authorized members of each firm.' },
    { icon: 'cite',    heading: 'Page-level citations',    body: 'Every result shows the document title and page number. Open the original PDF in one click.' },
    { icon: 'honest',  heading: 'Honest about gaps',       body: 'When nothing relevant is found, LexBase says so rather than generating an unsupported answer.' },
  ],
  why: {
    eyebrow: 'Why LexBase was built',
    heading: 'The problem, the gap, and the solution.',
    body: 'Five steps that explain why legal document search is harder than it looks, and how LexBase approaches it. Use the sidebar or arrow keys to move at your own pace.',
  },
  how: {
    eyebrow: 'The workflow',
    heading: 'Four steps from document to answer.',
    steps: [
      {
        n: '01', title: 'Upload your documents',
        body: 'A Lawyer uploads PDF files — statutes, judgments, commentaries, contracts. LexBase extracts and indexes the text. Scanned (image-only) PDFs are not supported.',
      },
      {
        n: '02', title: 'Ask a question or enter a phrase',
        body: 'Type a plain-English question or a legal reference. LexBase combines semantic and keyword retrieval and returns only passages that meet the relevance threshold.',
      },
      {
        n: '03', title: 'Review ranked passages',
        body: 'Each result shows the source document, page number, and the passage text. Click to open the original PDF at the exact page.',
      },
      {
        n: '04', title: 'Summarise with citations (optional)',
        body: 'Lawyers and Associates can request an answer based on retrieved passages, with numbered citations. Check the cited passages and context before relying on generated output.',
      },
    ],
  },
  features: {
    eyebrow: 'Capabilities',
    heading: 'What LexBase does today.',
    items: [
      { title: 'PDF ingestion',              body: 'Upload up to 1,000 PDFs per firm and per batch, up to 25 MB each. Duplicate extracted content is skipped. Scanned (image-only) PDFs are not supported.' },
      { title: 'Hybrid search',              body: 'Full-text keyword search combined with vector similarity search, fused via Reciprocal Rank Fusion. Finds passages relevant to the meaning of the query.' },
      { title: 'Page-level source links',    body: 'Every passage card shows the source filename and page number. Click to open the original PDF at the exact page.' },
      { title: 'AI answers with citations',  body: 'Lawyers and Associates can request answers using retrieved passages and numbered citations. Answers are generated and should be checked against the source.' },
      { title: 'Role-based access',          body: 'Lawyers manage firm documents and team access. Associates can search and request answers. Paralegals can search and view passages.' },
      { title: 'Persistent research chats',  body: 'Continue with follow-up questions, branch from answers or passages, and rename, pin, duplicate, export, or delete chats.' },
      { title: 'Document-scoped search',     body: 'Choose a ready document from the library to limit retrieval to it; remove the scope to search the full firm library.' },
      { title: 'Query suggestions',          body: 'The search bar surfaces suggestions based on content already indexed for your firm.' },
      { title: 'Local embeddings',           body: 'Document embeddings are generated on your server using a local model. No document text is sent to a third party during indexing.' },
      { title: 'Honest no-result handling',  body: 'If no passage meets the relevance threshold, LexBase returns an empty result rather than fabricating an answer.' },
    ],
  },
  privacy: {
    eyebrow: 'Privacy and security',
    heading: 'Firm-scoped access. Deployment-controlled data.',
    intro: 'Your deployment controls where documents and research chats are stored and which language model provider receives retrieved passages.',
    points: [
      { title: 'Firm and owner checks',      body: 'Protected document endpoints enforce firm access; saved research chats are additionally limited to their owner.' },
      { title: 'Local embeddings',           body: 'The model that converts documents into vectors runs on your own server. Document text is not sent to any external API during indexing.' },
      { title: 'Configured LLM provider',    body: 'When an AI answer is requested, retrieved passages are sent to the configured language model provider. Review that provider\'s terms and data handling before use.' },
      { title: 'Role-based access control',  body: 'Paralegals cannot use the summary feature. Access to documents is limited to members of the same firm.' },
      { title: 'No public sign-up',          body: 'Accounts are created by a firm administrator. There is no way for an outside party to register or access your workspace.' },
    ],
    note: 'LexBase does not claim any compliance certification. Review the source code and deployment configuration to assess suitability for your organisation.',
  },
  limits: {
    eyebrow: 'Limits, stated plainly',
    heading: 'What LexBase does not do.',
    items: [
      'English-language documents only.',
      'Digital-text PDFs only. Scanned or image-based PDFs are rejected.',
      'Up to 1,000 documents can be uploaded per firm and per batch.',
      'Maximum 25 MB per file.',
      'The summary feature is not available to Paralegals.',
      'LexBase does not give legal advice and does not replace professional judgment.',
      'Retrieval quality depends on the clarity of the query and the content of the uploaded documents.',
    ],
  },
  faq: {
    eyebrow: 'FAQ',
    heading: 'Common questions.',
    items: [
      {
        q: 'Can I check the source behind an answer?',
        a: 'Yes. Every passage result shows the source document and page number. Click the result to open the original PDF at that page. When you use Summary with citations, each claim carries a numbered citation mapped to a specific passage.',
      },
      {
        q: 'Do I need an account?',
        a: 'Yes. There is no public sign-up. A firm administrator (Lawyer role) creates accounts for their team. To get access, contact your firm\'s administrator or follow the Quick Start in the README to set up the first account.',
      },
      {
        q: 'What should I verify before relying on an answer?',
        a: 'Open the cited source passage and read the surrounding context. Confirm that the passage actually supports the conclusion. LexBase is a research aid — apply professional judgment before using any result in legal work.',
      },
      {
        q: 'Where do my documents go?',
        a: 'Documents are stored on the server where LexBase is deployed. Embeddings are generated locally on that server. When you use Summary with citations, only the retrieved passages are sent to the configured language model — not the full documents.',
      },
      {
        q: 'What happens if the answer is not in my documents?',
        a: 'If no passage meets the relevance threshold, LexBase returns an empty result and says so. The summary feature will not generate an answer from general knowledge. You will not receive a confident-sounding answer that has no basis in your documents.',
      },
      {
        q: 'Who can use the summary feature?',
        a: 'Lawyers and Associates. Paralegals can search and view results but cannot request a summary.',
      },
      {
        q: 'What document types are supported?',
        a: 'Digital-text PDFs only — files where the text can be selected and copied. Scanned documents that are images inside a PDF are not supported and will be rejected during upload.',
      },
    ],
  },
  cta: {
    heading: 'Your documents already contain the answer.',
    body: 'LexBase helps you find it, trace it to its source, and spend your time on analysis — not the search that precedes it.',
    cta1: 'Sign in to LexBase',
    cta2: 'View capabilities',
  },
  footer: {
    desc: 'Legal document research for law firms.',
    links: [
      { label: 'How it works',   href: '#how' },
      { label: 'Capabilities',   href: '#features' },
      { label: 'Privacy',        href: '#privacy' },
    ],
    licence: 'Self-hosted deployment',
  },
} as const

// ─────────────────────────────────────────────────────────────────────────────
// DESIGN TOKENS — mirrors index.css :root
// ─────────────────────────────────────────────────────────────────────────────
const C = {
  brand:    'var(--color-strong)',
  brandHov: 'var(--color-strong)',
  accent:   'var(--color-accent)',
  accentHov:'var(--color-accent)',
  accentBg: 'var(--color-selected)',
  accentTxt:'var(--color-accent)',
  gold:     'var(--color-accent)',
  goldBg:   'var(--color-selected)',
  goldTxt:  'var(--color-accent)',
  text:     'var(--color-text)',
  textSec:  'var(--color-text)',
  textMut:  'var(--color-muted)',
  textDis:  'var(--color-muted)',
  border:   'var(--color-border)',
  bg:       'var(--color-main)',
  bgSurf:   'var(--color-main)',
  bgSec:    'var(--color-sidebar)',
  bgElev:   'var(--color-selected)',
  info:     'var(--color-accent)',
  infoBg:   'var(--color-selected)',
  error:    'var(--color-danger)',
  errorBg:  'var(--color-danger-bg)',
  n50:      'var(--color-sidebar)',
  n200:     'var(--color-border)',
  n400:     'var(--color-muted)',
  n500:     'var(--color-muted)',
  n700:     'var(--color-text)',
  navTxt:   'var(--color-text-inverse)',
}

// ─────────────────────────────────────────────────────────────────────────────
// ICONS — inline SVG, 2px stroke, round caps/joins
// ─────────────────────────────────────────────────────────────────────────────
function IconScale({ s = 20 }: { s?: number }) {
  return (
    <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke="currentColor"
         strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 3v18M5 6l-2 8h4L5 6zM19 6l-2 8h4L19 6z"/><path d="M3 20h18"/>
    </svg>
  )
}
function IconSearch({ s = 18 }: { s?: number }) {
  return (
    <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke="currentColor"
         strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/>
    </svg>
  )
}
function IconFile({ s = 18 }: { s?: number }) {
  return (
    <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke="currentColor"
         strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
      <polyline points="14 2 14 8 20 8"/>
    </svg>
  )
}
function IconMenu() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor"
         strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/>
      <line x1="3" y1="18" x2="21" y2="18"/>
    </svg>
  )
}
function IconClose() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor"
         strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
    </svg>
  )
}
function IconChevLeft() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
         strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <polyline points="15 18 9 12 15 6"/>
    </svg>
  )
}
function IconChevRight() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
         strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <polyline points="9 18 15 12 9 6"/>
    </svg>
  )
}
function IconLock({ s = 20 }: { s?: number }) {
  return (
    <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke="currentColor"
         strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="3" y="11" width="18" height="11" rx="2" ry="2"/>
      <path d="M7 11V7a5 5 0 0 1 10 0v4"/>
    </svg>
  )
}
function IconBookOpen({ s = 20 }: { s?: number }) {
  return (
    <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke="currentColor"
         strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/>
      <path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>
    </svg>
  )
}
function IconCheckCircle({ s = 20 }: { s?: number }) {
  return (
    <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke="currentColor"
         strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/>
      <polyline points="22 4 12 14.01 9 11.01"/>
    </svg>
  )
}
function IconPlus() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
         strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>
    </svg>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// BUTTON PRIMITIVES
// ─────────────────────────────────────────────────────────────────────────────
interface BtnProps {
  children: React.ReactNode
  onClick?: () => void
  href?: string
  size?: 'sm' | 'md' | 'lg'
  light?: boolean    // ghost on dark bg
}

function BtnPrimary({ children, onClick, href, size = 'md' }: BtnProps) {
  const pad = size === 'lg' ? '0.875rem 2rem' : size === 'sm' ? '0.4rem 0.875rem' : '0.625rem 1.375rem'
  const fs  = size === 'lg' ? '1rem' : size === 'sm' ? '0.8rem' : '0.875rem'
  const base: React.CSSProperties = {
    backgroundColor: C.accent, color: 'var(--color-accent-foreground)', padding: pad,
    borderRadius: '0.625rem', fontWeight: 600, fontSize: fs, lineHeight: 1.4,
    display: 'inline-flex', alignItems: 'center', gap: '0.4rem',
    border: 'none', cursor: 'pointer', textDecoration: 'none',
    transition: 'background-color 0.15s', fontFamily: 'inherit',
  }
  const hov = (e: React.MouseEvent) => { (e.currentTarget as HTMLElement).style.backgroundColor = C.accentHov }
  const out = (e: React.MouseEvent) => { (e.currentTarget as HTMLElement).style.backgroundColor = C.accent }
  if (href) return <a href={href} target="_blank" rel="noopener noreferrer" style={base} onMouseEnter={hov} onMouseLeave={out}>{children}</a>
  return <button type="button" style={base} onClick={onClick} onMouseEnter={hov} onMouseLeave={out}>{children}</button>
}

function BtnGhost({ children, onClick, href, size = 'md', light = false }: BtnProps) {
  const pad = size === 'lg' ? '0.875rem 2rem' : size === 'sm' ? '0.4rem 0.875rem' : '0.625rem 1.375rem'
  const fs  = size === 'lg' ? '1rem' : size === 'sm' ? '0.8rem' : '0.875rem'
  // On light bg: text=#102a43 (AA on white/cream), border=#4a5568 (AA)
  // On dark bg (light=true): text=#c8d8e8 (AA on #0b1f33), border=rgba(200,216,232,0.4)
  const base: React.CSSProperties = {
    backgroundColor: 'transparent',
    color: light ? C.navTxt : C.text,
    border: `1.5px solid ${light ? 'rgba(200,216,232,0.4)' : C.textMut}`,
    padding: pad, borderRadius: '0.625rem', fontWeight: 600, fontSize: fs, lineHeight: 1.4,
    display: 'inline-flex', alignItems: 'center', gap: '0.4rem',
    cursor: 'pointer', textDecoration: 'none', transition: 'all 0.15s', fontFamily: 'inherit',
  }
  const hov = (e: React.MouseEvent) => {
    const el = e.currentTarget as HTMLElement
    if (light) { el.style.color = 'var(--color-main)'; el.style.borderColor = 'rgba(200,216,232,0.8)' }
    else { el.style.borderColor = C.accent; el.style.color = C.accent; el.style.backgroundColor = C.accentBg }
  }
  const out = (e: React.MouseEvent) => {
    const el = e.currentTarget as HTMLElement
    if (light) { el.style.color = C.navTxt; el.style.borderColor = 'rgba(200,216,232,0.4)' }
    else { el.style.borderColor = C.textMut; el.style.color = C.text; el.style.backgroundColor = 'transparent' }
  }
  if (href) return <a href={href} target="_blank" rel="noopener noreferrer" style={base} onMouseEnter={hov} onMouseLeave={out}>{children}</a>
  return <button type="button" style={base} onClick={onClick} onMouseEnter={hov} onMouseLeave={out}>{children}</button>
}

// ─────────────────────────────────────────────────────────────────────────────
// SHARED LAYOUT HELPERS
// ─────────────────────────────────────────────────────────────────────────────
function Divider() {
  return <hr style={{ border: 'none', borderTop: `1px solid ${C.border}`, margin: 0 }} />
}

function Eyebrow({ children }: { children: React.ReactNode }) {
  return (
    <p style={{ fontSize: '0.7rem', fontWeight: 700, color: C.accentTxt,
                letterSpacing: '0.1em', textTransform: 'uppercase', margin: '0 0 0.625rem' }}>
      {children}
    </p>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// PRODUCT PREVIEW — describes the real research workflow without sample results
// ─────────────────────────────────────────────────────────────────────────────
function HeroMockup() {
  const steps = [
    { icon: <IconFile s={15} />, title: 'Search indexed documents', detail: 'Ask a question or enter a legal reference.' },
    { icon: <IconSearch s={15} />, title: 'Review relevant passages', detail: 'Open each source at the cited page.' },
    { icon: <IconScale s={15} />, title: 'Summarise with citations', detail: 'Available to Lawyers and Associates.' },
  ]

  return (
    <div style={{ border: `1px solid ${C.border}`, borderRadius: '0.5rem', padding: '1rem',
                  backgroundColor: C.bgSurf }}>
      <p style={{ color: C.textMut, fontSize: '0.7rem', fontWeight: 600, margin: '0 0 0.75rem' }}>
        Research workflow
      </p>
      <div style={{ display: 'grid', gap: '0.5rem' }}>
        {steps.map(({ icon, title, detail }) => (
          <div key={title} style={{ display: 'flex', gap: '0.625rem', alignItems: 'flex-start',
                                    padding: '0.625rem', border: `1px solid ${C.border}`,
                                    borderRadius: '0.375rem', backgroundColor: C.bgSurf }}>
            <span style={{ color: C.accent, display: 'inline-flex' }}>{icon}</span>
            <div>
              <p style={{ color: C.text, fontSize: '0.78rem', fontWeight: 600, margin: 0 }}>{title}</p>
              <p style={{ color: C.textMut, fontSize: '0.7rem', margin: '0.2rem 0 0' }}>{detail}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// SLIDESHOW — 5-beat narrative (Why built section)
// ─────────────────────────────────────────────────────────────────────────────
function CitationVisual() {
  return <ProcessVisual title="Source-backed summaries" steps={[
    'Claims in the summary use numbered citations.',
    'Each citation points to a retrieved passage.',
    'Open the source document to verify its context.',
  ]} />
}

function ContextVisual() {
  return <ProcessVisual title="Relevance, not just matching words" steps={[
    'Search by plain-language question or legal reference.',
    'Combine semantic similarity with keyword retrieval.',
    'Review ranked passages and their source pages.',
  ]} />
}

function DocumentQueueVisual() {
  return <ProcessVisual title="From upload to research" steps={[
    'Upload searchable PDF documents to your firm workspace.',
    'LexBase extracts and indexes document text.',
    'Search results link back to the matching source page.',
  ]} />
}

function ProcessVisual({ title, steps }: { title: string; steps: string[] }) {
  return (
    <div style={{ backgroundColor: C.bgSurf, border: `1px solid ${C.border}`,
                  borderRadius: '0.5rem', padding: '1rem' }}>
      <p style={{ color: C.textMut, fontSize: '0.7rem', fontWeight: 600, margin: '0 0 0.75rem' }}>
        {title}
      </p>
      <ol style={{ display: 'grid', gap: '0.5rem', listStyle: 'none', margin: 0, padding: 0 }}>
        {steps.map(step => (
          <li key={step} style={{ backgroundColor: C.bgSurf, border: `1px solid ${C.border}`,
                                  borderRadius: '0.375rem', color: C.text,
                                  fontSize: '0.75rem', padding: '0.625rem' }}>
            {step}
          </li>
        ))}
      </ol>
    </div>
  )
}

function AccessVisual({ onAccess }: { onAccess: () => void }) {
  return (
    <div style={{ backgroundColor: C.brand, borderRadius: '0.75rem', padding: '1.25rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.875rem' }}>
        <div style={{ backgroundColor: C.gold, color: C.brand, width: 30, height: 30, borderRadius: '0.45rem',
                      display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <IconScale s={15} />
        </div>
        <div>
          <p style={{ fontWeight: 700, fontSize: '0.8rem', color: 'var(--color-text-inverse)', margin: 0 }}>LexBase research workspace</p>
          <p style={{ color: C.n400, fontSize: '0.68rem', margin: 0 }}>Sign in through your firm</p>
        </div>
      </div>
      {[
        'FastAPI + Python backend',
        'React + TypeScript frontend',
        'Hybrid vector + keyword search',
        'Pluggable LLM provider',
      ].map(t => (
        <div key={t} style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', marginBottom: '0.3rem' }}>
          <span style={{ width: 6, height: 6, borderRadius: '50%', backgroundColor: C.accent,
                         display: 'inline-block', flexShrink: 0 }} />
          <span style={{ fontSize: '0.72rem', color: C.navTxt }}>{t}</span>
        </div>
      ))}
      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginTop: '1rem' }}>
        <BtnPrimary size="sm" onClick={onAccess}>Sign in</BtnPrimary>
        <BtnGhost size="sm" light href="#features">View capabilities</BtnGhost>
      </div>
    </div>
  )
}

interface Beat {
  n:      string
  label:  string
  h:      string
  sub:    string
  body:   string
  visual: (onAccess: () => void) => React.ReactNode
}

const BEATS: Beat[] = [
  {
    n: '01', label: 'The problem',
    h:    'Legal information is buried in lengthy documents.',
    sub:  'Manual searching costs time that should go to legal analysis.',
    body: 'Finding the passage that answers a specific legal question often means opening each PDF, scanning pages, and repeating across multiple files under time pressure. The information is there — locating it efficiently is the problem.',
    visual: () => <DocumentQueueVisual />,
  },
  {
    n: '02', label: 'The gap',
    h:    'Finding a passage is not the same as finding a supported answer.',
    sub:  'Keywords match words. Legal questions have meaning.',
    body: 'A Ctrl+F search finds exact text, not relevance. A question about "grounds for dismissal" may be answered by a passage that describes the reasoning without using those words. Even when a passage is found, you still need to verify it supports the question.',
    visual: () => <ContextVisual />,
  },
  {
    n: '03', label: 'The solution',
    h:    'LexBase finds relevant passages and links every result to its source.',
    sub:  'Hybrid search. Ranked results. Every result traceable.',
    body: 'Upload your PDFs. Search using a question or a legal reference. LexBase combines keyword and semantic search, ranks passages by relevance, and shows the document title and page number on every result. Open the original PDF at the exact page in one click.',
    visual: () => <HeroMockup />,
  },
  {
    n: '04', label: 'The proof',
    h:    'Every summary in LexBase has a traceable source.',
    sub:  'Inline citations. Original PDF access. Verify generated answers.',
    body: 'When you request an AI answer, it includes numbered citations to retrieved passages. Review each cited passage and surrounding context; generated answers can be inaccurate and are not a replacement for professional judgment.',
    visual: () => <CitationVisual />,
  },
  {
    n: '05', label: 'Next steps',
    h:    'Sign in through your firm.',
    sub:  'Private accounts · firm-managed access',
    body: 'A firm administrator creates and manages accounts. Use the deployment guide to configure your own instance, or request access from your administrator.',
    visual: (onAccess) => <AccessVisual onAccess={onAccess} />,
  },
]

// ─────────────────────────────────────────────────────────────────────────────
// NARRATIVE SLIDESHOW
// ─────────────────────────────────────────────────────────────────────────────
function NarrativeSlideshow({ onAccess }: { onAccess: () => void }) {
  const [cur, setCur]         = useState(0)
  const [prefRed, setPrefRed] = useState(() =>
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  )
  const [visible, setVisible] = useState(true)
  const timerRef              = useRef<ReturnType<typeof setInterval> | null>(null)
  const [playing, setPlaying] = useState(false)
  const pendingRef            = useRef<ReturnType<typeof setTimeout> | null>(null)
  const count                 = BEATS.length

  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const h = (e: MediaQueryListEvent) => setPrefRed(e.matches)
    mq.addEventListener('change', h)
    return () => mq.removeEventListener('change', h)
  }, [])

  const go = useCallback((i: number) => {
    const target = ((i % count) + count) % count
    if (pendingRef.current) clearTimeout(pendingRef.current)
    if (prefRed) { setCur(target); setVisible(true); return }
    setVisible(false)
    pendingRef.current = setTimeout(() => {
      setCur(target); setVisible(true); pendingRef.current = null
    }, 180)
  }, [count, prefRed])

  const prev = useCallback(() => { go(cur - 1); setPlaying(false) }, [cur, go])
  const next = useCallback(() => { go(cur + 1); setPlaying(false) }, [cur, go])

  useEffect(() => {
    if (timerRef.current) clearInterval(timerRef.current)
    if (playing && !prefRed) {
      timerRef.current = setInterval(() => {
        setCur(c => { setVisible(false); setTimeout(() => setVisible(true), 180); return (c + 1) % count })
      }, 8000)
    }
    return () => { if (timerRef.current) clearInterval(timerRef.current) }
  }, [playing, prefRed, count])

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (
        e.target instanceof HTMLElement
        && e.target.closest('input, select, textarea, button, a, [contenteditable="true"]')
      ) return
      if (e.key === 'ArrowLeft') prev()
      if (e.key === 'ArrowRight') next()
    }
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [prev, next])

  useEffect(() => () => { if (pendingRef.current) clearTimeout(pendingRef.current) }, [])

  const beat = BEATS[cur]

  return (
    <div>
      <div className="lx-slideshow-grid" style={{ display: 'grid', gap: '0 2.5rem' }}>
        {/* Beat sidebar */}
        <nav aria-label="Story steps" className="lx-beat-sidebar"
             style={{ display: 'flex', flexDirection: 'column', paddingRight: '2rem',
                      borderRight: `1px solid ${C.border}`, gap: 0 }}>
          {BEATS.map((b, i) => (
            <button key={b.n} type="button"
                    onClick={() => { go(i); setPlaying(false) }}
                    aria-label={`${b.n} ${b.label}`}
                    aria-pressed={i === cur}
                    style={{ background: 'none', border: 'none', cursor: 'pointer',
                             padding: '0.75rem 0 0.75rem 0.875rem', textAlign: 'left',
                             fontFamily: 'inherit',
                             borderLeft: `2px solid ${i === cur ? C.accent : 'transparent'}`,
                             borderBottom: i < count - 1 ? `1px solid ${C.border}` : 'none',
                             transition: 'border-color 0.2s' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <span style={{ fontSize: '0.68rem', fontWeight: 700,
                               color: i === cur ? C.accentTxt : C.textDis,
                               backgroundColor: i === cur ? C.accentBg : C.bgSec,
                               width: 24, height: 24, borderRadius: '50%',
                               display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
                               transition: 'all 0.2s', flexShrink: 0 }}>
                  {b.n}
                </span>
                <span style={{ fontSize: '0.8rem', fontWeight: i === cur ? 600 : 400,
                               color: i === cur ? C.text : C.textMut, transition: 'color 0.2s' }}>
                  {b.label}
                </span>
              </div>
            </button>
          ))}
        </nav>

        {/* Slide content */}
        <div style={{ opacity: visible ? 1 : 0,
                      transition: prefRed ? 'none' : 'opacity 0.18s ease',
                      minHeight: 380 }}>
          <p style={{ fontSize: '0.7rem', fontWeight: 700, color: C.accentTxt,
                      letterSpacing: '0.1em', textTransform: 'uppercase', margin: '0 0 0.5rem' }}>
            {beat.n} · {beat.label}
          </p>
          <h3 style={{ fontSize: 'clamp(1.05rem, 2.2vw, 1.4rem)', fontWeight: 700, color: C.text,
                       lineHeight: 1.25, letterSpacing: '-0.015em', margin: '0 0 0.35rem' }}>
            {beat.h}
          </h3>
          <p style={{ fontSize: '0.85rem', fontWeight: 500, color: C.accentTxt, margin: '0 0 1rem' }}>
            {beat.sub}
          </p>
          <div className="lx-beat-content" style={{ display: 'grid', gap: '1.5rem', alignItems: 'start' }}>
            <div>
              <p style={{ fontSize: '0.875rem', color: C.textMut, lineHeight: 1.78, margin: 0 }}>
                {beat.body}
              </p>
              {cur === count - 1 && (
                <div style={{ marginTop: '1.25rem', display: 'flex', gap: '0.625rem', flexWrap: 'wrap' }}>
                  <BtnPrimary onClick={onAccess} size="md">Sign in</BtnPrimary>
                </div>
              )}
            </div>
            <div style={{ minWidth: 0 }}>{beat.visual(onAccess)}</div>
          </div>

          {/* Nav controls */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem',
                        marginTop: '1.5rem', paddingTop: '1rem', borderTop: `1px solid ${C.border}` }}>
            <button type="button" onClick={prev} aria-label="Previous step"
                    style={{ background: C.bgSec, border: `1px solid ${C.border}`, borderRadius: '0.4rem',
                             padding: '0.4rem', cursor: 'pointer', display: 'flex',
                             alignItems: 'center', color: C.text, fontFamily: 'inherit' }}>
              <IconChevLeft />
            </button>
            <div role="tablist" aria-label="Steps"
                 style={{ display: 'flex', gap: '0.3rem', flex: 1, justifyContent: 'center' }}>
              {BEATS.map((b, i) => (
                <button key={b.n} type="button" role="tab"
                        onClick={() => { go(i); setPlaying(false) }}
                        aria-label={`${b.n} ${b.label}`}
                        aria-selected={i === cur}
                        style={{ width: i === cur ? 20 : 6, height: 6, borderRadius: '999px',
                                 backgroundColor: i === cur ? C.accent : C.border,
                                 border: 'none', cursor: 'pointer', padding: 0,
                                 transition: prefRed ? 'none' : 'width 0.2s, background-color 0.2s' }} />
              ))}
            </div>
            <button type="button" onClick={next} aria-label="Next step"
                    style={{ background: C.bgSec, border: `1px solid ${C.border}`, borderRadius: '0.4rem',
                             padding: '0.4rem', cursor: 'pointer', display: 'flex',
                             alignItems: 'center', color: C.text, fontFamily: 'inherit' }}>
              <IconChevRight />
            </button>
            <button type="button" onClick={() => setPlaying(p => !p)}
                    aria-label={playing ? 'Pause auto-advance' : 'Start auto-advance'}
                    style={{ background: 'none', border: 'none', cursor: 'pointer',
                             fontSize: '0.72rem', color: C.textMut, fontFamily: 'inherit',
                             padding: '0.4rem 0.5rem' }}>
              {playing ? 'Pause' : 'Play'}
            </button>
            <span style={{ fontSize: '0.72rem', color: C.textMut, minWidth: '2.5rem', textAlign: 'right' }}>
              {cur + 1} / {count}
            </span>
          </div>
        </div>
      </div>
    </div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// FAQ ACCORDION ITEM
// ─────────────────────────────────────────────────────────────────────────────
function FAQItem({ q, a }: { q: string; a: string }) {
  const [open, setOpen] = useState(false)
  const id = `faq-${q.slice(0, 20).replace(/\s+/g, '-').toLowerCase()}`
  return (
    <div style={{ borderBottom: `1px solid ${C.border}` }}>
      <button type="button" id={`${id}-btn`}
              aria-expanded={open} aria-controls={`${id}-panel`}
              onClick={() => setOpen(o => !o)}
              style={{ width: '100%', background: 'none', border: 'none', cursor: 'pointer',
                       padding: '0.875rem 0', display: 'flex', alignItems: 'center',
                       justifyContent: 'space-between', gap: '1rem',
                       fontFamily: 'inherit', textAlign: 'left' }}>
        <span style={{ fontSize: '0.9rem', fontWeight: 600, color: C.text, flex: 1 }}>{q}</span>
        <span aria-hidden="true"
              style={{ color: C.accentTxt, flexShrink: 0, transition: 'transform 0.2s',
                       transform: open ? 'rotate(45deg)' : 'none', display: 'flex' }}>
          <IconPlus />
        </span>
      </button>
      <div id={`${id}-panel`} role="region" aria-labelledby={`${id}-btn`}
           style={{ overflow: 'hidden', maxHeight: open ? '20rem' : 0,
                    transition: 'max-height 0.22s ease',
                    visibility: open ? 'visible' : 'hidden' }}>
        <p style={{ fontSize: '0.875rem', color: C.textMut, lineHeight: 1.75,
                    margin: 0, paddingBottom: '0.875rem' }}>{a}</p>
      </div>
    </div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// PAGE ROOT
// ─────────────────────────────────────────────────────────────────────────────
export default function WelcomePage() {
  const [menuOpen, setMenuOpen] = useState(false)
  const mobileMenuButton = useRef<HTMLButtonElement>(null)
  const { preference: themePreference, setPreference: setThemePreference } = useTheme()

  useEffect(() => {
    if (!menuOpen) return
    const handleEscape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setMenuOpen(false)
      window.requestAnimationFrame(() => mobileMenuButton.current?.focus())
    }
    window.addEventListener('keydown', handleEscape)
    return () => window.removeEventListener('keydown', handleEscape)
  }, [menuOpen])

  useEffect(() => {
    const h = () => { if (window.innerWidth >= 768) setMenuOpen(false) }
    window.addEventListener('resize', h)
    return () => window.removeEventListener('resize', h)
  }, [])

  const trustIcons: Record<string, React.ReactNode> = {
    lock:   <IconLock s={20} />,
    cite:   <IconBookOpen s={20} />,
    honest: <IconCheckCircle s={20} />,
  }

  return (
    <div style={{ fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif',
                  backgroundColor: C.bg, color: C.text, overflowX: 'hidden' }}>

      {/* ── HEADER ─────────────────────────────────────────────────────────── */}
      <header style={{ position: 'sticky', top: 0, zIndex: 50,
                       backgroundColor: C.brand, borderBottom: '1px solid rgba(255,255,255,0.08)' }}>
        <div className="lx-px lx-inner"
             style={{ height: 56, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          {/* Logo */}
          <a href="/" aria-label="LexBase home"
             style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', textDecoration: 'none' }}>
            <div style={{ backgroundColor: C.gold, color: C.brand, width: 30, height: 30,
                          borderRadius: '0.5rem', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <IconScale s={15} />
            </div>
            <span style={{ color: 'var(--color-text-inverse)', fontWeight: 700, fontSize: '0.9rem', letterSpacing: '-0.01em' }}>
              LexBase
            </span>
          </a>

          {/* Desktop nav */}
          <nav aria-label="Site navigation" className="lx-nav-desk"
               style={{ display: 'flex', alignItems: 'center', gap: '0.1rem' }}>
            {CONTENT.nav.links.map(({ label, href }) => (
              <a key={label} href={href}
                 style={{ color: C.navTxt, fontSize: '0.83rem', fontWeight: 500,
                          padding: '0.375rem 0.625rem', borderRadius: '0.4rem',
                          textDecoration: 'none', transition: 'color 0.15s' }}
                 onMouseEnter={e => { (e.currentTarget as HTMLElement).style.color = 'var(--color-main)' }}
                 onMouseLeave={e => { (e.currentTarget as HTMLElement).style.color = C.navTxt }}>
                {label}
              </a>
            ))}
            <DropdownMenu
              ariaLabel="Theme preference"
              value={themePreference}
              onChange={value => {
                if (value === 'system' || value === 'light' || value === 'dark') {
                  setThemePreference(value)
                }
              }}
              trigger={null}
              items={[
                { value: 'system', label: 'System' },
                { value: 'light', label: 'Light' },
                { value: 'dark', label: 'Dark' },
              ]}
            />
            <a href="/login"
                    style={{ marginLeft: '0.375rem', backgroundColor: C.accent, color: 'var(--color-accent-foreground)',
                             border: 'none', borderRadius: '0.5rem', padding: '0.4rem 0.875rem',
                             fontSize: '0.83rem', fontWeight: 600, cursor: 'pointer',
                             transition: 'background-color 0.15s', fontFamily: 'inherit',
                             textDecoration: 'none', display: 'inline-block' }}
                    onMouseEnter={e => { (e.currentTarget as HTMLElement).style.backgroundColor = C.accentHov }}
                    onMouseLeave={e => { (e.currentTarget as HTMLElement).style.backgroundColor = C.accent }}>
              Sign in
            </a>
          </nav>

          {/* Mobile burger */}
          <button type="button" onClick={() => setMenuOpen(v => !v)}
                  ref={mobileMenuButton}
                  aria-label="Toggle navigation" aria-expanded={menuOpen}
                  className="lx-nav-mob"
                  style={{ background: 'none', border: 'none', color: C.navTxt,
                           cursor: 'pointer', padding: 4, display: 'none' }}>
            {menuOpen ? <IconClose /> : <IconMenu />}
          </button>
        </div>

        {/* Mobile drawer */}
        {menuOpen && (
          <div className="lx-px"
               style={{ backgroundColor: C.brand, borderTop: '1px solid rgba(255,255,255,0.08)',
                        paddingTop: '1rem', paddingBottom: '1.5rem' }}>
            {CONTENT.nav.links.map(({ label, href }) => (
              <a key={label} href={href} onClick={() => setMenuOpen(false)}
                 style={{ display: 'block', color: C.navTxt, padding: '0.7rem 0',
                          borderBottom: '1px solid rgba(255,255,255,0.06)',
                          textDecoration: 'none', fontSize: '0.92rem', fontWeight: 500 }}>
                {label}
              </a>
            ))}
            <DropdownMenu
              ariaLabel="Theme preference"
              value={themePreference}
              onChange={value => {
                if (value === 'system' || value === 'light' || value === 'dark') {
                  setThemePreference(value)
                }
              }}
              rootClassName="w-full"
              triggerClassName="mt-3 w-full"
              trigger={null}
              items={[
                { value: 'system', label: 'System' },
                { value: 'light', label: 'Light' },
                { value: 'dark', label: 'Dark' },
              ]}
            />
            <a href="/login"
                    onClick={() => setMenuOpen(false)}
                    style={{ marginTop: '0.875rem', display: 'block', textAlign: 'center',
                             backgroundColor: C.accent, color: 'var(--color-accent-foreground)', borderRadius: '0.625rem',
                             padding: '0.75rem', fontSize: '0.92rem', fontWeight: 600,
                             cursor: 'pointer', fontFamily: 'inherit', textDecoration: 'none' }}>
              Sign in
            </a>
          </div>
        )}
      </header>

      {/* ── HERO ───────────────────────────────────────────────────────────── */}
      <section aria-label="Introduction"
               className="lx-px" style={{ backgroundColor: C.bg, paddingTop: '4rem', paddingBottom: '3rem' }}>
        <div className="lx-inner lx-hero-grid">
          {/* Left */}
          <div>
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem',
                          backgroundColor: C.accentBg, color: C.accentTxt, borderRadius: '999px',
                          padding: '0.25rem 0.75rem', fontSize: '0.7rem', fontWeight: 600,
                          marginBottom: '1.5rem', border: `1px solid var(--color-border)` }}>
              <span aria-hidden="true" style={{ width: 5, height: 5, borderRadius: '50%',
                         backgroundColor: C.accent, display: 'inline-block' }} />
              {CONTENT.hero.eyebrow}
            </div>

            <h1 style={{ fontSize: 'clamp(2rem, 5vw, 3rem)', fontWeight: 700, color: C.text,
                         lineHeight: 1.15, letterSpacing: '-0.025em', margin: '0 0 1.125rem' }}>
              {CONTENT.hero.h1a}<br />{CONTENT.hero.h1b}
            </h1>

            <p style={{ fontSize: '1rem', color: C.textMut, lineHeight: 1.75,
                        maxWidth: 480, marginBottom: '1.75rem' }}>
              {CONTENT.hero.body}
            </p>

            <div style={{ display: 'flex', gap: '0.625rem', flexWrap: 'wrap', marginBottom: '0.875rem' }}>
              <BtnPrimary href="/login" size="lg">{CONTENT.hero.cta1}</BtnPrimary>
              <BtnGhost href="#how" size="lg">{CONTENT.hero.cta2}</BtnGhost>
            </div>

            <p style={{ fontSize: '0.78rem', color: C.textDis, marginBottom: '1.25rem' }}>
              {CONTENT.hero.ctaNote}
            </p>

            {/* Disclaimer */}
            <div style={{ display: 'inline-flex', alignItems: 'flex-start', gap: '0.5rem',
                          backgroundColor: C.goldBg, border: `1px solid var(--color-border)`,
                          borderRadius: '0.5rem', padding: '0.5rem 0.75rem', maxWidth: 480 }}>
              <span style={{ fontSize: '0.7rem', fontWeight: 700, lineHeight: 1.5 }}>Note</span>
              <p style={{ fontSize: '0.78rem', color: C.goldTxt, lineHeight: 1.5, margin: 0 }}>
                {CONTENT.hero.disclaimer}
              </p>
            </div>
          </div>

          {/* Right: mockup */}
          <div style={{ minWidth: 0 }}>
            <HeroMockup />
          </div>
        </div>
      </section>

      <Divider />

      {/* ── TRUST STRIP ────────────────────────────────────────────────────── */}
      <section aria-label="Key guarantees"
               className="lx-px" style={{ backgroundColor: C.bgSurf, paddingTop: '2.5rem', paddingBottom: '2.5rem' }}>
        <div className="lx-inner lx-trust-grid">
          {CONTENT.trust.map(({ icon, heading, body }) => (
            <div key={heading} style={{ display: 'flex', gap: '0.875rem', alignItems: 'flex-start' }}>
              <div style={{ backgroundColor: C.accentBg, color: C.accentTxt, width: 36, height: 36,
                            borderRadius: '0.5rem', display: 'flex', alignItems: 'center',
                            justifyContent: 'center', flexShrink: 0 }}>
                {trustIcons[icon]}
              </div>
              <div>
                <p style={{ fontSize: '0.875rem', fontWeight: 700, color: C.text, margin: '0 0 0.25rem' }}>
                  {heading}
                </p>
                <p style={{ fontSize: '0.825rem', color: C.textMut, lineHeight: 1.6, margin: 0 }}>
                  {body}
                </p>
              </div>
            </div>
          ))}
        </div>
      </section>

      <Divider />

      {/* ── WHY BUILT (SLIDESHOW) ───────────────────────────────────────────── */}
      <section id="narrative" aria-label="Why LexBase was built"
               className="lx-px" style={{ backgroundColor: C.bg, paddingTop: '4rem', paddingBottom: '4rem' }}>
        <div className="lx-inner">
          <Eyebrow>{CONTENT.why.eyebrow}</Eyebrow>
          <h2 style={{ fontSize: 'clamp(1.35rem, 3vw, 1.9rem)', fontWeight: 700, color: C.text,
                       lineHeight: 1.22, letterSpacing: '-0.02em', margin: '0 0 0.625rem' }}>
            {CONTENT.why.heading}
          </h2>
          <p style={{ fontSize: '0.9rem', color: C.textMut, lineHeight: 1.72,
                      maxWidth: 560, margin: '0 0 2.5rem' }}>
            {CONTENT.why.body}
          </p>
          <NarrativeSlideshow onAccess={() => { window.location.href = '/login' }} />
        </div>
      </section>

      <Divider />

      {/* ── HOW IT WORKS ───────────────────────────────────────────────────── */}
      <section id="how" aria-label="How LexBase works"
               className="lx-px" style={{ backgroundColor: C.bgSurf, paddingTop: '4rem', paddingBottom: '4rem' }}>
        <div className="lx-inner">
          <Eyebrow>{CONTENT.how.eyebrow}</Eyebrow>
          <h2 style={{ fontSize: 'clamp(1.35rem, 3vw, 1.9rem)', fontWeight: 700, color: C.text,
                       lineHeight: 1.22, letterSpacing: '-0.02em', margin: '0 0 2.25rem' }}>
            {CONTENT.how.heading}
          </h2>
          <div style={{ display: 'grid', gap: '1px', backgroundColor: C.border,
                        borderRadius: '0.875rem', overflow: 'hidden', border: `1px solid ${C.border}` }}>
            {CONTENT.how.steps.map(({ n, title, body }) => (
              <div key={n} style={{ backgroundColor: C.bgSurf, padding: '1.25rem 1.5rem',
                                    display: 'flex', alignItems: 'flex-start', gap: '1rem' }}>
                <div style={{ backgroundColor: C.accentBg, color: C.accentTxt, width: 34, height: 34,
                              borderRadius: '0.5rem', display: 'flex', alignItems: 'center',
                              justifyContent: 'center', flexShrink: 0, fontSize: '0.72rem', fontWeight: 700 }}>
                  {n}
                </div>
                <div>
                  <p style={{ fontSize: '0.9rem', fontWeight: 600, color: C.text, margin: '0 0 0.3rem' }}>
                    {title}
                  </p>
                  <p style={{ fontSize: '0.84rem', color: C.textMut, lineHeight: 1.7, margin: 0 }}>
                    {body}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <Divider />

      {/* ── FEATURES ───────────────────────────────────────────────────────── */}
      <section id="features" aria-label="Features"
               className="lx-px" style={{ backgroundColor: C.bg, paddingTop: '4rem', paddingBottom: '4rem' }}>
        <div className="lx-inner">
          <Eyebrow>{CONTENT.features.eyebrow}</Eyebrow>
          <h2 style={{ fontSize: 'clamp(1.35rem, 3vw, 1.9rem)', fontWeight: 700, color: C.text,
                       lineHeight: 1.22, letterSpacing: '-0.02em', margin: '0 0 2.25rem' }}>
            {CONTENT.features.heading}
          </h2>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))',
                        gap: '0.875rem' }}>
            {CONTENT.features.items.map(({ title, body }) => (
              <div key={title} style={{ backgroundColor: C.bgSurf, border: `1px solid ${C.border}`,
                                        borderRadius: '0.75rem', padding: '1.125rem' }}>
                <p style={{ fontSize: '0.875rem', fontWeight: 600, color: C.text,
                            margin: '0 0 0.375rem' }}>{title}</p>
                <p style={{ fontSize: '0.8rem', color: C.textMut, lineHeight: 1.65, margin: 0 }}>
                  {body}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <Divider />

      {/* ── PRIVACY ────────────────────────────────────────────────────────── */}
      <section id="privacy" aria-label="Privacy and security"
               className="lx-px" style={{ backgroundColor: C.bgSurf, paddingTop: '4rem', paddingBottom: '4rem' }}>
        <div className="lx-inner lx-privacy-grid">
          <div>
            <Eyebrow>{CONTENT.privacy.eyebrow}</Eyebrow>
            <h2 style={{ fontSize: 'clamp(1.35rem, 3vw, 1.9rem)', fontWeight: 700, color: C.text,
                         lineHeight: 1.22, letterSpacing: '-0.02em', margin: '0 0 0.875rem' }}>
              {CONTENT.privacy.heading}
            </h2>
            <p style={{ fontSize: '0.9rem', color: C.textMut, lineHeight: 1.72,
                        margin: '0 0 1.5rem' }}>
              {CONTENT.privacy.intro}
            </p>
            <div style={{ backgroundColor: C.goldBg, border: `1px solid var(--color-border)`,
                          borderRadius: '0.5rem', padding: '0.75rem 1rem' }}>
              <p style={{ fontSize: '0.8rem', color: C.goldTxt, lineHeight: 1.65, margin: 0 }}>
                {CONTENT.privacy.note}
              </p>
            </div>
          </div>
          <div>
            {CONTENT.privacy.points.map(({ title, body }) => (
              <div key={title} style={{ paddingTop: '1rem', paddingBottom: '1rem',
                                        borderBottom: `1px solid ${C.border}` }}>
                <p style={{ fontSize: '0.875rem', fontWeight: 600, color: C.text,
                            margin: '0 0 0.25rem' }}>{title}</p>
                <p style={{ fontSize: '0.84rem', color: C.textMut, lineHeight: 1.65, margin: 0 }}>
                  {body}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <Divider />

      {/* ── LIMITS ─────────────────────────────────────────────────────────── */}
      <section aria-label="Limits"
               className="lx-px" style={{ backgroundColor: C.bg, paddingTop: '4rem', paddingBottom: '4rem' }}>
        <div className="lx-inner" style={{ maxWidth: 680 }}>
          <Eyebrow>{CONTENT.limits.eyebrow}</Eyebrow>
          <h2 style={{ fontSize: 'clamp(1.35rem, 3vw, 1.9rem)', fontWeight: 700, color: C.text,
                       lineHeight: 1.22, letterSpacing: '-0.02em', margin: '0 0 1.5rem' }}>
            {CONTENT.limits.heading}
          </h2>
          <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
            {CONTENT.limits.items.map((item) => (
              <li key={item} style={{ display: 'flex', alignItems: 'flex-start', gap: '0.75rem',
                                      padding: '0.75rem 0', borderBottom: `1px solid ${C.border}` }}>
                <span style={{ color: C.accentTxt, flexShrink: 0, marginTop: '0.1rem' }}>
                  <IconCheckCircle s={15} />
                </span>
                <span style={{ fontSize: '0.875rem', color: C.textSec, lineHeight: 1.65 }}>{item}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <Divider />

      {/* ── FAQ ────────────────────────────────────────────────────────────── */}
      <section id="faq" aria-label="Frequently asked questions"
               className="lx-px" style={{ backgroundColor: C.bgSurf, paddingTop: '4rem', paddingBottom: '4rem' }}>
        <div className="lx-inner lx-faq-grid">
          <div>
            <Eyebrow>{CONTENT.faq.eyebrow}</Eyebrow>
            <h2 style={{ fontSize: 'clamp(1.35rem, 3vw, 1.9rem)', fontWeight: 700, color: C.text,
                         lineHeight: 1.22, letterSpacing: '-0.02em', margin: '0 0 0.875rem' }}>
              {CONTENT.faq.heading}
            </h2>
            <p style={{ fontSize: '0.875rem', color: C.textMut, lineHeight: 1.72 }}>
              Explore the workflow, capabilities, and privacy details below.
            </p>
          </div>
          <div>
            {CONTENT.faq.items.map(f => <FAQItem key={f.q} q={f.q} a={f.a} />)}
          </div>
        </div>
      </section>

      <Divider />

      {/* ── FINAL CTA ──────────────────────────────────────────────────────── */}
      <section aria-label="Get started"
               className="lx-px" style={{ backgroundColor: C.brand, paddingTop: '5rem', paddingBottom: '5rem' }}>
        <div className="lx-inner" style={{ textAlign: 'center', maxWidth: 600 }}>
          <h2 style={{ fontSize: 'clamp(1.5rem, 3.5vw, 2.2rem)', fontWeight: 700, color: 'var(--color-text-inverse)',
                       lineHeight: 1.2, letterSpacing: '-0.02em', margin: '0 0 1rem' }}>
            {CONTENT.cta.heading}
          </h2>
          <p style={{ fontSize: '0.95rem', color: C.navTxt, lineHeight: 1.75, margin: '0 0 2rem' }}>
            {CONTENT.cta.body}
          </p>
          <div style={{ display: 'flex', gap: '0.625rem', justifyContent: 'center', flexWrap: 'wrap' }}>
            <BtnPrimary href="/login" size="lg">{CONTENT.cta.cta1}</BtnPrimary>
            <BtnGhost href="#features" light size="lg">
              {CONTENT.cta.cta2}
            </BtnGhost>
          </div>
        </div>
      </section>

      {/* ── FOOTER ─────────────────────────────────────────────────────────── */}
      <footer className="lx-px"
              style={{ backgroundColor: C.brand, borderTop: '1px solid rgba(255,255,255,0.1)',
                       paddingTop: '1.5rem', paddingBottom: '1.5rem' }}>
        <div className="lx-inner"
             style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center',
                      justifyContent: 'space-between', gap: '1rem' }}>
          {/* Brand */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <div style={{ backgroundColor: C.gold, color: C.brand, width: 24, height: 24,
                          borderRadius: '0.4rem', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <IconScale s={12} />
            </div>
            <span style={{ color: 'var(--color-text-inverse)', fontWeight: 600, fontSize: '0.85rem' }}>LexBase</span>
            <span style={{ color: C.n400, fontSize: '0.78rem' }}>· {CONTENT.footer.desc}</span>
          </div>
          {/* Links */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '1.25rem', flexWrap: 'wrap' }}>
            {CONTENT.footer.links.map(({ label, href }) => (
              <a key={label} href={href} target="_blank" rel="noopener noreferrer"
                 style={{ color: C.n400, fontSize: '0.8rem', textDecoration: 'none', transition: 'color 0.15s' }}
                 onMouseEnter={e => { (e.currentTarget as HTMLElement).style.color = C.navTxt }}
                 onMouseLeave={e => { (e.currentTarget as HTMLElement).style.color = C.n400 }}>
                {label}
              </a>
            ))}
          </div>
          {/* Deployment model */}
          <p style={{ color: C.n400, fontSize: '0.76rem', margin: 0 }}>
            {CONTENT.footer.licence}
          </p>
        </div>
      </footer>

      {/* ── GLOBAL STYLES ─────────────────────────────────────────────────── */}
      <style>{`
        /* Nav show/hide */
        .lx-nav-desk { display: flex !important; }
        .lx-nav-mob  { display: none  !important; }

        /* Horizontal gutter: p-6 mobile / p-8 desktop */
        .lx-px { padding-left: 1.5rem; padding-right: 1.5rem; }
        @media (min-width: 768px) {
          .lx-px { padding-left: 2rem; padding-right: 2rem; }
        }

        /* Max content width — 1120px per spec */
        .lx-inner { max-width: 1120px; margin-left: auto; margin-right: auto; width: 100%; }

        /* Hero: two columns on md+ */
        .lx-hero-grid {
          display: grid;
          grid-template-columns: 1fr;
          gap: 3rem;
          align-items: center;
        }
        @media (min-width: 800px) {
          .lx-hero-grid { grid-template-columns: 1fr 1fr; }
        }

        /* Trust strip: 3 columns on md+ */
        .lx-trust-grid {
          display: grid;
          grid-template-columns: 1fr;
          gap: 1.5rem;
        }
        @media (min-width: 640px) {
          .lx-trust-grid { grid-template-columns: repeat(3, 1fr); }
        }

        /* Privacy: two columns on md+ */
        .lx-privacy-grid {
          display: grid;
          grid-template-columns: 1fr;
          gap: 2.5rem;
          align-items: start;
        }
        @media (min-width: 768px) {
          .lx-privacy-grid { grid-template-columns: 1fr 1fr; }
        }

        /* FAQ: sidebar + accordion on md+ */
        .lx-faq-grid {
          display: grid;
          grid-template-columns: 1fr;
          gap: 2.5rem;
          align-items: start;
        }
        @media (min-width: 768px) {
          .lx-faq-grid { grid-template-columns: 280px 1fr; }
        }

        /* Slideshow */
        .lx-slideshow-grid { grid-template-columns: 180px 1fr; }
        .lx-beat-sidebar   { display: flex !important; }
        .lx-beat-content   { grid-template-columns: 1fr 1fr; }

        @media (max-width: 767px) {
          .lx-nav-desk { display: none  !important; }
          .lx-nav-mob  { display: flex  !important; }
        }

        @media (max-width: 639px) {
          .lx-slideshow-grid { grid-template-columns: 1fr !important; }
          .lx-beat-sidebar   { display: none !important; }
          .lx-beat-content   { grid-template-columns: 1fr !important; }
        }

        /* Focus rings */
        button:focus-visible, a:focus-visible {
          outline: 2px solid var(--color-accent) !important;
          outline-offset: 2px;
        }

        /* Reduced motion */
        @media (prefers-reduced-motion: reduce) {
          * { transition: none !important; animation: none !important; }
        }
      `}</style>
    </div>
  )
}
