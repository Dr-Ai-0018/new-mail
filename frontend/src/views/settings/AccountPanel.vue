<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useAuthStore } from '@/stores/auth'
import { useToast } from '@/composables/useToast'
import * as usersApi from '@/api/users'

const { t } = useI18n()
const router = useRouter()
const auth = useAuthStore()
const toast = useToast()

const profileName = ref('')
const profileSaving = ref(false)

const oldPassword = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const pwSaving = ref(false)
const pwError = ref('')

const deletePassword = ref('')
const deleting = ref(false)
const deleteError = ref('')
const showDeleteConfirm = ref(false)

onMounted(() => {
  profileName.value = auth.displayName
})

async function saveProfile() {
  if (!profileName.value.trim()) return
  profileSaving.value = true
  try {
    const user = await usersApi.updateProfile(profileName.value.trim())
    auth.user = user
    toast.success(t('toast.profileUpdated'))
  } catch (e: unknown) {
    toast.error((e as { message?: string })?.message || t('settings.account.profileUpdateFailed'))
  } finally {
    profileSaving.value = false
  }
}

async function savePassword() {
  pwError.value = ''
  if (newPassword.value !== confirmPassword.value) {
    pwError.value = t('settings.account.passwordMismatch')
    return
  }
  if (newPassword.value.length < 8) {
    pwError.value = t('settings.account.passwordTooShort')
    return
  }
  pwSaving.value = true
  try {
    await usersApi.changePassword(oldPassword.value, newPassword.value)
    toast.success(t('toast.passwordChanged'))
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
      || t('settings.account.passwordChangeFailed')
  } finally {
    pwSaving.value = false
  }
}

async function confirmDeleteAccount() {
  deleteError.value = ''
  if (!deletePassword.value) {
    deleteError.value = t('settings.account.pleaseEnterPassword')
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
      || t('settings.account.deleteFailed')
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <div class="s-panel">
    <header class="s-panel-head">
      <h1 class="s-panel-title">{{ t('settings.account.title') }}</h1>
      <p class="s-panel-desc">{{ t('settings.account.description') }}</p>
    </header>

    <section class="s-card">
      <div class="s-card-head">
        <h2 class="s-card-title">{{ t('settings.account.profile') }}</h2>
      </div>
      <div class="s-field">
        <label class="s-label">{{ t('settings.account.username') }}</label>
        <input class="s-input" :value="auth.user?.username" disabled />
      </div>
      <div class="s-field">
        <label class="s-label">{{ t('settings.account.email') }}</label>
        <input class="s-input" :value="auth.user?.email" disabled />
      </div>
      <div class="s-field">
        <label class="s-label">{{ t('settings.account.displayName') }}</label>
        <input v-model="profileName" class="s-input" maxlength="128" />
      </div>
      <div class="s-actions">
        <button class="s-btn s-btn-primary"
          :disabled="profileSaving || !profileName.trim()"
          @click="saveProfile">
          {{ profileSaving ? t('common.saving') : t('settings.account.saveProfile') }}
        </button>
      </div>
    </section>

    <section class="s-card">
      <div class="s-card-head">
        <h2 class="s-card-title">{{ t('settings.account.changePassword') }}</h2>
      </div>
      <div class="s-field">
        <label class="s-label">{{ t('settings.account.currentPassword') }}</label>
        <input v-model="oldPassword" type="password" class="s-input" autocomplete="current-password" />
      </div>
      <div class="s-field">
        <label class="s-label">{{ t('settings.account.newPassword') }}</label>
        <input v-model="newPassword" type="password" class="s-input" autocomplete="new-password" />
      </div>
      <div class="s-field">
        <label class="s-label">{{ t('settings.account.confirmNewPassword') }}</label>
        <input v-model="confirmPassword" type="password" class="s-input" autocomplete="new-password" />
      </div>
      <div class="s-actions">
        <button class="s-btn s-btn-primary"
          :disabled="pwSaving || !oldPassword || !newPassword || !confirmPassword"
          @click="savePassword">
          {{ pwSaving ? t('settings.account.changingPassword') : t('settings.account.changePassword') }}
        </button>
        <span v-if="pwError" class="s-msg s-msg-err">{{ pwError }}</span>
      </div>
    </section>

    <section class="s-card">
      <div class="s-card-head">
        <h2 class="s-card-title">{{ t('settings.account.developer') }}</h2>
      </div>
      <p class="s-panel-desc">{{ t('settings.account.developerDescription') }}</p>
      <div class="s-actions">
        <button class="s-btn" @click="router.push('/dev/apply')">
          {{ t('settings.account.developerCta') }}
        </button>
      </div>
    </section>

    <section class="s-card s-card-danger">
      <div class="s-card-head">
        <h2 class="s-card-title s-title-danger">{{ t('settings.account.dangerZone') }}</h2>
      </div>
      <p class="s-panel-desc">{{ t('settings.account.dangerDescription') }}</p>
      <div v-if="!showDeleteConfirm" class="s-actions">
        <button class="s-btn s-btn-danger" @click="showDeleteConfirm = true">
          {{ t('settings.account.deleteAccount') }}
        </button>
      </div>
      <div v-else>
        <div class="s-field">
          <label class="s-label">{{ t('settings.account.enterPasswordToConfirm') }}</label>
          <input v-model="deletePassword" type="password" class="s-input" autocomplete="current-password" />
        </div>
        <div class="s-actions">
          <button class="s-btn s-btn-danger"
            :disabled="deleting || !deletePassword"
            @click="confirmDeleteAccount">
            {{ deleting ? t('settings.account.deleting') : t('settings.account.confirmDelete') }}
          </button>
          <button class="s-btn"
            @click="showDeleteConfirm = false; deletePassword = ''; deleteError = ''">
            {{ t('common.cancel') }}
          </button>
          <span v-if="deleteError" class="s-msg s-msg-err">{{ deleteError }}</span>
        </div>
      </div>
    </section>
  </div>
</template>
