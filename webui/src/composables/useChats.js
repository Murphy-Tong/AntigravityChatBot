import { computed, ref } from "vue";
import { apiJson, postJson } from "../api";

const chats = ref([]);
const activeChatId = ref("");
const messages = ref([]);
const loadingChat = ref(false);
const loadingList = ref(false);
const search = ref("");

function toMillis(value) {
  const num = Number(value);
  if (!Number.isFinite(num) || num <= 0) return 0;
  return num < 1e12 ? num * 1000 : num;
}

function toChat(raw) {
  return {
    chat_id: raw.chat_id,
    title: raw.title || "",
    preview: raw.preview || "",
    message_count: Number(raw.message_count) || 0,
    createdAt: toMillis(raw.created_at),
    updatedAt: toMillis(raw.updated_at),
  };
}

function toMessage(raw) {
  return {
    id: raw.id || `m-${Math.random().toString(36).slice(2, 10)}`,
    role: raw.role === "user" ? "user" : "assistant",
    content: raw.content || "",
    attachments: Array.isArray(raw.attachments) ? raw.attachments : [],
    createdAt: toMillis(raw.created_at) || Date.now(),
    streaming: false,
    note: "",
    error: false,
  };
}

export function useChats() {
  const activeChat = computed(
    () => chats.value.find((chat) => chat.chat_id === activeChatId.value) || null
  );

  const filteredChats = computed(() => {
    const query = search.value.trim().toLowerCase();
    if (!query) return chats.value;
    return chats.value.filter(
      (chat) =>
        (chat.title || "").toLowerCase().includes(query) ||
        (chat.preview || "").toLowerCase().includes(query)
    );
  });

  async function loadChats() {
    loadingList.value = true;
    try {
      const data = await apiJson("/api/chats");
      chats.value = Array.isArray(data.chats) ? data.chats.map(toChat) : [];
    } finally {
      loadingList.value = false;
    }
    return chats.value;
  }

  async function openChat(chatId) {
    if (!chatId) return;
    if (chatId === activeChatId.value && messages.value.length) return;
    loadingChat.value = true;
    activeChatId.value = chatId;
    try {
      const data = await apiJson(`/api/chats/${encodeURIComponent(chatId)}`);
      messages.value = (data.messages || []).map(toMessage);
    } finally {
      loadingChat.value = false;
    }
  }

  async function createChat({ title = "" } = {}) {
    const data = await postJson("/api/chats", { title });
    const chat = data.chat;
    chats.value = [
      { ...toChat({ ...chat, message_count: 0 }), preview: "" },
      ...chats.value,
    ];
    activeChatId.value = chat.chat_id;
    messages.value = [];
    return chat;
  }

  async function ensureChat() {
    if (activeChatId.value) return activeChatId.value;
    const chat = await createChat();
    return chat.chat_id;
  }

  async function renameChat(chatId, title) {
    const next = String(title || "").trim();
    if (!next) return;
    await postJson(`/api/chats/${encodeURIComponent(chatId)}/rename`, { title: next });
    const target = chats.value.find((chat) => chat.chat_id === chatId);
    if (target) target.title = next;
  }

  async function deleteChat(chatId) {
    await apiJson(`/api/chats/${encodeURIComponent(chatId)}`, { method: "DELETE" });
    chats.value = chats.value.filter((chat) => chat.chat_id !== chatId);
    if (activeChatId.value === chatId) {
      activeChatId.value = "";
      messages.value = [];
    }
  }

  function touchChat(chatId) {
    const index = chats.value.findIndex((chat) => chat.chat_id === chatId);
    if (index > 0) {
      const [item] = chats.value.splice(index, 1);
      chats.value.unshift(item);
    }
  }

  return {
    chats,
    activeChatId,
    activeChat,
    messages,
    loadingChat,
    loadingList,
    search,
    filteredChats,
    loadChats,
    openChat,
    createChat,
    ensureChat,
    renameChat,
    deleteChat,
    touchChat,
  };
}
