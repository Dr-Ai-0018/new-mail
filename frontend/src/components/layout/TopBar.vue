<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import { useRouter } from 'vue-router'
import { useAppearancePrefs } from '@/composables/useAppearancePrefs'

const { t } = useI18n()
const ui = useUiStore()
const auth = useAuthStore()
const router = useRouter()
const { toggleTheme, toggleNavMode } = useAppearancePrefs()
const profileRef = ref<HTMLElement | null>(null)
const loggingOut = ref(false)

async function handleLogout() {
  if (loggingOut.value) return
  loggingOut.value = true
  ui.profileDropdownOpen = false
  try {
    await auth.logout()
    await router.push('/login')
  } finally {
    loggingOut.value = false
  }
}

function handleClickOutside(e: MouseEvent) {
  if (
    ui.profileDropdownOpen &&
    profileRef.value &&
    !profileRef.value.contains(e.target as Node)
  ) {
    ui.profileDropdownOpen = false
  }
}

onMounted(() => document.addEventListener('click', handleClickOutside))
onUnmounted(() => document.removeEventListener('click', handleClickOutside))
</script>

<template>
  <div class="top-ctrl">
    <button class="tc-btn" :title="t('profile.switchNav')" @click="toggleNavMode()">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
        <rect x="3" y="3" width="7" height="7" /><rect x="14" y="3" width="7" height="7" />
        <rect x="3" y="14" width="7" height="7" /><rect x="14" y="14" width="7" height="7" />
      </svg>
    </button>
    <button class="tc-btn" :title="t('profile.toggleTheme')" @click="toggleTheme()">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
        <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
      </svg>
    </button>
    <div ref="profileRef" class="profile-wrap">
      <div class="tc-avatar" @click.stop="ui.toggleProfileDropdown()">
        {{ auth.initials }}
      </div>
      <Transition name="drop">
        <div v-if="ui.profileDropdownOpen" class="profile-drop">
          <div class="profile-header">
            <div class="profile-name">{{ auth.displayName }}</div>
            <div class="profile-email">{{ auth.userEmail }}</div>
          </div>
          <div class="profile-item" @click="ui.profileDropdownOpen = false; router.push('/settings/account')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" /><circle cx="12" cy="7" r="4" />
            </svg>
            {{ t('profile.account') }}
          </div>
          <div class="profile-item" @click="ui.profileDropdownOpen = false; router.push('/settings')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <circle cx="12" cy="12" r="3" />
              <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33" />
            </svg>
            {{ t('profile.settings') }}
          </div>
          <div v-if="auth.user?.is_admin" class="profile-item" @click="ui.profileDropdownOpen = false; router.push('/admin')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
            </svg>
            {{ t('profile.admin') }}
          </div>
          <div class="profile-item danger" @click="handleLogout">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
              <polyline points="16 17 21 12 16 7" /><line x1="21" y1="12" x2="9" y2="12" />
            </svg>
            {{ loggingOut ? t('profile.signingOut') : t('profile.signOut') }}
          </div>
        </div>
      </Transition>
    </div>
  </div>
</template>

<style scoped>
.top-ctrl {
  position: fixed;
  top: 10px;
  right: 14px;
  display: flex;
  gap: 5px;
  z-index: var(--z-chrome, 100);
}

.tc-btn {
  width: 28px;
  height: 28px;
  border-radius: 7px;
  border: none;
  background: transparent;
  color: var(--c-t3);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: color 0.12s, background 0.12s;
}
.tc-btn:hover {
  color: var(--c-t0);
  background: var(--c-hover);
}
.tc-btn:active {
  transform: scale(0.92);
}
.tc-btn svg {
  width: 14px;
  height: 14px;
}

.profile-wrap {
  position: relative;
}

.tc-avatar {
  width: 26px;
  height: 26px;
  border-radius: var(--r-round, 999px);
  border: none;
  background: var(--c-gradient3);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 10px;
  font-weight: 600;
  color: var(--c-primary-text);
  transition: transform 0.15s var(--spring), opacity 0.12s;
  user-select: none;
  opacity: 0.7;
}
.tc-avatar:hover {
  transform: scale(1.1);
  opacity: 1;
}

.profile-drop {
  position: absolute;
  top: calc(100% + 6px);
  right: 0;
  width: 220px;
  background: var(--c-bg2);
  border: 1px solid var(--c-border2);
  border-radius: 12px;
  box-shadow: var(--c-float-shadow);
  padding: 6px;
  z-index: 60;
}

.drop-enter-active {
  animation: dropIn 0.18s var(--spring);
}
.drop-leave-active {
  animation: dropIn 0.12s var(--ease) reverse;
}
@keyframes dropIn {
  from { opacity: 0; transform: translateY(-6px) scale(0.96); }
}

.profile-header {
  padding: 10px 10px 8px;
  border-bottom: 1px solid var(--c-border);
  margin-bottom: 4px;
}
.profile-name {
  font-size: 13px;
  font-weight: 580;
  color: var(--c-t0);
}
.profile-email {
  font-size: 11.5px;
  color: var(--c-t3);
  margin-top: 1px;
}

.profile-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 10px;
  border-radius: 7px;
  cursor: pointer;
  font-size: 12.5px;
  color: var(--c-t1);
  transition: background 0.08s, color 0.08s;
}
.profile-item:hover {
  background: var(--c-hover);
  color: var(--c-t0);
}
.profile-item svg {
  width: 14px;
  height: 14px;
  color: var(--c-t3);
}
.profile-item.danger {
  color: var(--c-danger);
}
.profile-item.danger svg {
  color: var(--c-danger);
}
</style>
