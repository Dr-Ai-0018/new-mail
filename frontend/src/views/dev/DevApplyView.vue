<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import * as devApi from '@/api/developer'
import type { DeveloperApplication } from '@/api/developer'

const router = useRouter()

const loading = ref(true)
const application = ref<DeveloperApplication | null>(null)
const reason = ref('')
const requestedQuota = ref(10)
const agreed = ref(false)
const submitting = ref(false)
const error = ref('')

/** 已是活跃开发者(tokens 端点 200)则直接进控制台 */
async function redirectIfDeveloper(): Promise<boolean> {
  try {
    await devApi.listTokens()
    router.replace('/dev')
    return true
  } catch {
    return false
  }
}

onMounted(async () => {
  if (await redirectIfDeveloper()) return
  try {
    application.value = await devApi.getMyApplication()
  } catch {
    application.value = null
  } finally {
    loading.value = false
  }
})

async function submit() {
  error.value = ''
  if (!reason.value.trim()) {
    error.value = '请填写申请用途'
    return
  }
  if (!agreed.value) {
    error.value = '请先勾选同意服务条款'
    return
  }
  submitting.value = true
  try {
    application.value = await devApi.applyDeveloper({
      reason: reason.value.trim(),
      requestedQuota: requestedQuota.value,
    })
  } catch (e: unknown) {
    const err = e as { message?: string; detail?: string }
    error.value = err.message ?? err.detail ?? '提交失败,请稍后重试'
  } finally {
    submitting.value = false
  }
}

function showForm() {
  return !application.value || application.value.status === 'rejected'
}
</script>

<template>
  <div class="apply-page">
    <div class="apply-card">
      <h1 class="apply-title">申请开发者账户</h1>
      <p class="apply-sub">
        开发者账户可创建独立子邮箱,并通过 API Token 程序化收发邮件、批量自动化。
        申请由管理员人工审批,实际配额以审批结果为准。
      </p>

      <div v-if="loading" class="apply-loading">加载中…</div>

      <!-- 待审批 -->
      <div v-else-if="application?.status === 'pending'" class="apply-status pending">
        <div class="status-badge">⏳ 审批中</div>
        <p>你的申请已提交({{ new Date(application.createdAt).toLocaleString() }}),等待管理员审批。</p>
        <p class="status-detail">期望配额:{{ application.requestedQuota }} 个邮箱</p>
      </div>

      <!-- 已通过(但 tokens 403 → 身份被暂停) -->
      <div v-else-if="application?.status === 'approved'" class="apply-status approved">
        <div class="status-badge ok">✓ 已通过</div>
        <p>你的开发者申请已通过,但当前身份不可用(可能已被管理员暂停)。请联系管理员。</p>
      </div>

      <!-- 表单(首次申请或被驳回后重新申请) -->
      <template v-if="!loading && showForm()">
        <div v-if="application?.status === 'rejected'" class="apply-status rejected">
          <div class="status-badge no">✕ 上次申请被驳回</div>
          <p class="status-detail">理由:{{ application.reviewNote || '(未填写)' }}</p>
        </div>

        <label class="apply-label">申请用途 <span class="req">*</span></label>
        <textarea
          v-model="reason"
          class="apply-textarea"
          rows="4"
          placeholder="说明你打算用 API 做什么,例如:为自营电商系统收发订单通知邮件…"
        />

        <label class="apply-label">期望邮箱数</label>
        <input v-model.number="requestedQuota" type="number" min="1" max="1000" class="apply-input" />
        <p class="apply-hint">默认 10 个。实际下发数量由管理员审批决定。</p>

        <label class="apply-agree">
          <input v-model="agreed" type="checkbox" />
          <span>我已阅读并同意服务条款:不用于垃圾邮件、钓鱼或任何滥用行为;违规将被停用账户。</span>
        </label>

        <div v-if="error" class="apply-error">{{ error }}</div>

        <button class="apply-submit" :disabled="submitting" @click="submit">
          {{ submitting ? '提交中…' : '提交申请' }}
        </button>
      </template>

      <router-link to="/mail/inbox" class="apply-back">← 返回邮箱</router-link>
    </div>
  </div>
</template>

<style scoped>
.apply-page {
  flex: 1;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 48px 20px;
  overflow-y: auto;
}
.apply-card {
  width: 560px;
  max-width: 100%;
  background: var(--c-bg2);
  border: 1px solid var(--c-border);
  border-radius: 14px;
  padding: 28px 32px 24px;
}
.apply-title {
  font-size: 19px;
  font-weight: 640;
  color: var(--c-t0);
  letter-spacing: -0.3px;
}
.apply-sub {
  margin-top: 8px;
  font-size: 12.5px;
  line-height: 1.65;
  color: var(--c-t2);
}
.apply-loading {
  padding: 32px 0;
  text-align: center;
  color: var(--c-t3);
  font-size: 13px;
}
.apply-status {
  margin-top: 18px;
  padding: 14px 16px;
  border-radius: 10px;
  border: 1px solid var(--c-border);
  background: var(--c-bg3);
  font-size: 12.5px;
  color: var(--c-t1);
  line-height: 1.6;
}
.status-badge {
  display: inline-block;
  font-size: 12px;
  font-weight: 600;
  margin-bottom: 6px;
  color: var(--c-t1);
}
.status-badge.ok { color: var(--c-success, #2e9e5b); }
.status-badge.no { color: var(--c-danger, #e5484d); }
.status-detail { color: var(--c-t3); margin-top: 4px; }

.apply-label {
  display: block;
  margin: 18px 0 6px;
  font-size: 12.5px;
  font-weight: 560;
  color: var(--c-t1);
}
.req { color: var(--c-danger, #e5484d); }
.apply-textarea,
.apply-input {
  width: 100%;
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: var(--c-input, var(--c-bg3));
  color: var(--c-t0);
  font-size: 13px;
  font-family: var(--font);
  padding: 9px 12px;
  box-sizing: border-box;
  transition: border-color 0.15s;
}
.apply-textarea:focus,
.apply-input:focus {
  outline: none;
  border-color: var(--c-primary);
}
.apply-input { height: 36px; width: 140px; }
.apply-hint {
  margin-top: 5px;
  font-size: 11.5px;
  color: var(--c-t3);
}
.apply-agree {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  margin-top: 18px;
  font-size: 12px;
  color: var(--c-t2);
  line-height: 1.55;
  cursor: pointer;
}
.apply-agree input { margin-top: 2px; }
.apply-error {
  margin-top: 12px;
  padding: 8px 12px;
  font-size: 12px;
  color: var(--c-danger, #e5484d);
  background: rgba(229, 72, 77, 0.06);
  border: 1px solid rgba(229, 72, 77, 0.12);
  border-radius: 7px;
}
.apply-submit {
  margin-top: 16px;
  height: 36px;
  padding: 0 24px;
  border: none;
  border-radius: 8px;
  background: var(--c-gradient2, var(--c-primary));
  color: #fff;
  font-size: 13px;
  font-weight: 560;
  font-family: var(--font);
  cursor: pointer;
  transition: filter 0.12s;
}
.apply-submit:hover { filter: brightness(1.08); }
.apply-submit:disabled { opacity: 0.6; cursor: not-allowed; }
.apply-back {
  display: inline-block;
  margin-top: 20px;
  font-size: 12px;
  color: var(--c-t3);
  text-decoration: none;
}
.apply-back:hover { color: var(--c-t1); }
</style>
