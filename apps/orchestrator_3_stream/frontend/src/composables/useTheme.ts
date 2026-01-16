/**
 * Theme Composable
 *
 * Manages theme state, persistence, and DOM updates.
 * Supports: 'dark' (default), 'gb-automation' (light)
 */

import { ref, computed, onMounted } from 'vue'

export type ThemeId = 'dark' | 'gb-automation'

export interface ThemeConfig {
  id: ThemeId
  name: string
  description: string
  icon: string
}

export const AVAILABLE_THEMES: ThemeConfig[] = [
  {
    id: 'dark',
    name: 'Dark',
    description: 'Dark theme with cyan accents',
    icon: '🌙'
  },
  {
    id: 'gb-automation',
    name: 'GB Automation',
    description: 'Light cream theme with terracotta accents',
    icon: '☀️'
  }
]

const STORAGE_KEY = 'orchestrator_theme'
const DEFAULT_THEME: ThemeId = 'dark'

// Singleton state - shared across all component instances
const currentTheme = ref<ThemeId>(DEFAULT_THEME)
const isInitialized = ref(false)

/**
 * Apply theme to DOM
 */
function applyTheme(themeId: ThemeId) {
  const html = document.documentElement

  // Add transitioning class to prevent flash
  html.classList.add('theme-transitioning')

  // Apply theme
  html.setAttribute('data-theme', themeId)

  // Update meta theme-color for mobile browsers
  const metaThemeColor = document.querySelector('meta[name="theme-color"]')
  if (metaThemeColor) {
    const themeColors: Record<ThemeId, string> = {
      'dark': '#1a1a2e',
      'gb-automation': '#F3F1E7'
    }
    metaThemeColor.setAttribute('content', themeColors[themeId])
  }

  // Remove transitioning class after a short delay
  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      html.classList.remove('theme-transitioning')
    })
  })
}

/**
 * Set and persist theme
 */
function setTheme(themeId: ThemeId) {
  currentTheme.value = themeId
  applyTheme(themeId)

  try {
    localStorage.setItem(STORAGE_KEY, themeId)
  } catch (error) {
    console.warn('Failed to persist theme preference:', error)
  }
}

/**
 * Toggle between available themes
 */
function toggleTheme() {
  const currentIndex = AVAILABLE_THEMES.findIndex(t => t.id === currentTheme.value)
  const nextIndex = (currentIndex + 1) % AVAILABLE_THEMES.length
  setTheme(AVAILABLE_THEMES[nextIndex].id)
}

/**
 * Load theme from localStorage or use default
 */
function loadTheme() {
  if (isInitialized.value) return

  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved && AVAILABLE_THEMES.some(t => t.id === saved)) {
      setTheme(saved as ThemeId)
      isInitialized.value = true
      return
    }
  } catch (error) {
    console.warn('Failed to load theme preference:', error)
  }

  // Use default theme
  setTheme(DEFAULT_THEME)
  isInitialized.value = true
}

export function useTheme() {
  /**
   * Current theme config object
   */
  const currentThemeConfig = computed(() =>
    AVAILABLE_THEMES.find(t => t.id === currentTheme.value) || AVAILABLE_THEMES[0]
  )

  /**
   * Boolean helpers
   */
  const isDark = computed(() => currentTheme.value === 'dark')
  const isGbAutomation = computed(() => currentTheme.value === 'gb-automation')

  // Initialize on first mount
  onMounted(() => {
    loadTheme()
  })

  return {
    // State
    currentTheme,
    currentThemeConfig,

    // Computed
    isDark,
    isGbAutomation,

    // Actions
    setTheme,
    toggleTheme,
    loadTheme,

    // Constants
    AVAILABLE_THEMES
  }
}

// Export for direct use without composable
export { loadTheme, setTheme, toggleTheme }
