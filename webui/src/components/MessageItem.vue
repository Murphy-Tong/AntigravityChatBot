<script setup>
import { computed, ref } from "vue";
import Avatar from "./Avatar.vue";
import { withTokenQuery } from "../api";
import { renderMarkdown } from "../utils/markdown";
import { clockTime } from "../utils/format";

const props = defineProps({
  message: { type: Object, required: true },
  assistantName: { type: String, default: "Antigravity" },
  assistantAvatar: { type: String, default: "" },
  userName: { type: String, default: "Me" },
  userAvatar: { type: String, default: "" },
  canRegenerate: { type: Boolean, default: false },
});

const emit = defineEmits(["regenerate"]);

const copied = ref(false);

const isUser = computed(() => props.message.role === "user");
const attachments = computed(() =>
  Array.isArray(props.message.attachments) ? props.message.attachments : []
);
const hasImage = computed(() =>
  attachments.value.some((att) => att.kind === "image")
);
const html = computed(() =>
  isUser.value ? "" : renderMarkdown(props.message.content || "")
);

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

async function copyMessage() {
  if (!props.message.content) return;
  const ok = await copyText(props.message.content);
  if (!ok) return;
  copied.value = true;
  setTimeout(() => {
    copied.value = false;
  }, 1500);
}

async function onMarkdownClick(event) {
  const button = event.target.closest(".code-copy");
  if (!button) return;
  const pre = button.closest("pre");
  const code = pre?.querySelector("code");
  const ok = await copyText(code?.innerText || pre?.innerText || "");
  button.textContent = ok ? "已复制" : "复制失败";
  setTimeout(() => {
    button.textContent = "复制";
  }, 1400);
}
</script>

<template>
  <article class="msg" :class="{ 'is-user': isUser, 'is-error': message.error, 'has-image': hasImage }">
    <Avatar
      v-if="!isUser"
      class="msg-avatar"
      :value="assistantAvatar"
      :name="assistantName"
      :size="28"
    />

    <div class="msg-body">
      <div v-if="!isUser" class="msg-meta">
        <span class="msg-author">{{ assistantName }}</span>
        <span v-if="message.createdAt" class="msg-time">{{ clockTime(message.createdAt) }}</span>
      </div>

      <div v-if="attachments.length" class="att-grid">
        <template v-for="att in attachments" :key="att.id || att.url">
          <a
            v-if="att.kind === 'image'"
            :href="withTokenQuery(att.url)"
            target="_blank"
            class="att-image"
          >
            <img :src="withTokenQuery(att.url)" :alt="att.filename" loading="lazy" />
          </a>
          <a v-else :href="withTokenQuery(att.url)" target="_blank" class="att-file">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
              <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
              <path d="M14 3v5h5" />
            </svg>
            <span>{{ att.filename }}</span>
          </a>
        </template>
      </div>

      <div v-if="isUser" class="user-bubble" :class="{ empty: !message.content }">
        <span class="user-text">{{ message.content }}</span>
      </div>

      <template v-else>
        <div
          v-if="message.content"
          class="markdown-body msg-markdown"
          :class="{ 'is-streaming': message.streaming }"
          @click="onMarkdownClick"
          v-html="html"
        ></div>
        <div v-else-if="message.streaming" class="typing">
          <span></span><span></span><span></span>
        </div>
        <div v-if="message.streaming && message.note" class="stream-note">
          <span class="dot dot-busy"></span>
          {{ message.note }}
        </div>
        <div v-else-if="!message.streaming && !message.content" class="stream-note muted">
          没有返回内容
        </div>
      </template>

      <div class="msg-actions">
        <button
          v-if="message.content && !message.streaming"
          class="msg-action"
          type="button"
          @click="copyMessage"
        >
          {{ copied ? "已复制" : "复制" }}
        </button>
        <button
          v-if="canRegenerate && !message.streaming"
          class="msg-action"
          type="button"
          title="用上一条提问重新发送，可先修改"
          @click="emit('regenerate', message)"
        >
          重新提问
        </button>
        <span v-if="isUser && message.createdAt" class="msg-action-time">
          {{ clockTime(message.createdAt) }}
        </span>
      </div>
    </div>

    <Avatar
      v-if="isUser"
      class="msg-avatar"
      :value="userAvatar"
      :name="userName"
      :size="28"
    />
  </article>
