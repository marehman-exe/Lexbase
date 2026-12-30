import { useEffect, useState } from 'react'

export type Theme = 'light' | 'dark'
export type ThemePreference = Theme | 'system'

const THEME_STORAGE_KEY = 'theme'

function getSystemTheme(): Theme {
  return typeof window !== 'undefined'
    && window.matchMedia('(prefers-color-scheme: dark)').matches
    ? 'dark'
    : 'light'
}

function getPreference(): ThemePreference {
  try {
    const stored = localStorage.getItem(THEME_STORAGE_KEY)
    return stored === 'light' || stored === 'dark' || stored === 'system' ? stored : 'system'
  } catch {
    return 'system'
  }
}

export function useTheme() {
  const [preference, setPreference] = useState<ThemePreference>(getPreference)
  const [systemTheme, setSystemTheme] = useState<Theme>(getSystemTheme)
  const theme = preference === 'system' ? systemTheme : preference

  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    const updateSystemTheme = (event: MediaQueryListEvent) =>
      setSystemTheme(event.matches ? 'dark' : 'light')
    media.addEventListener('change', updateSystemTheme)
    return () => media.removeEventListener('change', updateSystemTheme)
  }, [])

  useEffect(() => {
    const root = document.documentElement
    root.dataset.theme = theme
    root.dataset.themePreference = preference
    try {
      localStorage.setItem(THEME_STORAGE_KEY, preference)
    } catch {
      // Theme changes still apply for the current page when storage is unavailable.
    }
  }, [preference, theme])

  function toggleTheme() {
    setPreference(theme === 'dark' ? 'light' : 'dark')
  }

  return { theme, preference, setPreference, toggleTheme }
}
