<script setup>
import { nextTick, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { relativeTime } from "../utils/format";

const props = defineProps({
  chat: { type: Object, required: true },
  active: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
});

const emit = defineEmits(["select", "rename", "delete", "reset"]);

const menuOpen = ref(false);
const confirming = ref(false);
const renaming = ref(false);
const renameText = ref("");
const renameInput = ref(null);
const menuPos = reactive({ top: 0, left: 0 });

function closeMenu() {
  menuOpen.value = false;
  confirming.value = false;
}

function toggleMenu(event) {
  const rect = event.currentTarget.getBoundingClientRect();
  menuPos.top = Math.min(rect.bottom + 4, window.innerHeight - 200);
  menuPos.left = Math.max(8, Math.min(rect.right - 184, window.innerWidth - 192));
  menuOpen.value = !menuOpen.value;
  confirming.value = false;
}

function startRename() {
  closeMenu();
  renameText.value = props.chat.title || "";
  renaming.value = true;
  nextTick(() => {
    renameInput.value?.focus();
    renameInput.value?.select();
  });
}

function commitRename() {
  if (!renaming.value) return;
  renaming.value = false;
  const next = renameText.value.trim();
  if (next && next !== props.chat.title) emit("rename", props.chat.chat_id, next);
}

function cancelRename() {
  renaming.value = false;
}

function resetContext() {
  closeMenu();
  emit("reset", props.chat);
}

async function copyId() {
  try {
    await navigator.clipboard.writeText(props.chat.chat_id);
  } catch {
    /* clipboard may be unavailable */
  }
  closeMenu();
}

function confirmDelete() {
  closeMenu();
  emit("delete", props.chat.chat_id);
}

onMounted(() => document.addEventListener("click", closeMenu));
onBeforeUnmount(() => document.removeEventListener("click", closeMenu));
</script>

<template>
  <div class="chat-item" :class="{ active }" @click="emit('select', chat.chat_id)">
    <div class="chat-item-main">
      <input
        v-if="renaming"
        ref="renameInput"
        v-model="renameText"
        class="chat-item-rename"
        @click.stop
        @keydown.enter.prevent="commitRename"
        @keydown.esc.prevent="cancelRename"
        @blur="commitRename"
      />
      <div v-else class="chat-item-title">{{ chat.title || "新对话" }}</div>
      <div class="chat-item-meta">
        <span>{{ relativeTime(chat.updatedAt) }}</span>
        <span v-if="chat.message_count">{{ chat.message_count }} 条</span>
      </div>
    </div>

    <span v-if="busy" class="dot dot-busy" title="正在处理"></span>

    <button
      class="chat-item-more"
      type="button"
      title="会话操作"
      @click.stop="toggleMenu"
      @dblclick.stop
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <circle cx="5" cy="12" r="1.4" fill="currentColor" stroke="none" />
        <circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none" />
        <circle cx="19" cy="12" r="1.4" fill="currentColor" stroke="none" />
      </svg>
    </button>
  </div>

  <Teleport to="body">
    <div
      v-if="menuOpen"
      class="menu chat-item-pop"
      :style="{ top: `${menuPos.top}px`, left: `${menuPos.left}px` }"
      @click.stop
    >
      <template v-if="!confirming">
        <button class="menu-item" type="button" @click="startRename">重命名</button>
        <button class="menu-item" type="button" @click="resetContext">重置上下文</button>
        <button class="menu-item" type="button" @click="copyId">复制会话 ID</button>
        <div class="menu-sep"></div>
        <button class="menu-item danger" type="button" @click="confirming = true">删除会话</button>
      </template>
      <template v-else>
        <div class="confirm-text">删除后不可恢复，确认删除？</div>
        <div class="confirm-actions">
          <button class="btn btn-sm" type="button" @click="confirming = false">取消</button>
          <button class="btn btn-sm btn-danger" type="button" @click="confirmDelete">删除</button>
        </div>
      </template>
    </div>
  </Teleport>
</template>

<style scoped>
.chat-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 9px 9px 9px 11px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: background var(--dur) var(--ease);
  content-visibility: auto;
}

/* 选中：苔绿细竖条 + 纸色底 */
.chat-item::before {
  content: "";
  position: absolute;
  top: 7px;
  bottom: 7px;
  left: 0;
  width: 3px;
  border-radius: 2px;
  background: var(--accent);
  opacity: 0;
  transition: opacity var(--dur) var(--ease);
}

.chat-item:hover {
  background: var(--surface-2);
}

.chat-item.active {
  background: var(--surface);
  box-shadow: var(--shadow-lift);
}

.chat-item.active::before {
  opacity: 1;
}

.chat-item-main {
  flex: 1;
  min-width: 0;
}

.chat-item-title {
  overflow: hidden;
  color: var(--text);
  font-size: var(--text-13);
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chat-item.active .chat-item-title {
  font-weight: 600;
}

.chat-item-meta {
  display: flex;
  gap: 6px;
  margin-top: 2px;
  color: var(--text-3);
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.03em;
}

.chat-item-rename {
  width: 100%;
  padding: 2px 6px;
  border: 1px solid var(--accent);
  border-radius: 6px;
  background: var(--surface);
  color: var(--text);
  font-size: var(--text-13);
  outline: none;
}

.chat-item-more {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--text-3);
  opacity: 0;
  transition: opacity var(--dur) var(--ease), background var(--dur) var(--ease);
}

.chat-item-more svg {
  width: 16px;
  height: 16px;
}

.chat-item:hover .chat-item-more,
.chat-item.active .chat-item-more,
.chat-item-more:focus-visible {
  opacity: 1;
}

.chat-item-more:hover {
  background: var(--surface-3);
  color: var(--text);
}

.chat-item-pop {
  position: fixed;
}

.confirm-text {
  padding: 6px 9px 8px;
  color: var(--text-2);
  font-size: var(--text-12);
  line-height: 1.5;
}

.confirm-actions {
  display: flex;
  justify-content: flex-end;
  gap: 6px;
  padding: 0 6px 4px;
}
</style>
