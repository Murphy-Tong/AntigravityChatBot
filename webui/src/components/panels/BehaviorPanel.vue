<script setup>
import { computed, inject, ref, watch } from "vue";
import { useOverview } from "../../composables/useOverview";

const notify = inject("notify", () => {});
const { overview, saveConfig } = useOverview();

const form = ref({
  default_model: "",
  permission_mode: "ro",
  workspaces: "",
});
const saving = ref(false);

const models = computed(() => overview.value.common_models || []);

watch(
  () => overview.value,
  (value) => {
    form.value = {
      default_model: value.default_model || "",
      permission_mode: value.permission_mode || "ro",
      workspaces: (value.default_workspaces || []).join(", "),
    };
  },
  { immediate: true, deep: true }
);

async function save() {
  saving.value = true;
  try {
    const workspaces = form.value.workspaces
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
    await saveConfig({
      default_model: form.value.default_model,
      permission_mode: form.value.permission_mode,
      default_workspaces: workspaces,
    });
    notify("默认参数已保存并生效");
  } catch (err) {
    notify(err.message || "保存失败");
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <div class="panel">
    <section class="panel-section">
      <div class="section-head">
        <h3>默认模型与权限</h3>
        <p>新会话默认使用这里的配置，单个会话可以单独覆盖。</p>
      </div>

      <div class="form-grid">
        <label class="field">
          <span class="field-label">默认模型</span>
          <select v-model="form.default_model" class="select">
            <option value="">自动选择</option>
            <option v-for="model in models" :key="model" :value="model">{{ model }}</option>
          </select>
        </label>

        <label class="field">
          <span class="field-label">默认权限模式</span>
          <select v-model="form.permission_mode" class="select">
            <option value="ro">ro · 只读</option>
            <option value="rw">rw · 读写</option>
            <option value="turbo">turbo · 全自动</option>
          </select>
        </label>
      </div>

      <label class="field">
        <span class="field-label">默认工作区目录</span>
        <input v-model="form.workspaces" class="input" placeholder="/Users/you/project" />
        <span class="field-hint">逗号分隔，保存时会创建不存在的目录。</span>
      </label>
    </section>

    <div class="panel-actions">
      <button class="btn btn-primary" type="button" :disabled="saving" @click="save">
        {{ saving ? "保存中…" : "保存默认参数" }}
      </button>
    </div>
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
  gap: 14px;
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

.panel-actions {
  display: flex;
  justify-content: flex-end;
}
</style>
