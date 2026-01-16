<template>
  <Transition name="settings-modal">
    <div v-show="visible" class="settings-modal-overlay" @click.self="closeModal">
      <div class="settings-modal">
        <div class="modal-header">
          <h2 class="modal-title">
            <svg class="settings-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <circle cx="12" cy="12" r="3"></circle>
              <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"></path>
            </svg>
            Settings
          </h2>
          <button class="close-btn" @click="closeModal" title="Close (Esc)">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="18" y1="6" x2="6" y2="18"></line>
              <line x1="6" y1="6" x2="18" y2="18"></line>
            </svg>
          </button>
        </div>

        <div class="modal-content">
          <!-- TTS Notifications Toggle -->
          <div class="setting-item">
            <div class="setting-info">
              <div class="setting-label">
                <span class="setting-icon">🔊</span>
                Haiku TTS Summaries
              </div>
              <div class="setting-description">
                Generate & speak completion phrases using Claude Haiku when tasks finish
              </div>
            </div>
            <label class="toggle-switch">
              <input
                type="checkbox"
                :checked="store.hookSettings.ttsNotificationsEnabled"
                @change="handleTtsToggle"
                :disabled="store.settingsLoading"
              />
              <span class="toggle-slider"></span>
            </label>
          </div>

          <div class="setting-divider"></div>

          <!-- Connection Status Section -->
          <div class="setting-item connection-section">
            <div class="setting-info">
              <div class="setting-label">
                <span class="setting-icon">🔗</span>
                Connection
              </div>
              <div
                class="connection-status"
                :class="{
                  connected: store.isConnected && !isReconnecting,
                  reconnecting: isReconnecting
                }"
              >
                <span class="status-dot"></span>
                {{ isReconnecting ? 'Reconnecting...' : (store.isConnected ? 'Connected' : 'Disconnected') }}
              </div>
            </div>
            <button
              class="reconnect-btn"
              :class="{ spinning: isReconnecting }"
              @click="handleReconnect"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <polyline points="23 4 23 10 17 10"></polyline>
                <polyline points="1 20 1 14 7 14"></polyline>
                <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"></path>
              </svg>
              {{ isReconnecting ? 'Reconnecting...' : 'Reconnect WebSocket' }}
            </button>
          </div>
        </div>

        <div class="modal-footer">
          <div class="shortcut-hint">
            Press <kbd>Esc</kbd> to close • <kbd>Cmd+,</kbd> to toggle
          </div>
        </div>
      </div>
    </div>
  </Transition>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { useOrchestratorStore } from '../stores/orchestratorStore'

const store = useOrchestratorStore()

// Props
const props = defineProps<{
  visible: boolean
}>()

// Emits
const emit = defineEmits<{
  close: []
}>()

// Reconnecting state for visual feedback
const isReconnecting = ref(false)

// Close modal
const closeModal = () => {
  store.hideSettingsModal()
  emit('close')
}

// Handle TTS toggle
const handleTtsToggle = (event: Event) => {
  const target = event.target as HTMLInputElement
  store.updateHookSetting('ttsNotificationsEnabled', target.checked)
}

// Handle reconnect with visual feedback
const handleReconnect = async () => {
  if (isReconnecting.value) return

  // Start reconnecting - shows red status
  isReconnecting.value = true

  // Force disconnect first
  store.disconnectWebSocket()

  // Brief delay to show disconnected state
  await new Promise(resolve => setTimeout(resolve, 500))

  // Reconnect
  store.connectWebSocket()

  // Wait for connection to establish, then clear reconnecting state
  await new Promise(resolve => setTimeout(resolve, 1000))
  isReconnecting.value = false
}

// Global keyboard handler
const handleKeydown = (event: KeyboardEvent) => {
  // Escape to close
  if (event.key === 'Escape' && props.visible) {
    closeModal()
  }
  // Cmd+, to toggle settings
  if ((event.metaKey || event.ctrlKey) && event.key === ',') {
    event.preventDefault()
    store.toggleSettingsModal()
  }
}

onMounted(() => {
  document.addEventListener('keydown', handleKeydown)
})

onUnmounted(() => {
  document.removeEventListener('keydown', handleKeydown)
})
</script>

<style scoped>
/* Modal Overlay */
.settings-modal-overlay {
  position: fixed;
  inset: 0;
  z-index: 1000;
  background: rgba(0, 0, 0, 0.7);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
}

/* Modal Container */
.settings-modal {
  background: var(--bg-secondary);
  border: 1px solid var(--border-color);
  border-radius: 12px;
  width: 100%;
  max-width: 480px;
  box-shadow: 0 20px 40px rgba(0, 0, 0, 0.4);
}

/* Modal Header */
.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--spacing-lg);
  border-bottom: 1px solid var(--border-color);
}

.modal-title {
  display: flex;
  align-items: center;
  gap: var(--spacing-sm);
  font-size: 1.125rem;
  font-weight: 600;
  color: var(--text-primary);
  margin: 0;
}

.settings-icon {
  color: var(--accent-primary);
}

.close-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  padding: 0;
  background: transparent;
  border: none;
  border-radius: 6px;
  color: var(--text-muted);
  cursor: pointer;
  transition: all 0.2s ease;
}

