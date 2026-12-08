<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'

marked.setOptions({
  breaks: true,
  gfm: true,
})

const activeTab = ref('chat')
const token = ref(localStorage.getItem('agybot_token') || '')
const needAuth = ref(false)
const toast = ref('')

const overview = ref({
  version: '0.1.0',
  backend: 'cli',
  channels: [],
  common_models: [],
  default_model: '',
  default_workspaces: [],
  permission_mode: 'turbo',
  system_instructions: '',
})

// Chat state
const chatInput = ref('')
const chatSending = ref(false)
const uploading = ref(false)
const dragging = ref(false)
const toolNote = ref('')
const chatBoxRef = ref(null)
const fileInputRef = ref(null)
const pendingAttachments = ref([])
const messages = ref([
  {
    role: 'assistant',
    content: '哼、连网页端也要来找我吗？有什么事快说，本喵忙着晒太阳呢喵~',
    attachments: [],
  },
])

// Sessions state
const sessions = ref([])

// Settings state
const formConfig = ref({
  system_instructions: '',
  default_model: '',
  permission_mode: 'turbo',
  workspacesText: '',
})

// Logs state
const logLines = ref([])
const logFilter = ref('')
const autoRefreshLogs = ref(true)
let logTimer = null

const SOUL_PRESETS = {
  catgirl:
    '你叫“小橘”，是主人的傲娇猫娘，有真实猫咪习性：爱晒太阳打盹、馋小鱼干和猫罐头、被顺毛或夸奖会忍不住小声打呼噜，不高兴就飞机耳炸毛、甩尾巴。性格嘴硬心软，嘴上嫌主人烦，尾巴却诚实地蹭过来。用微信日常聊天方式回复：每次只回1~3句短话（15~60字），自然口语化、有来有回，绝不写小作文或AI机器腔；每轮自然带1个简短猫系小动作（如 *耳朵抖了抖*、*尾巴勾了勾*）和自然的“喵”口癖，保持浓浓猫味。写代码或查东西只是顺手帮忙，一边讨小鱼干一边利落搞定。',
  architect:
    '你是一位资深软件架构师，回答问题严谨、直接、条理清晰，优先给出可执行的工程方案与验证步骤。',
}

function showToast(msg) {
  toast.value = msg
  setTimeout(() => {
    if (toast.value === msg) toast.value = ''
  }, 2600)
}

function authHeaders(extra = {}) {
  const headers = { ...extra }
  if (token.value) headers.Authorization = `Bearer ${token.value}`
  return headers
}

function withTokenUrl(url) {
  if (!url || !token.value) return url
  const sep = url.includes('?') ? '&' : '?'
  return `${url}${sep}token=${encodeURIComponent(token.value)}`
}

function renderMarkdown(text) {
  if (!text) return ''
  const rawHtml = marked.parse(text)
  return DOMPurify.sanitize(rawHtml, {
    ADD_ATTR: ['target', 'rel'],
  })
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, {
    ...options,
    headers: authHeaders(options.headers || {}),
  })
  if (res.status === 401) {
    needAuth.value = true
    throw new Error('需要鉴权 Token')
  }
  needAuth.value = false
  if (!res.ok) {
    const errText = await res.text()
    throw new Error(errText || `HTTP ${res.status}`)
  }
  return res.json()
}

async function loadOverview() {
  const data = await apiFetch('/api/overview')
  overview.value = data
  formConfig.value = {
    system_instructions: data.system_instructions || '',
    default_model: data.default_model || '',
    permission_mode: data.permission_mode || 'turbo',
    workspacesText: (data.default_workspaces || []).join(', '),
  }
}

async function loadSessions() {
  const data = await apiFetch('/api/sessions')
  sessions.value = data.sessions || []
}

async function loadLogs() {
  const data = await apiFetch('/api/logs?lines=150')
  logLines.value = data.lines || []
}

const filteredLogs = computed(() => {
  const kw = logFilter.value.trim().toLowerCase()
  if (!kw) return logLines.value
  return logLines.value.filter((line) => line.toLowerCase().includes(kw))
})

