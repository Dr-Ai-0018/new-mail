<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'

interface NavItem {
  key: string
  route: string
  hue: number
  danger?: boolean
  icon: string
}

const { t } = useI18n()

const CATEGORIES: NavItem[] = [
  { key: 'account',       route: '/settings/account',       hue: 265, icon: 'M12 2a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM4 22c0-4.4 3.6-8 8-8s8 3.6 8 8' },
  { key: 'appearance',    route: '/settings/appearance',    hue: 300, icon: 'M12 2v20M2 12h20M4.9 4.9l14.2 14.2M19.1 4.9L4.9 19.1' },
  { key: 'mailbox',       route: '/settings/mailbox',       hue: 195, icon: 'M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2zM22 6l-10 7L2 6' },
  { key: 'composition',   route: '/settings/composition',   hue: 165, icon: 'M12 20h9M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z' },
  { key: 'notifications', route: '/settings/notifications', hue: 30,  icon: 'M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.94 1.94 0 0 0 3.4 0' },
  { key: 'filters',       route: '/settings/filters',       hue: 145, icon: 'M22 3H2l8 9.46V19l4 2v-8.54L22 3z' },
  { key: 'language',      route: '/settings/language',      hue: 220, icon: 'M2 12a10 10 0 1 0 20 0 10 10 0 0 0-20 0zM2 12h20M12 2a15.3 15.3 0 0 1 0 20M12 2a15.3 15.3 0 0 0 0 20' },
  { key: 'privacy',       route: '/settings/privacy',       hue: 260, icon: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z' },
  { key: 'sessions',      route: '/settings/sessions',      hue: 210, icon: 'M2 4h20v12H2zM8 20h8M12 16v4' },
]

const route = useRoute()
const router = useRouter()

const currentKey = computed(() => {
  const path = route.path
  const match = CATEGORIES.find((c) => path.startsWith(c.route))
  return match?.key || 'account'
})

function go(item: NavItem) {
  if (route.path !== item.route) router.push(item.route)
}
</script>

<template>
  <div class="settings-view">
    <div class="sv-shell">
      <aside class="sv-nav">
        <div class="sv-nav-head">
          <button class="sv-back" @click="router.push('/mail/inbox')" :title="t('settings.backToMail')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <line x1="19" y1="12" x2="5" y2="12" />
              <polyline points="12 19 5 12 12 5" />
            </svg>
            <span>{{ t('settings.backToMail') }}</span>
          </button>
          <h1 class="sv-nav-title">{{ t('settings.title') }}</h1>
        </div>
        <nav class="sv-nav-list">
          <button
            v-for="item in CATEGORIES"
            :key="item.key"
            class="sv-nav-item"
            :class="{ active: currentKey === item.key }"
            :style="{
              '--nav-hue': item.hue,
              '--nav-accent': `hsl(${item.hue}, 62%, 55%)`,
              '--nav-soft': `hsla(${item.hue}, 62%, 55%, 0.12)`,
            }"
            @click="go(item)"
          >
            <span class="sv-nav-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <path :d="item.icon" />
              </svg>
            </span>
            <span class="sv-nav-label">{{ t(`settings.nav.${item.key}`) }}</span>
          </button>
        </nav>
      </aside>

      <main class="sv-main">
        <RouterView />
      </main>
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
  z-index: 0;
}

.sv-shell {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: 240px 1fr;
  gap: 40px;
  max-width: 1180px;
  margin: 0 auto;
  padding: 40px 32px 80px;
  min-height: 100%;
}

/* ══════════ LEFT NAV ══════════ */
.sv-nav {
  position: sticky;
  top: 40px;
  align-self: start;
  display: flex;
  flex-direction: column;
  gap: 18px;
}
.sv-nav-head {
  padding: 0 8px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.sv-nav-title {
  font-size: 22px;
  font-weight: 680;
  color: var(--c-t0);
  letter-spacing: -0.4px;
  margin: 0;
}
.sv-back {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  align-self: flex-start;
  padding: 4px 8px 4px 4px;
  margin-left: -4px;
  background: transparent;
  border: none;
  border-radius: 6px;
  color: var(--c-t3);
  font-family: var(--font);
  font-size: 12px;
  font-weight: 480;
  cursor: pointer;
  transition: background 0.15s, color 0.15s;
}
.sv-back:hover {
  background: var(--c-bg2);
  color: var(--c-t1);
}
.sv-back svg {
  width: 14px;
  height: 14px;
}

.sv-nav-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.sv-nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 9px 12px;
  background: transparent;
  border: none;
  border-radius: 8px;
  cursor: pointer;
  font-family: var(--font);
  font-size: 13px;
  font-weight: 480;
  color: var(--c-t2);
  text-align: left;
  transition: background 0.15s, color 0.15s;
  position: relative;
}
.sv-nav-item:hover {
  background: var(--nav-soft);
  color: var(--c-t0);
}
.sv-nav-item.active {
  background: var(--nav-soft);
  color: var(--nav-accent);
  font-weight: 580;
}
.sv-nav-item.active::before {
  content: '';
  position: absolute;
  left: 0;
  top: 8px;
  bottom: 8px;
  width: 3px;
  border-radius: 0 3px 3px 0;
  background: var(--nav-accent);
}
.sv-nav-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  flex-shrink: 0;
}
.sv-nav-icon svg { width: 18px; height: 18px; }
.sv-nav-label { flex: 1; }

