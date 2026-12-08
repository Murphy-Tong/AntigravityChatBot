<script setup>
import { computed, inject, ref } from "vue";
import { getToken, setToken } from "../../api";

const props = defineProps({
  overview: { type: Object, default: () => ({}) },
});

const emit = defineEmits(["open-logs"]);

const notify = inject("notify", () => {});
const tokenInput = ref(getToken());
const copied = ref(false);

const url = computed(() => {
  const configured = String(props.overview?.webui_url || "");
  if (!configured) return window.location.origin;
  // 主机配成 0.0.0.0 时对手机无意义，换成当前访问域名
  return configured.replace("//0.0.0.0", `//${window.location.hostname}`);
});
const channels = computed(() => props.overview?.channels || []);

async function copyUrl() {
  try {
    await navigator.clipboard.writeText(url.value);
    copied.value = true;
    setTimeout(() => {
      copied.value = false;
    }, 1500);
  } catch {
    notify("复制失败，请手动选择链接");
  }
}

function saveToken() {
  setToken(tokenInput.value);
  notify("令牌已保存，正在重新连接…");
  setTimeout(() => window.location.reload(), 400);
}
</script>

<template>
  <div class="panel">
    <section class="panel-section">
      <div class="section-head">
        <h3>访问地址</h3>
        <p>局域网内手机可通过同一地址访问，需与电脑处于同一网络。</p>
      </div>
      <div class="copy-row">
        <code class="url">{{ url }}</code>
        <button class="btn btn-sm" type="button" @click="copyUrl">
          {{ copied ? "已复制" : "复制" }}
        </button>
      </div>
    </section>

    <section class="panel-section">
      <div class="section-head">
        <h3>访问令牌</h3>
        <p>网关设置了 WEBUI_TOKEN 时必填，令牌只保存在本机浏览器。</p>
      </div>
      <div class="copy-row">
        <input
          v-model="tokenInput"
          class="input"
          type="password"
          placeholder="未设置则留空"
          autocomplete="off"
        />
        <button class="btn" type="button" @click="saveToken">保存</button>
      </div>
    </section>

    <section class="panel-section">
      <div class="section-head">
        <h3>运行状态</h3>
      </div>
      <dl class="status-grid">
        <div class="status-item">
          <dt>版本</dt>
          <dd class="mono">v{{ overview.version || "0.1" }}</dd>
        </div>
        <div class="status-item">
          <dt>后端</dt>
          <dd class="mono">{{ (overview.backend || "cli").toUpperCase() }}</dd>
        </div>
        <div class="status-item">
          <dt>渠道</dt>
          <dd class="mono">{{ channels.length ? channels.join(" / ") : "web" }}</dd>
        </div>
        <div class="status-item">
          <dt>默认权限</dt>
          <dd class="mono">{{ overview.permission_mode || "ro" }}</dd>
        </div>
      </dl>
      <button class="btn btn-sm logs-btn" type="button" @click="emit('open-logs')">
        查看运行日志
      </button>
    </section>
  </div>
</template>

<style scoped>
.panel {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.panel-section {
  display: flex;
  flex-direction: column;
  gap: 10px;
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

.copy-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.url {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  padding: 8px 11px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface-2);
  color: var(--text-2);
  font-family: var(--font-mono);
  font-size: var(--text-12);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.status-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin: 0;
}

.status-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 9px 11px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
}

.status-item dt {
  color: var(--text-3);
  font-size: var(--text-12);
}

.status-item dd {
  margin: 0;
  color: var(--text);
  font-size: var(--text-12);
}

.logs-btn {
  align-self: flex-start;
}

@media (max-width: 560px) {
  .status-grid {
    grid-template-columns: 1fr;
  }
}
</style>
