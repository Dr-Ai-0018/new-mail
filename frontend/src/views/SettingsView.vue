<script setup lang="ts">
import { ref, onMounted, defineAsyncComponent } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import * as usersApi from '@/api/users'
import type { UserSettings } from '@/api/users'

// 富文本签名编辑器懒加载（与 ComposeModal 共用 tiptap chunk）
const RichTextEditor = defineAsyncComponent(() => import('@/components/email/RichTextEditor.vue'))
const FilterRules = defineAsyncComponent(() => import('@/components/settings/FilterRules.vue'))

/** 从 HTML 签名派生纯文本兜底，存入 textSignature */
function htmlToPlain(html: string): string {
  const tmp = document.createElement('div')
  tmp.innerHTML = html
  return (tmp.textContent || '').replace(/ /g, ' ').trim()
}

const router = useRouter()
const auth = useAuthStore()

const loading = ref(true)
const settings = ref<UserSettings | null>(null)
const error = ref('')
const success = ref('')

const profileName = ref('')
const profileSaving = ref(false)
const profileMsg = ref('')

const oldPassword = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const pwSaving = ref(false)
const pwMsg = ref('')
const pwError = ref('')

const deletePassword = ref('')
const deleting = ref(false)
const deleteError = ref('')
const showDeleteConfirm = ref(false)

onMounted(async () => {
  profileName.value = auth.displayName
  try {
    settings.value = await usersApi.getSettings()
  } catch {
    error.value = 'Unable to load settings'
  } finally {
    loading.value = false
  }
})

function clearMessages() {
  success.value = ''
  error.value = ''
  profileMsg.value = ''
  pwMsg.value = ''
  pwError.value = ''
  deleteError.value = ''
}

async function saveProfile() {
  clearMessages()
  if (!profileName.value.trim()) return
  profileSaving.value = true
  try {
    const user = await usersApi.updateProfile(profileName.value.trim())
    auth.user = user
    profileMsg.value = 'Profile updated'
  } catch (e: unknown) {
    profileMsg.value = (e as { message?: string })?.message || 'Failed to update profile'
  } finally {
    profileSaving.value = false
  }
}

async function savePassword() {
  clearMessages()
  if (newPassword.value !== confirmPassword.value) {
    pwError.value = 'Passwords do not match'
    return
  }
  if (newPassword.value.length < 8) {
    pwError.value = 'Password must be at least 8 characters'
    return
  }
  pwSaving.value = true
  try {
    await usersApi.changePassword(oldPassword.value, newPassword.value)
    pwMsg.value = 'Password changed. You will be logged out...'
    oldPassword.value = ''
    newPassword.value = ''
    confirmPassword.value = ''
    setTimeout(async () => {
      await auth.logout()
      router.push('/login')
    }, 1500)
  } catch (e: unknown) {
    pwError.value = (e as { message?: string; detail?: string })?.message
      || (e as { detail?: string })?.detail
      || 'Failed to change password'
  } finally {
    pwSaving.value = false
  }
}

async function saveSettings() {
  clearMessages()
  if (!settings.value) return
  // 富文本签名派生纯文本兜底
  settings.value.textSignature = htmlToPlain(settings.value.htmlSignature || '')
  try {
    settings.value = await usersApi.updateSettings(settings.value)
    success.value = 'Settings saved'
  } catch {
    error.value = 'Failed to save settings'
  }
}