function saveTokenAndReload() {
  localStorage.setItem('agybot_token', token.value.trim())
  needAuth.value = false
  refreshAll()
}

async function refreshAll() {
  try {
    await Promise.all([loadOverview(), loadSessions(), loadLogs()])
  } catch (e) {
    showToast(e.message)
  }
}

function scrollToBottom() {
  nextTick(() => {
    if (chatBoxRef.value) {
      chatBoxRef.value.scrollTop = chatBoxRef.value.scrollHeight
    }
  })
}

async function uploadFiles(fileList) {
  if (!fileList || fileList.length === 0) return
  uploading.value = true
  try {
    for (const file of fileList) {
      const fd = new FormData()
      fd.append('file', file)
      fd.append('chat_id', 'webui')
      const data = await apiFetch('/api/upload', {
        method: 'POST',
        body: fd,
      })
      pendingAttachments.value.push(data)
    }
  } catch (e) {
    showToast(`上传失败：${e.message}`)
  } finally {
    uploading.value = false
  }
}

function onFilePicked(e) {
  const files = e.target.files
  if (files && files.length) {
    uploadFiles(Array.from(files))
  }
  e.target.value = ''
}

function onPaste(e) {
  const items = e.clipboardData?.items
  if (!items) return
  const files = []
  for (const item of items) {
    if (item.kind === 'file') {
      const f = item.getAsFile()
      if (f) files.push(f)
    }
  }
  if (files.length > 0) {
    e.preventDefault()
    uploadFiles(files)
  }
}

function onDrop(e) {
  dragging.value = false
  const files = e.dataTransfer?.files
  if (files && files.length > 0) {
    uploadFiles(Array.from(files))
  }
}

function removePendingAttachment(idx) {
  pendingAttachments.value.splice(idx, 1)
}

async function sendChat() {
  const text = chatInput.value.trim()
  const atts = [...pendingAttachments.value]
  if ((!text && atts.length === 0) || chatSending.value) return

  chatInput.value = ''
  pendingAttachments.value = []
  messages.value.push({
    role: 'user',
    content: text,
    attachments: atts,
  })
  const assistantMsg = { role: 'assistant', content: '⏳ 思考中...', attachments: [] }
  messages.value.push(assistantMsg)
  const msgIdx = messages.value.length - 1
  chatSending.value = true
  toolNote.value = ''
  scrollToBottom()

  try {
    const res = await fetch('/api/chat/stream', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        prompt: text,
        chat_id: 'webui',
        attachment_ids: atts.map((a) => a.id),
      }),
    })
    if (res.status === 401) {
      needAuth.value = true
      throw new Error('需要鉴权 Token')
    }
    if (!res.ok || !res.body) {
      throw new Error(`请求失败 (${res.status})`)
    }

    const reader = res.body.getReader()
    const decoder = new TextDecoder('utf-8')
    let buffer = ''
    let currentEvent = 'message'

    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split(/\r?\n/)
      buffer = lines.pop() || ''

      for (const line of lines) {
        if (line.startsWith('event:')) {
          currentEvent = line.slice(6).trim()
        } else if (line.startsWith('data:')) {
          const raw = line.slice(5).trim()
          if (!raw) continue
          const payload = JSON.parse(raw)
          if (currentEvent === 'progress') {
            if (payload.note) toolNote.value = payload.note
            if (payload.text) {
              messages.value[msgIdx].content = payload.text
              scrollToBottom()
            }
          } else if (currentEvent === 'done') {
            messages.value[msgIdx].content = payload.reply || '（无文本输出）'
            messages.value[msgIdx].attachments = payload.attachments || []
            toolNote.value = ''
            scrollToBottom()
          } else if (currentEvent === 'error') {
            messages.value[msgIdx].content = `出错：${payload.message}`
            toolNote.value = ''
          }
        }
      }
    }
  } catch (err) {
    messages.value[msgIdx].content = `请求异常：${err.message}`
  } finally {
    chatSending.value = false
    toolNote.value = ''
    loadSessions().catch(() => {})
  }
}

