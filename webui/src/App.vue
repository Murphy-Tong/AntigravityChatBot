<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, provide, ref, watch } from "vue";
import { apiFetch, onUnauthorized, setToken } from "./api";
import { useProfile } from "./composables/useProfile";
import { useChats } from "./composables/useChats";
import { useChatStream } from "./composables/useChatStream";
import { useSessions } from "./composables/useSessions";
import { useOverview } from "./composables/useOverview";
import AppSidebar from "./components/AppSidebar.vue";
import ChatHeader from "./components/ChatHeader.vue";
import MessageList from "./components/MessageList.vue";
import Composer from "./components/Composer.vue";
import SessionDrawer from "./components/SessionDrawer.vue";
import SettingsView from "./components/SettingsView.vue";
import LogsDrawer from "./components/LogsDrawer.vue";
import EmberField from "./components/EmberField.vue";

const QUICK_PROMPTS = [
  "今天过得怎么样？陪我聊会儿天吧",
  "帮我整理一份简洁的工作日报",
  "检查一下当前工作区的项目结构",
  "用几句话解释一下这个项目的作用",
];

const { profile, resolvedMode, load: loadProfile, setMode } = useProfile();
const {
  chats,
  activeChatId,
  activeChat,
  messages,
  loadingChat,
  loadingList,
  search,
  filteredChats,
  loadChats,
  openChat,
  createChat,
  ensureChat,
  renameChat,
  deleteChat,
  touchChat,
} = useChats();
const { overview, loadOverview } = useOverview();
const { loadSessions, findSession, updateSession } = useSessions();

const toast = ref("");
let toastTimer = null;

function notify(message) {
  const text = String(message || "").trim();
  if (!text) return;
  toast.value = text;
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    toast.value = "";
  }, 2600);
}

provide("notify", notify);

const inputText = ref("");
const pendingAttachments = ref([]);
const uploadCount = ref(0);
const isUploading = computed(() => uploadCount.value > 0);
const isDragging = ref(false);
let dragDepth = 0;

const authOpen = ref(false);
const tokenInput = ref("");
const settingsOpen = ref(false);
const settingsGroup = ref("appearance");
const sessionDrawerOpen = ref(false);
const logsOpen = ref(false);
const drawerOpen = ref(false);
const sidebarCollapsed = ref(false);

const narrowQuery = window.matchMedia("(max-width: 768px)");
const isNarrow = ref(narrowQuery.matches);

const messageListRef = ref(null);
const composerRef = ref(null);
const sidebarRef = ref(null);

const { streaming, send, stop } = useChatStream({
  messages,
  getChatId: () => activeChatId.value,
  ensureChat,
  notify,
  onSettled: async (chatId) => {
    try {
      await loadChats();
    } catch {
      /* keep local order */
    }
    touchChat(chatId);
    messageListRef.value?.scrollToBottom("smooth");
  },
});

const headerTitle = computed(() => activeChat.value?.title || "新对话");
const currentSession = computed(() => findSession(activeChatId.value));
const currentModel = computed(
  () => currentSession.value?.model || overview.value.default_model || ""
);
const currentPermission = computed(
  () => currentSession.value?.permission_mode || overview.value.permission_mode || "ro"
);

onUnauthorized(() => {
  authOpen.value = true;
});

onMounted(async () => {
  await Promise.allSettled([loadProfile(), loadOverview(), loadSessions()]);
  try {
    await loadChats();
    if (chats.value.length) await openChat(chats.value[0].chat_id);
  } catch (err) {
    notify(err.message || "加载会话失败");
  }
  window.addEventListener("keydown", onGlobalKeydown);
  narrowQuery.addEventListener("change", onNarrowChange);
});

onBeforeUnmount(() => {
  window.removeEventListener("keydown", onGlobalKeydown);
  narrowQuery.removeEventListener("change", onNarrowChange);
  if (toastTimer) clearTimeout(toastTimer);
});

