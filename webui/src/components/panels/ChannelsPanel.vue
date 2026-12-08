<script setup>
import { computed, inject, onMounted, ref } from "vue";
import { useSessions } from "../../composables/useSessions";
import { useOverview } from "../../composables/useOverview";

const notify = inject("notify", () => {});
const { sessions, loading, loadSessions, updateSession } = useSessions();
const { overview, loadOverview } = useOverview();
const updating = ref("");

const channels = computed(() => sessions.value.filter((item) => item.platform !== "web"));
const models = computed(() => overview.value.common_models || []);

function modelOptions(session) {
  const current = session.model;
  return current && !models.value.includes(current) ? [current, ...models.value] : models.value;
}

onMounted(async () => {
  try {
    await Promise.all([loadSessions(), loadOverview()]);
  } catch (err) {
    notify(err.message || "加载渠道会话失败");
  }
});

function key(session) {
  return `${session.platform}:${session.chat_id}`;
}

async function patch(session, payload) {
  updating.value = key(session);
  try {
    await updateSession(session.platform, session.chat_id, payload);
    notify("渠道会话已更新");
  } catch (err) {
    notify(err.message || "更新失败");
  } finally {
    updating.value = "";
  }
}

async function reset(session) {
  updating.value = key(session);
  try {
    await updateSession(session.platform, session.chat_id, { reset: true });
    notify("上下文已重置");
  } catch (err) {
    notify(err.message || "重置失败");
  } finally {
    updating.value = "";
  }
}
</script>

<template>
  <div class="panel">
    <section class="panel-section">
      <div class="section-head">
        <div>
          <h3>渠道会话</h3>
          <p>微信、Telegram 等渠道的会话配置来自网关，修改后立即生效。</p>
        </div>
        <button class="btn btn-sm" type="button" :disabled="loading" @click="loadSessions">
          刷新
        </button>
      </div>

      <div v-if="!channels.length" class="empty">
        {{ loading ? "正在加载…" : "还没有其他渠道连接进来" }}
      </div>

      <div v-else class="channel-list">
        <article v-for="session in channels" :key="key(session)" class="channel-card">
          <header class="channel-head">
            <div class="channel-id">
              <span class="badge">{{ session.platform }}</span>
              <span class="mono muted">{{ session.chat_id }}</span>
            </div>
            <span class="status" :class="{ busy: session.busy }">
              <span class="dot" :class="session.busy ? 'dot-busy' : 'dot-live'"></span>
              {{ session.busy ? "处理中" : "空闲" }}
            </span>
          </header>

          <div class="form-grid">
            <label class="field">
              <span class="field-label">模型</span>
              <select
                class="select"
                :value="session.model"
                :disabled="updating === key(session)"
                @change="patch(session, { model: $event.target.value })"
              >
                <option value="">跟随默认</option>
                <option v-for="model in modelOptions(session)" :key="model" :value="model">
                  {{ model }}
                </option>
              </select>
            </label>

            <label class="field">
              <span class="field-label">权限模式</span>
              <select
                class="select"
                :value="session.permission_mode"
                :disabled="updating === key(session)"
                @change="patch(session, { permission_mode: $event.target.value })"
              >
                <option value="ro">ro · 只读</option>
                <option value="rw">rw · 读写</option>
                <option value="turbo">turbo · 全自动</option>
              </select>
            </label>
          </div>

          <footer class="channel-foot">
            <span class="mono muted">
              Conv: {{ session.conversation_id ? session.conversation_id.slice(0, 8) : "未创建" }}
            </span>
            <button
              class="btn btn-danger btn-sm"
              type="button"
              :disabled="updating === key(session)"
              @click="reset(session)"
            >
              重置上下文
            </button>
          </footer>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped>
.panel {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.panel-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.section-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.section-head h3 {
  font-size: var(--text-14);
  font-weight: 600;
}

.section-head p {
  margin-top: 2px;
  color: var(--text-3);
  font-size: var(--text-12);
}

.channel-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.channel-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
  background: var(--surface);
}

.channel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.channel-id {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.channel-id .mono {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--text-3);
  font-size: var(--text-11);
  white-space: nowrap;
}

.status.busy {
  color: var(--warn);
}

.channel-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--border);
}
</style>
