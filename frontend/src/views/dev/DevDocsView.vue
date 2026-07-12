<script setup lang="ts">
import { ref } from 'vue'

const tab = ref<'curl' | 'python' | 'js'>('curl')

const CURL = `# List mailboxes
curl -H "Authorization: Bearer kbm_YOUR_TOKEN" \\
  https://your-host/api/dev/v1/mailboxes

# Create a mailbox
curl -X POST -H "Authorization: Bearer kbm_YOUR_TOKEN" \\
  -H "Content-Type: application/json" \\
  -d '{"localpart": "order-bot", "label": "Order notifications"}' \\
  https://your-host/api/dev/v1/mailboxes

# Send a message from mailbox 1
curl -X POST -H "Authorization: Bearer kbm_YOUR_TOKEN" \\
  -H "Content-Type: application/json" \\
  -d '{"to": ["a@example.com"], "subject": "Hi", "text_body": "Hello!"}' \\
  https://your-host/api/dev/v1/mailboxes/1/messages/send`

const PYTHON = `import requests

BASE = "https://your-host/api/dev/v1"
H = {"Authorization": "Bearer kbm_YOUR_TOKEN"}

# List mailboxes (with quota)
r = requests.get(f"{BASE}/mailboxes", headers=H).json()
print(r["quotaUsed"], "/", r["quotaLimit"])

# Read latest messages of mailbox 1
msgs = requests.get(f"{BASE}/mailboxes/1/messages",
                    headers=H, params={"limit": 10}).json()

# Send
requests.post(f"{BASE}/mailboxes/1/messages/send", headers=H, json={
    "to": ["a@example.com"], "subject": "Hi", "text_body": "Hello!",
})

# Batch mark read
requests.post(f"{BASE}/mailboxes/1/messages/batch", headers=H, json={
    "action": "read", "ids": [m["id"] for m in msgs["messages"]],
})`

const JS = `const BASE = 'https://your-host/api/dev/v1'
const H = { Authorization: 'Bearer kbm_YOUR_TOKEN',
            'Content-Type': 'application/json' }

// List mailboxes
const list = await (await fetch(\`\${BASE}/mailboxes\`, { headers: H })).json()

// Send a message
await fetch(\`\${BASE}/mailboxes/1/messages/send\`, {
  method: 'POST', headers: H,
  body: JSON.stringify({ to: ['a@example.com'], subject: 'Hi', text_body: 'Hello!' }),
})`

const ENDPOINTS: Array<[string, string, string, string]> = [
  ['GET', '/mailboxes', 'List mailboxes + quota', 'mailboxes:read'],
  ['POST', '/mailboxes', 'Create mailbox {localpart, label}', 'mailboxes:write'],
  ['DELETE', '/mailboxes/{id}', 'Delete mailbox (destroys mail)', 'mailboxes:write'],
  ['GET', '/mailboxes/{id}/messages', 'List messages ?folder=&unread=&q=&limit=&cursor=', 'messages:read'],
  ['GET', '/mailboxes/{id}/messages/{mid}', 'Read one message', 'messages:read'],
  ['POST', '/mailboxes/{id}/messages/send', 'Send {to, cc, subject, text_body, html_body}', 'messages:send'],
  ['DELETE', '/mailboxes/{id}/messages/{mid}', 'Delete message', 'messages:write'],
  ['POST', '/mailboxes/{id}/messages/batch', 'Batch {action: read|unread|delete|move, ids, folder?}', 'messages:write'],
]

const ERRORS: Array<[string, string, string]> = [
  ['unauthorized', '401', 'Missing / unknown token'],
  ['token_revoked', '401', 'Token was revoked'],
  ['scope_missing', '403', 'Token lacks the required scope'],
  ['quota_exceeded', '403', 'Mailbox quota used up'],
  ['rate_limited', '429', '120 req/min per token; sending 30/hour'],
  ['mailbox_suspended', '403', 'Mailbox or developer suspended'],
  ['not_found', '404', 'Resource missing or not yours'],
  ['validation_error', '422', 'Bad request body'],
  ['upstream_error', '502', 'Mail server hiccup — retry with backoff'],
]
</script>

<template>
  <div class="dev-page">
    <header class="dev-head">
      <div>
        <h2>API Reference</h2>
        <p>Base URL <code>/api/dev/v1</code> · auth via <code>Authorization: Bearer kbm_…</code></p>
      </div>
    </header>

    <section class="dev-card">
      <div class="doc-tabs">
        <button :class="{ on: tab === 'curl' }" @click="tab = 'curl'">curl</button>
        <button :class="{ on: tab === 'python' }" @click="tab = 'python'">Python</button>
        <button :class="{ on: tab === 'js' }" @click="tab = 'js'">JavaScript</button>
      </div>
      <pre class="doc-code">{{ tab === 'curl' ? CURL : tab === 'python' ? PYTHON : JS }}</pre>
    </section>

    <h3 class="doc-h3">Endpoints</h3>
    <table class="dev-table">
      <thead><tr><th>Method</th><th>Path</th><th>Description</th><th>Scope</th></tr></thead>
      <tbody>
        <tr v-for="[m, p, d, s] in ENDPOINTS" :key="m + p">
          <td><code>{{ m }}</code></td>
          <td><code>{{ p }}</code></td>
          <td>{{ d }}</td>
          <td><code>{{ s }}</code></td>
        </tr>
      </tbody>
    </table>

    <h3 class="doc-h3">Error codes</h3>
    <table class="dev-table">
      <thead><tr><th>Code</th><th>HTTP</th><th>Meaning</th></tr></thead>
      <tbody>
        <tr v-for="[c, h, m] in ERRORS" :key="c">
          <td><code>{{ c }}</code></td>
          <td>{{ h }}</td>
          <td>{{ m }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.doc-tabs {
  display: flex;
  gap: 4px;
  margin-bottom: 10px;
}
.doc-tabs button {
  height: 26px;
  padding: 0 12px;
  border: 1px solid var(--c-border);
  border-radius: 6px;
  background: transparent;
  color: var(--c-t2);
  font-size: 11.5px;
  font-family: var(--font);
  cursor: pointer;
}
.doc-tabs button.on {
  background: var(--c-primary-soft, var(--c-hover));
  color: var(--c-primary-text, var(--c-t0));
  border-color: transparent;
}
.doc-code {
  background: var(--c-bg3);
  border: 1px solid var(--c-border);
  border-radius: 8px;
  padding: 14px 16px;
  font-family: var(--mono);
  font-size: 11.5px;
  line-height: 1.65;
  color: var(--c-t1);
  overflow-x: auto;
  white-space: pre;
}
.doc-h3 {
  margin: 24px 0 10px;
  font-size: 13px;
  font-weight: 620;
  color: var(--c-t0);
}
</style>
