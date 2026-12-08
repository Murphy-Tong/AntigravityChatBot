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
          <div class="welcome-verse">东风夜放花千树 · 更吹落 星如雨</div>
          <div class="welcome-halo">
            <Avatar :value="assistantAvatar" :name="assistantName" :size="48" />
          </div>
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
  gap: 26px;
  width: 100%;
  max-width: var(--content-w);
  margin: 0 auto;
  padding: 28px 24px 8px;
}

.messages-end {
  height: 8px;
}

.welcome {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 56px 12px 20px;
  text-align: center;
}

.welcome-verse {
  margin-bottom: 22px;
  color: var(--accent-strong);
  font-family: var(--font-serif);
  font-size: var(--text-13);
  font-weight: 600;
  letter-spacing: 0.32em;
  opacity: 0.9;
}

/* 头像月华灯辉：金环光晕 + 呼吸 */
.welcome-halo {
  position: relative;
  display: grid;
  place-items: center;
  width: 92px;
  height: 92px;
  border-radius: 50%;
  background: radial-gradient(circle, var(--moon-glow) 0%, transparent 68%);
}

.welcome-halo::before {
  content: "";
  position: absolute;
  inset: -14px;
  border-radius: 50%;
  border: 1px solid color-mix(in srgb, var(--accent) 45%, transparent);
  box-shadow: 0 0 26px 6px var(--accent-soft);
  animation: halo-breathe 4.5s ease-in-out infinite;
}

.welcome-halo > :deep(.avatar) {
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--accent) 55%, transparent),
    0 6px 20px rgba(var(--ember-a), 0.35);
}

@keyframes halo-breathe {
  0%,
  100% {
    opacity: 0.55;
    transform: scale(0.96);
  }
  50% {
    opacity: 1;
    transform: scale(1.04);
  }
}

.welcome h2 {
  margin: 20px 0 8px;
  font-family: var(--font-serif);
  font-size: var(--text-28);
  font-weight: 600;
  letter-spacing: 0.02em;
  line-height: 1.3;
  /* 金红流光标题：灯火金 → 绛红 → 灯火金 */
  background: linear-gradient(
    100deg,
    var(--accent-strong) 0%,
    var(--accent-2) 42%,
    var(--accent) 74%,
    var(--accent-strong) 100%
  );
  background-size: 220% auto;
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  animation: title-sheen 7s linear infinite;
}

@keyframes title-sheen {
  to {
    background-position: 220% center;
  }
}

.welcome p {
  max-width: 420px;
  color: var(--text-3);
  font-size: var(--text-13);
  line-height: 1.7;
}

/* 快捷提问：便签纸，微微错位摆放 */
.quick-prompts {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  width: 100%;
  max-width: 520px;
  margin-top: 30px;
}

.quick-chip {
  padding: 12px 14px;
  border: 1px dashed var(--border-strong);
  border-radius: var(--radius-note);
  background: var(--surface);
  color: var(--text-2);
  font-size: 12.5px;
  line-height: 1.55;
  text-align: left;
  transition: transform var(--dur) var(--ease), border-color var(--dur) var(--ease),
    box-shadow var(--dur) var(--ease), color var(--dur) var(--ease);
}

.quick-chip:nth-child(1) {
  transform: rotate(-0.4deg);
}

.quick-chip:nth-child(2) {
  transform: rotate(0.35deg);
}

.quick-chip:nth-child(3) {
  transform: rotate(0.3deg);
}

.quick-chip:nth-child(4) {
  transform: rotate(-0.3deg);
}

.quick-chip:hover {
  border-color: var(--accent);
  box-shadow: var(--shadow-lift);
  color: var(--text);
  transform: translateY(-2px) rotate(0deg);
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
    padding: 34px 4px 10px;
  }

  .welcome h2 {
    font-size: var(--text-22);
    margin-top: 14px;
  }

  .quick-prompts {
    grid-template-columns: minmax(0, 1fr);
    gap: 8px;
    margin-top: 22px;
  }

  .quick-chip {
    transform: none;
  }
}
</style>
