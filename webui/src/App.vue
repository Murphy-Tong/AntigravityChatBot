<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { marked } from "marked";
import DOMPurify from "dompurify";

marked.setOptions({ breaks: true, gfm: true });

const THEMES = [
  { id: "paper", label: "温润纸感", swatch: ["#faf8f3", "#c96442"] },
  { id: "pastel", label: "日系轻气泡", swatch: ["#fff5f8", "#ec4899"] },
  { id: "apple", label: "Apple 玻璃", swatch: ["#f2f2f7", "#007aff"] },
  { id: "swiss", label: "瑞士平面", swatch: ["#f2f2ed", "#ff4d00"] },
  { id: "terminal", label: "复古终端", swatch: ["#070b07", "#22c55e"] },
];

const AVATAR_PRESETS = [
  { id: "preset:cat-orange", label: "橘猫" },
  { id: "preset:cat-black", label: "黑猫" },
  { id: "preset:cat-white", label: "白猫" },
  { id: "preset:spark", label: "星芒" },
  { id: "preset:terminal", label: "终端" },
  { id: "preset:user-minimal", label: "极简" },
];

const QUICK_PROMPTS = [
  "今天过得怎么样？陪我聊会儿天吧",
  "帮我整理一份简洁的工作日报",
  "检查一下当前工作区的项目结构",
  "用几句话解释一下这个项目的作用",
];

const activeTab = ref("chat");
const token = ref(localStorage.getItem("agy_webui_token") || "");
const showAuthModal = ref(false);
const showAppearanceModal = ref(false);

const profile = ref({
  theme: localStorage.getItem("agy_webui_theme") || "paper",
  assistant_name: "Antigravity",
  assistant_avatar: "preset:cat-orange",
  user_name: "Me",
  user_avatar: "preset:user-minimal",
});

const overview = ref({
  version: "",
  backend: "cli",
  channels: [],
  common_models: [],
  default_model: "",
  default_workspaces: [],
  permission_mode: "ro",
  system_instructions: "",
  webui_url: "",
});

const sessions = ref([]);
const logs = ref([]);

const chatId = ref("web-default");
const inputText = ref("");
const messages = ref([
  {
    id: "welcome",
    role: "assistant",
    content: "你好，我已经准备好了。你可以直接和我聊天、发送图片或上传文档。",
    attachments: [],
    streaming: false,
  },
]);
const pendingAttachments = ref([]);
const isStreaming = ref(false);
const isUploading = ref(false);
const isDragging = ref(false);
const currentStreamController = ref(null);

const fileInputRef = ref(null);
const assistantAvatarInputRef = ref(null);
const userAvatarInputRef = ref(null);
const textareaRef = ref(null);
const messagesEndRef = ref(null);

const globalForm = ref({
  system_instructions: "",
  default_model: "",
  permission_mode: "ro",
  workspaces_text: "",
});
const configSaving = ref(false);
const toastMessage = ref("");
let toastTimer = null;
let logPollTimer = null;

function notify(msg) {
  toastMessage.value = msg;
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    toastMessage.value = "";
  }, 2600);
}

function applyTheme(themeId) {
  const valid = THEMES.some((t) => t.id === themeId) ? themeId : "paper";
  profile.value.theme = valid;
  localStorage.setItem("agy_webui_theme", valid);
  document.documentElement.setAttribute("data-theme", valid);
}

function authHeaders(extra = {}) {
  const h = { ...extra };
  if (token.value.trim()) {
    h["Authorization"] = `Bearer ${token.value.trim()}`;
  }
  return h;
}

function withTokenQuery(url) {
  if (!token.value.trim() || !url) return url;
  if (!url.startsWith("/")) return url;
  const sep = url.includes("?") ? "&" : "?";
  return `${url}${sep}token=${encodeURIComponent(token.value.trim())}`;
}

function isImageAvatar(val) {
  return Boolean(val && !val.startsWith("preset:"));
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, {
    ...options,
    headers: authHeaders(options.headers || {}),
  });
  if (res.status === 401) {
    showAuthModal.value = true;
    throw new Error("未授权访问，请填写 WEBUI_TOKEN");
  }
  return res;
}

function renderMarkdown(text) {
  if (!text) return "";
  return DOMPurify.sanitize(marked.parse(text));
}

function scrollToBottom() {
  nextTick(() => {
    messagesEndRef.value?.scrollIntoView({ behavior: "smooth" });
  });
}

function adjustTextareaHeight() {
  const el = textareaRef.value;
  if (!el) return;
  el.style.height = "auto";
  el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
}

watch(inputText, () => nextTick(adjustTextareaHeight));

async function loadProfile() {
  try {
    const res = await apiFetch("/api/profile");
    const data = await res.json();
    profile.value = {
      theme: data.theme || profile.value.theme || "paper",
      assistant_name: data.assistant_name || "Antigravity",
      assistant_avatar: data.assistant_avatar || "preset:cat-orange",
      user_name: data.user_name || "Me",
      user_avatar: data.user_avatar || "preset:user-minimal",
    };
    applyTheme(profile.value.theme);
  } catch {
    applyTheme(profile.value.theme);
  }
}

async function saveProfile(showToast = true) {
  applyTheme(profile.value.theme);
  try {
    await apiFetch("/api/profile", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(profile.value),
    });
    if (showToast) notify("外观与头像已保存");
  } catch (e) {
    if (showToast) notify(e.message || "保存外观失败");
  }
}

async function selectTheme(themeId) {
  applyTheme(themeId);
  await saveProfile(false);
  const target = THEMES.find((t) => t.id === themeId);
  if (target) notify(`已切换至「${target.label}」主题`);
}

async function uploadAvatarFor(targetKey, event) {
  const file = event.target.files?.[0];
  event.target.value = "";
  if (!file) return;
  const formData = new FormData();
  formData.append("file", file);
  try {
    const res = await apiFetch("/api/avatar", { method: "POST", body: formData });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "头像上传失败");
    profile.value[targetKey] = data.url;
    await saveProfile(true);
  } catch (e) {
    notify(e.message || "头像上传失败");
  }
}

async function loadOverview() {
  try {
    const res = await apiFetch("/api/overview");
    const data = await res.json();
    overview.value = data;
    globalForm.value = {
      system_instructions: data.system_instructions || "",
      default_model: data.default_model || "",
      permission_mode: data.permission_mode || "ro",
      workspaces_text: (data.default_workspaces || []).join(", "),
    };
  } catch (e) {
    notify(e.message || "加载概览失败");
  }
}

async function loadSessions() {
  try {
    const res = await apiFetch("/api/sessions");
    const data = await res.json();
    sessions.value = data.sessions || [];
  } catch (e) {
    notify(e.message || "加载会话失败");
  }
}