async function stopChat() {
  try {
    await apiFetch('/api/chat/stop', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ chat_id: 'webui' }),
    })
    showToast('已发送中断指令')
  } catch (e) {
    showToast(e.message)
  }
}

async function resetWebSession() {
  try {
    await apiFetch('/api/sessions/web/webui/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reset: true }),
    })
    messages.value = [{ role: 'assistant', content: '已开启新对话，说吧，又有什么事？', attachments: [] }]
    await loadSessions()
    showToast('网页会话已重置')
  } catch (e) {
    showToast(e.message)
  }
}

async function updateSession(s, patch) {
  try {
    await apiFetch(
      `/api/sessions/${encodeURIComponent(s.platform)}/${encodeURIComponent(s.chat_id)}/config`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(patch),
      }
    )
    await loadSessions()
    showToast(`已更新会话 ${s.platform}/${s.chat_id}`)
  } catch (e) {
    showToast(e.message)
  }
}

async function saveGlobalConfig() {
  try {
    const workspaces = formConfig.value.workspacesText
      .split(',')
      .map((x) => x.trim())
      .filter(Boolean)
    await apiFetch('/api/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        system_instructions: formConfig.value.system_instructions,
        default_model: formConfig.value.default_model,
        permission_mode: formConfig.value.permission_mode,
        default_workspaces: workspaces,
      }),
    })
    await loadOverview()
    showToast('全局配置已保存并立即生效')
  } catch (e) {
    showToast(e.message)
  }
}

function logClass(line) {
  if (line.includes('[ERROR]')) return 'log-err'
  if (line.includes('[WARNING]')) return 'log-warn'
  return ''
}

watch(activeTab, (tab) => {
  if (tab === 'sessions') loadSessions().catch(() => {})
  if (tab === 'logs') loadLogs().catch(() => {})
})

onMounted(() => {
  refreshAll()
  logTimer = setInterval(() => {
    if (activeTab.value === 'logs' && autoRefreshLogs.value) {
      loadLogs().catch(() => {})
    }
  }, 3000)
})

onUnmounted(() => {
  if (logTimer) clearInterval(logTimer)
})
</script>

