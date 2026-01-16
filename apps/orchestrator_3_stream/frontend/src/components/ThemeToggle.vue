<template>
  <div class="theme-toggle" :title="`Switch theme (${currentThemeConfig.name})`">
    <button
      class="theme-btn"
      @click="toggleTheme"
      :aria-label="`Current theme: ${currentThemeConfig.name}. Click to switch.`"
    >
      <span class="theme-icon">{{ currentThemeConfig.icon }}</span>
      <span class="theme-label">{{ currentThemeConfig.name }}</span>
    </button>
  </div>
</template>

<script setup lang="ts">
import { useTheme } from '../composables/useTheme'

const { currentThemeConfig, toggleTheme } = useTheme()
</script>

<style scoped>
.theme-toggle {
  display: flex;
  align-items: center;
}

.theme-btn {
  display: flex;
  align-items: center;
  gap: var(--spacing-xs);
  padding: 0.375rem 0.75rem;
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.025em;
  border-radius: 4px;
  background: var(--bg-tertiary);
  color: var(--text-secondary);
  border: 1px solid var(--border-color);
  cursor: pointer;
  transition: all 0.2s ease;
}

.theme-btn:hover {
  background: var(--bg-quaternary);
  color: var(--text-primary);
  border-color: var(--accent-primary);
  transform: translateY(-1px);
}

.theme-btn:active {
  transform: translateY(0);
}

.theme-icon {
  font-size: 0.875rem;
  line-height: 1;
}

.theme-label {
  text-transform: uppercase;
}

/* Mobile: show only icon */
@media (max-width: 1024px) {
  .theme-label {
    display: none;
  }

  .theme-btn {
    padding: 0.375rem 0.5rem;
  }
}
</style>