/* ══════════ MAIN CONTENT ══════════ */
.sv-main {
  min-width: 0;
  max-width: 760px;
}

/* ══════════ RESPONSIVE ══════════ */
@media (max-width: 900px) {
  .sv-shell {
    grid-template-columns: 1fr;
    gap: 24px;
    padding: 24px 16px 60px;
  }
  .sv-nav {
    position: static;
    flex-direction: row;
    overflow-x: auto;
    gap: 0;
    padding-bottom: 8px;
    border-bottom: 1px solid var(--c-border);
  }
  .sv-nav-head { display: none; }
  .sv-nav-list {
    flex-direction: row;
    flex-shrink: 0;
  }
  .sv-nav-item {
    flex-shrink: 0;
    padding: 8px 12px;
  }
  .sv-nav-item.active::before {
    left: 8px;
    right: 8px;
    top: auto;
    bottom: 0;
    width: auto;
    height: 2px;
    border-radius: 2px 2px 0 0;
  }
}

</style>

<!-- Shared panel styles: unscoped so every child panel gets them -->
<style>
.s-panel {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.s-panel-head {
  padding: 0 4px;
  margin-bottom: 4px;
}
.s-panel-title {
  font-size: 20px;
  font-weight: 640;
  color: var(--c-t0);
  letter-spacing: -0.3px;
  margin: 0 0 6px;
}
.s-panel-desc {
  font-size: 12.5px;
  color: var(--c-t3);
  line-height: 1.5;
  margin: 0;
}

.s-card {
  background: var(--c-bg2);
  border: 1px solid var(--c-border);
  border-radius: 12px;
  padding: 20px 22px;
}
.s-card-flush { padding: 0; overflow: hidden; }
.s-card-danger { border-color: rgba(229, 72, 77, 0.22); }
.s-card-coming {
  border-style: dashed;
  background: transparent;
}

.s-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
.s-card-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--c-t0);
  letter-spacing: -0.2px;
  margin: 0;
}
.s-title-danger { color: var(--c-danger); }

.s-field {
  margin-bottom: 14px;
}
.s-field:last-child { margin-bottom: 0; }

.s-label {
  display: block;
  font-size: 12px;
  font-weight: 500;
  color: var(--c-t2);
  margin-bottom: 5px;
}

.s-input {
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
.s-input:focus {
  outline: none;
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px rgba(91, 91, 214, 0.1);
}
.s-input:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.s-input option {
  background: var(--c-bg2);
  color: var(--c-t0);
}

.s-textarea {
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
.s-textarea:focus {
  outline: none;
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px rgba(91, 91, 214, 0.1);
}

.s-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--c-t2);
  cursor: pointer;
  user-select: none;
}
.s-toggle input {
  width: 14px;
  height: 14px;
  accent-color: var(--c-primary);
  cursor: pointer;
}

.s-sig-editor {
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: var(--c-input);
  padding: 0 10px;
  min-height: 120px;
  margin-bottom: 14px;
  transition: border-color 0.15s, opacity 0.15s;
}
.s-sig-editor:focus-within {
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px rgba(91, 91, 214, 0.1);
}
.s-sig-editor.disabled {
  opacity: 0.5;
  pointer-events: none;
}

.s-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
}
.s-card > .s-actions:first-child { margin-top: 0; }
.s-card > .s-panel-desc + .s-actions { margin-top: 14px; }

.s-btn {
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
.s-btn:hover {
  border-color: var(--c-border2);
  color: var(--c-t0);
}
.s-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.s-btn-primary {
  background: var(--c-gradient2);
  color: #fff;
  border-color: transparent;
}
.s-btn-primary:hover {
  filter: brightness(1.1);
  color: #fff;
}
.s-btn-danger {
  background: var(--c-danger);
  color: #fff;
  border-color: transparent;
}
.s-btn-danger:hover {
  filter: brightness(1.1);
  color: #fff;
}

.s-msg {
  font-size: 12px;
  font-weight: 480;
}
.s-msg-ok { color: #10b981; }
.s-msg-err { color: var(--c-danger); }

.s-loading {
  color: var(--c-t3);
  font-size: 13px;
  padding: 24px 0;
  text-align: center;
}

.s-coming-inner {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 24px 12px;
  text-align: center;
  color: var(--c-t3);
}
.s-coming-inner svg {
  width: 32px;
  height: 32px;
  opacity: 0.4;
  color: var(--c-t2);
}
.s-coming-inner h3 {
  font-size: 13px;
  font-weight: 580;
  color: var(--c-t1);
  margin: 4px 0 0;
  letter-spacing: -0.2px;
}
.s-coming-inner p {
  font-size: 12.5px;
  color: var(--c-t3);
  line-height: 1.5;
  max-width: 340px;
  margin: 0;
}
.s-coming-inner code {
  font-family: var(--mono);
  font-size: 11.5px;
  padding: 1px 5px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  border-radius: 4px;
}
</style>
