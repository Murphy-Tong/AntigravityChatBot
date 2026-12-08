<script setup>
import { ref } from "vue";
import ChatItem from "./ChatItem.vue";

const props = defineProps({
  chats: { type: Array, default: () => [] },
  total: { type: Number, default: 0 },
  activeId: { type: String, default: "" },
  modelValue: { type: String, default: "" },
  loading: { type: Boolean, default: false },
  busyId: { type: String, default: "" },
});

const emit = defineEmits(["update:modelValue", "select", "rename", "delete", "reset"]);

const searchInput = ref(null);

function focusSearch() {
  searchInput.value?.focus();
  searchInput.value?.select();
}

defineExpose({ focusSearch });
</script>

<template>
  <div class="chat-list">
    <label class="chat-list-search">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <circle cx="11" cy="11" r="7" />
        <path d="M20 20l-3.5-3.5" />
      </svg>
      <input
        ref="searchInput"
        :value="modelValue"
        type="search"
        placeholder="搜索会话"
        @input="emit('update:modelValue', $event.target.value)"
      />
      <kbd>⌘K</kbd>
    </label>

    <div class="chat-list-scroll">
      <ChatItem
        v-for="chat in chats"
        :key="chat.chat_id"
        :chat="chat"
        :active="chat.chat_id === activeId"
        :busy="chat.chat_id === busyId"
        @select="emit('select', $event)"
        @rename="(id, title) => emit('rename', id, title)"
        @delete="emit('delete', $event)"
        @reset="emit('reset', $event)"
      />
      <div v-if="!chats.length" class="chat-list-empty">
        {{ loading ? "正在加载会话…" : total ? "没有匹配的会话" : "还没有会话，点击上方开始" }}
      </div>
    </div>
  </div>
</template>

<style scoped>
.chat-list {
  display: flex;
  flex-direction: column;
  min-height: 0;
  flex: 1;
}

.chat-list-search {
  display: flex;
  align-items: center;
  gap: 7px;
  height: 34px;
  margin: 0 2px 10px;
  padding: 0 9px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--text-3);
  transition: border-color var(--dur) var(--ease), box-shadow var(--dur) var(--ease);
}

.chat-list-search:focus-within {
  border-color: color-mix(in srgb, var(--accent) 55%, var(--border));
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.chat-list-search svg {
  width: 14px;
  height: 14px;
  flex-shrink: 0;
}

.chat-list-search input {
  flex: 1;
  min-width: 0;
  border: none;
  background: transparent;
  color: var(--text);
  font-size: var(--text-12);
  outline: none;
}

.chat-list-search input::-webkit-search-cancel-button {
  display: none;
}

.chat-list-search kbd {
  padding: 1px 4px;
  border: 1px solid var(--border);
  border-radius: 4px;
  background: var(--surface-2);
  color: var(--text-3);
  font-family: var(--font-mono);
  font-size: 10px;
  line-height: 1.4;
  letter-spacing: 0.04em;
}

.chat-list-scroll {
  flex: 1;
  min-height: 0;
  margin: 0 -2px;
  padding: 0 2px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.chat-list-empty {
  padding: 26px 10px;
  color: var(--text-3);
  font-size: var(--text-12);
  line-height: 1.7;
  text-align: center;
}

@media (max-width: 768px) {
  .chat-list-search {
    height: 38px;
    margin-bottom: 8px;
  }

  .chat-list-search input {
    font-size: 16px;
  }

  .chat-list-search kbd {
    display: none;
  }
}
</style>
