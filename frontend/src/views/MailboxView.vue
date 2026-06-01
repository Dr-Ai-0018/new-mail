<script setup lang="ts">
import { onMounted, watch, computed } from 'vue'
import { useRoute } from 'vue-router'
import { useEmailStore, type FilterKey } from '@/stores/email'
import { useUiStore } from '@/stores/ui'
import EmailList from '@/components/email/EmailList.vue'
import EmailDetail from '@/components/email/EmailDetail.vue'

const route = useRoute()
const emailStore = useEmailStore()
const ui = useUiStore()

const folderRoleMap: Record<string, string> = {
  inbox: 'inbox',
  sent: 'sent',
  drafts: 'drafts',
  trash: 'trash',
  junk: 'junk',
  archive: 'archive',
}

const currentFolder = computed(() => (route.params['folder'] as string) || 'inbox')

const folderTitle = computed(() => {
  if (emailStore.isStarredView) return 'Starred'
  const f = currentFolder.value
  return f.charAt(0).toUpperCase() + f.slice(1)
})

const unreadCount = computed(() => {
  if (emailStore.isStarredView) return 0
  return emailStore.currentMailbox?.unreadEmails ?? 0
})

const filters: { key: FilterKey; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'unread', label: 'Unread' },
  { key: 'flagged', label: 'Flagged' },
  { key: 'attachments', label: 'Has files' },
]

function setFilter(key: FilterKey) {
  emailStore.setFilter(key)
}

async function loadFolder(folder: string) {
  const role = folderRoleMap[folder] ?? folder
  const mb = emailStore.mailboxByRole(role)
  if (mb) {
    await emailStore.selectMailbox(mb.id)
  }
}

onMounted(async () => {
  if (emailStore.mailboxes.length === 0) {
    try {
      await emailStore.fetchMailboxes()
    } catch {}
  }
  try {
    await loadFolder(currentFolder.value)
  } catch {}
})

watch(currentFolder, (folder) => {
  loadFolder(folder).catch(() => undefined)
})
</script>

<template>
  <div class="mailbox-view">
    <!-- List Panel -->
    <div class="list-panel">
      <div class="lp-head">
        <div class="lp-title-row">
          <div class="lp-title">{{ folderTitle }}</div>
          <div v-if="unreadCount" class="lp-count">{{ unreadCount }} unread</div>
          <button
            class="lp-batch-btn"
            :class="{ active: emailStore.batchMode }"
            title="Select multiple"
            @click="emailStore.toggleBatchMode()"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <polyline points="9 11 12 14 22 4" />
              <path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" />
            </svg>
          </button>
        </div>
        <div class="lp-filters">
          <button
            v-for="f in filters"
            :key="f.key"
            class="f-chip"
            :class="{ active: emailStore.currentFilter === f.key }"
            @click="setFilter(f.key)"
          >{{ f.label }}</button>
        </div>
        <div class="lp-search" @click="ui.toggleCommandPalette()">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <circle cx="11" cy="11" r="8" /><line x1="21" y1="21" x2="16.65" y2="16.65" />
          </svg>
          <span class="lp-search-text">Search...</span>
          <kbd>⌘K</kbd>
        </div>
      </div>
      <div v-if="emailStore.mailboxError" class="mail-error-banner">
        {{ emailStore.mailboxError }}
      </div>
      <EmailList />
    </div>

    <!-- Reading Pane -->
    <div class="reading-pane">
      <EmailDetail v-if="emailStore.selectedEmail" />
      <div v-else class="empty-state">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
          <path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"/>
          <polyline points="22,6 12,13 2,6"/>
        </svg>
        <p>Select an email to read</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.mailbox-view {
  display: flex;
  width: 100%;
  height: 100%;
  overflow: hidden;
}

.list-panel {
  width: 370px;
  min-width: 300px;
  display: flex;
  flex-direction: column;
  background: var(--c-bg2);
  border-right: 1px solid var(--c-border);
  position: relative;
}
.list-panel::after {
  content: '';
  position: absolute;
  inset: 0;
  background: var(--c-gradient);
  pointer-events: none;
}

