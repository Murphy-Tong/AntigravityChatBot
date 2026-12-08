<script setup>
import { inject, ref } from "vue";
import Avatar from "../Avatar.vue";
import { useProfile } from "../../composables/useProfile";

const notify = inject("notify", () => {});
const { profile, saving, setMode, save, uploadAvatar } = useProfile();

const assistantInput = ref(null);
const userInput = ref(null);

const MODES = [
  { id: "system", label: "跟随系统" },
  { id: "light", label: "浅色" },
  { id: "dark", label: "深色" },
];

const PRESETS = [
  { id: "preset:cat-orange", label: "橘猫" },
  { id: "preset:cat-black", label: "黑猫" },
  { id: "preset:cat-white", label: "白猫" },
  { id: "preset:spark", label: "星芒" },
  { id: "preset:terminal", label: "终端" },
  { id: "preset:user-minimal", label: "极简" },
];

async function onPickAvatar(key, event) {
  const file = event.target.files?.[0];
  event.target.value = "";
  if (!file) return;
  try {
    await uploadAvatar(key, file);
    notify("头像已更新");
  } catch (err) {
    notify(err.message || "头像上传失败");
  }
}

async function saveAll() {
  try {
    await save(true);
    notify("外观已保存");
  } catch (err) {
    notify(err.message || "保存失败");
  }
}
</script>

<template>
  <div class="panel">
    <section class="panel-section">
      <div class="section-head">
        <h3>外观模式</h3>
        <p>浅色与深色共用一套排版，跟随系统时随设备自动切换。</p>
      </div>
      <div class="mode-grid">
        <button
          v-for="mode in MODES"
          :key="mode.id"
          class="mode-card"
          :class="{ active: profile.mode === mode.id }"
          type="button"
          @click="setMode(mode.id)"
        >
          <span class="mode-preview" :class="`mode-${mode.id}`">
            <span class="preview-bar"></span>
            <span class="preview-line"></span>
            <span class="preview-line short"></span>
          </span>
          <span class="mode-label">{{ mode.label }}</span>
        </button>
      </div>
    </section>

    <section class="panel-section">
      <div class="section-head">
        <h3>头像与昵称</h3>
        <p>会同步到服务端，手机与电脑共用同一套身份。</p>
      </div>

      <div class="identity-grid">
        <div class="identity">
          <div class="identity-head">
            <Avatar :value="profile.assistant_avatar" :name="profile.assistant_name" :size="38" />
            <div class="identity-fields">
              <input v-model="profile.assistant_name" class="input" placeholder="助手昵称" />
              <div class="field-hint">助手</div>
            </div>
            <input
              ref="assistantInput"
              type="file"
              accept="image/*"
              class="sr-only"
              @change="onPickAvatar('assistant_avatar', $event)"
            />
            <button class="btn btn-sm" type="button" @click="assistantInput?.click()">
              上传
            </button>
          </div>
          <input
            v-model="profile.assistant_avatar"
            class="input input-path"
            placeholder="图片地址或 preset:cat-orange"
          />
          <div class="preset-row">
            <button
              v-for="preset in PRESETS"
              :key="`a-${preset.id}`"
              class="preset-chip"
              :class="{ active: profile.assistant_avatar === preset.id }"
              type="button"
              @click="profile.assistant_avatar = preset.id"
            >
              <Avatar :value="preset.id" :size="18" />
              {{ preset.label }}
            </button>
          </div>
        </div>

        <div class="identity">
          <div class="identity-head">
            <Avatar :value="profile.user_avatar" :name="profile.user_name" :size="38" />
            <div class="identity-fields">
              <input v-model="profile.user_name" class="input" placeholder="我的昵称" />
              <div class="field-hint">我</div>
            </div>
            <input
              ref="userInput"
              type="file"
              accept="image/*"
              class="sr-only"
              @change="onPickAvatar('user_avatar', $event)"
            />
            <button class="btn btn-sm" type="button" @click="userInput?.click()">上传</button>
          </div>
          <input
            v-model="profile.user_avatar"
            class="input input-path"
            placeholder="图片地址或 preset:user-minimal"
          />
          <div class="preset-row">
            <button
              v-for="preset in PRESETS"
              :key="`u-${preset.id}`"
              class="preset-chip"
              :class="{ active: profile.user_avatar === preset.id }"
              type="button"
              @click="profile.user_avatar = preset.id"
            >
              <Avatar :value="preset.id" :size="18" />
              {{ preset.label }}
            </button>
          </div>
        </div>
      </div>
    </section>

    <div class="panel-actions">
      <button class="btn btn-primary" type="button" :disabled="saving" @click="saveAll">
        {{ saving ? "保存中…" : "保存外观" }}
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

.mode-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.mode-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 8px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface);
  text-align: left;
  transition: border-color var(--dur) var(--ease);
}

.mode-card:hover {
  border-color: var(--border-strong);
}

.mode-card.active {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.mode-preview {
  display: flex;
  flex-direction: column;
  gap: 5px;
  height: 62px;
  padding: 8px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background: #f4ecd8;
}

.mode-preview.mode-dark {
  background: #0a0e16;
}

.mode-preview.mode-system {
  background: linear-gradient(110deg, #f4ecd8 0 50%, #0a0e16 50% 100%);
}

.preview-bar {
  width: 26%;
  height: 6px;
  border-radius: 3px;
  background: rgba(127, 127, 127, 0.45);
}

.preview-line {
  height: 4px;
  border-radius: 2px;
  background: rgba(127, 127, 127, 0.3);
}

.preview-line.short {
  width: 60%;
}

.mode-label {
  color: var(--text-2);
  font-size: var(--text-12);
}

.mode-card.active .mode-label {
  color: var(--text);
  font-weight: 500;
}

.identity-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.identity {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
}

.identity-head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.identity-fields {
  flex: 1;
  min-width: 0;
}

.identity-fields .field-hint {
  margin-top: 2px;
}

.preset-row {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.input-path {
  color: var(--text-3);
  font-family: var(--font-mono);
  font-size: var(--text-11);
  letter-spacing: 0.01em;
}

.preset-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 26px;
  padding: 0 8px 0 5px;
  border: 1px solid var(--border);
  border-radius: var(--radius-pill);
  background: var(--surface);
  color: var(--text-2);
  font-size: var(--text-11);
}

.preset-chip:hover {
  border-color: var(--border-strong);
}

.preset-chip.active {
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--accent);
}

.panel-actions {
  display: flex;
  justify-content: flex-end;
  padding-top: 4px;
}

@media (max-width: 900px) {
  .identity-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 560px) {
  .mode-grid {
    gap: 8px;
  }

  .mode-card {
    padding: 6px;
    gap: 6px;
  }

  .mode-preview {
    height: 52px;
    padding: 6px;
    gap: 4px;
  }

  .panel-actions .btn {
    width: 100%;
  }
}
</style>