</template>

<style scoped>
.msg {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}

.msg.is-user {
  flex-direction: row;
  justify-content: flex-end;
}

.msg-avatar {
  margin-top: 20px;
}

.msg-body {
  min-width: 0;
  max-width: 100%;
  flex: 1;
}

.msg.is-user .msg-body {
  flex: 0 1 auto;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  max-width: 78%;
}

/* 带图片时不再限制气泡宽度，让图片占满内容区 */
.msg.has-image .msg-body,
.msg.is-user.has-image .msg-body {
  flex: 1 1 auto;
  max-width: 100%;
  align-items: stretch;
}

.msg-meta {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 5px;
  color: var(--text-3);
  font-size: var(--text-11);
  line-height: 1.4;
}

.msg-author {
  color: var(--text);
  font-family: var(--font-serif);
  font-size: 12.5px;
  font-weight: 600;
  letter-spacing: 0.02em;
}

.msg-time {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.04em;
}

.user-bubble {
  padding: 10px 14px;
  border: 1px solid var(--border);
  border-radius: 14px 14px 4px 14px;
  background: var(--surface-2);
  color: var(--text);
  white-space: pre-wrap;
  word-break: break-word;
}

.user-bubble.empty {
  display: none;
}

.user-text {
  font-size: var(--text-14);
  line-height: 1.65;
}

.msg-markdown.is-streaming > :last-child::after {
  content: "";
  display: inline-block;
  width: 6px;
  height: 1em;
  margin-left: 3px;
  vertical-align: -0.14em;
  border-radius: 1px;
  background: var(--accent);
  animation: blink 1s steps(2, start) infinite;
}

@keyframes blink {
  50% {
    opacity: 0;
  }
}

.typing {
  display: inline-flex;
  gap: 4px;
  padding: 4px 0;
}

.typing span {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--text-3);
  animation: bounce 1.2s ease-in-out infinite;
}

.typing span:nth-child(2) {
  animation-delay: 0.15s;
}

.typing span:nth-child(3) {
  animation-delay: 0.3s;
}

@keyframes bounce {
  0%,
  60%,
  100% {
    transform: translateY(0);
    opacity: 0.4;
  }
  30% {
    transform: translateY(-4px);
    opacity: 1;
  }
}

.stream-note {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 6px;
  color: var(--text-3);
  font-size: var(--text-12);
}

.msg-actions {
  display: flex;
  align-items: center;
  gap: 2px;
  min-height: 24px;
  margin-top: 2px;
  opacity: 0;
  transition: opacity var(--dur) var(--ease);
}

.msg:hover .msg-actions,
.msg-actions:focus-within {
  opacity: 1;
}

.msg.is-user .msg-actions {
  justify-content: flex-end;
}

.msg-action {
  height: 24px;
  padding: 0 7px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--text-3);
  font-size: var(--text-11);
}

.msg-action:hover {
  background: var(--surface-2);
  color: var(--text);
}

.msg-action-time {
  padding: 0 7px;
  color: var(--text-3);
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-variant-numeric: tabular-nums;
}

.msg.is-error .msg-markdown {
  color: var(--danger);
}

.att-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}

.msg.is-user .att-grid {
  justify-content: flex-end;
  margin-bottom: 6px;
}

.att-image {
  display: block;
  max-width: min(100%, 480px);
  overflow: hidden;
  border: 1px solid var(--border);
  border-radius: var(--radius);
}

.att-image img {
  display: block;
  width: 100%;
  height: auto;
  background: var(--surface-2);
}

.att-file {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 220px;
  padding: 6px 9px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--text-2);
  font-size: var(--text-12);
}

.att-file svg {
  width: 15px;
  height: 15px;
  flex-shrink: 0;
}

.att-file span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 768px) {
  /* 移动端图片铺满内容区宽度 */
  .att-image {
    max-width: 100%;
  }
}

@media (hover: none) {
  .msg-actions {
    opacity: 1;
  }
}
</style>
