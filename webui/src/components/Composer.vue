<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { withTokenQuery } from "../api";

const props = defineProps({
  modelValue: { type: String, default: "" },
  attachments: { type: Array, default: () => [] },
  streaming: { type: Boolean, default: false },
  uploading: { type: Boolean, default: false },
});

const emit = defineEmits([
  "update:modelValue",
  "send",
  "stop",
  "files",
  "remove",
]);

const textarea = ref(null);
const fileInput = ref(null);

const canSend = computed(
  () => Boolean(props.modelValue.trim() || props.attachments.length) && !props.uploading
);

function adjustHeight() {
  const el = textarea.value;
  if (!el) return;
  el.style.height = "auto";
  el.style.height = `${Math.min(el.scrollHeight, 168)}px`;
}

watch(
  () => props.modelValue,
  () => nextTick(adjustHeight)
);

onMounted(() => {
  adjustHeight();
  window.addEventListener("resize", adjustHeight);
});

onBeforeUnmount(() => window.removeEventListener("resize", adjustHeight));

function onKeydown(event) {
  if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
  event.preventDefault();
  if (canSend.value) emit("send");
}

function onPaste(event) {
  const items = event.clipboardData?.items;
  if (!items) return;
  const files = [];
  for (const item of items) {
    if (item.kind === "file") {
      const file = item.getAsFile();
      if (file) files.push(file);
    }
  }
  if (files.length) {
    event.preventDefault();
    emit("files", files);
  }
}

function onFileChange(event) {
  const files = Array.from(event.target.files || []);
  event.target.value = "";
  if (files.length) emit("files", files);
}

function focus() {
  textarea.value?.focus();
}

defineExpose({ focus });
</script>

<template>
  <div class="composer-wrap">
    <form class="composer" @submit.prevent="canSend && emit('send')">
      <div v-if="attachments.length" class="pending">
        <div v-for="(att, index) in attachments" :key="att.id" class="pending-chip">
          <img
            v-if="att.kind === 'image'"
            class="pending-thumb"
            :src="withTokenQuery(att.url)"
            :alt="att.filename"
          />
          <svg
            v-else
            class="pending-icon"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.7"
          >
            <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
            <path d="M14 3v5h5" />
          </svg>
          <span class="pending-name">{{ att.filename }}</span>
          <button
            class="pending-remove"
            type="button"
            title="移除附件"
            @click="emit('remove', index)"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        </div>
      </div>

      <div class="composer-row">
        <input ref="fileInput" type="file" multiple class="sr-only" @change="onFileChange" />

        <button
          class="tool-btn"
          type="button"
          title="上传图片或文件"
          :disabled="uploading"
          @click="fileInput?.click()"
        >
          <svg
            v-if="!uploading"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
          >
            <path
              d="M21.4 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"
            />
          </svg>
          <svg v-else class="spin" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M12 3a9 9 0 1 0 9 9" stroke-linecap="round" />
          </svg>
        </button>

        <textarea
          ref="textarea"
          rows="1"
          :value="modelValue"
          placeholder="发消息，或粘贴图片与文件"
          @input="emit('update:modelValue', $event.target.value)"
          @keydown="onKeydown"
          @paste="onPaste"
        ></textarea>

        <button v-if="streaming" class="send-btn is-stop" type="button" title="停止生成" @click="emit('stop')">
          <svg viewBox="0 0 24 24" fill="currentColor">
            <rect x="7" y="7" width="10" height="10" rx="2" />
          </svg>
        </button>
        <button v-else class="send-btn" type="submit" :disabled="!canSend" title="发送">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
            <path d="M12 19V5" stroke-linecap="round" />
            <path d="M5 12l7-7 7 7" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </button>
      </div>
    </form>

    <div class="composer-hint">
      <span>Enter 发送 · Shift + Enter 换行</span>
    </div>
  </div>
</template>

<style scoped>
.composer-wrap {
  flex-shrink: 0;
  padding: 0 24px 14px;
}

.composer {
  max-width: var(--content-w);
  margin: 0 auto;
  padding: 9px;
  border: 1px solid color-mix(in srgb, var(--border) 85%, transparent);
  border-radius: var(--radius-card);
  background: color-mix(in srgb, var(--surface) 90%, transparent);
  -webkit-backdrop-filter: blur(10px) saturate(1.03);
  backdrop-filter: blur(10px) saturate(1.03);
  box-shadow: var(--shadow-lift);
  transition: border-color var(--dur) var(--ease), box-shadow var(--dur) var(--ease);
}

.composer:focus-within {
  border-color: color-mix(in srgb, var(--accent) 55%, var(--border));
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.pending {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 2px 2px 8px;
}

.pending-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 220px;
  height: 30px;
  padding: 0 4px 0 5px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--surface-2);
}

.pending-thumb {
  width: 22px;
  height: 22px;
  border-radius: 4px;
  object-fit: cover;
}

.pending-icon {
  width: 15px;
  height: 15px;
  color: var(--text-3);
}

.pending-name {
  overflow: hidden;
  color: var(--text-2);
  font-size: var(--text-11);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pending-remove {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: var(--text-3);
}

.pending-remove svg {
  width: 12px;
  height: 12px;
}

.pending-remove:hover {
  background: var(--border);
  color: var(--text);
}

.composer-row {
  display: flex;
  align-items: flex-end;
  gap: 6px;
}

.tool-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  flex-shrink: 0;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-3);
  transition: background var(--dur) var(--ease), color var(--dur) var(--ease);
}

.tool-btn svg {
  width: 17px;
  height: 17px;
}

.tool-btn:hover:not(:disabled) {
  background: var(--surface-2);
  color: var(--text);
}

.tool-btn:disabled {
  opacity: 0.5;
  cursor: default;
}

.composer textarea {
  flex: 1;
  min-width: 0;
  max-height: 168px;
  padding: 5px 2px;
  border: none;
  background: transparent;
  color: var(--text);
  font-size: var(--text-14);
  line-height: 1.55;
  resize: none;
  outline: none;
  scrollbar-width: none;
}

.composer textarea::-webkit-scrollbar {
  display: none;
}

.composer textarea::placeholder {
  color: var(--text-3);
}

.send-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  height: 34px;
  min-width: 34px;
  padding: 0;
  flex-shrink: 0;
  border: none;
  border-radius: 9px;
  background: var(--seal);
  color: var(--seal-fg);
  font-size: var(--text-12);
  font-weight: 600;
  box-shadow: 0 2px 8px rgba(var(--ember-b), 0.28);
  transition: background var(--dur) var(--ease), opacity var(--dur) var(--ease),
    transform var(--dur) var(--ease);
}

.send-btn svg {
  width: 16px;
  height: 16px;
}

.send-btn:hover:not(:disabled) {
  background: color-mix(in srgb, var(--seal) 88%, #000);
  transform: translateY(-1px);
}

.send-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

.send-btn.is-stop {
  background: var(--surface-2);
  color: var(--text);
}

.send-btn.is-stop:hover {
  background: var(--surface-3);
}

.composer-hint {
  max-width: var(--content-w);
  margin: 8px auto 0;
  padding: 0 2px;
  color: var(--text-3);
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.06em;
  text-align: center;
}

@media (max-width: 768px) {
  .composer-wrap {
    padding: 0 10px calc(8px + env(safe-area-inset-bottom));
  }

  .composer {
    padding: 6px;
    border-radius: var(--radius-note);
  }

  .composer textarea {
    font-size: 16px;
  }

  .composer-hint {
    display: none;
  }
}
</style>
