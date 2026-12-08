<script setup>
import { computed } from "vue";

const props = defineProps({
  title: { type: String, default: "新对话" },
  model: { type: String, default: "" },
  permissionMode: { type: String, default: "ro" },
  streaming: { type: Boolean, default: false },
});

const emit = defineEmits(["new-chat", "open-session", "toggle-sidebar"]);

const PERMISSION_LABELS = { ro: "只读", rw: "读写", turbo: "全自动" };

const permissionLabel = computed(
  () => PERMISSION_LABELS[props.permissionMode] || props.permissionMode || "只读"
);
</script>

<template>
  <header class="chat-header">
    <button
      class="btn btn-ghost btn-icon sidebar-toggle"
      type="button"
      title="展开/收起侧栏（⌘B）"
      @click="emit('toggle-sidebar')"
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
        <rect x="3" y="4" width="18" height="16" rx="2.5" />
        <path d="M9 4v16" stroke-linecap="round" />
      </svg>
    </button>

    <div class="header-main">
      <h1 class="header-title">{{ title }}</h1>
      <div class="header-tags">
        <span v-if="streaming" class="dot dot-busy"></span>
        <button class="pill" type="button" @click="emit('open-session')">
          {{ model || "默认模型" }}
        </button>
        <button class="pill" type="button" @click="emit('open-session')">
          {{ permissionLabel }}
        </button>
      </div>
    </div>

    <div class="header-actions">
      <button class="btn btn-sm" type="button" @click="emit('new-chat')">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M12 5v14M5 12h14" stroke-linecap="round" />
        </svg>
        <span class="btn-text">新对话</span>
      </button>
      <button
        class="btn btn-ghost btn-icon btn-sm"
        type="button"
        title="会话设置"
        @click="emit('open-session')"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
          <path d="M4 7h10M18 7h2M4 17h6M14 17h6" stroke-linecap="round" />
          <circle cx="16" cy="7" r="2" />
          <circle cx="12" cy="17" r="2" />
        </svg>
      </button>
    </div>
  </header>
</template>

<style scoped>
.chat-header {
  display: flex;
  align-items: center;
  gap: 10px;
  height: var(--header-h);
  flex-shrink: 0;
  padding: 0 16px 0 20px;
  border-bottom: 1px solid color-mix(in srgb, var(--border) 82%, transparent);
  background: color-mix(in srgb, var(--bg) 82%, transparent);
  -webkit-backdrop-filter: blur(10px) saturate(1.04);
  backdrop-filter: blur(10px) saturate(1.04);
}

.sidebar-toggle {
  margin-left: -6px;
}

.header-main {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  flex: 1;
}

.header-title {
  overflow: hidden;
  color: var(--text);
  font-family: var(--font-serif);
  font-size: var(--text-15);
  font-weight: 600;
  letter-spacing: 0.03em;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.header-tags {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.header-tags .pill {
  font-size: 10.5px;
  letter-spacing: 0.04em;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}

.btn-text {
  font-size: var(--text-12);
}

@media (max-width: 768px) {
  .chat-header {
    height: 52px;
    padding: 0 8px;
    gap: 4px;
  }

  .sidebar-toggle {
    margin-left: 0;
  }

  .header-tags {
    display: none;
  }

  .btn-text {
    display: none;
  }

  .header-actions .btn-sm {
    width: 34px;
    height: 34px;
    padding: 0;
  }
}
</style>
