import { ref } from "vue";
import { apiJson, postJson } from "../api";

const sessions = ref([]);
const loading = ref(false);

export function useSessions() {
  async function loadSessions() {
    loading.value = true;
    try {
      const data = await apiJson("/api/sessions");
      sessions.value = Array.isArray(data.sessions) ? data.sessions : [];
    } finally {
      loading.value = false;
    }
    return sessions.value;
  }

  function findSession(chatId) {
    return sessions.value.find(
      (item) => item.platform === "web" && item.chat_id === chatId
    );
  }

  function channelSessions() {
    return sessions.value.filter((item) => item.platform !== "web");
  }

  async function updateSession(platform, chatId, patch) {
    await postJson(
      `/api/sessions/${encodeURIComponent(platform)}/${encodeURIComponent(chatId)}/config`,
      patch
    );
    await loadSessions();
  }

  return { sessions, loading, loadSessions, findSession, channelSessions, updateSession };
}