async function loadLogs() {
  try {
    const res = await apiFetch("/api/logs?lines=150");
    const data = await res.json();
    logs.value = data.lines || [];
  } catch {
    // ignore transient poll errors
  }
}

async function saveGlobalConfig() {
  configSaving.value = true;
  try {
    const workspaces = globalForm.value.workspaces_text
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const res = await apiFetch("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        system_instructions: globalForm.value.system_instructions,
        default_model: globalForm.value.default_model,
        permission_mode: globalForm.value.permission_mode,
        default_workspaces: workspaces,
      }),
    });
    if (!res.ok) throw new Error("保存失败");
    notify("配置已保存并立即生效");
    await loadOverview();
  } catch (e) {
    notify(e.message || "保存配置失败");
  } finally {
    configSaving.value = false;
  }
}

async function updateSession(s, patch) {
  try {
    const res = await apiFetch(
      `/api/sessions/${encodeURIComponent(s.platform)}/${encodeURIComponent(s.chat_id)}/config`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(patch),
      }
    );
    if (!res.ok) throw new Error("操作失败");
    notify(patch.reset ? "会话上下文已重置" : "会话设置已更新");
    await loadSessions();
  } catch (e) {
    notify(e.message || "操作失败");
  }
}

async function uploadFiles(fileList) {
  const files = Array.from(fileList || []);
  if (!files.length) return;
  isUploading.value = true;
  try {
    for (const file of files) {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("chat_id", chatId.value);
      const res = await apiFetch("/api/upload", { method: "POST", body: formData });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "上传失败");
      pendingAttachments.value.push(data);
    }
  } catch (e) {
    notify(e.message || "文件上传失败");
  } finally {
    isUploading.value = false;
  }
}

function handleFileInput(e) {
  uploadFiles(e.target.files);
  e.target.value = "";
}

function handlePaste(e) {
  const items = e.clipboardData?.items;
  if (!items) return;
  const files = [];
  for (const item of items) {
    if (item.kind === "file") {
      const f = item.getAsFile();
      if (f) files.push(f);
    }
  }
  if (files.length) {
    e.preventDefault();
    uploadFiles(files);
  }
}

function handleDrop(e) {
  isDragging.value = false;
  if (e.dataTransfer?.files?.length) {
    uploadFiles(e.dataTransfer.files);
  }
}

function removePending(idx) {
  pendingAttachments.value.splice(idx, 1);
}

function useQuickPrompt(text) {
  inputText.value = text;
  nextTick(() => textareaRef.value?.focus());
}

async function stopChat() {
  if (currentStreamController.value) {
    currentStreamController.value.abort();
  }
  try {
    await apiFetch("/api/chat/stop", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat_id: chatId.value }),
    });
  } catch {
    // ignore
  }
}

async function resetCurrentWebChat() {
  await updateSession({ platform: "web", chat_id: chatId.value }, { reset: true });
  messages.value = [
    {
      id: `reset-${Date.now()}`,
      role: "assistant",
      content: "上下文已清空，我们可以重新开始了。",
      attachments: [],
      streaming: false,
    },
  ];
}

async function sendMessage() {
  const prompt = inputText.value.trim();
  const attachments = [...pendingAttachments.value];
  if ((!prompt && !attachments.length) || isStreaming.value) return;

  messages.value.push({
    id: `u-${Date.now()}`,
    role: "user",
    content: prompt,
    attachments,
    streaming: false,
  });

  const botMsg = ref({
    id: `a-${Date.now() + 1}`,
    role: "assistant",
    content: "",
    attachments: [],
    streaming: true,
  });
  messages.value.push(botMsg.value);

  inputText.value = "";
  pendingAttachments.value = [];
  isStreaming.value = true;
  scrollToBottom();

  const controller = new AbortController();
  currentStreamController.value = controller;

  try {
    const res = await apiFetch("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        chat_id: chatId.value,
        prompt,
        attachment_ids: attachments.map((a) => a.id),
      }),
      signal: controller.signal,
    });

    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    let currentEvent = "message";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split(/\r?\n/);
      buffer = lines.pop() || "";

      for (const line of lines) {
        if (line.startsWith("event:")) {
          currentEvent = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          const rawData = line.slice(5).trim();
          if (!rawData) continue;
          try {
            const payload = JSON.parse(rawData);
            if (currentEvent === "chunk" && payload.text) {
              botMsg.value.content += payload.text;
              scrollToBottom();
            } else if (currentEvent === "done") {
              if (payload.text) botMsg.value.content = payload.text;
              if (Array.isArray(payload.attachments)) {
                botMsg.value.attachments = payload.attachments;
              }
            } else if (currentEvent === "error") {
              botMsg.value.content = `请求出错：${payload.message || "未知错误"}`;
            }
          } catch {
            // ignore non-json heartbeat
          }
        }
      }
    }
  } catch (err) {
    if (err.name === "AbortError") {
      if (!botMsg.value.content) botMsg.value.content = "已停止生成。";
    } else {
      botMsg.value.content = `发送失败：${err.message || "网络异常"}`;
    }
  } finally {
    botMsg.value.streaming = false;
    isStreaming.value = false;
    currentStreamController.value = null;
    scrollToBottom();
  }
}

function handleKeydown(e) {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    sendMessage();
  }
}

function saveTokenAndReload() {
  localStorage.setItem("agy_webui_token", token.value.trim());
  showAuthModal.value = false;
  loadProfile();
  loadOverview();
  loadSessions();
}

const currentSessionInfo = computed(() =>
  sessions.value.find((s) => s.platform === "web" && s.chat_id === chatId.value)
);

const currentThemeLabel = computed(
  () => THEMES.find((t) => t.id === profile.value.theme)?.label || "温润纸感"
);

watch(activeTab, (tab) => {
  if (tab === "sessions") loadSessions();
  if (tab === "config") loadOverview();
  if (tab === "logs") loadLogs();
});

onMounted(async () => {
  applyTheme(profile.value.theme);
  await loadProfile();
  await loadOverview();
  await loadSessions();
  logPollTimer = setInterval(() => {
    if (activeTab.value === "logs") loadLogs();
  }, 3000);
});

onBeforeUnmount(() => {
  if (logPollTimer) clearInterval(logPollTimer);
  if (toastTimer) clearTimeout(toastTimer);
});
</script>

