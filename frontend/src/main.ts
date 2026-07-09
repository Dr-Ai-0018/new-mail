import './assets/main.css'

import { createApp } from 'vue'
import { createPinia } from 'pinia'

import App from './App.vue'
import router from './router'
import { i18n } from './i18n'

const app = createApp(App)

// 全局错误兜底：未被 ErrorBoundary 捕获的错误记录到控制台（生产可接 Sentry）
app.config.errorHandler = (err, _instance, info) => {
  console.error('[app error]', info, err)
}

app.use(createPinia())
app.use(router)
app.use(i18n)

app.mount('#app')
