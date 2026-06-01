# KB Mail 全面开发 Checklist

> 生成时间：2026-05-31　|　最后更新：2026-05-31
> 范围：基于 `dev` 分支当前代码库（后端 `backend/app/` + 前端 `frontend/src/`）
> 用途：跨上下文/跨 Agent 的协作基准文档，每项均给出**位置 / 现状 / 改法 / 验收**，可勾选。
> 设计稿：`startup/mockup.html`（已审批通过，作为前端开发的视觉基准）

---

## 0. 阅读指南

- `- [x]` 已完成　`- [~]` 进行中　`- [ ]` 待做
- 严重度：🔴 必修 / 🟠 重要 / 🟡 中等 / 🟢 锦上添花
- "位置"使用相对路径 + 行号，方便点跳
- 每个 item 标注负责 Agent：`[Claude]` / `[Codex]` / `[Human]`

---

## 1. 🔴 必修：后端补全与加固

### 1.1 Redis 集成
- [x] **负责**：`[Codex]` — `249f3ac`
- 已完成：redis.asyncio 连接池 + ping 健康检查 + 降级模式（Redis 不可用不阻止启动）+ lifespan init/close + refresh token 存储/吊销 + 频率限制基础设施

### 1.2 邮件发送接口
- [x] **负责**：`[Codex]` — `72c77d0` + `356ae02`
- 已完成：`POST /send` + `GET /identities`，含 cc/bcc、`In-Reply-To`/`References` 回复链路、`extract_sent_email_id`

### 1.3 错误处理中间件
- [x] **负责**：`[Codex]` — `72c77d0` + `1b14afd`
- 已完成：`exceptions.py`（StalwartError/JMAPError）+ `error_handler.py`（统一 `{error,message,detail}` 格式，含 HTTPException 统一处理）+ jmap_client 全链路异常包装（timeout/connect/status/method 四层）

### 1.4 httpx 超时与连接池
- [x] **负责**：`[Codex]` — `72c77d0`
- 已完成：`_call()` 统一 `timeout=30.0`，TimeoutException/ConnectError 均包装为 StalwartError

### 1.5 Alembic 迁移配置
- [x] **负责**：`[Codex]` — `a398ce6`
- 已完成：alembic.ini + env.py + 初始迁移 `20260531_01_initial_schema.py`，main.py 移除 `create_all()`，Docker CMD 先执行 `alembic upgrade head`

### 1.6 邮件 Schema 补全
- [x] **负责**：`[Codex]` — `72c77d0`
- 已完成：12 个 Pydantic 模型（EmailSummary/Detail/MailboxInfo/IdentityInfo/SendEmailRequest/Response 等），populate_by_name + extra=ignore + response_model 全覆盖

### 1.7 注册事务完整性（审查新增）
- [x] **负责**：`[Codex]` — `1b14afd`
- 已完成：先创 Stalwart → 再写 DB → DB 失败时 rollback + delete_account 补偿回滚；异常信息不透传前端

### 1.8 默认密钥启动校验（审查新增）
- [x] **负责**：`[Codex]` — `1b14afd`
- 已完成：`DEBUG=false` 时检查 secret_key/jwt_secret/aes_key 是否为默认值，是则 RuntimeError 拒绝启动

### 1.9 decrypt 异常处理（审查新增）
- [x] **负责**：`[Codex]` — `1b14afd`
- 已完成：deps.py `get_jmap_client()` 中 decrypt 失败返回友好 500

### 1.10 Sent 文件夹校验（审查新增）
- [x] **负责**：`[Codex]` — `1b14afd`
- 已完成：sent role 找不到时抛 JMAPError("未找到已发送文件夹")，附 available_roles

---

## 2. 🔴 必修：前端核心实现

### 2.1 布局系统
- [x] **负责**：`[Claude]` — `7d30372`
- 已完成：AppLayout + DockNav（磁吸放大）+ SidebarNav（tooltip + badge）+ TopBar（Profile 下拉），⌘N 切换

### 2.2 主题系统
- [x] **负责**：`[Claude]` — `7d30372`
- 已完成：mockup 全部 CSS 变量移植，浅色/暗色切换 + localStorage 持久化

### 2.3 认证页面
- [x] **负责**：`[Claude]` — `7d30372`
- 已完成：LoginView + RegisterView，表单验证 + 错误提示 + 邮箱预览