<template>
  <div class="shell">
    <!-- Desktop Sidebar -->
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-avatar">
          <img
            v-if="isImageAvatar(profile.assistant_avatar)"
            :src="withTokenQuery(profile.assistant_avatar)"
            alt="assistant avatar"
          />
          <svg v-else-if="profile.assistant_avatar === 'preset:cat-orange'" viewBox="0 0 32 32" fill="none">
            <rect width="32" height="32" rx="10" fill="#f97316" />
            <path d="M8 13L9.5 7L14 10.5H18L22.5 7L24 13C25 14.5 25.5 16.5 25.5 18.5C25.5 23 21.5 25.5 16 25.5C10.5 25.5 6.5 23 6.5 18.5C6.5 16.5 7 14.5 8 13Z" fill="#fff7ed" />
            <circle cx="12.5" cy="17" r="1.4" fill="#1c1917" />
            <circle cx="19.5" cy="17" r="1.4" fill="#1c1917" />
            <path d="M14.5 20.2L16 21.4L17.5 20.2" stroke="#ea580c" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
          <svg v-else-if="profile.assistant_avatar === 'preset:cat-black'" viewBox="0 0 32 32" fill="none">
            <rect width="32" height="32" rx="10" fill="#18181b" />
            <path d="M8 13L9.5 7L14 10.5H18L22.5 7L24 13C25 14.5 25.5 16.5 25.5 18.5C25.5 23 21.5 25.5 16 25.5C10.5 25.5 6.5 23 6.5 18.5C6.5 16.5 7 14.5 8 13Z" fill="#27272a" stroke="#f4f4f5" stroke-width="1.3" />
            <circle cx="12.5" cy="17" r="1.5" fill="#fbbf24" />
            <circle cx="19.5" cy="17" r="1.5" fill="#fbbf24" />
            <path d="M14.6 20.4L16 21.4L17.4 20.4" stroke="#f472b6" stroke-width="1.4" stroke-linecap="round" />
          </svg>
          <svg v-else-if="profile.assistant_avatar === 'preset:cat-white'" viewBox="0 0 32 32" fill="none">
            <rect width="32" height="32" rx="10" fill="#fce7f3" />
            <path d="M8 13L9.5 7L14 10.5H18L22.5 7L24 13C25 14.5 25.5 16.5 25.5 18.5C25.5 23 21.5 25.5 16 25.5C10.5 25.5 6.5 23 6.5 18.5C6.5 16.5 7 14.5 8 13Z" fill="#ffffff" stroke="#f472b6" stroke-width="1.3" />
            <circle cx="12.5" cy="17" r="1.4" fill="#3b0764" />
            <circle cx="19.5" cy="17" r="1.4" fill="#3b0764" />
            <path d="M14.5 20.2L16 21.4L17.5 20.2" stroke="#ec4899" stroke-width="1.4" stroke-linecap="round" />
          </svg>
          <svg v-else-if="profile.assistant_avatar === 'preset:terminal'" viewBox="0 0 32 32" fill="none">
            <rect width="32" height="32" rx="8" fill="#091109" />
            <path d="M9 12L14 16L9 20" stroke="#22c55e" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" />
            <path d="M16 20H23" stroke="#22c55e" stroke-width="2.2" stroke-linecap="round" />
          </svg>
          <svg v-else viewBox="0 0 32 32" fill="none">
            <rect width="32" height="32" rx="10" fill="var(--accent)" />
            <path d="M16 7L18.2 13.8L25 16L18.2 18.2L16 25L13.8 18.2L7 16L13.8 13.8L16 7Z" fill="var(--accent-fg)" />
          </svg>
        </div>
        <div class="brand-text">
          <div class="brand-name">{{ profile.assistant_name }}</div>
          <div class="brand-sub">v{{ overview.version || "0.1" }} · {{ currentThemeLabel }}</div>
        </div>
      </div>

      <nav class="nav">
        <button class="nav-item" :class="{ active: activeTab === 'chat' }" @click="activeTab = 'chat'">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
            <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
          </svg>
          <span>对话</span>
        </button>
        <button class="nav-item" :class="{ active: activeTab === 'sessions' }" @click="activeTab = 'sessions'">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
            <rect x="3" y="4" width="18" height="6" rx="2" />
            <rect x="3" y="14" width="18" height="6" rx="2" />
          </svg>
          <span>会话管理</span>
        </button>
        <button class="nav-item" :class="{ active: activeTab === 'config' }" @click="activeTab = 'config'">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
            <circle cx="12" cy="12" r="3" />
            <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.77 1 1.51 1H21a2 2 0 1 1 0 4h-.09c-.74 0-1.25.4-1.51 1Z" />
          </svg>
          <span>Soul & 设置</span>
        </button>
        <button class="nav-item" :class="{ active: activeTab === 'logs' }" @click="activeTab = 'logs'">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
            <polyline points="4 17 10 11 4 5" />
            <line x1="12" y1="19" x2="20" y2="19" />
          </svg>
          <span>实时日志</span>
        </button>
      </nav>

      <!-- Theme Switcher & Avatar Entry -->
      <div class="sidebar-footer">
        <div class="theme-picker-label">主题风格</div>
        <div class="theme-swatches">
          <button
            v-for="t in THEMES"
            :key="t.id"
            class="theme-swatch-btn"
            :class="{ active: profile.theme === t.id }"
            :title="t.label"
            @click="selectTheme(t.id)"
          >
            <span class="swatch-split" :style="{ background: `linear-gradient(135deg, ${t.swatch[0]} 50%, ${t.swatch[1]} 50%)` }"></span>
          </button>
        </div>

        <button class="ghost-btn full-width" @click="showAppearanceModal = true">
          外观与头像配置
        </button>
        <div class="status-meta">
          <span class="dot-live"></span>
          <span>{{ overview.backend.toUpperCase() }} · {{ overview.channels.join(" / ") || "web" }}</span>
        </div>
      </div>
    </aside>

    <!-- Main Workspace -->
    <main class="main">
      <!-- Mobile Header -->
      <header class="mobile-header">
        <div class="mobile-brand" @click="showAppearanceModal = true">
          <div class="mobile-avatar">
            <img
              v-if="isImageAvatar(profile.assistant_avatar)"
              :src="withTokenQuery(profile.assistant_avatar)"
              alt="assistant"
            />
            <span v-else class="mobile-avatar-fallback">{{ profile.assistant_name.slice(0, 1) }}</span>
          </div>
          <div>
            <div class="mobile-title">{{ profile.assistant_name }}</div>
            <div class="mobile-sub">{{ currentThemeLabel }}</div>
          </div>
        </div>
        <div class="mobile-actions">
          <button class="icon-chip" title="外观与主题" @click="showAppearanceModal = true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <circle cx="12" cy="12" r="4" />
              <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41" />
            </svg>
          </button>
          <button
            v-if="activeTab === 'chat'"
            class="icon-chip"
            title="新建对话"
            @click="resetCurrentWebChat"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M12 5v14M5 12h14" />
            </svg>
          </button>
        </div>
      </header>

      <!-- TAB 1: Chat -->
      <section
        v-show="activeTab === 'chat'"
        class="chat-view"
        @dragover.prevent="isDragging = true"
        @dragleave.prevent="isDragging = false"
        @drop.prevent="handleDrop"
      >
        <div v-if="isDragging" class="drop-overlay">
          <div class="drop-box">松开即可上传图片或文件</div>
        </div>

        <header class="chat-header">
          <div class="chat-header-left">
            <h1 class="chat-title">{{ profile.assistant_name }}</h1>
            <span class="pill-tag">{{ currentSessionInfo?.model || overview.default_model || "默认模型" }}</span>
            <span class="pill-tag">{{ currentSessionInfo?.permission_mode || overview.permission_mode }}</span>
          </div>
          <div class="chat-header-right">
            <div class="header-themes">
              <button
                v-for="t in THEMES"
                :key="t.id"
                class="header-theme-pill"
                :class="{ active: profile.theme === t.id }"
                @click="selectTheme(t.id)"
              >
                {{ t.label }}
              </button>
            </div>
            <button class="ghost-btn" @click="showAppearanceModal = true">头像</button>
            <button class="ghost-btn" @click="resetCurrentWebChat">新对话</button>
          </div>
        </header>

        <div class="messages-scroll">
          <div class="messages-container">
            <div v-if="messages.length <= 1" class="welcome-card">
              <div class="welcome-avatar">
                <img
                  v-if="isImageAvatar(profile.assistant_avatar)"
                  :src="withTokenQuery(profile.assistant_avatar)"
                  alt="assistant"
                />
                <span v-else>{{ profile.assistant_name.slice(0, 1) }}</span>
              </div>
              <h2>{{ profile.assistant_name }}</h2>
              <p>支持图片、文件、Markdown 与多风格主题实时切换。</p>
              <div class="quick-prompts">
                <button
                  v-for="p in QUICK_PROMPTS"
                  :key="p"
                  class="quick-chip"
                  @click="useQuickPrompt(p)"
                >
                  {{ p }}
                </button>
              </div>
            </div>

            <div
              v-for="m in messages"
              :key="m.id"
              class="msg-row"
              :class="m.role"
            >
              <!-- Assistant Avatar -->
              <div v-if="m.role === 'assistant'" class="msg-avatar">
                <img
                  v-if="isImageAvatar(profile.assistant_avatar)"
                  :src="withTokenQuery(profile.assistant_avatar)"
                  alt="assistant"
                />
                <svg v-else-if="profile.assistant_avatar === 'preset:cat-orange'" viewBox="0 0 32 32" fill="none">
                  <rect width="32" height="32" rx="10" fill="#f97316" />
                  <path d="M8 13L9.5 7L14 10.5H18L22.5 7L24 13C25 14.5 25.5 16.5 25.5 18.5C25.5 23 21.5 25.5 16 25.5C10.5 25.5 6.5 23 6.5 18.5C6.5 16.5 7 14.5 8 13Z" fill="#fff7ed" />
                  <circle cx="12.5" cy="17" r="1.4" fill="#1c1917" />
                  <circle cx="19.5" cy="17" r="1.4" fill="#1c1917" />
                  <path d="M14.5 20.2L16 21.4L17.5 20.2" stroke="#ea580c" stroke-width="1.5" stroke-linecap="round" />
                </svg>
                <svg v-else-if="profile.assistant_avatar === 'preset:cat-black'" viewBox="0 0 32 32" fill="none">
                  <rect width="32" height="32" rx="10" fill="#18181b" />
                  <path d="M8 13L9.5 7L14 10.5H18L22.5 7L24 13C25 14.5 25.5 16.5 25.5 18.5C25.5 23 21.5 25.5 16 25.5C10.5 25.5 6.5 23 6.5 18.5C6.5 16.5 7 14.5 8 13Z" fill="#27272a" stroke="#f4f4f5" stroke-width="1.3" />
                  <circle cx="12.5" cy="17" r="1.5" fill="#fbbf24" />
                  <circle cx="19.5" cy="17" r="1.5" fill="#fbbf24" />
                </svg>
                <svg v-else-if="profile.assistant_avatar === 'preset:cat-white'" viewBox="0 0 32 32" fill="none">
                  <rect width="32" height="32" rx="10" fill="#fce7f3" />
                  <path d="M8 13L9.5 7L14 10.5H18L22.5 7L24 13C25 14.5 25.5 16.5 25.5 18.5C25.5 23 21.5 25.5 16 25.5C10.5 25.5 6.5 23 6.5 18.5C6.5 16.5 7 14.5 8 13Z" fill="#ffffff" stroke="#f472b6" stroke-width="1.3" />
                  <circle cx="12.5" cy="17" r="1.4" fill="#3b0764" />
                  <circle cx="19.5" cy="17" r="1.4" fill="#3b0764" />
                </svg>
                <svg v-else-if="profile.assistant_avatar === 'preset:terminal'" viewBox="0 0 32 32" fill="none">
                  <rect width="32" height="32" rx="8" fill="#091109" />
                  <path d="M9 12L14 16L9 20M16 20H23" stroke="#22c55e" stroke-width="2.2" stroke-linecap="round" />
                </svg>
                <svg v-else viewBox="0 0 32 32" fill="none">
                  <rect width="32" height="32" rx="10" fill="var(--accent)" />
                  <path d="M16 7L18.2 13.8L25 16L18.2 18.2L16 25L13.8 18.2L7 16L13.8 13.8L16 7Z" fill="var(--accent-fg)" />
                </svg>
              </div>

              <div class="msg-body">
                <div class="msg-meta">
                  <span v-if="profile.theme === 'terminal'" class="term-prefix">
                    {{ m.role === "user" ? "[USR]" : "[SYS]" }}
                  </span>
                  <span>{{ m.role === "user" ? profile.user_name : profile.assistant_name }}</span>
                </div>

                <div class="msg-bubble">
                  <div v-if="m.attachments && m.attachments.length" class="att-grid">
                    <template v-for="att in m.attachments" :key="att.id || att.url">
                      <a
                        v-if="att.kind === 'image'"
                        :href="withTokenQuery(att.url)"
                        target="_blank"
                        class="att-image-wrap"
                      >
                        <img :src="withTokenQuery(att.url)" :alt="att.filename" />
                      </a>
                      <a
                        v-else
                        :href="withTokenQuery(att.url)"
                        target="_blank"
                        class="att-file-pill"
                      >
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                          <polyline points="14 2 14 8 20 8" />
                        </svg>
                        <span>{{ att.filename }}</span>
                      </a>
                    </template>
                  </div>

                  <div v-if="m.content" class="markdown-body" v-html="renderMarkdown(m.content)"></div>
                  <div v-else-if="m.streaming" class="typing-indicator">
                    <span></span><span></span><span></span>
                  </div>
                </div>
              </div>

              <!-- User Avatar -->
              <div v-if="m.role === 'user'" class="msg-avatar">
                <img
                  v-if="isImageAvatar(profile.user_avatar)"
                  :src="withTokenQuery(profile.user_avatar)"
                  alt="user"
                />
                <svg v-else viewBox="0 0 32 32" fill="none">
                  <rect width="32" height="32" rx="10" fill="var(--bg-surface-2)" />
                  <circle cx="16" cy="12.5" r="4.5" stroke="var(--text-primary)" stroke-width="1.8" />
                  <path d="M8.5 25C9.8 21 12.6 19.2 16 19.2C19.4 19.2 22.2 21 23.5 25" stroke="var(--text-primary)" stroke-width="1.8" stroke-linecap="round" />
                </svg>
              </div>
            </div>
            <div ref="messagesEndRef"></div>
          </div>
        </div>

        <footer class="composer-shell">
          <div class="composer-box">
            <div v-if="pendingAttachments.length" class="pending-strip">
              <div v-for="(att, idx) in pendingAttachments" :key="att.id" class="pending-chip">
                <img v-if="att.kind === 'image'" :src="withTokenQuery(att.url)" class="pending-thumb" />
                <span class="pending-name">{{ att.filename }}</span>
                <button class="pending-remove" @click="removePending(idx)">×</button>
              </div>
            </div>

            <div class="composer-row">
              <input ref="fileInputRef" type="file" multiple class="hidden-input" @change="handleFileInput" />
              <button
                class="tool-btn"
                title="上传图片或文件"
                :disabled="isUploading"
                @click="fileInputRef?.click()"
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
                  <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
                </svg>
              </button>

              <textarea
                ref="textareaRef"
                v-model="inputText"
                rows="1"
                placeholder="发送消息、粘贴截图或拖入文件..."
                @keydown="handleKeydown"
                @paste="handlePaste"
              ></textarea>

              <button v-if="isStreaming" class="send-btn stop" @click="stopChat">停止</button>
              <button
                v-else
                class="send-btn"
                :disabled="(!inputText.trim() && !pendingAttachments.length) || isUploading"
                @click="sendMessage"
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
                  <line x1="12" y1="19" x2="12" y2="5" />
                  <polyline points="5 12 12 5 19 12" />
                </svg>
              </button>
            </div>
          </div>
        </footer>
      </section>

      <!-- TAB 2: Sessions -->
      <section v-show="activeTab === 'sessions'" class="panel-scroll">
        <div class="panel-inner">
          <div class="panel-header">
            <div>
              <h2>会话管理</h2>
              <p>独立调整各个平台或会话的模型、权限模式与上下文</p>
            </div>
            <button class="ghost-btn" @click="loadSessions">刷新</button>
          </div>

          <div v-if="!sessions.length" class="empty-card">暂无持久化会话记录</div>

          <div class="card-grid">
            <div v-for="s in sessions" :key="`${s.platform}:${s.chat_id}`" class="card">
              <div class="card-head">
                <div class="card-badges">
                  <span class="badge accent">{{ s.platform }}</span>
                  <span class="mono-id">{{ s.chat_id }}</span>
                </div>
                <span class="status-pill" :class="{ busy: s.busy }">
                  {{ s.busy ? "处理中" : "空闲" }}
                </span>
              </div>

              <div class="form-grid">
                <label class="field">
                  <span>模型</span>
                  <select
                    :value="s.model"
                    @change="updateSession(s, { model: $event.target.value })"
                  >
                    <option value="">跟随默认</option>
                    <option v-for="m in overview.common_models" :key="m" :value="m">{{ m }}</option>
                  </select>
                </label>

                <label class="field">
                  <span>权限模式</span>
                  <select
                    :value="s.permission_mode"
                    @change="updateSession(s, { permission_mode: $event.target.value })"
                  >
                    <option value="ro">ro · 只读</option>
                    <option value="rw">rw · 读写</option>
                    <option value="turbo">turbo · 全自动</option>
                  </select>
                </label>
              </div>

              <div class="card-footer">
                <span class="muted-text">Conv: {{ s.conversation_id ? s.conversation_id.slice(0, 12) : "未创建" }}</span>
                <button class="danger-btn" @click="updateSession(s, { reset: true })">重置上下文</button>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- TAB 3: Soul & Config -->
      <section v-show="activeTab === 'config'" class="panel-scroll">
        <div class="panel-inner">
          <div class="panel-header">
            <div>
              <h2>Soul 人设与全局设置</h2>
              <p>修改后立即生效并自动写入 .env，同时支持切换主题和配置头像</p>
            </div>
            <button class="ghost-btn" @click="showAppearanceModal = true">外观与头像</button>
          </div>

          <div class="card stack-form">
            <label class="field">
              <span>System Instructions (Soul 人设)</span>
              <textarea v-model="globalForm.system_instructions" rows="7"></textarea>
            </label>

            <div class="form-grid">
              <label class="field">
                <span>默认模型</span>
                <select v-model="globalForm.default_model">
                  <option value="">自动选择</option>
                  <option v-for="m in overview.common_models" :key="m" :value="m">{{ m }}</option>
                </select>
              </label>

              <label class="field">
                <span>默认权限模式</span>
                <select v-model="globalForm.permission_mode">
                  <option value="ro">ro · 只读安全</option>
                  <option value="rw">rw · 读写执行</option>
                  <option value="turbo">turbo · 极速免确认</option>
                </select>
              </label>
            </div>

            <label class="field">
              <span>默认工作区目录（逗号分隔）</span>
              <input v-model="globalForm.workspaces_text" type="text" />
            </label>

            <div class="form-actions">
              <button class="primary-btn" :disabled="configSaving" @click="saveGlobalConfig">
                {{ configSaving ? "保存中..." : "保存并应用设置" }}
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- TAB 4: Logs -->
      <section v-show="activeTab === 'logs'" class="panel-scroll">
        <div class="panel-inner">
          <div class="panel-header">
            <div>
              <h2>实时网关日志</h2>
              <p>每 3 秒自动刷新最新 150 行记录</p>
            </div>
            <button class="ghost-btn" @click="loadLogs">立即刷新</button>
          </div>
          <pre class="log-box">{{ logs.join("\n") || "暂无日志" }}</pre>
        </div>
      </section>

      <!-- Mobile Bottom Navigation -->
      <nav class="mobile-tabbar">
        <button class="tab-btn" :class="{ active: activeTab === 'chat' }" @click="activeTab = 'chat'">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
            <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
          </svg>
          <span>对话</span>
        </button>
        <button class="tab-btn" :class="{ active: activeTab === 'sessions' }" @click="activeTab = 'sessions'">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
            <rect x="3" y="4" width="18" height="6" rx="2" />
            <rect x="3" y="14" width="18" height="6" rx="2" />
          </svg>
          <span>会话</span>
        </button>
        <button class="tab-btn" :class="{ active: activeTab === 'config' }" @click="activeTab = 'config'">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
            <circle cx="12" cy="12" r="3" />
            <path d="M12 2v3M12 19v3M4.93 4.93l2.12 2.12M16.95 16.95l2.12 2.12M2 12h3M19 12h3" />
          </svg>
          <span>设置</span>
        </button>
        <button class="tab-btn" :class="{ active: activeTab === 'logs' }" @click="activeTab = 'logs'">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
            <polyline points="4 17 10 11 4 5" />
            <line x1="12" y1="19" x2="20" y2="19" />
          </svg>
          <span>日志</span>
        </button>
      </nav>
    </main>

    <!-- Appearance & Avatar Modal -->
    <div v-if="showAppearanceModal" class="modal-backdrop" @click.self="showAppearanceModal = false">
      <div class="modal-card modal-wide">
        <div class="modal-head">
          <h3>主题风格与头像配置</h3>
          <button class="ghost-btn" @click="showAppearanceModal = false">关闭</button>
        </div>

        <div class="modal-section">
          <div class="section-label">选择界面主题</div>
          <div class="theme-card-grid">
            <button
              v-for="t in THEMES"
              :key="t.id"
              class="theme-card-option"
              :class="{ active: profile.theme === t.id }"
              @click="selectTheme(t.id)"
            >
              <span
                class="theme-card-dot"
                :style="{ background: `linear-gradient(135deg, ${t.swatch[0]} 50%, ${t.swatch[1]} 50%)` }"
              ></span>
              <span>{{ t.label }}</span>
            </button>
          </div>
        </div>

        <div class="modal-section">
          <div class="section-label">助手昵称与头像</div>
          <div class="avatar-config-row">
            <input
              v-model="profile.assistant_name"
              type="text"
              placeholder="助手名称（如：小橘猫）"
              class="flex-1"
            />
            <input
              ref="assistantAvatarInputRef"
              type="file"
              accept="image/*"
              class="hidden-input"
              @change="uploadAvatarFor('assistant_avatar', $event)"
            />
            <button class="ghost-btn" @click="assistantAvatarInputRef?.click()">上传图片</button>
          </div>
          <input
            v-model="profile.assistant_avatar"
            type="text"
            placeholder="或填写图片 URL / preset:cat-orange"
          />
          <div class="preset-row">
            <button
              v-for="p in AVATAR_PRESETS"
              :key="`a-${p.id}`"
              class="preset-chip"
              :class="{ active: profile.assistant_avatar === p.id }"
              @click="profile.assistant_avatar = p.id"
            >
              {{ p.label }}
            </button>
          </div>
        </div>

        <div class="modal-section">
          <div class="section-label">我的昵称与头像</div>
          <div class="avatar-config-row">
            <input v-model="profile.user_name" type="text" placeholder="我的名称" class="flex-1" />
            <input
              ref="userAvatarInputRef"
              type="file"
              accept="image/*"
              class="hidden-input"
              @change="uploadAvatarFor('user_avatar', $event)"
            />
            <button class="ghost-btn" @click="userAvatarInputRef?.click()">上传图片</button>
          </div>
          <input
            v-model="profile.user_avatar"
            type="text"
            placeholder="或填写图片 URL / preset:user-minimal"
          />
          <div class="preset-row">
            <button
              v-for="p in AVATAR_PRESETS"
              :key="`u-${p.id}`"
              class="preset-chip"
              :class="{ active: profile.user_avatar === p.id }"
              @click="profile.user_avatar = p.id"
            >
              {{ p.label }}
            </button>
          </div>
        </div>

        <div class="form-actions">
          <button
            class="primary-btn"
            @click="
              saveProfile(true);
              showAppearanceModal = false;
            "
          >
            保存配置（局域网设备同步）
          </button>
        </div>
      </div>
    </div>

    <!-- Token Modal -->
    <div v-if="showAuthModal" class="modal-backdrop">
      <div class="modal-card">
        <h3>需要访问令牌</h3>
        <p class="muted-text">当前后端启用了 WEBUI_TOKEN，请输入令牌以继续。</p>
        <input v-model="token" type="password" placeholder="输入 WEBUI_TOKEN" />
        <div class="form-actions">
          <button class="primary-btn" @click="saveTokenAndReload">验证并连接</button>
        </div>
      </div>
    </div>

    <!-- Toast -->
    <transition name="fade">
      <div v-if="toastMessage" class="toast">{{ toastMessage }}</div>
    </transition>
  </div>
