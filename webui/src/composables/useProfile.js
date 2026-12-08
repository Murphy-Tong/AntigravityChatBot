import { computed, ref } from "vue";
import { apiFetch, apiJson, postJson } from "../api";

const MODE_KEY = "agy_webui_mode";
const LEGACY_THEME_KEY = "agy_webui_theme";

try {
  // 旧的 5 套主题已下线，残留值直接清掉
  localStorage.removeItem(LEGACY_THEME_KEY);
} catch {
  /* ignore storage errors */
}

const DEFAULTS = {
  mode: "system",
  assistant_name: "Antigravity",
  assistant_avatar: "preset:cat-orange",
  user_name: "Me",
  user_avatar: "preset:user-minimal",
};

const profile = ref({
  ...DEFAULTS,
  mode: localStorage.getItem(MODE_KEY) || "system",
});
const saving = ref(false);

const media =
  typeof window !== "undefined" ? window.matchMedia("(prefers-color-scheme: dark)") : null;
let mediaBound = false;

const resolvedMode = computed(() => {
  if (profile.value.mode === "dark") return "dark";
  if (profile.value.mode === "light") return "light";
  return media?.matches ? "dark" : "light";
});

function applyMode() {
  const mode = resolvedMode.value;
  document.documentElement.dataset.mode = mode;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", mode === "dark" ? "#15130f" : "#faf6ec");
}

function bindMedia() {
  if (mediaBound || !media) return;
  mediaBound = true;
  media.addEventListener("change", () => {
    if (profile.value.mode === "system") applyMode();
  });
}

export function useProfile() {
  async function load() {
    applyMode();
    bindMedia();
    try {
      const data = await apiJson("/api/profile");
      profile.value = { ...DEFAULTS, ...data };
    } catch {
      /* keep local defaults when offline or unauthorized */
    }
    try {
      localStorage.setItem(MODE_KEY, profile.value.mode || "system");
    } catch {
      /* ignore storage errors */
    }
    applyMode();
  }

  async function save(showToast = true) {
    saving.value = true;
    applyMode();
    try {
      await postJson("/api/profile", profile.value);
      if (showToast) return true;
    } catch (err) {
      if (err?.status !== 401) throw err;
    } finally {
      saving.value = false;
    }
    return true;
  }

  async function setMode(mode) {
    profile.value.mode = mode;
    try {
      localStorage.setItem(MODE_KEY, mode);
    } catch {
      /* ignore storage errors */
    }
    applyMode();
    await save(false);
  }

  async function uploadAvatar(key, file) {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    const res = await apiFetch("/api/avatar", { method: "POST", body: form });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "头像上传失败");
    profile.value[key] = data.url;
    await save(false);
  }

  return { profile, saving, resolvedMode, load, save, setMode, uploadAvatar, applyMode };
}
