<script setup>
import { inject, ref, watch } from "vue";
import { useSessions } from "../composables/useSessions";

const props = defineProps({
  open: { type: Boolean, default: false },
  chatId: { type: String, default: "" },
  overview: { type: Object, default: () => ({}) },
});

const emit = defineEmits(["close", "saved", "reset"]);

const notify = inject("notify", () => {});
const { loadSessions, findSession, updateSession } = useSessions();

const form = ref({ model: "", permission_mode: "ro", soul: "", workspaces: "" });
const saving = ref(false);
const resetting = ref(false);

function syncForm() {
  const session = findSession(props.chatId);
  form.value = {
    model: session?.model || "",
    permission_mode: session?.permission_mode || props.overview?.permission_mode || "ro",
    soul: session?.soul || "",
    workspaces: (session?.workspaces || props.overview?.default_workspaces || []).join(", "),
  };
}

watch(
  () => props.open,
  async (open) => {
    if (!open) return;
    try {
      await loadSessions();
    } catch {
      /* fall back to overview defaults */
    }
    syncForm();
  }
);

async function save() {
  if (!props.chatId) return;
  saving.value = true;
  try {
    const workspaces = form.value.workspaces
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
    await updateSession("web", props.chatId, {
      model: form.value.model,
      permission_mode: form.value.permission_mode,
      soul: form.value.soul,
      ...(workspaces.length ? { workspaces } : {}),
    });
    notify("会话设置已更新");
    emit("saved");
  } catch (err) {
    notify(err.message || "保存失败");
  } finally {
    saving.value = false;
  }
}

async function resetContext() {
  if (!props.chatId) return;
  resetting.value = true;
  try {
    await updateSession("web", props.chatId, { reset: true });
    notify("上下文已重置，下一条消息将开启新对话");
    emit("reset");
  } catch (err) {
    notify(err.message || "重置失败");
  } finally {
    resetting.value = false;
  }
}
</script>

<template>
  <Teleport to="body">
    <transition name="fade">
      <div v-if="open" class="overlay" @click="emit('close')"></div>
    </transition>
    <transition name="drawer">
      <aside v-if="open" class="session-drawer" :aria-label="'会话设置'">
        <header class="drawer-head">
          <div>
            <h2>会话设置</h2>
            <p class="mono">{{ chatId || "尚未创建会话" }}</p>
          </div>
          <button class="btn btn-ghost btn-icon btn-sm" type="button" @click="emit('close')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M6 6l12 12M18 6L6 18" stroke-linecap="round" />
            </svg>
          </button>
        </header>

        <div class="drawer-body">
          <label class="field">
            <span class="field-label">模型</span>
            <select v-model="form.model" class="select">
              <option value="">跟随全局默认</option>
              <option v-for="model in overview.common_models || []" :key="model" :value="model">
                {{ model }}
              </option>
            </select>
          </label>

          <label class="field">
            <span class="field-label">权限模式</span>
            <select v-model="form.permission_mode" class="select">
              <option value="ro">ro · 只读</option>
              <option value="rw">rw · 读写</option>
              <option value="turbo">turbo · 全自动</option>
            </select>
            <span class="field-hint">仅对当前会话生效，不会改动全局默认。</span>
          </label>

          <label class="field">
            <span class="field-label">会话人设（Soul）</span>
            <textarea
              v-model="form.soul"
              class="textarea"
              rows="6"
              placeholder="留空则继承全局 Soul"
            ></textarea>
          </label>

          <label class="field">
            <span class="field-label">工作区目录</span>
            <input v-model="form.workspaces" class="input" placeholder="/Users/you/project, /Users/you/notes" />
            <span class="field-hint">逗号分隔，保存时会自动创建不存在的目录。</span>
          </label>
        </div>

        <footer class="drawer-foot">
          <button
            class="btn btn-danger btn-sm"
            type="button"
            :disabled="resetting || !chatId"
            @click="resetContext"
          >
            {{ resetting ? "重置中…" : "重置上下文" }}
          </button>
          <button class="btn btn-primary" type="button" :disabled="saving || !chatId" @click="save">
            {{ saving ? "保存中…" : "保存设置" }}
          </button>
        </footer>
      </aside>
    </transition>
  </Teleport>
</template>

<style scoped>
.session-drawer {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  z-index: 45;
  display: flex;
  flex-direction: column;
  width: 380px;
  max-width: 92vw;
  border-left: 1px solid var(--border);
  background: var(--surface);
  box-shadow: var(--shadow-sheet);
}

.drawer-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 16px 12px;
  border-bottom: 1px solid var(--border);
}

.drawer-head h2 {
  font-size: var(--text-15);
  font-weight: 600;
}

.drawer-head p {
  margin-top: 2px;
  color: var(--text-3);
  font-size: var(--text-11);
}

.drawer-body {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 16px;
  overflow-y: auto;
}

.drawer-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 12px 16px calc(12px + env(safe-area-inset-bottom));
  border-top: 1px solid var(--border);
}

.drawer-enter-active,
.drawer-leave-active {
  transition: transform var(--dur) var(--ease);
}

.drawer-enter-from,
.drawer-leave-to {
  transform: translateX(100%);
}

@media (max-width: 768px) {
  .session-drawer {
    top: auto;
    left: 0;
    width: 100%;
    max-width: none;
    height: 88dvh;
    border-left: none;
    border-top: 1px solid var(--border);
    border-radius: var(--radius-sheet) var(--radius-sheet) 0 0;
  }

  .drawer-enter-from,
  .drawer-leave-to {
    transform: translateY(100%);
  }
}
</style>