</template>

<style scoped>
.shell {
  display: flex;
  width: 100%;
  height: 100dvh;
  background: var(--bg-page);
  color: var(--text-primary);
}

/* Sidebar */
.sidebar {
  width: 256px;
  flex-shrink: 0;
  background: var(--bg-sidebar);
  backdrop-filter: var(--backdrop);
  border-right: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  padding: 18px 14px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 4px 6px 18px;
}

.brand-avatar {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  overflow: hidden;
  flex-shrink: 0;
  box-shadow: var(--shadow-card);
}

.brand-avatar img,
.brand-avatar svg {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.brand-name {
  font-family: var(--font-display);
  font-size: 15px;
  font-weight: 700;
  line-height: 1.2;
}

.brand-sub {
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 2px;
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
  padding: 10px 12px;
  border-radius: var(--radius-control);
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-secondary);
  font-size: 13.5px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
  text-align: left;
}

.nav-item svg {
  width: 17px;
  height: 17px;
  flex-shrink: 0;
}

.nav-item:hover {
  background: var(--bg-surface);
  color: var(--text-primary);
}

.nav-item.active {
  background: var(--bg-surface);
  color: var(--text-primary);
  border-color: var(--border-subtle);
  box-shadow: var(--shadow-card);
  font-weight: 600;
}