function onNarrowChange(event) {
  isNarrow.value = event.matches;
  if (!event.matches) drawerOpen.value = false;
}

function toggleSidebar() {
  if (isNarrow.value) drawerOpen.value = !drawerOpen.value;
  else sidebarCollapsed.value = !sidebarCollapsed.value;
}

function onGlobalKeydown(event) {
  const meta = event.metaKey || event.ctrlKey;
  if (meta && event.key.toLowerCase() === "k") {
    event.preventDefault();
    if (isNarrow.value) drawerOpen.value = true;
    else sidebarCollapsed.value = false;
    nextTick(() => sidebarRef.value?.focusSearch());
    return;
  }
  if (meta && event.key.toLowerCase() === "n") {
    event.preventDefault();
    handleNewChat();
    return;
  }
  if (meta && event.key.toLowerCase() === "b") {
    event.preventDefault();
    toggleSidebar();
    return;
  }
  if (event.key === "Escape") {
    if (authOpen.value) return;
    settingsOpen.value = false;
    sessionDrawerOpen.value = false;
    logsOpen.value = false;
    drawerOpen.value = false;
  }
}

async function handleSend() {
  if (streaming.value) return;
  const prompt = inputText.value;
  const attachments = [...pendingAttachments.value];
  if (!prompt.trim() && !attachments.length) return;
  inputText.value = "";
  pendingAttachments.value = [];
  try {
    await send({ prompt, attachments });
  } catch (err) {
    notify(err.message || "发送失败");
  }
}

function handleStop() {
  stop();
}

async function handleNewChat() {
  if (streaming.value) return;
  settingsOpen.value = false;
  drawerOpen.value = false;
  if (activeChatId.value && messages.value.length === 0) {
    nextTick(() => composerRef.value?.focus());
    return;
  }
  try {
    await createChat();
    inputText.value = "";
    pendingAttachments.value = [];
    nextTick(() => composerRef.value?.focus());
  } catch (err) {
    notify(err.message || "新建会话失败");
  }
}

async function handleSelect(chatId) {
  if (streaming.value) {
    notify("请先停止当前回复");
    return;
  }
  drawerOpen.value = false;
  settingsOpen.value = false;
  try {
    await openChat(chatId);
  } catch (err) {
    notify(err.message || "加载会话失败");
  }
}

async function handleRename(chatId, title) {
  try {
    await renameChat(chatId, title);
    notify("会话已重命名");
  } catch (err) {
    notify(err.message || "重命名失败");
  }
}

async function handleDelete(chatId) {
  try {
    await deleteChat(chatId);
    notify("会话已删除");
    if (!activeChatId.value && chats.value.length) await openChat(chats.value[0].chat_id);
    if (!chats.value.length) messages.value = [];
  } catch (err) {
    notify(err.message || "删除失败");
  }
}

async function handleReset(chat) {
  try {
    await updateSession("web", chat.chat_id, { reset: true });
    if (chat.chat_id === activeChatId.value) messages.value = [];
    notify("上下文已重置");
  } catch (err) {
    notify(err.message || "重置失败");
  }
}

async function handleRegenerate(message) {
  if (streaming.value) return;
  const index = messages.value.findIndex((item) => item.id === message.id);
  if (index < 0) return;
  for (let i = index - 1; i >= 0; i -= 1) {
    const candidate = messages.value[i];
    if (candidate.role === "user") {
      inputText.value = candidate.content;
      nextTick(() => composerRef.value?.focus());
      notify("已填入上一条提问，可修改后发送");
      return;
    }
  }
}

function useQuickPrompt(text) {
  inputText.value = text;
  nextTick(() => composerRef.value?.focus());
}

function removePending(index) {
  pendingAttachments.value.splice(index, 1);
}

