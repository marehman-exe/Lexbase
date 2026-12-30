// LoginPage.tsx — LexBase login with ui.html visual identity
// This is the first screen users see when they visit the app.
// It collects email and password, calls the login API, and on success
// stores the tokens and navigates to the dashboard.

// useState manages the form field values and UI loading/error state
import { useState } from 'react'
// useNavigate lets us redirect the user to the dashboard after login
import { useNavigate, Navigate } from 'react-router-dom'
// useAuth gives us the login() helper that stores the user in context
import { useAuth } from '../context/AuthContext'
// The pre-configured axios instance that points at the backend
import api, { HAS_BACKEND } from '../lib/api'
// TypeScript shape of the JSON response body from the login endpoint
import type { TokenResponse } from '../types/auth'

// Full-page login form component — no auth required to render this
export default function LoginPage() {
  // Pull the login helper out of the auth context
  const { login }  = useAuth()
  // Router hook used to redirect to /dashboard after successful login
  const navigate   = useNavigate()
  // Controlled state for each form field and the UI feedback states
  const [email,    setEmail]    = useState('')
  const [password, setPassword] = useState('')
  const [error,    setError]    = useState('')
  const [loading,  setLoading]  = useState(false)
  // Toggles the password field between hidden dots and visible plain text
  const [showPw,   setShowPw]   = useState(false)

  // If no backend is configured (demo / welcome-page-only deploy),
  // redirect straight back to the welcome page instead of showing a broken form.
  if (!HAS_BACKEND) return <Navigate to="/" replace />

  // Called when the user submits the login form
  // Prevents the default browser form submission and calls the API
  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      // POST credentials to /auth/login and expect tokens in the response
      const { data } = await api.post<TokenResponse>('/auth/login', { email, password })
      // Store the tokens in localStorage and update the auth context state
      login(data.access_token, data.refresh_token, data.must_change_pw)
      // Navigate to the main dashboard now that login succeeded
      navigate('/dashboard')
    } catch {
      // Show a generic error message — do not reveal whether the email exists
      setError('Invalid email or password')
    } finally {
      // Always re-enable the submit button whether the request succeeded or not
      setLoading(false)
    }
  }

  return (
    // Full-screen centred container with the app background colour
    <div
      className="min-h-screen flex items-center justify-center p-4"
      style={{ backgroundColor: 'var(--color-main)' }}
    >
      {/* Narrow card column that holds the brand and the form */}
      <div className="w-full max-w-sm">
        {/* Brand */}
        {/* Navy logo square with the gold scales icon and app name */}
        <div className="text-center mb-8">
          <div className="inline-flex h-14 w-14 rounded-2xl items-center justify-center shadow-lg mb-4"
               style={{ backgroundColor: 'var(--color-strong)' }}>
            {/* Scales of justice SVG icon in brand gold colour */}
            <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="var(--color-accent)"
                 strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 3v18M5 6l-2 8h4L5 6zM19 6l-2 8h4L19 6z"/>
              <path d="M3 20h18"/>
            </svg>
          </div>
          <h1 className="text-2xl font-semibold" style={{ color: 'var(--color-text)' }}>LexBase</h1>
          <p className="mt-1 text-sm" style={{ color: 'var(--color-muted)' }}>Legal Knowledge Assistant</p>
        </div>

        {/* Card */}
        {/* White rounded card containing the sign-in form */}
        <div className="rounded-3xl border bg-white p-8" style={{ borderColor: 'var(--color-border)' }}>
          <h2 className="text-lg font-semibold mb-6" style={{ color: 'var(--color-text)' }}>
            Sign in to your workspace
          </h2>

          {/* Login form with noValidate so we control validation ourselves */}
          <form onSubmit={handleSubmit} className="space-y-5" noValidate>
            {/* Email address input field with gold focus ring */}
            <div>
              <label htmlFor="login-email" className="block text-sm font-semibold mb-1.5" style={{ color: 'var(--color-text)' }}>
                Email address
              </label>
              <input
                id="login-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={e => setEmail(e.target.value)}
                className="w-full rounded-xl border py-3 px-4 text-sm focus:outline-none"
                style={{ borderColor: 'var(--color-border)', backgroundColor: 'var(--color-main)', color: 'var(--color-text)' }}
                // Show gold outline ring when the user clicks into this field
                onFocus={e => {
                  e.currentTarget.style.boxShadow = '0 0 0 2px color-mix(in srgb, var(--color-accent) 35%, transparent)'
                  e.currentTarget.style.borderColor = 'var(--color-accent)'
                }}
                // Remove the gold ring when the user moves to another element
                onBlur={e => {
                  e.currentTarget.style.boxShadow = 'none'
                  e.currentTarget.style.borderColor = 'var(--color-border)'
                }}
              />
            </div>

            {/* Password input field with show/hide toggle eye button */}
            <div>
              <label htmlFor="login-password" className="block text-sm font-semibold mb-1.5" style={{ color: 'var(--color-text)' }}>
                Password
              </label>
              <div className="relative">
                <input
                  id="login-password"
                  type={showPw ? 'text' : 'password'}
                  required
                  autoComplete="current-password"
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  className="w-full rounded-xl border py-3 pl-4 pr-11 text-sm focus:outline-none"
                  style={{ borderColor: 'var(--color-border)', backgroundColor: 'var(--color-main)', color: 'var(--color-text)' }}
                  onFocus={e => {
                    e.currentTarget.style.boxShadow = '0 0 0 2px color-mix(in srgb, var(--color-accent) 35%, transparent)'
                    e.currentTarget.style.borderColor = 'var(--color-accent)'
                  }}
                  onBlur={e => {
                    e.currentTarget.style.boxShadow = 'none'
                    e.currentTarget.style.borderColor = 'var(--color-border)'
                  }}
                />
                {/* Eye toggle button — sits inside the input on the right */}
                <button
                  type="button"
                  onClick={() => setShowPw(v => !v)}
                  className="absolute inset-y-0 right-3 flex items-center text-[var(--color-muted)] hover:text-[var(--color-text)]"
                  aria-label={showPw ? 'Hide password' : 'Show password'}
                >
                  {showPw ? (
                    // Eye-off icon — shown when password is visible (click to hide)
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none"
                         stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94"/>
                      <path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19"/>
                      <line x1="1" y1="1" x2="23" y2="23"/>
                    </svg>
                  ) : (
                    // Eye icon — shown when password is hidden (click to reveal)
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none"
                         stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/>
                      <circle cx="12" cy="12" r="3"/>
                    </svg>
                  )}
                </button>
              </div>
            </div>

            {/* Red error banner — only shown when the login attempt failed */}
            {error && (
              <div className="rounded-xl px-4 py-3 text-sm font-semibold"
                   role="alert"
                   style={{ backgroundColor: 'var(--color-danger-bg)', color: 'var(--color-danger)' }}>
                {error}
              </div>
            )}

            {/* Submit button — disabled while loading or if fields are empty */}
            <button
              type="submit"
              disabled={loading || !email || !password}
              className="w-full rounded-xl py-3.5 text-sm font-bold text-white
                         disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              style={{ backgroundColor: 'var(--color-accent)', color: 'var(--color-accent-foreground)' }}
              // Darken the button on hover to provide visual hover feedback
              onMouseEnter={e => {
                if (!loading) (e.currentTarget as HTMLElement).style.backgroundColor = 'var(--color-accent)'
              }}
              onMouseLeave={e => (e.currentTarget as HTMLElement).style.backgroundColor = 'var(--color-accent)'}
            >
              {/* Show spinner text while the request is in flight */}
              {loading ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
        </div>

        {/* Footnote reminding users that credentials come from their admin */}
        <p className="text-center text-xs mt-6" style={{ color: 'var(--color-muted)' }}>
          Your credentials are managed by your firm administrator.
        </p>
      </div>
    </div>
  )
}