.sidebar-footer {
  border-top: 1px solid var(--border-subtle);
  padding-top: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.theme-picker-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.theme-swatches {
  display: flex;
  gap: 8px;
}

.theme-swatch-btn {
  width: 30px;
  height: 30px;
  padding: 2px;
  border-radius: 999px;
  border: 1.5px solid var(--border-subtle);
  background: var(--bg-surface);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: transform 0.15s ease, border-color 0.15s ease;
}

.theme-swatch-btn:hover {
  transform: translateY(-1px);
}

.theme-swatch-btn.active {
  border-color: var(--accent);
  box-shadow: 0 0 0 2px var(--accent-soft);
}

.swatch-split {
  width: 100%;
  height: 100%;
  border-radius: 999px;
  display: block;
}

.status-meta {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 11.5px;
  color: var(--text-muted);
}

.dot-live {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--success);
}

/* Main */
.main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  height: 100dvh;
  position: relative;
}

.mobile-header,
.mobile-tabbar {
  display: none;
}

/* Chat */
.chat-view {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  position: relative;
}

.chat-header {
  height: 58px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--bg-header);
  backdrop-filter: var(--backdrop);
}

.chat-header-left,
.chat-header-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.chat-title {
  margin: 0;
  font-family: var(--font-display);
  font-size: 16px;
  font-weight: 700;
}

