<script setup>
import { computed, nextTick, ref, watch } from "vue";
import Avatar from "./Avatar.vue";
import MessageItem from "./MessageItem.vue";

const props = defineProps({
  messages: { type: Array, default: () => [] },
  assistantName: { type: String, default: "Antigravity" },
  assistantAvatar: { type: String, default: "" },
  userName: { type: String, default: "Me" },
  userAvatar: { type: String, default: "" },
  streaming: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  prompts: { type: Array, default: () => [] },
});

const emit = defineEmits(["regenerate", "quick"]);

const scrollEl = ref(null);
const atBottom = ref(true);
const showJump = ref(false);

function distanceToBottom() {
  const el = scrollEl.value;
  if (!el) return 0;
  return el.scrollHeight - el.scrollTop - el.clientHeight;
}

function onScroll() {
  atBottom.value = distanceToBottom() < 80;
  showJump.value = !atBottom.value;
}

function scrollToBottom(behavior = "smooth") {
  nextTick(() => {
    const el = scrollEl.value;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior });
    atBottom.value = true;
    showJump.value = false;
  });
}

const lastSignature = computed(() => {
  const last = props.messages[props.messages.length - 1];
  return `${props.messages.length}:${last?.content?.length ?? 0}:${last?.note ?? ""}`;
});

watch(lastSignature, () => {
  if (atBottom.value) scrollToBottom("auto");
});

watch(
  () => props.loading,
  (loading, previous) => {
    if (previous && !loading) scrollToBottom("auto");
  }
);

defineExpose({ scrollToBottom });
</script>

<template>
  <div class="messages">
    <div ref="scrollEl" class="messages-scroll" @scroll.passive="onScroll">
      <div class="messages-inner">
        <div v-if="!messages.length && !loading" class="welcome">
          <Avatar :value="assistantAvatar" :name="assistantName" :size="48" />
          <h2>你好，我是 {{ assistantName }}</h2>
          <p>发送消息、粘贴截图或拖入文件，开始新的对话。</p>
          <div v-if="prompts.length" class="quick-prompts">
            <button
              v-for="prompt in prompts"
              :key="prompt"
              class="quick-chip"
              type="button"
              @click="emit('quick', prompt)"
            >
              {{ prompt }}
            </button>
          </div>
        </div>

        <div v-if="loading" class="empty">正在加载会话…</div>

        <MessageItem
          v-for="(message, index) in messages"
          :key="message.id"
          :message="message"
          :assistant-name="assistantName"
          :assistant-avatar="assistantAvatar"
          :user-name="userName"
          :user-avatar="userAvatar"
          :can-regenerate="
            !streaming && index === messages.length - 1 && message.role === 'assistant'
          "
          @regenerate="emit('regenerate', $event)"
        />

        <div class="messages-end"></div>
      </div>
    </div>

    <transition name="fade">
      <button v-if="showJump" class="jump-btn" type="button" @click="scrollToBottom('smooth')">
        回到底部
      </button>
    </transition>
  </div>
</template>

<style scoped>
.messages {
  position: relative;
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.messages-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  scroll-padding-bottom: 24px;
}

.messages-inner {
  display: flex;
  flex-direction: column;
  gap: 22px;
  width: 100%;
  max-width: var(--content-w);
  margin: 0 auto;
  padding: 24px 24px 8px;
}

.messages-end {
  height: 8px;
}

.welcome {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 48px 12px 16px;
  text-align: center;
}

.welcome h2 {
  margin: 14px 0 6px;
  color: var(--text);
  font-size: var(--text-22);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.welcome p {
  max-width: 380px;
  color: var(--text-3);
  font-size: var(--text-13);
}

.quick-prompts {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
  margin-top: 22px;
  max-width: 560px;
}

.quick-chip {
  padding: 7px 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius-pill);
  background: var(--surface);
  color: var(--text-2);
  font-size: var(--text-12);
  transition: border-color var(--dur) var(--ease), color var(--dur) var(--ease),
    background var(--dur) var(--ease);
}

.quick-chip:hover {
  border-color: var(--border-strong);
  background: var(--surface-2);
  color: var(--text);
}

.jump-btn {
  position: absolute;
  left: 50%;
  bottom: 12px;
  transform: translateX(-50%);
  height: 30px;
  padding: 0 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius-pill);
  background: var(--surface);
  color: var(--text-2);
  font-size: var(--text-12);
  box-shadow: var(--shadow-float);
}

.jump-btn:hover {
  color: var(--text);
}

@media (max-width: 768px) {
  .messages-inner {
    gap: 18px;
    padding: 16px 14px 4px;
  }

  .welcome {
    padding: 32px 4px 8px;
  }

  .welcome h2 {
    font-size: var(--text-18);
  }
}
</style>