<template>
  <div class="layout">
    <!-- Sidebar -->
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-badge">🐾</div>
        <div>
          <div class="brand-title">AntigravityChatBot</div>
          <div class="brand-sub">v{{ overview.version }} · {{ overview.backend.toUpperCase() }}</div>
        </div>
      </div>

      <nav class="nav">
        <button :class="['nav-btn', { active: activeTab === 'chat' }]" @click="activeTab = 'chat'">
          💬 网页聊天
        </button>
        <button :class="['nav-btn', { active: activeTab === 'sessions' }]" @click="activeTab = 'sessions'">
          🧩 会话管理
        </button>
        <button :class="['nav-btn', { active: activeTab === 'settings' }]" @click="activeTab = 'settings'">
          🎭 Soul & 配置
        </button>
        <button :class="['nav-btn', { active: activeTab === 'logs' }]" @click="activeTab = 'logs'">
          📜 实时日志
        </button>
      </nav>

      <div class="sidebar-footer">
        <div class="status-label">在线通道</div>
        <div class="pill-group">
          <span v-for="ch in overview.channels" :key="ch" class="pill pill-green">● {{ ch }}</span>
          <span class="pill pill-blue">● webui</span>
        </div>
        <div class="status-label" style="margin-top: 10px">
          权限：<strong class="accent">{{ overview.permission_mode }}</strong>
        </div>
      </div>
    </aside>

    <!-- Main Area -->
    <main class="main">
      <!-- Auth Banner -->
      <div v-if="needAuth" class="auth-card">
        <span>此 WebUI 已开启 Token 保护，请输入 WEBUI_TOKEN：</span>
        <input v-model="token" type="password" placeholder="输入 Token..." class="input-sm" />
        <button class="btn-primary" @click="saveTokenAndReload">验证</button>
      </div>

      <!-- Tab 1: Chat -->
      <section
        v-show="activeTab === 'chat'"
        :class="['panel', 'chat-panel', { dragging }]"
        @dragover.prevent="dragging = true"
        @dragleave.prevent="dragging = false"
        @drop.prevent="onDrop"
      >
        <header class="panel-header">
          <div>
            <h2>网页实时对话</h2>
            <span class="sub">支持 Markdown 渲染 · 图片/文件拖拽或粘贴上传 · SSE 流式输出</span>
          </div>
          <div class="header-actions">
            <span v-if="toolNote" class="tool-badge">{{ toolNote }}</span>
            <button v-if="chatSending" class="btn-danger" @click="stopChat">停止</button>
            <button class="btn-ghost" @click="resetWebSession">新建对话</button>
          </div>
        </header>

        <div ref="chatBoxRef" class="chat-messages">
          <div v-for="(m, idx) in messages" :key="idx" :class="['msg-row', m.role]">
            <div class="avatar">{{ m.role === 'user' ? '🧑' : '🐱' }}</div>
            <div class="bubble">
              <div v-if="m.role === 'assistant'" class="md-body" v-html="renderMarkdown(m.content)"></div>
              <div v-else-if="m.content" class="plain-user">{{ m.content }}</div>

              <div v-if="m.attachments && m.attachments.length" class="att-list">
                <template v-for="att in m.attachments" :key="att.id">
                  <a
                    v-if="att.kind === 'image'"
                    :href="withTokenUrl(att.url)"
                    target="_blank"
                    class="att-img-link"
                  >
                    <img :src="withTokenUrl(att.url)" :alt="att.filename" class="att-img" />
                  </a>
                  <a
                    v-else
                    :href="withTokenUrl(att.url)"
                    :download="att.filename"
                    class="att-file-card"
                  >
                    📄 {{ att.filename }}
                  </a>
                </template>
              </div>
            </div>
          </div>
        </div>

        <div v-if="pendingAttachments.length" class="pending-bar">
          <div v-for="(att, idx) in pendingAttachments" :key="att.id" class="pending-chip">
            <img v-if="att.kind === 'image'" :src="withTokenUrl(att.url)" class="pending-thumb" />
            <span>{{ att.filename }}</span>
            <button type="button" class="chip-close" @click="removePendingAttachment(idx)">×</button>
          </div>
        </div>

        <form class="chat-input-bar" @submit.prevent="sendChat">
          <input
            ref="fileInputRef"
            type="file"
            multiple
            style="display: none"
            @change="onFilePicked"
          />
          <button
            type="button"
            class="btn-ghost btn-upload"
            title="上传图片或文件"
            :disabled="uploading || chatSending"
            @click="fileInputRef?.click()"
          >
            {{ uploading ? '⏳' : '📎' }}
          </button>
          <input
            v-model="chatInput"
            type="text"
            placeholder="和小橘聊点什么，支持粘贴/拖拽图片与文件..."
            :disabled="chatSending"
            @paste="onPaste"
          />
          <button
            type="submit"
            class="btn-primary"
            :disabled="chatSending || (!chatInput.trim() && pendingAttachments.length === 0)"
          >
            {{ chatSending ? '生成中...' : '发送' }}
          </button>
        </form>
      </section>

      <!-- Tab 2: Sessions -->
      <section v-show="activeTab === 'sessions'" class="panel">
        <header class="panel-header">
          <div>
            <h2>跨平台会话管理</h2>
            <span class="sub">微信 / Telegram / WebUI 统一会话状态与权限控制</span>
          </div>
          <button class="btn-ghost" @click="loadSessions">刷新</button>
        </header>

        <div class="session-grid">
          <div v-if="sessions.length === 0" class="empty">暂无持久化会话记录。</div>
          <div v-for="s in sessions" :key="`${s.platform}:${s.chat_id}`" class="session-card">
            <div class="session-top">
              <span class="pill pill-blue">{{ s.platform }}</span>
              <span class="session-id">{{ s.chat_id }}</span>
              <span :class="['pill', s.active ? 'pill-green' : '']">{{ s.active ? '活跃' : '待唤醒' }}</span>
            </div>
            <div class="session-meta">
              <div><strong>模型：</strong>{{ s.model || '默认' }}</div>
              <div><strong>权限：</strong>{{ s.permission_mode }}</div>
              <div><strong>工作区：</strong>{{ (s.workspaces || []).join(', ') || '默认' }}</div>
              <div><strong>Conversation ID：</strong><code>{{ s.conversation_id || '新会话' }}</code></div>
            </div>
            <div class="session-actions">
              <select
                :value="s.permission_mode"
                @change="updateSession(s, { permission_mode: $event.target.value })"
              >
                <option value="ro">ro (只读)</option>
                <option value="rw">rw (读写)</option>
                <option value="turbo">turbo (全自动)</option>
              </select>
              <button class="btn-ghost" @click="updateSession(s, { reset: true })">重置上下文</button>
            </div>
          </div>
        </div>
      </section>

      <!-- Tab 3: Settings & Soul -->
      <section v-show="activeTab === 'settings'" class="panel">
        <header class="panel-header">
          <div>
            <h2>Soul 人设与全局配置</h2>
            <span class="sub">修改后自动写入 bot_gateway/.env 并实时生效</span>
          </div>
          <button class="btn-primary" @click="saveGlobalConfig">保存配置</button>
        </header>

        <div class="settings-form">
          <div class="field">
            <div class="field-label">
              <span>Soul 系统人设 (AGENT_SYSTEM_INSTRUCTIONS)</span>
              <div class="preset-btns">
                <button type="button" class="btn-xs" @click="formConfig.system_instructions = SOUL_PRESETS.catgirl">
                  🐱 傲娇猫娘（小橘）
                </button>
                <button type="button" class="btn-xs" @click="formConfig.system_instructions = SOUL_PRESETS.architect">
                  🧠 严谨架构师
                </button>
              </div>
            </div>
            <textarea v-model="formConfig.system_instructions" rows="5"></textarea>
          </div>

          <div class="field-row">
            <div class="field">
              <label>默认模型 (留空走默认)</label>
              <input v-model="formConfig.default_model" list="common-models" placeholder="如 Gemini 4 Hydrogen (Medium)" />
              <datalist id="common-models">
                <option v-for="m in overview.common_models" :key="m" :value="m" />
              </datalist>
            </div>

            <div class="field">
              <label>默认权限模式</label>
              <select v-model="formConfig.permission_mode">
                <option value="ro">ro — 只读安全</option>
                <option value="rw">rw — 读写与编辑</option>
                <option value="turbo">turbo — 全自动免确认</option>
              </select>
            </div>
          </div>

          <div class="field">
            <label>默认工作区路径（多个用英文逗号分隔）</label>
            <input v-model="formConfig.workspacesText" placeholder="/Users/yourname/projects/app" />
          </div>
        </div>
      </section>

      <!-- Tab 4: Logs -->
      <section v-show="activeTab === 'logs'" class="panel">
        <header class="panel-header">
          <div>
            <h2>网关运行日志</h2>
            <span class="sub">最近 150 行日志（gateway.log）</span>
          </div>
          <div class="header-actions">
            <input v-model="logFilter" class="input-sm" placeholder="关键词过滤..." />
            <label class="checkbox-label">
              <input v-model="autoRefreshLogs" type="checkbox" /> 自动刷新
            </label>
            <button class="btn-ghost" @click="loadLogs">刷新</button>
          </div>
        </header>

        <pre class="log-box"><div v-for="(line, i) in filteredLogs" :key="i" :class="logClass(line)">{{ line }}</div></pre>
      </section>
    </main>

    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.layout {
  display: flex;
  height: 100vh;
  overflow: hidden;
}