.pill-tag {
  font-size: 11.5px;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--bg-surface-2);
  border: 1px solid var(--border-subtle);
  color: var(--text-secondary);
}

.header-themes {
  display: flex;
  gap: 4px;
  padding: 3px;
  border-radius: 999px;
  background: var(--bg-surface-2);
  border: 1px solid var(--border-subtle);
}

.header-theme-pill {
  border: none;
  background: transparent;
  color: var(--text-secondary);
  font-size: 11.5px;
  padding: 4px 9px;
  border-radius: 999px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.header-theme-pill.active {
  background: var(--accent);
  color: var(--accent-fg);
  font-weight: 600;
}

.messages-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 24px 20px;
}

.messages-container {
  max-width: 780px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.welcome-card {
  text-align: center;
  padding: 28px 20px 14px;
}

.welcome-avatar {
  width: 60px;
  height: 60px;
  margin: 0 auto 12px;
  border-radius: 18px;
  overflow: hidden;
  background: var(--accent);
  color: var(--accent-fg);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 24px;
  font-weight: 700;
  box-shadow: var(--shadow-float);
}

.welcome-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.welcome-card h2 {
  margin: 0 0 6px;
  font-family: var(--font-display);
  font-size: 22px;
}

.welcome-card p {
  margin: 0 0 18px;
  color: var(--text-muted);
  font-size: 13.5px;
}

.quick-prompts {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
}

.quick-chip {
  padding: 8px 13px;
  border-radius: 999px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-surface);
  color: var(--text-secondary);
  font-size: 12.5px;
  cursor: pointer;
  box-shadow: var(--shadow-card);
  transition: all 0.15s ease;
}