async function confirmDeleteAccount() {
  clearMessages()
  if (!deletePassword.value) {
    deleteError.value = 'Please enter your password'
    return
  }
  deleting.value = true
  try {
    await usersApi.deleteAccount(deletePassword.value)
    await auth.logout()
    router.push('/login')
  } catch (e: unknown) {
    deleteError.value = (e as { message?: string; detail?: string })?.message
      || (e as { detail?: string })?.detail
      || 'Failed to delete account'
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <div class="settings-view">
    <div class="sv-container">
      <h1 class="sv-title">Settings</h1>

      <div v-if="loading" class="sv-loading">Loading...</div>

      <template v-else>
        <!-- Profile -->
        <section class="sv-section">
          <h2 class="sv-h2">Profile</h2>
          <div class="sv-field">
            <label class="sv-label">Username</label>
            <input class="sv-input" :value="auth.user?.username" disabled />
          </div>
          <div class="sv-field">
            <label class="sv-label">Email</label>
            <input class="sv-input" :value="auth.user?.email" disabled />
          </div>
          <div class="sv-field">
            <label class="sv-label">Display Name</label>
            <input v-model="profileName" class="sv-input" maxlength="128" />
          </div>
          <div class="sv-actions">
            <button class="sv-btn sv-btn-primary" :disabled="profileSaving || !profileName.trim()" @click="saveProfile">
              {{ profileSaving ? 'Saving...' : 'Save Profile' }}
            </button>
            <span v-if="profileMsg" class="sv-msg sv-msg-ok">{{ profileMsg }}</span>
          </div>
        </section>

        <!-- Password -->
        <section class="sv-section">
          <h2 class="sv-h2">Change Password</h2>
          <div class="sv-field">
            <label class="sv-label">Current Password</label>
            <input v-model="oldPassword" type="password" class="sv-input" autocomplete="current-password" />
          </div>
          <div class="sv-field">
            <label class="sv-label">New Password</label>
            <input v-model="newPassword" type="password" class="sv-input" autocomplete="new-password" />
          </div>
          <div class="sv-field">
            <label class="sv-label">Confirm New Password</label>
            <input v-model="confirmPassword" type="password" class="sv-input" autocomplete="new-password" />
          </div>
          <div class="sv-actions">
            <button class="sv-btn sv-btn-primary" :disabled="pwSaving || !oldPassword || !newPassword || !confirmPassword" @click="savePassword">
              {{ pwSaving ? 'Changing...' : 'Change Password' }}
            </button>
            <span v-if="pwMsg" class="sv-msg sv-msg-ok">{{ pwMsg }}</span>
            <span v-if="pwError" class="sv-msg sv-msg-err">{{ pwError }}</span>
          </div>
        </section>

        <!-- Preferences -->
        <section v-if="settings" class="sv-section">
          <h2 class="sv-h2">Preferences</h2>
          <div class="sv-field">
            <label class="sv-label">Language</label>
            <select v-model="settings.language" class="sv-input">
              <option value="zh-CN">中文</option>
              <option value="en-US">English</option>
            </select>
          </div>
          <div class="sv-field">
            <label class="sv-label">Timezone</label>
            <select v-model="settings.timezone" class="sv-input">
              <option value="Asia/Shanghai">Asia/Shanghai (UTC+8)</option>
              <option value="Asia/Tokyo">Asia/Tokyo (UTC+9)</option>
              <option value="America/New_York">America/New_York (UTC-5)</option>
              <option value="America/Los_Angeles">America/Los_Angeles (UTC-8)</option>
              <option value="Europe/London">Europe/London (UTC+0)</option>
              <option value="Europe/Berlin">Europe/Berlin (UTC+1)</option>
            </select>
          </div>
          <div class="sv-field">
            <label class="sv-label">Emails per page</label>
            <select v-model.number="settings.emailsPerPage" class="sv-input">
              <option :value="10">10</option>
              <option :value="25">25</option>
              <option :value="50">50</option>
              <option :value="100">100</option>
            </select>
          </div>
          <div class="sv-field">
            <div class="sv-sig-head">
              <label class="sv-label">Email Signature</label>
              <label class="sv-sig-toggle">
                <input type="checkbox" v-model="settings.signatureEnabled" />
                <span>Append to new emails</span>
              </label>
            </div>
            <div class="sv-sig-editor" :class="{ disabled: !settings.signatureEnabled }">
              <RichTextEditor v-model="settings.htmlSignature" placeholder="Your signature..." />
            </div>
          </div>
          <div class="sv-actions">
            <button class="sv-btn sv-btn-primary" @click="saveSettings">Save Preferences</button>
            <span v-if="success" class="sv-msg sv-msg-ok">{{ success }}</span>
            <span v-if="error" class="sv-msg sv-msg-err">{{ error }}</span>
          </div>
        </section>

        <!-- Filter Rules -->
        <section class="sv-section">
          <FilterRules />
        </section>

        <!-- Danger Zone -->
        <section class="sv-section sv-danger-zone">
          <h2 class="sv-h2 sv-h2-danger">Danger Zone</h2>
          <p class="sv-desc">Permanently delete your account and all associated data. This action cannot be undone.</p>
          <div v-if="!showDeleteConfirm">
            <button class="sv-btn sv-btn-danger" @click="showDeleteConfirm = true">Delete Account</button>
          </div>
          <div v-else class="sv-delete-confirm">
            <div class="sv-field">
              <label class="sv-label">Enter your password to confirm</label>
              <input v-model="deletePassword" type="password" class="sv-input" autocomplete="current-password" />
            </div>
            <div class="sv-actions">
              <button class="sv-btn sv-btn-danger" :disabled="deleting || !deletePassword" @click="confirmDeleteAccount">
                {{ deleting ? 'Deleting...' : 'Confirm Delete' }}
              </button>
              <button class="sv-btn" @click="showDeleteConfirm = false; deletePassword = ''; deleteError = ''">Cancel</button>
              <span v-if="deleteError" class="sv-msg sv-msg-err">{{ deleteError }}</span>
            </div>
          </div>
        </section>
      </template>
    </div>
  </div>
</template>

<style scoped>
.settings-view {
  width: 100%;
  height: 100%;
  overflow-y: auto;
  background: var(--c-bg);
  position: relative;
}
.settings-view::after {
  content: '';
  position: absolute;
  inset: 0;
  background: var(--c-gradient);
  pointer-events: none;
}

.sv-container {
  max-width: 560px;
  margin: 0 auto;
  padding: 40px 44px 100px;
  position: relative;
  z-index: 1;
}

.sv-title {
  font-size: 24px;
  font-weight: 680;
  color: var(--c-t0);
  letter-spacing: -0.4px;
  margin-bottom: 32px;
}

.sv-loading {
  color: var(--c-t3);
  font-size: 13px;
  padding: 40px 0;
  text-align: center;
}

.sv-section {
  margin-bottom: 32px;
  padding: 20px 24px;
  background: var(--c-bg2);
  border: 1px solid var(--c-border);
  border-radius: 12px;
}

.sv-h2 {
  font-size: 15px;
  font-weight: 600;
  color: var(--c-t0);
  margin-bottom: 18px;
  letter-spacing: -0.2px;
}
.sv-h2-danger {
  color: var(--c-danger);
}

.sv-field {
  margin-bottom: 14px;
}
.sv-label {
  display: block;
  font-size: 12px;
  font-weight: 500;
  color: var(--c-t2);
  margin-bottom: 5px;
}
.sv-input {
  width: 100%;
  height: 36px;
  padding: 0 12px;
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: var(--c-input);
  color: var(--c-t0);
  font-size: 13px;
  font-family: var(--font);
  transition: border-color 0.15s, box-shadow 0.15s;
  box-sizing: border-box;
}
.sv-input:focus {
  outline: none;
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px rgba(91, 91, 214, 0.1);
}
.sv-input:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.sv-input option {
  background: var(--c-bg2);
  color: var(--c-t0);
}

.sv-textarea {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: var(--c-input);
  color: var(--c-t0);
  font-size: 13px;
  font-family: var(--font);
  resize: vertical;
  min-height: 60px;
  box-sizing: border-box;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.sv-textarea:focus {
  outline: none;
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px rgba(91, 91, 214, 0.1);
}

.sv-sig-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}
.sv-sig-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--c-t2);
  cursor: pointer;
  user-select: none;
}
.sv-sig-toggle input {
  width: 14px;
  height: 14px;
  accent-color: var(--c-primary);
  cursor: pointer;
}
.sv-sig-editor {
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: var(--c-input);
  padding: 0 10px;
  min-height: 120px;
  transition: border-color 0.15s, opacity 0.15s;
}
.sv-sig-editor:focus-within {
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px rgba(91, 91, 214, 0.1);
}
.sv-sig-editor.disabled {
  opacity: 0.5;
  pointer-events: none;
}

