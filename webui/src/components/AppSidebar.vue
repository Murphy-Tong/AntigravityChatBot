<script setup>
import { computed, ref } from "vue";
import Avatar from "./Avatar.vue";
import ChatList from "./ChatList.vue";

const props = defineProps({
  profile: { type: Object, required: true },
  resolvedMode: { type: String, default: "light" },
  chats: { type: Array, default: () => [] },
  total: { type: Number, default: 0 },
  activeId: { type: String, default: "" },
  overview: { type: Object, default: () => ({}) },
  search: { type: String, default: "" },
  loading: { type: Boolean, default: false },
  busyId: { type: String, default: "" },
  mobile: { type: Boolean, default: false },
});

const emit = defineEmits([
  "create",
  "select",
  "rename",
  "delete",
  "reset",
  "open-settings",
  "open-logs",
  "cycle-mode",
  "update:search",
  "close",
]);

const MODE_LABELS = { system: "跟随系统", light: "浅色", dark: "深色" };

const modeLabel = computed(() => MODE_LABELS[props.profile.mode] || "跟随系统");

const channelLabel = computed(() => {
  const channels = props.overview?.channels || [];
  const backend = String(props.overview?.backend || "cli").toUpperCase();
  return channels.length ? `${backend} · ${channels.join(" / ")}` : `${backend} · web`;
});

const listRef = ref(null);

defineExpose({
  focusSearch: () => listRef.value?.focusSearch(),
});
</script>

<template>
  <aside class="sidebar">
    <div class="brand">
      <Avatar :value="profile.assistant_avatar" :name="profile.assistant_name" :size="32" />
      <div class="brand-text">
        <div class="brand-name">{{ profile.assistant_name }}</div>
        <div class="brand-sub">v{{ overview.version || "0.1" }} · {{ modeLabel }}</div>
      </div>
      <button
        v-if="mobile"
        class="btn btn-ghost btn-icon btn-sm brand-close"
        type="button"
        title="关闭"
        @click="emit('close')"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M6 6l12 12M18 6L6 18" stroke-linecap="round" />
        </svg>
      </button>
    </div>

    <button class="btn new-chat" type="button" @click="emit('create')">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
        <path d="M12 5v14M5 12h14" stroke-linecap="round" />
      </svg>
      新对话
    </button>

    <ChatList
      ref="listRef"
      :chats="chats"
      :total="total"
      :active-id="activeId"
      :model-value="search"
      :loading="loading"
      :busy-id="busyId"
      @update:model-value="emit('update:search', $event)"
      @select="emit('select', $event)"
      @rename="(id, title) => emit('rename', id, title)"
      @delete="emit('delete', $event)"
      @reset="emit('reset', $event)"
    />

    <div class="sidebar-footer">
      <button class="footer-btn" type="button" @click="emit('open-settings')">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
          <circle cx="12" cy="12" r="3" />
          <path
            d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.77 1 1.51 1H21a2 2 0 1 1 0 4h-.09c-.74 0-1.25.4-1.51 1Z"
          />
        </svg>
        设置
      </button>
      <button class="footer-btn" type="button" @click="emit('open-logs')">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
          <polyline points="5 17 10 12 5 7" stroke-linecap="round" stroke-linejoin="round" />
          <path d="M13 17h6" stroke-linecap="round" />
        </svg>
        日志
      </button>
      <button
        class="mode-btn"
        type="button"
        :title="`当前：${modeLabel}（点击切换）`"
        @click="emit('cycle-mode')"
      >
        <svg v-if="resolvedMode === 'dark'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
          <path d="M20 14.5A8 8 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z" stroke-linejoin="round" />
        </svg>
        <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" stroke-linecap="round" />
        </svg>
      </button>
    </div>

    <div class="sidebar-status">
      <span class="dot dot-live"></span>
      <span class="status-text">{{ channelLabel }}</span>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  display: flex;
  flex-direction: column;
  width: var(--sidebar-w);
  flex-shrink: 0;
  height: 100%;
  padding: 16px 12px 10px;
  border-right: 1px solid color-mix(in srgb, var(--border) 88%, transparent);
  background: color-mix(in srgb, var(--bg-2) 80%, transparent);
  -webkit-backdrop-filter: blur(8px);
  backdrop-filter: blur(8px);
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 4px 16px;
}

.brand-text {
  flex: 1;
  min-width: 0;
}

.brand-name {
  overflow: hidden;
  color: var(--text);
  font-family: var(--font-serif);
  font-size: var(--text-15);
  font-weight: 600;
  letter-spacing: 0.02em;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.brand-sub {
  margin-top: 1px;
  color: var(--text-3);
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.04em;
  line-height: 1.4;
}

.brand-close {
  display: inline-flex;
}

.new-chat {
  width: 100%;
  height: 38px;
  margin-bottom: 12px;
  justify-content: flex-start;
  border-color: color-mix(in srgb, var(--accent) 34%, var(--border));
  background: var(--surface);
  color: var(--text);
  font-weight: 500;
  box-shadow: var(--shadow-lift);
}

.new-chat svg {
  color: var(--accent);
}

.new-chat:hover:not(:disabled) {
  border-color: var(--accent);
  background: var(--surface);
  color: var(--accent-strong);
}

.sidebar-footer {
  display: flex;
  align-items: center;
  gap: 2px;
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--border);
}

.footer-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 30px;
  padding: 0 8px;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-3);
  font-size: var(--text-12);
}

.footer-btn svg {
  width: 15px;
  height: 15px;
}

.footer-btn:hover {
  background: var(--surface-2);
  color: var(--text);
}

.mode-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  margin-left: auto;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-3);
}

.mode-btn svg {
  width: 15px;
  height: 15px;
}

.mode-btn:hover {
  background: var(--surface-2);
  color: var(--text);
}

.sidebar-status {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 8px 6px 2px;
  color: var(--text-3);
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.04em;
}

.status-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