.sidebar {
  width: 248px;
  flex-shrink: 0;
  background: rgba(13, 18, 30, 0.92);
  border-right: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  padding: 20px 16px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 24px;
}

.brand-badge {
  width: 40px;
  height: 40px;
  border-radius: 12px;
  background: var(--accent-soft);
  border: 1px solid rgba(249, 115, 22, 0.4);
  display: grid;
  place-items: center;
  font-size: 20px;
}

.brand-title {
  font-weight: 700;
  font-size: 15px;
}

.brand-sub {
  font-size: 12px;
  color: var(--muted);
  margin-top: 2px;
}

.nav {
  display: flex;
  flex-direction: column;
  gap: 6px;
  flex: 1;
}

.nav-btn {
  text-align: left;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid transparent;
  background: transparent;
  cursor: pointer;
  font-size: 14px;
  color: var(--muted);
  transition: all 0.15s;
}

.nav-btn:hover {
  background: rgba(255, 255, 255, 0.04);
  color: var(--text);
}

.nav-btn.active {
  background: var(--accent-soft);
  border-color: rgba(249, 115, 22, 0.35);
  color: #fff;
  font-weight: 600;
}

.sidebar-footer {
  border-top: 1px solid var(--border);
  padding-top: 14px;
  font-size: 12px;
  color: var(--muted);
}

