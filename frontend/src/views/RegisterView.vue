<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { getPublicConfig } from '@/api/config'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()

const username = ref('')
const displayName = ref('')
const password = ref('')
const confirmPassword = ref('')
const error = ref('')
const mailDomain = ref('example.com')

onMounted(async () => {
  try {
    const config = await getPublicConfig()
    mailDomain.value = config.mail_domain
  } catch {
    // Keep the anonymous fallback so registration remains usable during transient config failures.
  }
})

async function handleRegister() {
  error.value = ''

  if (password.value !== confirmPassword.value) {
    error.value = '两次密码不一致'
    return
  }

  if (password.value.length < 8) {
    error.value = '密码至少 8 个字符'
    return
  }

  try {
    await auth.register(username.value, password.value, displayName.value)
    router.push('/mail/inbox')
  } catch (e: unknown) {
    const err = e as { message?: string; detail?: string }
    error.value = err.detail ?? err.message ?? '注册失败'
  }
}
</script>

<template>
  <div class="auth-page">
    <div class="auth-card">
      <div class="auth-logo">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"/>
          <polyline points="22,6 12,13 2,6"/>
        </svg>
      </div>
      <h1 class="auth-title">Create account</h1>
      <p class="auth-subtitle">Get your @{{ mailDomain }} email address</p>

      <form @submit.prevent="handleRegister" class="auth-form">
        <div class="field">
          <label class="field-label">Username</label>
          <input
            v-model="username"
            type="text"
            class="field-input"
            placeholder="Letters, numbers, - or _"
            autocomplete="username"
            pattern="^[a-zA-Z0-9_-]+$"
            minlength="3"
            maxlength="32"
            required
          />
          <span class="field-hint">{{ username || 'username' }}@{{ mailDomain }}</span>
        </div>
        <div class="field">
          <label class="field-label">Display name</label>
          <input
            v-model="displayName"
            type="text"
            class="field-input"
            placeholder="Your name"
            maxlength="128"
            required
          />
        </div>
        <div class="field">
          <label class="field-label">Password</label>
          <input
            v-model="password"
            type="password"
            class="field-input"
            placeholder="At least 8 characters"
            autocomplete="new-password"
            minlength="8"
            required
          />
        </div>
        <div class="field">
          <label class="field-label">Confirm password</label>
          <input
            v-model="confirmPassword"
            type="password"
            class="field-input"
            placeholder="Type password again"
            autocomplete="new-password"
            required
          />
        </div>

        <div v-if="error" class="auth-error">{{ error }}</div>

        <button type="submit" class="auth-btn" :disabled="auth.loading">
          <template v-if="auth.loading">Creating account...</template>
          <template v-else>Create account</template>
        </button>
      </form>

      <p class="auth-footer">
        Already have an account?
        <RouterLink to="/login" class="auth-link">Sign in</RouterLink>
      </p>
    </div>
  </div>
</template>

<style scoped>
.auth-page {
  width: 100%;
  height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--c-bg);
  padding: 20px;
}

.auth-card {
  width: 100%;
  max-width: 380px;
  background: var(--c-bg2);
  border: 1px solid var(--c-border);
  border-radius: 16px;
  padding: 40px 36px;
  box-shadow: var(--c-card-shadow2);
  animation: slideUp 0.4s var(--ease);
}

.auth-logo {
  width: 48px;
  height: 48px;
  border-radius: 14px;
  background: var(--c-gradient2);
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0 auto 24px;
  box-shadow: 0 4px 14px rgba(91, 91, 214, 0.2);
}
.auth-logo svg {
  width: 22px;
  height: 22px;
  color: #fff;
}

.auth-title {
  font-size: 22px;
  font-weight: 680;
  color: var(--c-t0);
  text-align: center;
  letter-spacing: -0.3px;
  margin-bottom: 6px;
}

.auth-subtitle {
  font-size: 13px;
  color: var(--c-t3);
  text-align: center;
  margin-bottom: 28px;
}

.auth-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.field-label {
  font-size: 12.5px;
  font-weight: 500;
  color: var(--c-t2);
}
.field-input {
  height: 40px;
  padding: 0 14px;
  background: var(--c-input);
  border: 1px solid var(--c-border);
  border-radius: 9px;
  color: var(--c-t0);
  font-size: 13.5px;
  font-family: var(--font);
  outline: none;
  transition: border-color 0.2s, box-shadow 0.2s;
}
.field-input::placeholder {
  color: var(--c-t4);
}
.field-input:focus {
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px var(--c-primary-ring);
}
.field-hint {
  font-size: 11px;
  color: var(--c-t3);
  font-family: var(--mono);
}

.auth-error {
  font-size: 12.5px;
  color: var(--c-danger);
  text-align: center;
  padding: 8px 12px;
  background: rgba(229, 72, 77, 0.06);
  border-radius: 8px;
  border: 1px solid rgba(229, 72, 77, 0.12);
}

.auth-btn {
  height: 40px;
  border: none;
  border-radius: 9px;
  background: var(--c-gradient2);
  color: #fff;
  font-size: 14px;
  font-weight: 560;
  font-family: var(--font);
  cursor: pointer;
  transition: filter 0.12s, transform 0.1s, box-shadow 0.2s;
  box-shadow: 0 2px 8px rgba(91, 91, 214, 0.2);
  margin-top: 4px;
}
.auth-btn:hover {
  filter: brightness(1.1);
  box-shadow: 0 4px 16px rgba(91, 91, 214, 0.3);
  transform: translateY(-1px);
}
.auth-btn:active {
  transform: translateY(0) scale(0.98);
}
.auth-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
}

.auth-footer {
  font-size: 12.5px;
  color: var(--c-t3);
  text-align: center;
  margin-top: 24px;
}
.auth-link {
  color: var(--c-primary-text);
  text-decoration: none;
  font-weight: 520;
  transition: opacity 0.1s;
}
.auth-link:hover {
  opacity: 0.8;
}
</style>
