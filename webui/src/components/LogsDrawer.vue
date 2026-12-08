<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from "vue";
import { apiJson } from "../api";

const props = defineProps({
  open: { type: Boolean, default: false },
});

const emit = defineEmits(["close"]);

const lines = ref([]);
const paused = ref(false);
const logEl = ref(null);
const loading = ref(false);
let timer = null;

async function refresh() {
  if (paused.value) return;
  loading.value = true;
  try {
    const data = await apiJson("/api/logs?lines=200");
    lines.value = Array.isArray(data.lines) ? data.lines : [];
    if (logEl.value) {
      const nearBottom =
        logEl.value.scrollHeight - logEl.value.scrollTop - logEl.value.clientHeight < 60;
      if (nearBottom) {
        nextTick(() => {
          if (logEl.value) logEl.value.scrollTop = logEl.value.scrollHeight;
        });
      }
    }
  } catch {
    /* transient poll errors are ignored */
  } finally {
    loading.value = false;
  }
}

function startPolling() {
  stopPolling();
  refresh();
  timer = setInterval(refresh, 3000);
}

function stopPolling() {
  if (timer) {
    clearInterval(timer);
    timer = null;
  }
}

watch(
  () => props.open,
  (open) => {
    if (open) startPolling();
    else stopPolling();
  }
);

onBeforeUnmount(stopPolling);

async function copyAll() {
  try {
    await navigator.clipboard.writeText(lines.value.join("\n"));
  } catch {
    /* ignore clipboard errors */
  }
}
</script>

<template>
  <Teleport to="body">
    <transition name="fade">
      <div v-if="open" class="overlay" @click="emit('close')"></div>
    </transition>
    <transition name="logs">
      <section v-if="open" class="logs-drawer">
        <header class="logs-head">
          <div class="logs-title">
            <h2>运行日志</h2>
            <span class="pill">{{ paused ? "已暂停" : "每 3 秒刷新" }}</span>
          </div>
          <div class="logs-actions">
            <button class="btn btn-sm" type="button" @click="copyAll">复制</button>
            <button class="btn btn-sm" type="button" @click="paused = !paused">
              {{ paused ? "继续" : "暂停" }}
            </button>
            <button class="btn btn-sm" type="button" :disabled="loading" @click="refresh">
              刷新
            </button>
            <button class="btn btn-ghost btn-icon btn-sm" type="button" @click="emit('close')">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M6 6l12 12M18 6L6 18" stroke-linecap="round" />
              </svg>
            </button>
          </div>
        </header>
        <pre ref="logEl" class="logs-body">{{ lines.join("\n") || "暂无日志" }}</pre>
      </section>
    </transition>
  </Teleport>
</template>

<style scoped>
.logs-drawer {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 45;
  display: flex;
  flex-direction: column;
  height: 42dvh;
  border-top: 1px solid var(--border);
  border-radius: var(--radius-sheet) var(--radius-sheet) 0 0;
  background: var(--surface);
  box-shadow: var(--shadow-sheet);
}

.logs-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--border);
}

.logs-title {
  display: flex;
  align-items: center;
  gap: 8px;
}

.logs-title h2 {
  font-size: var(--text-13);
  font-weight: 600;
}

.logs-actions {
  display: flex;
  align-items: center;
  gap: 4px;
}

.logs-body {
  flex: 1;
  min-height: 0;
  margin: 0;
  padding: 12px 14px calc(12px + env(safe-area-inset-bottom));
  overflow: auto;
  color: var(--text-2);
  font-family: var(--font-mono);
  font-size: var(--text-11);
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-all;
}

.logs-enter-active,
.logs-leave-active {
  transition: transform var(--dur) var(--ease);
}

.logs-enter-from,
.logs-leave-to {
  transform: translateY(100%);
}

@media (max-width: 768px) {
  .logs-drawer {
    height: 72dvh;
  }
}
</style>