### 2.4 API 请求层
- [x] **负责**：`[Claude]` — `7d30372`
- 已完成：client.ts JWT 自动刷新拦截器（并发去重）+ auth.ts + emails.ts 全端点封装

### 2.5 Pinia 状态管理
- [x] **负责**：`[Claude]` — `7d30372`
- 已完成：auth.ts + email.ts + ui.ts（含 composePrefill、error 状态）

### 2.6 邮件列表与详情
- [x] **负责**：`[Claude]` — `03318a7`
- 已完成：MailboxView 三栏布局 + EmailList（未读标记/骨架屏）+ EmailDetail（正文渲染/操作栏/空状态）

### 2.7 写邮件弹窗
- [x] **负责**：`[Claude]` — `03318a7`
- 已完成：ComposeModal（From/To/Subject/Body + Send API + Toast + Escape 关闭 + prefill 预填）

### 2.8 路由与导航守卫
- [x] **负责**：`[Claude]` — `7d30372`
- 已完成：/login, /register, /mail/:folder? + beforeEach 守卫

---

## 3. 🟠 重要：对接与集成

### 3.1 前后端联调
- [x] **负责**：`[Codex]` 对接 + `[Claude]` 审计
- 已完成：Vite proxy 通了，登录 → 邮箱列表 → 邮件详情全链路在浏览器中实测通过（`a07883a` 截图验证）

### 3.2 邮件发送完整链路
- [x] **负责**：`[Codex]` — `356ae02` + `1b14afd`
- 已完成：identities 自动获取 + 默认 identity + Reply/Forward 链路（In-Reply-To/References header）+ 前端 ComposeModal 对接

### 3.3 附件处理
- [x] **负责**：`[Codex]` 后端 `a398ce6` + `[Claude]` 前端 `12e322a`
- 已完成：后端 JMAP Blob upload/download 接口 + multipart/mixed 发送 + 前端 EmailDetail 附件展示下载 + ComposeModal 拖拽上传/chip 预览/发送携带 blobId

---

## 4. 🟠 重要：安全加固

### 4.1 输入验证
- [x] **负责**：`[Codex]` — `249f3ac`
- 已完成：密码强度校验（大写+小写+数字）+ display_name 控制字符拦截 + username pattern + EmailStr

### 4.2 HTML 邮件安全渲染
- [x] **负责**：`[Claude]` — `a07883a`
- 已完成：DOMPurify 净化，禁止 script/iframe/object/embed/form + 危险事件属性

### 4.3 频率限制
- [x] **负责**：`[Codex]` — `249f3ac`
- 已完成：Redis 滑动窗口（register 3/min/ip, login 5/min/ip, send 20/min/user, 其他 60/min/user），Redis 不可用时降级跳过

### 4.4 安全审计
- [x] **负责**：`[Claude]` — 2026-05-31 完成首轮全面审查
- 已完成：20 项后端 + 30 项前端发现，🔴 项全部修复，输出审计报告。剩余中低风险项记入后续 sprint。

---

## 5. 🟡 中等：体验优化

### 5.1 Toast 通知系统
- [x] **负责**：`[Claude]` — `03318a7`
- 已完成：ComposeModal 内置 Toast（成功/进度条动画），全局 DOM 注入

### 5.2 命令面板（⌘K）
- [x] **负责**：`[Claude]` — `28c4f75`
- 已完成：全局搜索面板，导航跳转 + 快捷操作 + 邮件搜索（300ms 防抖）+ 键盘导航（↑↓ Enter）+ 分组展示

### 5.3 Profile 下拉菜单
- [x] **负责**：`[Claude]` — `7d30372`
- 已完成：TopBar 用户头像 → 下拉菜单（用户名/邮箱/Account/Settings/Logout）

### 5.4 空状态与骨架屏
- [x] **负责**：`[Claude]` — `03318a7`
- 已完成：邮件列表骨架屏 + "No emails here" 空状态 + "Select an email to read" 阅读区空状态 + 邮件详情骨架屏

### 5.5 响应式适配
- [x] **负责**：`[Claude]` — `28c4f75`
- 已完成：900px 以下列表/详情上下排列，600px 以下头部缩小 + 隐藏快捷键提示

### 5.6 Reply/Forward（审查新增）
- [x] **负责**：`[Claude]` — `a07883a`
- 已完成：Reply 预填收件人 + Re: 主题 + 引用原文；Forward 预填 Fwd: 主题 + 原始邮件信息