.sv-actions {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 4px;
}

.sv-btn {
  height: 32px;
  padding: 0 16px;
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: var(--c-bg2);
  color: var(--c-t2);
  font-size: 12.5px;
  font-weight: 520;
  font-family: var(--font);
  cursor: pointer;
  transition: all 0.12s var(--ease);
}
.sv-btn:hover {
  border-color: var(--c-border2);
  color: var(--c-t0);
}
.sv-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.sv-btn-primary {
  background: var(--c-gradient2);
  color: #fff;
  border-color: transparent;
}
.sv-btn-primary:hover {
  filter: brightness(1.1);
  color: #fff;
}
.sv-btn-danger {
  background: var(--c-danger);
  color: #fff;
  border-color: transparent;
}
.sv-btn-danger:hover {
  filter: brightness(1.1);
  color: #fff;
}

.sv-msg {
  font-size: 12px;
  font-weight: 480;
}
.sv-msg-ok {
  color: #10b981;
}
.sv-msg-err {
  color: var(--c-danger);
}

.sv-danger-zone {
  border-color: rgba(229, 72, 77, 0.2);
}
.sv-desc {
  font-size: 12.5px;
  color: var(--c-t3);
  margin-bottom: 14px;
  line-height: 1.5;
}
.sv-delete-confirm {
  padding-top: 8px;
}

:global([data-nav='dock']) .settings-view {
  padding-bottom: 70px;
}
</style>
