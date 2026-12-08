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
          <div class="welcome-banner" aria-hidden="true">
            <span class="welcome-banner-main">东风夜放花千树</span>
            <span class="welcome-banner-sub">更吹落 星如雨</span>
          </div>
          <div class="welcome-moon">
            <Avatar :value="assistantAvatar" :name="assistantName" :size="44" />
            <span class="welcome-seal" aria-hidden="true">元夕</span>
          </div>
          <div class="welcome-copy">
            <h2>你好，我是 <em>{{ assistantName }}</em></h2>
            <p>发送消息、粘贴截图或拖入文件，开始新的对话。</p>
          </div>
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

/* 欢迎页：非对称书画构图 —— 左上月轮压角印，右上竖排条幅，下方墨字与诗笺 */
.welcome {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  padding: 54px 26px 24px;
  text-align: left;
  overflow: hidden;
}

/* 右上竖排条幅 */
.welcome-banner {
  position: absolute;
  top: 38px;
  right: 20px;
  display: flex;
  flex-direction: row-reverse;
  align-items: flex-start;
  gap: 10px;
  font-family: var(--font-serif);
  pointer-events: none;
  user-select: none;
}

.welcome-banner-main,
.welcome-banner-sub {
  writing-mode: vertical-rl;
  -webkit-writing-mode: vertical-rl;
  line-height: 1;
  white-space: nowrap;
}

.welcome-banner-main {
  font-size: 22px;
  font-weight: 600;
  letter-spacing: 0.2em;
  color: var(--accent-strong);
}

.welcome-banner-sub {
  margin-top: 6px;
  font-size: var(--text-12);
  letter-spacing: 0.18em;
  color: var(--text-3);
}

/* 左上月轮：细环呼吸 + 压角朱砂印 */
.welcome-moon {
  position: relative;
  display: grid;
  place-items: center;
  width: 96px;
  height: 96px;
  margin-bottom: 26px;
  border-radius: 50%;
  background: radial-gradient(circle at 40% 34%, var(--moon-glow) 0%, transparent 66%);
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--accent) 30%, transparent),
    0 0 0 6px color-mix(in srgb, var(--accent) 8%, transparent);
  animation: moon-breathe 6s ease-in-out infinite;
}

.welcome-moon > :deep(.avatar) {
  border-radius: 50%;
}

@keyframes moon-breathe {
  0%,
  100% {
    box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--accent) 26%, transparent),
      0 0 0 6px color-mix(in srgb, var(--accent) 6%, transparent);
  }
  50% {
    box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--accent) 46%, transparent),
      0 0 0 9px color-mix(in srgb, var(--accent) 10%, transparent);
  }
}

/* 朱砂压角印 */
.welcome-seal {
  position: absolute;
  right: -14px;
  bottom: -10px;
  display: inline-grid;
  place-items: center;
  width: 26px;
  height: 34px;
  border-radius: 4px;
  background: var(--seal);
  color: var(--seal-fg);
  font-family: var(--font-serif);
  font-size: 11px;
  line-height: 1;
  letter-spacing: 2px;
  writing-mode: vertical-rl;
  -webkit-writing-mode: vertical-rl;
  text-indent: 2px;
  transform: rotate(-5deg);
  box-shadow: 0 2px 7px rgba(var(--ember-b), 0.34);
}

/* 墨字落款 */
.welcome-copy {
  max-width: 100%;
}

.welcome h2 {
  font-family: var(--font-serif);
  font-size: var(--text-28);
  font-weight: 600;
  letter-spacing: 0.03em;
  line-height: 1.32;
  color: var(--text);
}

.welcome h2 em {
  position: relative;
  font-style: normal;
  color: var(--accent-strong);
  padding-bottom: 1px;
  border-bottom: 2px solid color-mix(in srgb, var(--seal) 55%, transparent);
}

.welcome p {
  max-width: 300px;
  margin-top: 12px;
  color: var(--text-3);
  font-size: var(--text-13);
  line-height: 1.75;
}

/* 快捷提问：一叠诗笺，左侧朱砂短签 */
.quick-prompts {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  width: 100%;
  max-width: 528px;
  margin-top: 34px;
}

.quick-chip {
  position: relative;
  padding: 12px 14px 12px 18px;
  border: 1px solid var(--border);
  border-radius: var(--radius-note);
  background: color-mix(in srgb, var(--surface) 88%, transparent);
  color: var(--text-2);
  font-family: var(--font-serif);
  font-size: 12.5px;
  letter-spacing: 0.01em;
  line-height: 1.6;
  text-align: left;
  backdrop-filter: blur(2px);
  transition: transform var(--dur) var(--ease), border-color var(--dur) var(--ease),
    box-shadow var(--dur) var(--ease), color var(--dur) var(--ease);
}

.quick-chip::before {
  content: "";
  position: absolute;
  left: 8px;
  top: 11px;
  bottom: 11px;
  width: 2px;
  border-radius: 2px;
  background: var(--accent-2);
  opacity: 0.7;
  transition: opacity var(--dur) var(--ease), top var(--dur) var(--ease),
    bottom var(--dur) var(--ease);
}

.quick-chip:hover {
  border-color: color-mix(in srgb, var(--accent) 50%, var(--border));
  box-shadow: var(--shadow-lift);
  color: var(--text);
  transform: translateY(-2px);
}

.quick-chip:hover::before {
  opacity: 1;
  top: 7px;
  bottom: 7px;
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
    padding: 44px 18px 16px;
  }

  .welcome-banner {
    top: 30px;
    right: 12px;
    gap: 8px;
  }

  .welcome-banner-main {
    font-size: 19px;
  }

  .welcome-moon {
    width: 84px;
    height: 84px;
    margin-bottom: 22px;
  }

  .welcome h2 {
    font-size: var(--text-22);
  }

  .welcome p {
    font-size: var(--text-12);
  }

  .quick-prompts {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
    margin-top: 26px;
  }
}
</style>