### 5.7 导航空壳处理（审查新增）
- [x] **负责**：`[Claude]` — `a07883a`
- 已完成：Starred/Contacts/Calendar/Settings 加 disabled 样式 + "Coming soon" tooltip

### 5.8 已读 badge 同步（审查新增）
- [x] **负责**：`[Claude]` — `a07883a`
- 已完成：markEmailRead 时同步减少 mailbox.unreadEmails

---

## 6. 🟡 中等：工程化

### 6.1 TypeScript 类型体系
- [x] **负责**：`[Claude]` — `7d30372`
- 已完成：types/index.ts 定义 User/Email/Mailbox/Identity 等接口，`vue-tsc --noEmit` 零错误

### 6.2 环境变量模板
- [x] **负责**：`[Codex]` — `249f3ac`
- 已完成：backend/.env.example 更新 + frontend/.env.example 创建

### 6.3 开发脚本
- [x] **负责**：`[Codex]` — `249f3ac`
- 已完成：根目录 Makefile（dev-backend / dev-frontend / dev）

---

## 7. 🟢 锦上添花 / 后续规划

- [ ] 邮件分页 / 加载更多（当前仅加载前 50 封）
- [ ] 邮件签名管理
- [ ] 邮件过滤规则
- [ ] 草稿自动保存（每 30 秒）
- [ ] 键盘快捷键系统（j/k 上下选择邮件，r 回复，a 全部回复）
- [ ] 邮件会话线程视图（Thread/get）
- [ ] 批量操作（全选、批量已读/删除/移动）
- [ ] WebSocket/SSE 实时新邮件通知
- [ ] 管理员后台（Phase 3）
- [ ] 日历/联系人（Phase 4）
- [ ] API 网关（Phase 5）

---

## 8. Agent 协作宪法

> 本节定义 Claude Code 与 Codex 在 KB Mail 项目中的协作规则。
> 确认时间：2026-05-31。

### 8.1 角色分配

| 角色 | Agent | 职责范围 |
|------|-------|----------|
| **前端开发** | Claude Code | Vue3 组件开发、样式实现、交互逻辑、mockup → 代码转换 |
| **后端开发** | Codex | FastAPI 接口补全、中间件、数据库迁移、Redis 集成 |
| **对接集成** | Codex | 前后端联调、JMAP/Stalwart API 对接、边界问题修复 |
| **代码审计** | Claude Code | 安全审查、代码质量审查、PR review |
| **最终 Debug** | Codex | 全链路测试、Bug 修复、边界情况处理 |
| **设计决策** | Human | UI/UX 审批、产品方向、安全策略确认 |

### 8.2 工作规则

1. **分支策略**：`dev` 为开发分支，feature 分支命名 `feat/xxx`，修完 PR 合入 `dev`，阶段性合入 `main`。
2. **Commit 规范**：中文 commit message，不携带任何 AI 标识。格式：`类型(范围): 描述`。
3. **测试红线**：Codex 不得弱化或删除已有测试以通过 CI；需修改断言须说明原因由 Human 裁定。
4. **并行工作**：Claude 做前端和 Codex 做后端可以并行推进，互不阻塞。对接阶段由 Codex 主导。

---

## 9. 推荐推进节奏

| Sprint | 主题 | 包含项 | 状态 |
|--------|------|--------|------|
| S1 | 前后端骨架 + 核心功能 | §1.2-1.4, §1.6-1.10, §2.1-2.8, §3.1-3.2, §4.2, §4.4, §5.1, §5.3-5.4, §5.6-5.8, §6.1 | ✅ 完成 |
| S2 | 安全加固 + 体验打磨 | §1.1, §4.1, §4.3, §5.2, §5.5, §6.2-6.3, §7(分页) | ✅ 完成 |
| S3 | 附件 + 工程化 | §1.5, §3.3, 全链路测试 | ✅ 完成 |
| S4 | 管理后台 | Phase 3 内容 | 规划中 |
| S5 | 日历/联系人 | Phase 4 内容 | 规划中 |

---

## 10. 维护说明

- 修完打 `- [x]`，标注 commit hash
- 新发现的问题追加到对应章节，保持严重度分级
- 本文件**不应被自动压缩/总结掉**，是跨会话、跨 Agent 的事实基准
- §8（协作宪法）如需修订，必须 Human 确认后更新