.close-btn:hover {
  background: var(--bg-tertiary);
  color: var(--text-primary);
}

/* Modal Content */
.modal-content {
  padding: var(--spacing-lg);
}

/* Setting Item */
.setting-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--spacing-lg);
}

.setting-info {
  flex: 1;
}

.setting-label {
  display: flex;
  align-items: center;
  gap: var(--spacing-sm);
  font-size: 0.9375rem;
  font-weight: 500;
  color: var(--text-primary);
  margin-bottom: var(--spacing-xs);
}

.setting-icon {
  font-size: 1.125rem;
}

.setting-description {
  font-size: 0.8125rem;
  color: var(--text-muted);
  line-height: 1.4;
}

/* Toggle Switch */
.toggle-switch {
  position: relative;
  display: inline-block;
  width: 48px;
  height: 26px;
  flex-shrink: 0;
}

.toggle-switch input {
  opacity: 0;
  width: 0;
  height: 0;
}

.toggle-slider {
  position: absolute;
  cursor: pointer;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: var(--bg-tertiary);
  border: 1px solid var(--border-color);
  border-radius: 26px;
  transition: all 0.3s ease;
}

.toggle-slider:before {
  position: absolute;
  content: "";
  height: 20px;
  width: 20px;
  left: 2px;
  bottom: 2px;
  background-color: var(--text-muted);
  border-radius: 50%;
  transition: all 0.3s ease;
}

.toggle-switch input:checked + .toggle-slider {
  background-color: var(--accent-primary);
  border-color: var(--accent-primary);
}

.toggle-switch input:checked + .toggle-slider:before {
  transform: translateX(22px);
  background-color: white;
}

.toggle-switch input:disabled + .toggle-slider {
  opacity: 0.5;
  cursor: not-allowed;
}

/* Divider */
.setting-divider {
  height: 1px;
  background: var(--border-color);
  margin: var(--spacing-lg) 0;
}

/* Connection Section */
.connection-section {
  flex-wrap: wrap;
  gap: var(--spacing-md);
}

.connection-status {
  display: flex;
  align-items: center;
  gap: var(--spacing-xs);
  font-size: 0.8125rem;
  color: var(--text-muted);
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--text-muted);
}

.connection-status.connected .status-dot {
  background: var(--status-success);
  box-shadow: 0 0 8px rgba(16, 185, 129, 0.5);
}

.connection-status.connected {
  color: var(--status-success);
}

/* Reconnecting state - red/orange pulsing */
.connection-status.reconnecting .status-dot {
  background: var(--status-error, #ef4444);
  box-shadow: 0 0 8px rgba(239, 68, 68, 0.5);
  animation: pulse-dot 0.8s ease-in-out infinite;
}

.connection-status.reconnecting {
  color: var(--status-error, #ef4444);
}

@keyframes pulse-dot {
  0%, 100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.5;
    transform: scale(1.2);
  }
}

/* Reconnect Button */
.reconnect-btn {
  display: flex;
  align-items: center;
  gap: var(--spacing-xs);
  padding: var(--spacing-sm) var(--spacing-md);
  background: var(--bg-tertiary);
  border: 1px solid var(--border-color);
  border-radius: 6px;
  color: var(--text-secondary);
  font-size: 0.8125rem;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s ease;
}

.reconnect-btn:hover {
  background: var(--bg-quaternary);
  color: var(--text-primary);
  border-color: var(--accent-primary);
}

.reconnect-btn.spinning {
  pointer-events: none;
  border-color: var(--accent-primary);
  color: var(--accent-primary);
}

.reconnect-btn.spinning svg {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from {
    transform: rotate(0deg);
  }
  to {
    transform: rotate(360deg);
  }
}

/* Modal Footer */
.modal-footer {
  padding: var(--spacing-md) var(--spacing-lg);
  border-top: 1px solid var(--border-color);
  text-align: center;
}

.shortcut-hint {
  font-size: 0.75rem;
  color: var(--text-muted);
}

.shortcut-hint kbd {
  padding: 2px 6px;
  background: var(--bg-tertiary);
  border: 1px solid var(--border-light);
  border-radius: 4px;
  font-family: monospace;
  font-size: 0.85em;
  color: var(--text-secondary);
}

/* Transition animations */
.settings-modal-enter-active,
.settings-modal-leave-active {
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

.settings-modal-enter-from,
.settings-modal-leave-to {
  opacity: 0;
}

.settings-modal-enter-from .settings-modal,
.settings-modal-leave-to .settings-modal {
  transform: scale(0.95) translateY(-10px);
}

/* Responsive */
@media (max-width: 520px) {
  .settings-modal {
    margin: var(--spacing-md);
    max-width: calc(100% - var(--spacing-lg));
  }

  .setting-item {
    flex-direction: column;
    align-items: flex-start;
  }

  .toggle-switch {
    margin-top: var(--spacing-sm);
  }

  .connection-section {
    flex-direction: column;
    align-items: flex-start;
  }

  .reconnect-btn {
    width: 100%;
    justify-content: center;
  }
}
</style>
