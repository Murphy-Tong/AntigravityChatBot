import { ref } from "vue";
import { apiJson, postJson } from "../api";

const EMPTY = {
  version: "",
  backend: "cli",
  channels: [],
  common_models: [],
  default_model: "",
  default_workspaces: [],
  permission_mode: "ro",
  system_instructions: "",
  webui_url: "",
};

const overview = ref({ ...EMPTY });
const saving = ref(false);

export function useOverview() {
  async function loadOverview() {
    const data = await apiJson("/api/overview");
    overview.value = { ...EMPTY, ...data };
    return overview.value;
  }

  async function saveConfig(payload) {
    saving.value = true;
    try {
      await postJson("/api/config", payload);
      await loadOverview();
    } finally {
      saving.value = false;
    }
  }

  return { overview, saving, loadOverview, saveConfig };
}
