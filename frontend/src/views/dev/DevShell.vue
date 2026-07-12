<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import * as devApi from '@/api/developer'
import './dev-common.css'

const router = useRouter()
const checking = ref(true)

const NAV = [
  { to: '/dev', label: 'Overview', exact: true },
  { to: '/dev/mailboxes', label: 'Mailboxes' },
  { to: '/dev/tokens', label: 'Tokens' },
  { to: '/dev/logs', label: 'Logs' },
  { to: '/dev/docs', label: 'Docs' },
]

onMounted(async () => {
  // 守卫:非活跃开发者(403)一律送去申请页
  try {
    await devApi.listTokens()
    checking.value = false
  } catch (e: unknown) {
    if ((e as { status?: number }).status === 403) {
      router.replace('/dev/apply')
    } else {
      checking.value = false
    }
  }
})
</script>

<template>
  <div class="dev-shell">
    <aside class="dev-nav">
      <div class="dev-nav-head">
        <router-link to="/mail/inbox" class="dev-back">← Mail</router-link>
        <h1>Developer</h1>
      </div>
      <router-link
        v-for="item in NAV"
        :key="item.to"
        :to="item.to"
        class="dev-nav-item"
        :class="{ active: item.exact ? $route.path === item.to : $route.path.startsWith(item.to) }"
      >
        {{ item.label }}
      </router-link>
    </aside>
    <main class="dev-main">
      <div v-if="checking" class="dev-checking">Checking developer access…</div>
      <router-view v-else />
    </main>
  </div>
</template>

<style scoped>
.dev-shell {
  flex: 1;
  display: flex;
  overflow: hidden;
  background: var(--c-bg1, var(--c-bg2));
}
.dev-nav {
  width: 180px;
  flex-shrink: 0;
  border-right: 1px solid var(--c-border);
  padding: 20px 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.dev-nav-head {
  padding: 0 10px 14px;
}
.dev-nav-head h1 {
  font-size: 15px;
  font-weight: 640;
  color: var(--c-t0);
  letter-spacing: -0.2px;
  margin-top: 6px;
}
.dev-back {
  font-size: 11px;
  color: var(--c-t3);
  text-decoration: none;
}
.dev-back:hover { color: var(--c-t1); }
.dev-nav-item {
  padding: 7px 10px;
  border-radius: 7px;
  font-size: 12.5px;
  color: var(--c-t2);
  text-decoration: none;
  transition: background 0.08s, color 0.08s;
}
.dev-nav-item:hover { background: var(--c-hover); color: var(--c-t0); }
.dev-nav-item.active {
  background: var(--c-primary-soft, var(--c-hover));
  color: var(--c-primary-text, var(--c-t0));
  font-weight: 560;
}
.dev-main {
  flex: 1;
  overflow-y: auto;
  padding: 28px 36px 48px;
}
.dev-checking {
  padding: 48px 0;
  text-align: center;
  color: var(--c-t3);
  font-size: 13px;
}
</style>