async function handleFiles(files) {
  const list = Array.from(files || []);
  if (!list.length) return;
  uploadCount.value += 1;
  try {
    for (const file of list) {
      const form = new FormData();
      form.append("file", file);
      form.append("chat_id", activeChatId.value || "webui");
      const res = await apiFetch("/api/upload", { method: "POST", body: form });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || "上传失败");
      pendingAttachments.value.push(data);
    }
  } catch (err) {
    notify(err.message || "文件上传失败");
  } finally {
    uploadCount.value = Math.max(0, uploadCount.value - 1);
  }
}

function onDragEnter(event) {
  if (!event.dataTransfer?.types?.includes("Files")) return;
  dragDepth += 1;
  isDragging.value = true;
}

function onDragLeave() {
  dragDepth = Math.max(0, dragDepth - 1);
  if (!dragDepth) isDragging.value = false;
}

function onDrop(event) {
  dragDepth = 0;
  isDragging.value = false;
  const files = event.dataTransfer?.files;
  if (files?.length) handleFiles(files);
}

function openSettings(group = "appearance") {
  settingsGroup.value = group;
  drawerOpen.value = false;
  settingsOpen.value = true;
}

function closeSettings() {
  settingsOpen.value = false;
}

function cycleMode() {
  const order = ["system", "light", "dark"];
  const index = order.indexOf(profile.value.mode);
  setMode(order[(index + 1) % order.length]);
}

function saveToken() {
  setToken(tokenInput.value);
  authOpen.value = false;
  tokenInput.value = "";
  Promise.allSettled([loadProfile(), loadOverview(), loadSessions()]).then(async () => {
    try {
      await loadChats();
      if (chats.value.length) await openChat(chats.value[0].chat_id);
    } catch (err) {
      notify(err.message || "加载失败");
    }
  });
}

watch(
  () => activeChatId.value,
  () => {
    sessionDrawerOpen.value = false;
  }
);
</script>

<template>
  <EmberField />
  <div class="shell" :class="{ collapsed: sidebarCollapsed && !isNarrow }">
    <div v-if="drawerOpen" class="drawer-scrim" @click="drawerOpen = false"></div>

    <AppSidebar
      ref="sidebarRef"
      :class="{ 'drawer-open': drawerOpen }"
      :mobile="isNarrow"
      :profile="profile"
      :resolved-mode="resolvedMode"
      :chats="filteredChats"
      :total="chats.length"
      :active-id="activeChatId"
      :overview="overview"
      :search="search"
      :loading="loadingList"
      :busy-id="streaming ? activeChatId : ''"
      @update:search="search = $event"
      @create="handleNewChat"
      @select="handleSelect"
      @rename="handleRename"
      @delete="handleDelete"
      @reset="handleReset"
      @open-settings="openSettings()"
      @open-logs="logsOpen = true"
      @cycle-mode="cycleMode"
      @close="drawerOpen = false"
    />

    <main class="main">
      <section class="chat-view">
        <ChatHeader
          :title="headerTitle"
          :model="currentModel"
          :permission-mode="currentPermission"
          :streaming="streaming"
          @new-chat="handleNewChat"
          @open-session="sessionDrawerOpen = true"
          @toggle-sidebar="toggleSidebar"
        />

        <MessageList
          ref="messageListRef"
          :messages="messages"
          :assistant-name="profile.assistant_name"
          :assistant-avatar="profile.assistant_avatar"
          :user-name="profile.user_name"
          :user-avatar="profile.user_avatar"
          :streaming="streaming"
          :loading="loadingChat"
          :prompts="QUICK_PROMPTS"
          @quick="useQuickPrompt"
          @regenerate="handleRegenerate"
        />

        <Composer
          ref="composerRef"
          v-model="inputText"
          :attachments="pendingAttachments"
          :streaming="streaming"
          :uploading="isUploading"
          @send="handleSend"
          @stop="handleStop"
          @files="handleFiles"
          @remove="removePending"
        />

        <div
          v-if="isDragging"
          class="drop-overlay"
          @dragover.prevent
          @dragleave.prevent="onDragLeave"
          @drop.prevent="onDrop"
        >
          <div class="drop-box">松开即可上传图片或文件</div>
        </div>
      </section>

      <SettingsView
        :open="settingsOpen"
        :initial-group="settingsGroup"
        @close="closeSettings"
        @open-logs="logsOpen = true"
      />
    </main>

    <SessionDrawer
      :open="sessionDrawerOpen"
      :chat-id="activeChatId"
      :overview="overview"
      @close="sessionDrawerOpen = false"
      @saved="loadSessions"
      @reset="loadSessions"
    />

    <LogsDrawer :open="logsOpen" @close="logsOpen = false" />

    <Teleport to="body">
      <transition name="fade">
        <div v-if="authOpen" class="overlay auth-overlay">
          <div class="sheet auth-card">
            <h2>需要访问令牌</h2>
            <p>当前网关启用了 WEBUI_TOKEN，请输入令牌以继续。</p>
            <input
              v-model="tokenInput"
              class="input"
              type="password"
              placeholder="WEBUI_TOKEN"
              autocomplete="off"
              @keydown.enter="saveToken"
            />
            <div class="auth-actions">
              <button class="btn btn-primary" type="button" @click="saveToken">连接</button>
            </div>
          </div>
        </div>
      </transition>
    </Teleport>

    <transition name="slide-up">
      <div v-if="toast" class="app-toast">{{ toast }}</div>
    </transition>
  </div>