.quick-chip:hover {
  border-color: var(--accent);
  color: var(--text-primary);
}

.msg-row {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}

.msg-row.user {
  justify-content: flex-end;
}

.msg-avatar {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  overflow: hidden;
  flex-shrink: 0;
  margin-top: 18px;
  box-shadow: var(--shadow-card);
}

.msg-avatar img,
.msg-avatar svg {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.msg-body {
  max-width: min(82%, 640px);
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.msg-row.user .msg-body {
  align-items: flex-end;
}

.msg-meta {
  font-size: 11.5px;
  color: var(--text-muted);
  padding: 0 4px;
  display: flex;
  align-items: center;
  gap: 5px;
}

.term-prefix {
  color: var(--accent);
  font-weight: 700;
}

.msg-bubble {
  padding: 11px 15px;
  border-radius: var(--radius-bubble);
  background: var(--bg-bot-bubble);
  color: var(--text-bot-bubble);
  border: 1px solid var(--border-subtle);
  box-shadow: var(--shadow-card);
  word-break: break-word;
}

.msg-row.user .msg-bubble {
  background: var(--bg-user-bubble);
  color: var(--text-user-bubble);
  border-color: transparent;
}

.markdown-body :deep(p) {
  margin: 0 0 0.55em;
}
.markdown-body :deep(p:last-child) {
  margin-bottom: 0;
}
.markdown-body :deep(pre) {
  background: rgba(0, 0, 0, 0.08);
  padding: 10px 12px;
  border-radius: var(--radius-control);
  overflow-x: auto;
  font-family: var(--font-mono);
  font-size: 12.5px;
}
[data-theme="terminal"] .markdown-body :deep(pre) {
  background: rgba(34, 197, 94, 0.08);
  border: 1px solid var(--border-subtle);
}
.markdown-body :deep(code) {
  font-family: var(--font-mono);
  font-size: 0.9em;
}
.markdown-body :deep(a) {
  color: var(--accent);
}

.att-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}

.att-image-wrap {
  display: block;
  max-width: 240px;
  border-radius: var(--radius-control);
  overflow: hidden;
  border: 1px solid var(--border-subtle);
}

.att-image-wrap img {
  display: block;
  width: 100%;
  max-height: 240px;
  object-fit: cover;
}

.att-file-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border-radius: var(--radius-control);
  background: var(--bg-surface-2);
  border: 1px solid var(--border-subtle);
  color: var(--text-primary);
  text-decoration: none;
  font-size: 12.5px;
}

.att-file-pill svg {
  width: 14px;
  height: 14px;
}

.typing-indicator {
  display: inline-flex;
  gap: 5px;
  padding: 4px 2px;
}

.typing-indicator span {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--text-muted);
  animation: pulse 1.2s infinite ease-in-out;
}
.typing-indicator span:nth-child(2) {
  animation-delay: 0.2s;
}
.typing-indicator span:nth-child(3) {
  animation-delay: 0.4s;
}
@keyframes pulse {
  0%, 80%, 100% {
    opacity: 0.3;
    transform: scale(0.85);
  }
  40% {
    opacity: 1;
    transform: scale(1);
  }
}

/* Composer */
.composer-shell {
  padding: 12px 20px 18px;
  flex-shrink: 0;
}

.composer-box {
  max-width: 780px;
  margin: 0 auto;
  background: var(--bg-surface);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-card);
  padding: 8px 10px;
  box-shadow: var(--shadow-float);
}

.pending-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 4px 4px 8px;
}

.pending-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  border-radius: var(--radius-control);
  background: var(--bg-surface-2);
  border: 1px solid var(--border-subtle);
  font-size: 12px;
}

.pending-thumb {
  width: 22px;
  height: 22px;
  border-radius: 4px;
  object-fit: cover;
}

.pending-remove {
  border: none;
  background: transparent;
  cursor: pointer;
  font-size: 14px;
  color: var(--text-muted);
}

.composer-row {
  display: flex;
  align-items: flex-end;
  gap: 8px;
}

.composer-row textarea {
  flex: 1;
  border: none;
  outline: none;
  background: transparent;
  resize: none;
  font-size: 14px;
  line-height: 1.5;
  padding: 6px 2px;
  max-height: 160px;
}

.tool-btn,
.send-btn {
  width: 36px;
  height: 36px;
  border-radius: var(--radius-control);
  border: 1px solid var(--border-subtle);
  background: var(--bg-surface-2);
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
}

