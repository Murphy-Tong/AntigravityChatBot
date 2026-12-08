<script setup>
import { computed } from "vue";
import { withTokenQuery } from "../api";

const props = defineProps({
  value: { type: String, default: "" },
  name: { type: String, default: "" },
  size: { type: Number, default: 28 },
  shape: { type: String, default: "rounded" },
});

const preset = computed(() =>
  props.value && props.value.startsWith("preset:") ? props.value.slice(7) : ""
);

const isImage = computed(() => Boolean(props.value) && !props.value.startsWith("preset:"));

const imageSrc = computed(() => withTokenQuery(props.value));

const initial = computed(() => (props.name || "A").trim().slice(0, 1).toUpperCase());

const boxStyle = computed(() => ({
  width: `${props.size}px`,
  height: `${props.size}px`,
  fontSize: `${Math.max(11, Math.round(props.size * 0.4))}px`,
}));
</script>

<template>
  <span class="avatar" :class="[`shape-${shape}`]" :style="boxStyle">
    <img v-if="isImage" :src="imageSrc" :alt="name || 'avatar'" />

    <svg v-else-if="preset === 'cat-orange'" viewBox="0 0 32 32" fill="none">
      <rect width="32" height="32" rx="8" fill="#f97316" />
      <path
        d="M8 13L9.5 7L14 10.5H18L22.5 7L24 13C25 14.5 25.5 16.5 25.5 18.5C25.5 23 21.5 25.5 16 25.5C10.5 25.5 6.5 23 6.5 18.5C6.5 16.5 7 14.5 8 13Z"
        fill="#fff7ed"
      />
      <circle cx="12.5" cy="17" r="1.4" fill="#1c1917" />
      <circle cx="19.5" cy="17" r="1.4" fill="#1c1917" />
      <path
        d="M14.5 20.2L16 21.4L17.5 20.2"
        stroke="#ea580c"
        stroke-width="1.5"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
    </svg>

    <svg v-else-if="preset === 'cat-black'" viewBox="0 0 32 32" fill="none">
      <rect width="32" height="32" rx="8" fill="#18181b" />
      <path
        d="M8 13L9.5 7L14 10.5H18L22.5 7L24 13C25 14.5 25.5 16.5 25.5 18.5C25.5 23 21.5 25.5 16 25.5C10.5 25.5 6.5 23 6.5 18.5C6.5 16.5 7 14.5 8 13Z"
        fill="#27272a"
        stroke="#f4f4f5"
        stroke-width="1.2"
      />
      <circle cx="12.5" cy="17" r="1.5" fill="#fbbf24" />
      <circle cx="19.5" cy="17" r="1.5" fill="#fbbf24" />
      <path d="M14.6 20.4L16 21.4L17.4 20.4" stroke="#f472b6" stroke-width="1.4" stroke-linecap="round" />
    </svg>

    <svg v-else-if="preset === 'cat-white'" viewBox="0 0 32 32" fill="none">
      <rect width="32" height="32" rx="8" fill="#fce7f3" />
      <path
        d="M8 13L9.5 7L14 10.5H18L22.5 7L24 13C25 14.5 25.5 16.5 25.5 18.5C25.5 23 21.5 25.5 16 25.5C10.5 25.5 6.5 23 6.5 18.5C6.5 16.5 7 14.5 8 13Z"
        fill="#ffffff"
        stroke="#f472b6"
        stroke-width="1.2"
      />
      <circle cx="12.5" cy="17" r="1.4" fill="#3b0764" />
      <circle cx="19.5" cy="17" r="1.4" fill="#3b0764" />
      <path d="M14.5 20.2L16 21.4L17.5 20.2" stroke="#ec4899" stroke-width="1.4" stroke-linecap="round" />
    </svg>

    <svg v-else-if="preset === 'terminal'" viewBox="0 0 32 32" fill="none">
      <rect width="32" height="32" rx="8" fill="#0b100b" />
      <path
        d="M9 12L14 16L9 20"
        stroke="#22c55e"
        stroke-width="2.2"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
      <path d="M16 20H23" stroke="#22c55e" stroke-width="2.2" stroke-linecap="round" />
    </svg>

    <svg v-else-if="preset === 'user-minimal'" viewBox="0 0 32 32" fill="none">
      <rect width="32" height="32" rx="8" fill="var(--surface-2)" />
      <circle cx="16" cy="12.5" r="4.2" stroke="var(--text-2)" stroke-width="1.7" />
      <path
        d="M9 25C10.3 21.2 12.8 19.4 16 19.4C19.2 19.4 21.7 21.2 23 25"
        stroke="var(--text-2)"
        stroke-width="1.7"
        stroke-linecap="round"
      />
    </svg>

    <svg v-else viewBox="0 0 32 32" fill="none">
      <rect width="32" height="32" rx="8" fill="var(--accent)" />
      <path
        d="M16 7L18.2 13.8L25 16L18.2 18.2L16 25L13.8 18.2L7 16L13.8 13.8L16 7Z"
        fill="var(--accent-fg)"
      />
    </svg>
  </span>
</template>

<style scoped>
.avatar {
  position: relative;
  display: inline-flex;
  flex-shrink: 0;
  overflow: hidden;
  background: var(--surface-2);
  color: var(--text-2);
  font-weight: 600;
  line-height: 1;
}

.avatar.shape-rounded {
  border-radius: 8px;
}

.avatar.shape-circle {
  border-radius: 50%;
}

.avatar img,
.avatar svg {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.avatar-initial {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
}
</style>
