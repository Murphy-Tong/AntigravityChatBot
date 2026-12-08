<script setup>
import { computed, inject, ref, watch } from "vue";
import { useOverview } from "../../composables/useOverview";

const notify = inject("notify", () => {});
const { overview, saveConfig } = useOverview();

const soul = ref("");
const saving = ref(false);
const canSave = computed(() => soul.value.trim().length > 0 && !saving.value);

watch(
  () => overview.value.system_instructions,
  (value) => {
    soul.value = value || "";
  },
  { immediate: true }
);

async function save() {
  const next = soul.value.trim();
  // 空内容会把 .env 里现有的系统人设清空，这里直接拦住
  if (!next) {
    notify("人设不能为空");
    return;
  }
  saving.value = true;
  try {
    await saveConfig({ system_instructions: next });
    notify("人设已保存，下一条消息生效");
  } catch (err) {
    notify(err.message || "保存失败");
  } finally {
    saving.value = false;
  }
}

function useTemplate() {
  const current = soul.value.trim();
  if (current && !window.confirm("填入模板会覆盖当前人设，确认继续？")) return;
  soul.value =
    "你是一个可靠的个人助理。回答先给结论，再给必要细节；不确定时明确说明假设；涉及文件改动时先说明影响范围。";
}
</script>

<template>
  <div class="panel">
    <section class="panel-section">
      <div class="section-head">
        <div>
          <h3>Soul 人设</h3>
          <p>作为系统提示词注入到所有会话，会话级 Soul 会覆盖这里的默认值。</p>
        </div>
        <button class="btn btn-sm" type="button" @click="useTemplate">填入模板</button>
      </div>

      <textarea
        v-model="soul"
        class="textarea soul-input"
        rows="14"
        placeholder="描述助手的人设、语气与行为准则…"
      ></textarea>
      <div class="field-hint">{{ soul.length }} 字符 · 保存后立即对新的对话生效</div>
    </section>

    <div class="panel-actions">
      <button class="btn btn-primary" type="button" :disabled="!canSave" @click="save">
        {{ saving ? "保存中…" : "保存人设" }}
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
  gap: 10px;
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

.soul-input {
  min-height: 240px;
  font-family: var(--font-mono);
  font-size: var(--text-12);
  line-height: 1.7;
}

.panel-actions {
  display: flex;
  justify-content: flex-end;
}
</style>
