<script setup>
import { onMounted, ref, watch } from "vue";
import { useOverview } from "../composables/useOverview";
import { useProfile } from "../composables/useProfile";
import AppearancePanel from "./panels/AppearancePanel.vue";
import SoulPanel from "./panels/SoulPanel.vue";
import BehaviorPanel from "./panels/BehaviorPanel.vue";
import ChannelsPanel from "./panels/ChannelsPanel.vue";
import ConnectionPanel from "./panels/ConnectionPanel.vue";

const props = defineProps({
  open: { type: Boolean, default: false },
  initialGroup: { type: String, default: "appearance" },
});

const emit = defineEmits(["close", "open-logs"]);

const GROUPS = [
  { id: "appearance", label: "外观" },
  { id: "soul", label: "人设" },
  { id: "behavior", label: "默认参数" },
  { id: "channels", label: "渠道会话" },
  { id: "connection", label: "连接" },
];

const active = ref("appearance");
const { overview, loadOverview } = useOverview();
const { load: loadProfile } = useProfile();

watch(
  () => props.open,
  (open) => {
    if (open) active.value = props.initialGroup || "appearance";
  }
);

onMounted(async () => {
  await Promise.allSettled([loadProfile(), loadOverview()]);
});
</script>

<template>
  <transition name="fade">
    <section v-if="open" class="settings">
      <header class="settings-head">
        <div>
          <h1>设置</h1>
          <p>所有改动会同步到服务端，手机与电脑共用同一份配置。</p>
        </div>
        <button class="btn" type="button" @click="emit('close')">完成</button>
      </header>

      <div class="settings-body">
        <nav class="settings-nav">
          <button
            v-for="group in GROUPS"
            :key="group.id"
            class="nav-item"
            :class="{ active: active === group.id }"
            type="button"
            @click="active = group.id"
          >
            {{ group.label }}
          </button>
        </nav>

        <div class="settings-content">
          <AppearancePanel v-if="active === 'appearance'" />
          <SoulPanel v-else-if="active === 'soul'" />
          <BehaviorPanel v-else-if="active === 'behavior'" />
          <ChannelsPanel v-else-if="active === 'channels'" />
          <ConnectionPanel
            v-else-if="active === 'connection'"
            :overview="overview"
            @open-logs="emit('open-logs')"
          />
        </div>
      </div>
    </section>
  </transition>
</template>

<style scoped>
.settings {
  position: absolute;
  inset: 0;
  z-index: 30;
  display: flex;
  flex-direction: column;
  background: var(--bg);
}

.settings-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 20px 26px 18px;
  border-bottom: 1px solid var(--border);
}

.settings-head h1 {
  font-family: var(--font-serif);
  font-size: 20px;
  font-weight: 600;
  letter-spacing: 0.02em;
}

.settings-head p {
  margin-top: 4px;
  color: var(--text-3);
  font-size: var(--text-12);
  line-height: 1.6;
}

.settings-body {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 190px minmax(0, 1fr);
}

.settings-nav {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 16px 12px;
  border-right: 1px solid var(--border);
  background: var(--bg-2);
}

.nav-item {
  position: relative;
  height: 34px;
  padding: 0 10px;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-2);
  font-size: var(--text-13);
  text-align: left;
  transition: background var(--dur) var(--ease), color var(--dur) var(--ease);
}

.nav-item::before {
  content: "";
  position: absolute;
  top: 8px;
  bottom: 8px;
  left: 0;
  width: 2px;
  border-radius: 2px;
  background: var(--accent);
  opacity: 0;
  transition: opacity var(--dur) var(--ease);
}

.nav-item:hover {
  background: var(--surface-2);
  color: var(--text);
}

.nav-item.active {
  background: var(--surface);
  color: var(--text);
  font-weight: 600;
}

.nav-item.active::before {
  opacity: 1;
}

.settings-content {
  min-height: 0;
  padding: 26px;
  overflow-y: auto;
}

.settings-content > * {
  max-width: 720px;
}

@media (max-width: 768px) {
  .settings-head {
    padding: 14px 14px 12px;
  }

  .settings-head p {
    display: none;
  }

  .settings-body {
    display: flex;
    flex-direction: column;
  }

  .settings-nav {
    flex-direction: row;
    gap: 4px;
    padding: 8px 10px;
    border-right: none;
    border-bottom: 1px solid var(--border);
    overflow-x: auto;
    scrollbar-width: none;
  }

  .settings-nav::-webkit-scrollbar {
    display: none;
  }

  .nav-item {
    height: 30px;
    padding: 0 12px;
    border: 1px solid var(--border);
    border-radius: var(--radius-pill);
    font-size: var(--text-12);
    white-space: nowrap;
  }

  .nav-item.active {
    border-color: var(--accent);
    background: var(--accent-soft);
    color: var(--accent-strong);
  }

  .nav-item::before {
    display: none;
  }

  .settings-content {
    flex: 1;
    padding: 16px 14px calc(24px + env(safe-area-inset-bottom));
  }
}
</style>