.tool-btn svg,
.send-btn svg {
  width: 17px;
  height: 17px;
}

.send-btn {
  background: var(--accent);
  color: var(--accent-fg);
  border-color: transparent;
}

.send-btn.stop {
  width: auto;
  padding: 0 12px;
  background: var(--danger);
  font-size: 12.5px;
  font-weight: 600;
}

.send-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

/* Panels */
.panel-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 24px;
}

.panel-inner {
  max-width: 900px;
  margin: 0 auto;
}

.panel-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 18px;
}

.panel-header h2 {
  margin: 0 0 4px;
  font-family: var(--font-display);
  font-size: 20px;
}

.panel-header p {
  margin: 0;
  color: var(--text-muted);
  font-size: 13px;
}

.card-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 14px;
}

.card,
.empty-card {
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  padding: 16px;
  box-shadow: var(--shadow-card);
}

.stack-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}

.card-badges {
  display: flex;
  align-items: center;
  gap: 8px;
}

.badge {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent);
}

.mono-id {
  font-family: var(--font-mono);
  font-size: 12px;
}

.status-pill {
  font-size: 11.5px;
  color: var(--success);
}
.status-pill.busy {
  color: var(--accent);
}

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 12.5px;
  color: var(--text-secondary);
}

.field input,
.field select,
.field textarea,
.modal-card input {
  width: 100%;
  padding: 9px 11px;
  border-radius: var(--radius-control);
  border: 1px solid var(--border-strong);
  background: var(--bg-surface-2);
  color: var(--text-primary);
  font-size: 13.5px;
  outline: none;
}

.card-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--border-subtle);
}

.muted-text {
  color: var(--text-muted);
  font-size: 12px;
}

.form-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

.primary-btn,
.ghost-btn,
.danger-btn {
  padding: 8px 14px;
  border-radius: var(--radius-control);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid var(--border-subtle);
  transition: all 0.15s ease;
}

.primary-btn {
  background: var(--accent);
  color: var(--accent-fg);
  border-color: transparent;
}

.ghost-btn {
  background: var(--bg-surface);
  color: var(--text-primary);
}

.danger-btn {
  background: transparent;
  color: var(--danger);
  border-color: rgba(220, 38, 38, 0.35);
}

.full-width {
  width: 100%;
}

.log-box {
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  padding: 14px;
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.55;
  overflow: auto;
  max-height: calc(100dvh - 170px);
  white-space: pre-wrap;
  word-break: break-all;
}

/* Modal */
.modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.45);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  z-index: 60;
}

.modal-card {
  width: 100%;
  max-width: 420px;
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  padding: 20px;
  box-shadow: var(--shadow-float);
  display: flex;
  flex-direction: column;
  gap: 14px;
  max-height: 90dvh;
  overflow-y: auto;
}

.modal-wide {
  max-width: 520px;
}

.modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.modal-head h3 {
  margin: 0;
  font-size: 16px;
}

.modal-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-top: 8px;
  border-top: 1px solid var(--border-subtle);
}

.section-label {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-secondary);
}

.theme-card-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(112px, 1fr));
  gap: 8px;
}

.theme-card-option {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border-radius: var(--radius-control);
  border: 1px solid var(--border-subtle);
  background: var(--bg-surface-2);
  font-size: 12.5px;
  cursor: pointer;
}

.theme-card-option.active {
  border-color: var(--accent);
  background: var(--accent-soft);
  font-weight: 600;
}

.theme-card-dot {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  border: 1px solid var(--border-strong);
  flex-shrink: 0;
}

.avatar-config-row {
  display: flex;
  gap: 8px;
  align-items: center;
}

.flex-1 {
  flex: 1;
}

.preset-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.preset-chip {
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-surface-2);
  font-size: 12px;
  cursor: pointer;
}

.preset-chip.active {
  background: var(--accent);
  color: var(--accent-fg);
  border-color: transparent;
}

.drop-overlay {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.35);
  z-index: 40;
  display: flex;
  align-items: center;
  justify-content: center;
}

.drop-box {
  padding: 20px 30px;
  border-radius: var(--radius-card);
  background: var(--bg-surface);
  border: 2px dashed var(--accent);
  font-weight: 600;
}

.hidden-input {
  display: none;
}

.toast {
  position: fixed;
  top: 18px;
  left: 50%;
  transform: translateX(-50%);
  background: var(--text-primary);
  color: var(--bg-surface);
  padding: 8px 16px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 500;
  z-index: 80;
  box-shadow: var(--shadow-float);
}

/* =========================================================
   Mobile Responsive (<= 768px)
   ========================================================= */
@media (max-width: 768px) {
  .sidebar,
  .chat-header {
    display: none;
  }

  .mobile-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: calc(10px + env(safe-area-inset-top)) 14px 10px;
    background: var(--bg-header);
    backdrop-filter: var(--backdrop);
    border-bottom: 1px solid var(--border-subtle);
    flex-shrink: 0;
  }

  .mobile-brand {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .mobile-avatar {
    width: 34px;
    height: 34px;
    border-radius: 10px;
    overflow: hidden;
    background: var(--accent);
    color: var(--accent-fg);
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 700;
  }

  .mobile-avatar img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }

  .mobile-title {
    font-weight: 700;
    font-size: 14.5px;
    line-height: 1.2;
  }

  .mobile-sub {
    font-size: 11px;
    color: var(--text-muted);
  }

  .mobile-actions {
    display: flex;
    gap: 8px;
  }

  .icon-chip {
    width: 34px;
    height: 34px;
    border-radius: 10px;
    border: 1px solid var(--border-subtle);
    background: var(--bg-surface);
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }

  .icon-chip svg {
    width: 17px;
    height: 17px;
  }

  .messages-scroll {
    padding: 14px 12px;
  }

  .msg-body {
    max-width: 84%;
  }

  .msg-avatar {
    width: 28px;
    height: 28px;
  }

  .composer-shell {
    padding: 8px 10px;
  }

  .panel-scroll {
    padding: 14px 12px;
  }

  .card-grid,
  .form-grid {
    grid-template-columns: 1fr;
  }

  .mobile-tabbar {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    background: var(--bg-header);
    backdrop-filter: var(--backdrop);
    border-top: 1px solid var(--border-subtle);
    padding: 6px 8px calc(6px + env(safe-area-inset-bottom));
    flex-shrink: 0;
  }

  .tab-btn {
    border: none;
    background: transparent;
    color: var(--text-muted);
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 2px;
    padding: 4px 0;
    font-size: 11px;
    cursor: pointer;
  }

  .tab-btn svg {
    width: 19px;
    height: 19px;
  }

  .tab-btn.active {
    color: var(--accent);
    font-weight: 600;
  }
}
</style>
