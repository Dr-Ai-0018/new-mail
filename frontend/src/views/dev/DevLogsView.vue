<script setup lang="ts">
// 请求日志依赖 S17.1 的统计端点(Redis 计数器聚合),先占位
</script>

<template>
  <div class="dev-page">
    <header class="dev-head">
      <div>
        <h2>Request Logs</h2>
        <p>Recent API requests: time · endpoint · status · latency · token prefix.</p>
      </div>
    </header>
    <div class="dev-banner">
      Request logging and usage analytics land with the S17 stats endpoints.
      Until then, watch your own client logs — errors follow the stable error contract
      (<code>unauthorized</code> / <code>quota_exceeded</code> / <code>rate_limited</code> / …, see Docs).
    </div>
  </div>
</template>
