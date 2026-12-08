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

const chatInput = ref('')
const chatSending = ref(false)
const uploading = ref(false)
const dragging = ref(false)
const toolNote = ref('')
const chatBoxRef = ref(null)
const fileInputRef = ref(null)
const textareaRef = ref(null)
const pendingAttachments = ref([])
const messages = ref([])

const sessions = ref([])
const formConfig = ref({
  system_instructions: '',
  default_model: '',
  permission_mode: 'turbo',
  workspacesText: '',
})

const logLines = ref([])
const logFilter = ref('')
const autoRefreshLogs = ref(true)
let logTimer = null

const QUICK_PROMPTS = [
  '在干嘛呢，小橘？',
  '帮我看看当前工作区有什么文件',
  '用 Python 写一个快速排序并解释复杂度',
]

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

function autoResizeTextarea() {
  const el = textareaRef.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 140)}px`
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

function onComposerKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    sendChat()
  }
}

function useQuickPrompt(text) {
  chatInput.value = text
  sendChat()
}

async function sendChat() {
  const text = chatInput.value.trim()
  const atts = [...pendingAttachments.value]
  if ((!text && atts.length === 0) || chatSending.value) return

  chatInput.value = ''
  nextTick(autoResizeTextarea)
  pendingAttachments.value = []
  messages.value.push({
    role: 'user',
    content: text,
    attachments: atts,
  })
  messages.value.push({
    role: 'assistant',
    content: '',
    streaming: true,
    attachments: [],
  })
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
            messages.value[msgIdx].streaming = false
            toolNote.value = ''
            scrollToBottom()
          } else if (currentEvent === 'error') {
            messages.value[msgIdx].content = `出错：${payload.message}`
            messages.value[msgIdx].streaming = false
            toolNote.value = ''
          }
        }
      }
    }
  } catch (err) {
    messages.value[msgIdx].content = `请求异常：${err.message}`
    messages.value[msgIdx].streaming = false
  } finally {
    if (messages.value[msgIdx]) messages.value[msgIdx].streaming = false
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
    messages.value = []
    await loadSessions()
    showToast('已开启新对话')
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
    showToast('配置已保存并立即生效')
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
  <div class="shell">
    <!-- Desktop Sidebar -->
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M12 3l2.5 5.5L20 11l-5.5 2.5L12 19l-2.5-5.5L4 11l5.5-2.5L12 3z" />
          </svg>
        </div>
        <div>
          <div class="brand-name">Antigravity</div>
          <div class="brand-sub">ChatBot · v{{ overview.version }}</div>
        </div>
      </div>

      <nav class="nav">
        <button :class="['nav-item', { active: activeTab === 'chat' }]" @click="activeTab = 'chat'">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
            <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
          </svg>
          <span>对话</span>
        </button>
        <button :class="['nav-item', { active: activeTab === 'sessions' }]" @click="activeTab = 'sessions'">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
            <rect x="3" y="3" width="7" height="7" rx="1.5" />
            <rect x="14" y="3" width="7" height="7" rx="1.5" />
            <rect x="3" y="14" width="7" height="7" rx="1.5" />
            <rect x="14" y="14" width="7" height="7" rx="1.5" />
          </svg>
          <span>会话</span>
        </button>
        <button :class="['nav-item', { active: activeTab === 'settings' }]" @click="activeTab = 'settings'">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
            <circle cx="12" cy="12" r="3" />
            <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.79 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
          </svg>
          <span>Soul & 设置</span>
        </button>
        <button :class="['nav-item', { active: activeTab === 'logs' }]" @click="activeTab = 'logs'">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
            <polyline points="4 17 10 11 4 5" />
            <line x1="12" y1="19" x2="20" y2="19" />
          </svg>
          <span>日志</span>
        </button>
      </nav>

      <div class="sidebar-footer">
        <div class="meta-row">
          <span class="meta-k">后端</span>
          <span class="meta-v">{{ overview.backend.toUpperCase() }}</span>
        </div>
        <div class="meta-row">
          <span class="meta-k">权限</span>
          <span class="meta-v accent-text">{{ overview.permission_mode }}</span>
        </div>
        <div class="channel-dots">
          <span v-for="ch in overview.channels" :key="ch" class="dot-tag">
            <i class="dot green" />{{ ch }}
          </span>
          <span class="dot-tag"><i class="dot blue" />web</span>
        </div>
      </div>
    </aside>

    <!-- Main Workspace -->
    <div class="workspace">
      <!-- Mobile Header -->
      <header class="mobile-header">
        <div class="mobile-brand">
          <span class="brand-mark sm">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M12 3l2.5 5.5L20 11l-5.5 2.5L12 19l-2.5-5.5L4 11l5.5-2.5L12 3z" />
            </svg>
          </span>
          <span>Antigravity</span>
          <span class="badge-mode">{{ overview.permission_mode }}</span>
        </div>
        <div class="mobile-actions">
          <button v-if="activeTab === 'chat'" class="icon-btn" title="新建对话" @click="resetWebSession">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="12" y1="5" x2="12" y2="19" />
              <line x1="5" y1="12" x2="19" y2="12" />
            </svg>
          </button>
        </div>
      </header>

      <!-- Auth Banner -->
      <div v-if="needAuth" class="auth-banner">
        <span>已启用 Token 保护</span>
        <input v-model="token" type="password" placeholder="输入 WEBUI_TOKEN" class="input-compact" />
        <button class="btn-accent sm" @click="saveTokenAndReload">验证</button>
      </div>

      <!-- Tab 1: Chat -->
      <section
        v-show="activeTab === 'chat'"
        :class="['view', 'chat-view', { dragging }]"
        @dragover.prevent="dragging = true"
        @dragleave.prevent="dragging = false"
        @drop.prevent="onDrop"
      >
        <div class="view-topbar desktop-only">
          <div class="topbar-left">
            <h1>对话</h1>
            <span v-if="toolNote" class="tool-pill">
              <span class="pulse" />{{ toolNote }}
            </span>
          </div>
          <div class="topbar-right">
            <button v-if="chatSending" class="btn-stop" @click="stopChat">停止生成</button>
            <button class="btn-subtle" @click="resetWebSession">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <line x1="12" y1="5" x2="12" y2="19" />
                <line x1="5" y1="12" x2="19" y2="12" />
              </svg>
              新对话
            </button>
          </div>
        </div>

        <div ref="chatBoxRef" class="chat-scroll">
          <!-- Empty Welcome State -->
          <div v-if="messages.length === 0" class="welcome">
            <div class="welcome-orb">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                <path d="M12 3l2.5 5.5L20 11l-5.5 2.5L12 19l-2.5-5.5L4 11l5.5-2.5L12 3z" />
              </svg>
            </div>
            <h2>有什么可以帮你的？</h2>
            <p>支持流式回复、Markdown 排版、图片与文件分析</p>
            <div class="quick-chips">
              <button
                v-for="qp in QUICK_PROMPTS"
                :key="qp"
                class="quick-chip"
                @click="useQuickPrompt(qp)"
              >
                {{ qp }}
              </button>
            </div>
          </div>

          <!-- Message Stream -->
          <div v-else class="chat-container">
            <div v-for="(m, idx) in messages" :key="idx" :class="['msg', m.role]">
              <div v-if="m.role === 'assistant'" class="bot-avatar">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="M12 3l2.5 5.5L20 11l-5.5 2.5L12 19l-2.5-5.5L4 11l5.5-2.5L12 3z" />
                </svg>
              </div>
              <div class="msg-body">
                <div v-if="m.role === 'assistant'" class="md-content">
                  <div v-if="m.streaming && !m.content" class="thinking">
                    <span /><span /><span />
                  </div>
                  <div v-else v-html="renderMarkdown(m.content)" />
                </div>
                <div v-else-if="m.content" class="user-text">{{ m.content }}</div>

                <div v-if="m.attachments && m.attachments.length" class="att-grid">
                  <template v-for="att in m.attachments" :key="att.id">
                    <a
                      v-if="att.kind === 'image'"
                      :href="withTokenUrl(att.url)"
                      target="_blank"
                      class="att-img-wrap"
                    >
                      <img :src="withTokenUrl(att.url)" :alt="att.filename" />
                    </a>
                    <a
                      v-else
                      :href="withTokenUrl(att.url)"
                      :download="att.filename"
                      class="att-file-pill"
                    >
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                        <polyline points="14 2 14 8 20 8" />
                      </svg>
                      <span>{{ att.filename }}</span>
                    </a>
                  </template>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Floating Composer -->
        <div class="composer-wrap">
          <div v-if="toolNote" class="mobile-tool-pill mobile-only">
            <span class="pulse" />{{ toolNote }}
          </div>
          <div class="composer">
            <div v-if="pendingAttachments.length" class="pending-strip">
              <div v-for="(att, idx) in pendingAttachments" :key="att.id" class="pending-item">
                <img v-if="att.kind === 'image'" :src="withTokenUrl(att.url)" />
                <span v-else class="file-dot">FILE</span>
                <span class="pending-name">{{ att.filename }}</span>
                <button type="button" class="remove-btn" @click="removePendingAttachment(idx)">×</button>
              </div>
            </div>

            <div class="composer-row">
              <input
                ref="fileInputRef"
                type="file"
                multiple
                hidden
                @change="onFilePicked"
              />
              <button
                type="button"
                class="icon-btn"
                title="上传图片或文件"
                :disabled="uploading || chatSending"
                @click="fileInputRef?.click()"
              >
                <svg v-if="!uploading" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
                  <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
                </svg>
                <span v-else class="spin-dot" />
              </button>

              <textarea
                ref="textareaRef"
                v-model="chatInput"
                rows="1"
                placeholder="发送消息、粘贴截图或拖拽文件..."
                :disabled="chatSending"
                @input="autoResizeTextarea"
                @keydown="onComposerKeydown"
                @paste="onPaste"
              />

              <button
                v-if="chatSending"
                type="button"
                class="send-btn stop"
                title="停止生成"
                @click="stopChat"
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
                  <rect x="6" y="6" width="12" height="12" rx="2" />
                </svg>
              </button>
              <button
                v-else
                type="button"
                class="send-btn"
                :disabled="!chatInput.trim() && pendingAttachments.length === 0"
                title="发送 (Enter)"
                @click="sendChat"
              >
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3">
                  <line x1="12" y1="19" x2="12" y2="5" />
                  <polyline points="5 12 12 5 19 12" />
                </svg>
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- Tab 2: Sessions -->
      <section v-show="activeTab === 'sessions'" class="view scroll-view">
        <div class="view-topbar">
          <div class="topbar-left">
            <h1>会话管理</h1>
          </div>
          <button class="btn-subtle" @click="loadSessions">刷新</button>
        </div>

        <div class="content-wrap">
          <div v-if="sessions.length === 0" class="empty-box">暂无持久化会话记录</div>
          <div class="cards-grid">
            <div v-for="s in sessions" :key="`${s.platform}:${s.chat_id}`" class="card">
              <div class="card-head">
                <span class="tag blue">{{ s.platform }}</span>
                <span class="card-id">{{ s.chat_id }}</span>
                <span :class="['tag', s.active ? 'green' : '']">{{ s.active ? '活跃' : '待唤醒' }}</span>
              </div>
              <div class="card-kv">
                <div><span>模型</span><b>{{ s.model || '默认' }}</b></div>
                <div><span>权限</span><b>{{ s.permission_mode }}</b></div>
                <div><span>工作区</span><b>{{ (s.workspaces || []).join(', ') || '默认' }}</b></div>
                <div><span>会话 ID</span><code>{{ s.conversation_id ? s.conversation_id.slice(0, 14) + '…' : '新会话' }}</code></div>
              </div>
              <div class="card-foot">
                <select
                  :value="s.permission_mode"
                  @change="updateSession(s, { permission_mode: $event.target.value })"
                >
                  <option value="ro">ro · 只读</option>
                  <option value="rw">rw · 读写</option>
                  <option value="turbo">turbo · 全自动</option>
                </select>
                <button class="btn-subtle" @click="updateSession(s, { reset: true })">重置</button>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- Tab 3: Soul & Settings -->
      <section v-show="activeTab === 'settings'" class="view scroll-view">
        <div class="view-topbar">
          <div class="topbar-left">
            <h1>Soul & 配置</h1>
          </div>
          <button class="btn-accent" @click="saveGlobalConfig">保存生效</button>
        </div>

        <div class="content-wrap narrow">
          <div class="form-card">
            <div class="form-group">
              <div class="group-head">
                <label>Soul 系统人设</label>
                <div class="preset-row">
                  <button type="button" class="btn-chip" @click="formConfig.system_instructions = SOUL_PRESETS.catgirl">
                    傲娇猫娘 · 小橘
                  </button>
                  <button type="button" class="btn-chip" @click="formConfig.system_instructions = SOUL_PRESETS.architect">
                    严谨架构师
                  </button>
                </div>
              </div>
              <textarea v-model="formConfig.system_instructions" rows="5" />
            </div>

            <div class="form-grid-2">
              <div class="form-group">
                <label>默认模型</label>
                <input v-model="formConfig.default_model" list="common-models" placeholder="留空走默认" />
                <datalist id="common-models">
                  <option v-for="m in overview.common_models" :key="m" :value="m" />
                </datalist>
              </div>

              <div class="form-group">
                <label>默认权限模式</label>
                <select v-model="formConfig.permission_mode">
                  <option value="ro">ro · 只读安全</option>
                  <option value="rw">rw · 读写编辑</option>
                  <option value="turbo">turbo · 全自动免确认</option>
                </select>
              </div>
            </div>

            <div class="form-group">
              <label>默认工作区路径（逗号分隔）</label>
              <input v-model="formConfig.workspacesText" placeholder="/Users/yourname/projects/app" />
            </div>
          </div>
        </div>
      </section>

      <!-- Tab 4: Logs -->
      <section v-show="activeTab === 'logs'" class="view">
        <div class="view-topbar">
          <div class="topbar-left">
            <h1>运行日志</h1>
          </div>
          <div class="topbar-right">
            <input v-model="logFilter" class="input-compact" placeholder="过滤..." />
            <label class="toggle">
              <input v-model="autoRefreshLogs" type="checkbox" />
              <span>自动</span>
            </label>
            <button class="btn-subtle" @click="loadLogs">刷新</button>
          </div>
        </div>

        <div class="log-container">
          <pre class="log-pre"><div v-for="(line, i) in filteredLogs" :key="i" :class="logClass(line)">{{ line }}</div></pre>
        </div>
      </section>

      <!-- Mobile Bottom Tab Bar -->
      <nav class="mobile-tabbar">
        <button :class="['tab-btn', { active: activeTab === 'chat' }]" @click="activeTab = 'chat'">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
            <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
          </svg>
          <span>对话</span>
        </button>
        <button :class="['tab-btn', { active: activeTab === 'sessions' }]" @click="activeTab = 'sessions'">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
            <rect x="3" y="3" width="7" height="7" rx="1.5" />
            <rect x="14" y="3" width="7" height="7" rx="1.5" />
            <rect x="3" y="14" width="7" height="7" rx="1.5" />
            <rect x="14" y="14" width="7" height="7" rx="1.5" />
          </svg>
          <span>会话</span>
        </button>
        <button :class="['tab-btn', { active: activeTab === 'settings' }]" @click="activeTab = 'settings'">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
            <circle cx="12" cy="12" r="3" />
            <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.79 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
          </svg>
          <span>设置</span>
        </button>
        <button :class="['tab-btn', { active: activeTab === 'logs' }]" @click="activeTab = 'logs'">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
            <polyline points="4 17 10 11 4 5" />
            <line x1="12" y1="19" x2="20" y2="19" />
          </svg>
          <span>日志</span>
        </button>
      </nav>
    </div>

    <transition name="fade">
      <div v-if="toast" class="toast">{{ toast }}</div>
    </transition>
  </div>
</template>

<style scoped>
.shell {
  display: flex;
  height: 100%;
  width: 100%;
  overflow: hidden;
}

/* Sidebar */
.sidebar {
  width: 236px;
  flex-shrink: 0;
  background: var(--bg-elevated);
  border-right: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  padding: 20px 14px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 0 6px;
  margin-bottom: 24px;
}

.brand-mark {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: linear-gradient(135deg, rgba(249, 115, 22, 0.24), rgba(249, 115, 22, 0.06));
  border: 1px solid rgba(249, 115, 22, 0.35);
  color: var(--accent-hover);
  display: grid;
  place-items: center;
}

.brand-mark.sm {
  width: 26px;
  height: 26px;
  border-radius: 8px;
}

.brand-name {
  font-size: 14px;
  font-weight: 600;
  letter-spacing: -0.01em;
}

.brand-sub {
  font-size: 11.5px;
  color: var(--text-muted);
  margin-top: 1px;
}

.nav {
  display: flex;
  flex-direction: column;
  gap: 4px;
  flex: 1;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 12px;
  border-radius: var(--radius-md);
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-secondary);
  font-size: 13.5px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
}

.nav-item:hover {
  background: rgba(255, 255, 255, 0.04);
  color: var(--text);
}

.nav-item.active {
  background: rgba(255, 255, 255, 0.07);
  border-color: var(--border);
  color: var(--text);
}

.sidebar-footer {
  border-top: 1px solid var(--border);
  padding: 14px 6px 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  font-size: 12px;
}

.meta-row {
  display: flex;
  justify-content: space-between;
  color: var(--text-muted);
}

.meta-v {
  color: var(--text-secondary);
  font-weight: 500;
}

.accent-text {
  color: var(--accent-hover);
}

.channel-dots {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 4px;
}

.dot-tag {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--border);
  font-size: 11px;
  color: var(--text-secondary);
}

.dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.dot.green {
  background: var(--green);
  box-shadow: 0 0 6px rgba(34, 197, 94, 0.6);
}

.dot.blue {
  background: var(--blue);
}

/* Workspace */
.workspace {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  height: 100%;
  position: relative;
}

.mobile-header,
.mobile-tabbar,
.mobile-only {
  display: none;
}

.auth-banner {
  margin: 12px 20px 0;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  background: rgba(239, 68, 68, 0.12);
  border: 1px solid rgba(239, 68, 68, 0.3);
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 13px;
}

.view {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.view.dragging::after {
  content: '松开即可上传文件到对话';
  position: absolute;
  inset: 14px;
  border-radius: var(--radius-lg);
  border: 2px dashed var(--accent);
  background: rgba(9, 9, 11, 0.85);
  display: grid;
  place-items: center;
  font-size: 15px;
  font-weight: 500;
  color: var(--accent-hover);
  z-index: 20;
  pointer-events: none;
}

.view-topbar {
  height: 58px;
  padding: 0 24px;
  border-bottom: 1px solid var(--border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-shrink: 0;
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.view-topbar h1 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
}

.topbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.tool-pill,
.mobile-tool-pill {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(56, 189, 248, 0.1);
  border: 1px solid rgba(56, 189, 248, 0.25);
  color: #7dd3fc;
  font-size: 12px;
}

.pulse {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--blue);
  animation: pulse 1.2s infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.3; }
}

/* Chat Area */
.chat-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 24px 20px 16px;
}

.welcome {
  max-width: 620px;
  margin: 8vh auto 0;
  text-align: center;
  padding: 0 16px;
}

.welcome-orb {
  width: 56px;
  height: 56px;
  margin: 0 auto 18px;
  border-radius: 16px;
  background: linear-gradient(135deg, rgba(249, 115, 22, 0.22), rgba(249, 115, 22, 0.04));
  border: 1px solid rgba(249, 115, 22, 0.35);
  color: var(--accent-hover);
  display: grid;
  place-items: center;
}

.welcome h2 {
  margin: 0 0 8px;
  font-size: 22px;
  font-weight: 600;
  letter-spacing: -0.02em;
}

.welcome p {
  margin: 0 0 24px;
  font-size: 13.5px;
  color: var(--text-muted);
}

.quick-chips {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
}

.quick-chip {
  padding: 8px 14px;
  border-radius: 999px;
  background: var(--bg-surface);
  border: 1px solid var(--border);
  font-size: 13px;
  color: var(--text-secondary);
  cursor: pointer;
  transition: all 0.15s ease;
}

.quick-chip:hover {
  border-color: var(--border-strong);
  color: var(--text);
  background: rgba(255, 255, 255, 0.06);
}

.chat-container {
  max-width: 780px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 22px;
}

.msg {
  display: flex;
  gap: 12px;
  align-items: flex-start;
}

.msg.user {
  justify-content: flex-end;
}

.bot-avatar {
  width: 28px;
  height: 28px;
  border-radius: 9px;
  background: var(--accent-soft);
  border: 1px solid rgba(249, 115, 22, 0.3);
  color: var(--accent-hover);
  display: grid;
  place-items: center;
  flex-shrink: 0;
  margin-top: 2px;
}

.msg-body {
  max-width: 85%;
  min-width: 0;
}

.msg.user .msg-body {
  background: var(--bg-surface);
  border: 1px solid var(--border);
  border-radius: 16px 16px 4px 16px;
  padding: 10px 14px;
}

.msg.assistant .msg-body {
  flex: 1;
  max-width: 100%;
  padding-top: 2px;
}

.user-text {
  white-space: pre-wrap;
  font-size: 14.5px;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.thinking {
  display: inline-flex;
  gap: 5px;
  padding: 8px 2px;
}

.thinking span {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--text-muted);
  animation: bounce 1.1s infinite ease-in-out;
}

.thinking span:nth-child(2) { animation-delay: 0.15s; }
.thinking span:nth-child(3) { animation-delay: 0.3s; }

@keyframes bounce {
  0%, 80%, 100% { transform: scale(0.7); opacity: 0.4; }
  40% { transform: scale(1); opacity: 1; }
}

/* Markdown Styling */
.md-content {
  font-size: 14.5px;
  line-height: 1.65;
  color: var(--text);
  overflow-wrap: anywhere;
}

.md-content :deep(p) {
  margin: 0 0 10px;
}

.md-content :deep(p:last-child) {
  margin-bottom: 0;
}

.md-content :deep(h1),
.md-content :deep(h2),
.md-content :deep(h3) {
  margin: 14px 0 8px;
  font-size: 15.5px;
  font-weight: 600;
}

.md-content :deep(pre) {
  background: #0f0f13;
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  padding: 12px 14px;
  overflow-x: auto;
  font-size: 13px;
  line-height: 1.5;
  margin: 10px 0;
}

.md-content :deep(code) {
  background: rgba(255, 255, 255, 0.08);
  padding: 2px 5px;
  border-radius: 5px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12.5px;
}

.md-content :deep(pre code) {
  background: transparent;
  padding: 0;
}

.md-content :deep(ul),
.md-content :deep(ol) {
  margin: 6px 0 10px;
  padding-left: 20px;
}

.md-content :deep(blockquote) {
  margin: 8px 0;
  padding-left: 12px;
  border-left: 2px solid var(--accent);
  color: var(--text-secondary);
}

.md-content :deep(table) {
  border-collapse: collapse;
  margin: 10px 0;
  font-size: 13px;
  width: 100%;
  display: block;
  overflow-x: auto;
}

.md-content :deep(th),
.md-content :deep(td) {
  border: 1px solid var(--border);
  padding: 6px 10px;
}

.md-content :deep(a) {
  color: var(--accent-hover);
  text-decoration: none;
}

.md-content :deep(a:hover) {
  text-decoration: underline;
}

/* Attachments */
.att-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}

.att-img-wrap img {
  max-width: min(280px, 100%);
  max-height: 220px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border);
  object-fit: cover;
  display: block;
}

.att-file-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 11px;
  border-radius: var(--radius-sm);
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  color: var(--text-secondary);
  text-decoration: none;
  font-size: 12.5px;
}

/* Composer */
.composer-wrap {
  padding: 8px 20px 18px;
  flex-shrink: 0;
}

.composer {
  max-width: 780px;
  margin: 0 auto;
  background: var(--bg-surface);
  border: 1px solid var(--border-strong);
  border-radius: 20px;
  padding: 8px 10px;
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.35);
  transition: border-color 0.15s ease;
}

.composer:focus-within {
  border-color: rgba(249, 115, 22, 0.5);
}

.pending-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 4px 4px 8px;
}

.pending-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 4px 8px;
  font-size: 12px;
  max-width: 200px;
}

.pending-item img {
  width: 20px;
  height: 20px;
  border-radius: 4px;
  object-fit: cover;
}

.file-dot {
  font-size: 10px;
  padding: 1px 4px;
  border-radius: 4px;
  background: rgba(56, 189, 248, 0.2);
  color: #7dd3fc;
}

.pending-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.remove-btn {
  background: none;
  border: none;
  color: var(--text-muted);
  cursor: pointer;
  font-size: 14px;
  padding: 0 2px;
}

.composer-row {
  display: flex;
  align-items: flex-end;
  gap: 8px;
}

.composer-row textarea {
  flex: 1;
  background: transparent;
  border: none;
  outline: none;
  resize: none;
  padding: 7px 4px;
  font-size: 14.5px;
  line-height: 1.45;
  max-height: 140px;
}

.icon-btn {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  display: grid;
  place-items: center;
  cursor: pointer;
  flex-shrink: 0;
  transition: background 0.15s;
}

.icon-btn:hover {
  background: rgba(255, 255, 255, 0.06);
  color: var(--text);
}

.send-btn {
  width: 36px;
  height: 36px;
  border-radius: 12px;
  border: none;
  background: var(--accent);
  color: #fff;
  display: grid;
  place-items: center;
  cursor: pointer;
  flex-shrink: 0;
  transition: opacity 0.15s, transform 0.1s;
}

.send-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.send-btn.stop {
  background: var(--red);
}

.spin-dot {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 2px solid var(--text-muted);
  border-top-color: var(--accent);
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

/* Other Views */
.scroll-view {
  overflow-y: auto;
}

.content-wrap {
  padding: 20px 24px 32px;
}

.content-wrap.narrow {
  max-width: 760px;
  width: 100%;
  margin: 0 auto;
}

.cards-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 14px;
}

.card,
.form-card {
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 16px;
}

.card {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.card-head {
  display: flex;
  align-items: center;
  gap: 8px;
}

.card-id {
  flex: 1;
  font-size: 12.5px;
  color: var(--text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
}

.tag {
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  background: rgba(255, 255, 255, 0.07);
  color: var(--text-secondary);
}

.tag.blue { background: rgba(56, 189, 248, 0.14); color: #7dd3fc; }
.tag.green { background: rgba(34, 197, 94, 0.14); color: #86efac; }

.card-kv {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 12.5px;
}

.card-kv > div {
  display: flex;
  justify-content: space-between;
  gap: 12px;
}

.card-kv span {
  color: var(--text-muted);
  flex-shrink: 0;
}

.card-kv b,
.card-kv code {
  color: var(--text-secondary);
  font-weight: 500;
  text-align: right;
  overflow: hidden;
  text-overflow: ellipsis;
}

.card-foot {
  display: flex;
  gap: 8px;
  margin-top: auto;
}

.card-foot select {
  flex: 1;
}

.form-card {
  display: flex;
  flex-direction: column;
  gap: 18px;
  padding: 20px;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.form-group label {
  font-size: 13px;
  color: var(--text-secondary);
  font-weight: 500;
}

.group-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.preset-row {
  display: flex;
  gap: 6px;
}

.form-grid-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
}

input,
select,
textarea {
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  padding: 10px 12px;
  font-size: 13.5px;
  outline: none;
}

input:focus,
select:focus,
textarea:focus {
  border-color: rgba(249, 115, 22, 0.5);
}

.input-compact {
  padding: 6px 10px;
  font-size: 12.5px;
  border-radius: var(--radius-sm);
  width: 130px;
}

.btn-accent,
.btn-subtle,
.btn-stop,
.btn-chip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  border-radius: var(--radius-sm);
  padding: 7px 14px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  border: 1px solid transparent;
}

.btn-accent {
  background: var(--accent);
  color: #fff;
}

.btn-subtle {
  background: rgba(255, 255, 255, 0.05);
  border-color: var(--border);
  color: var(--text-secondary);
}

.btn-subtle:hover {
  color: var(--text);
  background: rgba(255, 255, 255, 0.08);
}

.btn-stop {
  background: rgba(239, 68, 68, 0.16);
  border-color: rgba(239, 68, 68, 0.35);
  color: #fca5a5;
}

.btn-chip {
  padding: 4px 10px;
  font-size: 12px;
  background: rgba(255, 255, 255, 0.05);
  border-color: var(--border);
  color: var(--text-secondary);
}

.log-container {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 14px 20px;
}

.log-pre {
  margin: 0;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
  line-height: 1.55;
  color: var(--text-secondary);
}

.log-err { color: #fca5a5; }
.log-warn { color: #fcd34d; }

.toggle {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12.5px;
  color: var(--text-secondary);
}

.empty-box {
  text-align: center;
  color: var(--text-muted);
  padding: 40px 0;
  font-size: 14px;
}

.toast {
  position: fixed;
  top: 18px;
  left: 50%;
  transform: translateX(-50%);
  background: var(--bg-surface);
  border: 1px solid var(--border-strong);
  padding: 8px 16px;
  border-radius: 999px;
  font-size: 13px;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.45);
  z-index: 50;
}

/* Mobile Responsive Layout */
@media (max-width: 768px) {
  .sidebar,
  .desktop-only {
    display: none !important;
  }

  .mobile-only {
    display: inline-flex;
  }

  .mobile-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    height: 52px;
    padding: 0 16px;
    padding-top: env(safe-area-inset-top);
    background: var(--bg-glass);
    backdrop-filter: blur(16px);
    border-bottom: 1px solid var(--border);
    flex-shrink: 0;
  }

  .mobile-brand {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 15px;
    font-weight: 600;
  }

  .badge-mode {
    font-size: 10.5px;
    padding: 2px 7px;
    border-radius: 999px;
    background: var(--accent-soft);
    color: var(--accent-hover);
    font-weight: 500;
  }

  .view-topbar {
    padding: 0 16px;
    height: 52px;
  }

  .chat-scroll {
    padding: 14px 14px 10px;
  }

  .msg-body {
    max-width: 90%;
  }

  .composer-wrap {
    padding: 6px 12px 10px;
  }

  .mobile-tool-pill {
    margin-bottom: 6px;
  }

  .content-wrap {
    padding: 14px;
  }

  .cards-grid,
  .form-grid-2 {
    grid-template-columns: 1fr;
  }

  .input-compact {
    width: 96px;
  }

  .mobile-tabbar {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    background: var(--bg-glass);
    backdrop-filter: blur(16px);
    border-top: 1px solid var(--border);
    padding-bottom: env(safe-area-inset-bottom);
    flex-shrink: 0;
  }

  .tab-btn {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 3px;
    padding: 8px 0;
    background: transparent;
    border: none;
    color: var(--text-muted);
    font-size: 11px;
    cursor: pointer;
  }

  .tab-btn.active {
    color: var(--accent-hover);
  }
}
</style>