</template>

<style scoped>
.shell {
  display: flex;
  width: 100%;
  height: 100dvh;
  /* 透明，让 body 的夜空/暮色光晕与星火粒子透出来 */
  background: transparent;
  color: var(--text);
  position: relative;
  z-index: 1;
}

.main {
  position: relative;
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  height: 100dvh;
}

.chat-view {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  position: relative;
}

.drop-overlay {
  position: absolute;
  inset: 10px;
  z-index: 20;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1.5px dashed var(--accent);
  border-radius: var(--radius-card);
  background: color-mix(in srgb, var(--accent) 8%, var(--bg));
  pointer-events: none;
}

.drop-box {
  padding: 10px 16px;
  border-radius: var(--radius-pill);
  background: var(--surface);
  color: var(--text);
  font-size: var(--text-13);
  box-shadow: var(--shadow-float);
}

.drawer-scrim {
  display: none;
}

.shell.collapsed > :deep(.sidebar) {
  display: none;
}

.auth-overlay {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  z-index: 60;
}

.auth-card {
  width: 100%;
  max-width: 360px;
  padding: 22px;
}

.auth-card h2 {
  font-size: var(--text-15);
  font-weight: 600;
}

.auth-card p {
  margin: 6px 0 14px;
  color: var(--text-3);
  font-size: var(--text-13);
}

.auth-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
}

.app-toast {
  position: fixed;
  left: 50%;
  bottom: 24px;
  z-index: 70;
  transform: translateX(-50%);
  max-width: min(90vw, 480px);
  padding: 8px 14px;
  border: 1px solid var(--border);
  border-radius: var(--radius-pill);
  background: var(--surface);
  color: var(--text);
  font-size: var(--text-12);
  box-shadow: var(--shadow-float);
}

@media (max-width: 768px) {
  .shell {
    position: relative;
  }

  .shell > :deep(.sidebar) {
    position: fixed;
    top: 0;
    bottom: 0;
    left: 0;
    z-index: 55;
    width: min(84vw, var(--sidebar-w));
    padding-bottom: calc(10px + env(safe-area-inset-bottom));
    transform: translateX(-100%);
    transition: transform 180ms var(--ease);
    box-shadow: var(--shadow-sheet);
  }

  .shell > :deep(.sidebar.drawer-open) {
    transform: none;
  }

  .drawer-scrim {
    display: block;
    position: fixed;
    inset: 0;
    z-index: 54;
    background: var(--overlay);
    animation: fade-in 150ms var(--ease);
  }

  .app-toast {
    bottom: calc(20px + env(safe-area-inset-bottom));
  }
}

@keyframes fade-in {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}
</style>