.lp-head {
  padding: 22px 18px 14px;
  flex-shrink: 0;
  position: relative;
  z-index: 1;
}
.lp-title-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
}
.lp-title {
  font-size: 18px;
  font-weight: 640;
  color: var(--c-t0);
  letter-spacing: -0.3px;
}
.lp-count {
  font-size: 11px;
  font-weight: 500;
  color: var(--c-t2);
  background: var(--c-bg3);
  padding: 2px 9px;
  border-radius: 20px;
  border: 1px solid var(--c-border);
}
.lp-batch-btn {
  width: 26px;
  height: 26px;
  border-radius: 6px;
  border: 1px solid var(--c-border);
  background: var(--c-bg2);
  color: var(--c-t3);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-left: auto;
  transition: all 0.12s;
}
.lp-batch-btn:hover {
  color: var(--c-t0);
  border-color: var(--c-border2);
}
.lp-batch-btn.active {
  color: var(--c-primary-text);
  background: var(--c-primary-soft);
  border-color: rgba(91, 91, 214, 0.2);
}
.lp-batch-btn svg {
  width: 13px;
  height: 13px;
}

.lp-filters {
  display: flex;
  gap: 5px;
  margin-bottom: 12px;
}
.f-chip {
  height: 26px;
  padding: 0 11px;
  border: 1px solid transparent;
  border-radius: 20px;
  background: transparent;
  color: var(--c-t3);
  font-size: 11.5px;
  font-weight: 480;
  font-family: var(--font);
  cursor: pointer;
  transition: all 0.15s var(--ease);
}
.f-chip:hover {
  color: var(--c-t0);
  background: var(--c-hover);
}
.f-chip:active {
  transform: scale(0.95);
}
.f-chip.active {
  background: var(--c-primary-soft);
  border-color: rgba(91, 91, 214, 0.12);
  color: var(--c-primary-text);
  font-weight: 540;
}

.lp-search {
  height: 34px;
  background: var(--c-input);
  border: 1px solid var(--c-border);
  border-radius: 9px;
  display: flex;
  align-items: center;
  padding: 0 10px;
  gap: 7px;
  cursor: pointer;
  transition: border-color 0.2s, box-shadow 0.2s;
}
.lp-search:hover {
  border-color: var(--c-border2);
}
.lp-search svg {
  color: var(--c-t4);
  width: 14px;
  height: 14px;
  flex-shrink: 0;
}
.lp-search-text {
  flex: 1;
  font-size: 12.5px;
  color: var(--c-t4);
}
.lp-search kbd {
  font-family: var(--mono);
  font-size: 10px;
  color: var(--c-t3);
  background: var(--c-bg2);
  padding: 2px 5px;
  border-radius: 4px;
  border: 1px solid var(--c-border);
}

.mail-error-banner {
  margin: 0 18px 12px;
  padding: 10px 12px;
  border-radius: 10px;
  background: rgba(229, 72, 77, 0.08);
  border: 1px solid rgba(229, 72, 77, 0.18);
  color: var(--c-danger);
  font-size: 12px;
  position: relative;
  z-index: 1;
}

.reading-pane {
  flex: 1;
  overflow-y: auto;
  background: var(--c-bg);
  position: relative;
}
.reading-pane::after {
  content: '';
  position: absolute;
  inset: 0;
  background: var(--c-gradient);
  pointer-events: none;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  gap: 16px;
  color: var(--c-t4);
  position: relative;
  z-index: 1;
}
.empty-state svg {
  width: 48px;
  height: 48px;
  opacity: 0.4;
}
.empty-state p {
  font-size: 14px;
  font-weight: 420;
}

/* Dock mode padding */
:global([data-nav='dock']) .list-panel {
  padding-bottom: 60px;
}
:global([data-nav='dock']) .reading-pane {
  padding-bottom: 70px;
}

/* Responsive: narrow screens */
@media (max-width: 900px) {
  .mailbox-view {
    flex-direction: column;
  }
  .list-panel {
    width: 100%;
    min-width: unset;
    max-height: 45vh;
    border-right: none;
    border-bottom: 1px solid var(--c-border);
  }
  .reading-pane {
    flex: 1;
    min-height: 0;
  }
}

@media (max-width: 600px) {
  .lp-head {
    padding: 16px 14px 10px;
  }
  .lp-title {
    font-size: 16px;
  }
  .lp-search kbd {
    display: none;
  }
}
</style>