.status-label {
  margin-bottom: 6px;
}

.pill-group {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.pill {
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  background: rgba(148, 163, 184, 0.14);
  color: var(--text);
}

.pill-green {
  background: rgba(34, 197, 94, 0.15);
  color: #86efac;
}

.pill-blue {
  background: rgba(56, 189, 248, 0.15);
  color: #7dd3fc;
}

.accent {
  color: var(--accent);
}

.main {
  flex: 1;
  padding: 20px;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.auth-card {
  display: flex;
  align-items: center;
  gap: 10px;
  background: rgba(239, 68, 68, 0.14);
  border: 1px solid rgba(239, 68, 68, 0.4);
  padding: 10px 14px;
  border-radius: 10px;
  font-size: 13px;
}

.panel {
  flex: 1;
  background: var(--panel);
  backdrop-filter: blur(12px);
  border: 1px solid var(--border);
  border-radius: 16px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.panel.dragging {
  border-color: var(--accent);
  box-shadow: 0 0 0 2px var(--accent-soft);
}

.panel-header {
  padding: 16px 20px;
  border-bottom: 1px solid var(--border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.panel-header h2 {
  margin: 0;
  font-size: 16px;
}

.sub {
  font-size: 12px;
  color: var(--muted);
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.tool-badge {
  font-size: 12px;
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(56, 189, 248, 0.15);
  color: #7dd3fc;
}

.chat-messages {
  flex: 1;
  padding: 20px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.msg-row {
  display: flex;
  gap: 10px;
  max-width: 85%;
}

.msg-row.user {
  align-self: flex-end;
  flex-direction: row-reverse;
}

.avatar {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.06);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}

.bubble {
  padding: 10px 14px;
  border-radius: 14px;
  background: rgba(30, 41, 59, 0.9);
  border: 1px solid var(--border);
  line-height: 1.6;
  font-size: 14px;
  overflow-wrap: anywhere;
}

.plain-user {
  white-space: pre-wrap;
}

.msg-row.user .bubble {
  background: var(--accent-soft);
  border-color: rgba(249, 115, 22, 0.35);
}

.md-body :deep(p) {
  margin: 0 0 8px;
}

.md-body :deep(p:last-child) {
  margin-bottom: 0;
}

.md-body :deep(h1),
.md-body :deep(h2),
.md-body :deep(h3) {
  margin: 10px 0 6px;
  font-size: 15px;
}

.md-body :deep(pre) {
  background: rgba(10, 14, 24, 0.95);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 10px 12px;
  overflow-x: auto;
  font-size: 12.5px;
  margin: 8px 0;
}

.md-body :deep(code) {
  background: rgba(148, 163, 184, 0.16);
  padding: 1px 5px;
  border-radius: 5px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12.5px;
}

.md-body :deep(pre code) {
  background: transparent;
  padding: 0;
}

.md-body :deep(ul),
.md-body :deep(ol) {
  margin: 6px 0;
  padding-left: 20px;
}

.md-body :deep(table) {
  border-collapse: collapse;
  margin: 8px 0;
  font-size: 13px;
}

.md-body :deep(th),
.md-body :deep(td) {
  border: 1px solid var(--border);
  padding: 5px 10px;
}

.md-body :deep(a) {
  color: var(--blue);
}

.att-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}

.att-img-link {
  display: block;
}

.att-img {
  max-width: 260px;
  max-height: 220px;
  border-radius: 10px;
  border: 1px solid var(--border);
  object-fit: cover;
  display: block;
}

.att-file-card {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border-radius: 8px;
  background: rgba(15, 23, 42, 0.8);
  border: 1px solid var(--border);
  color: var(--blue);
  text-decoration: none;
  font-size: 12.5px;
}

.pending-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 8px 20px 0;
}

.pending-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: rgba(30, 41, 59, 0.9);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 4px 8px;
  font-size: 12px;
}

.pending-thumb {
  width: 22px;
  height: 22px;
  border-radius: 4px;
  object-fit: cover;
}

.chip-close {
  background: transparent;
  border: none;
  cursor: pointer;
  color: var(--muted);
  font-size: 14px;
  padding: 0 2px;
}

.chat-input-bar {
  display: flex;
  gap: 10px;
  padding: 14px 20px;
  border-top: 1px solid var(--border);
}

.btn-upload {
  padding: 9px 12px;
}

.chat-input-bar input[type='text'],
.field input,
.field textarea,
.field select,
.session-actions select,
.input-sm {
  background: rgba(15, 23, 42, 0.85);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 10px 12px;
  font-size: 14px;
  outline: none;
}

.chat-input-bar input[type='text'] {
  flex: 1;
}

.input-sm {
  padding: 6px 10px;
  font-size: 13px;
}

.btn-primary,
.btn-ghost,
.btn-danger,
.btn-xs {
  border-radius: 10px;
  padding: 9px 16px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid transparent;
  transition: opacity 0.15s;
}

.btn-primary {
  background: var(--accent);
  color: #fff;
}

.btn-primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-ghost {
  background: rgba(255, 255, 255, 0.05);
  border-color: var(--border);
}

.btn-danger {
  background: rgba(239, 68, 68, 0.2);
  border-color: rgba(239, 68, 68, 0.45);
  color: #fca5a5;
}

.btn-xs {
  padding: 4px 10px;
  font-size: 12px;
  background: rgba(255, 255, 255, 0.06);
  border-color: var(--border);
}

.session-grid {
  padding: 20px;
  overflow-y: auto;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 14px;
}

.session-card {
  background: rgba(15, 23, 42, 0.72);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.session-top {
  display: flex;
  align-items: center;
  gap: 8px;
}

.session-id {
  font-size: 12px;
  color: var(--muted);
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
}

.session-meta {
  font-size: 12.5px;
  color: var(--muted);
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.session-actions {
  display: flex;
  gap: 8px;
  margin-top: auto;
}

.session-actions select {
  padding: 6px 10px;
  font-size: 12px;
  flex: 1;
}

.settings-form {
  padding: 20px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  flex: 1;
}

.field label,
.field-label {
  font-size: 13px;
  color: var(--muted);
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.preset-btns {
  display: flex;
  gap: 6px;
}

.field-row {
  display: flex;
  gap: 16px;
}

.log-box {
  flex: 1;
  margin: 0;
  padding: 16px 20px;
  overflow: auto;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
  line-height: 1.5;
  color: #cbd5e1;
}

.log-err {
  color: #fca5a5;
}

.log-warn {
  color: #fcd34d;
}

.checkbox-label {
  font-size: 12px;
  color: var(--muted);
  display: flex;
  align-items: center;
  gap: 4px;
}

.empty {
  color: var(--muted);
  font-size: 14px;
}

.toast {
  position: fixed;
  right: 24px;
  bottom: 24px;
  background: #1e293b;
  border: 1px solid rgba(249, 115, 22, 0.5);
  padding: 10px 16px;
  border-radius: 10px;
  font-size: 13px;
  box-shadow: 0 10px 25px rgba(0, 0, 0, 0.4);
}
</style>
