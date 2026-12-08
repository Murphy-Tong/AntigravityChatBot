import { reactive, ref } from "vue";
import { apiFetch, readSse } from "../api";

export function useChatStream({ messages, getChatId, ensureChat, onSettled, notify }) {
  const streaming = ref(false);
  const streamNote = ref("");
  let controller = null;

  async function send({ prompt, attachments = [] }) {
    if (streaming.value) return;
    const text = String(prompt || "").trim();
    if (!text && !attachments.length) return;

    const chatId = getChatId() || (await ensureChat());
    if (!chatId) return;

    const now = Date.now();
    messages.value.push({
      id: `u-${now}`,
      role: "user",
      content: text,
      attachments: [...attachments],
      createdAt: now,
      streaming: false,
      note: "",
      error: false,
    });

    const bot = reactive({
      id: `a-${now}`,
      role: "assistant",
      content: "",
      attachments: [],
      createdAt: now,
      streaming: true,
      note: "",
      error: false,
    });
    messages.value.push(bot);

    streaming.value = true;
    streamNote.value = "";
    controller = new AbortController();

    try {
      const res = await apiFetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          chat_id: chatId,
          prompt: text,
          attachment_ids: attachments.map((item) => item.id),
        }),
        signal: controller.signal,
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.error || `发送失败 (${res.status})`);
      }

      await readSse(res, (event, payload) => {
        if (event === "chunk" && payload) {
          if (typeof payload.text === "string") bot.content = payload.text;
          bot.note = payload.note || "";
          streamNote.value = bot.note;
        } else if (event === "done" && payload) {
          const finalText = payload.reply ?? payload.text;
          if (typeof finalText === "string" && finalText) bot.content = finalText;
          if (Array.isArray(payload.attachments)) bot.attachments = payload.attachments;
          bot.note = "";
          streamNote.value = "";
        } else if (event === "error" && payload) {
          bot.error = true;
          if (!bot.content) bot.content = `请求出错：${payload.message || "未知错误"}`;
        }
      });
    } catch (err) {
      if (err?.name === "AbortError") {
        if (!bot.content) bot.content = "已停止生成。";
      } else {
        bot.error = true;
        if (!bot.content) bot.content = `发送失败：${err?.message || "网络异常"}`;
        notify?.(err?.message || "发送失败");
      }
    } finally {
      bot.streaming = false;
      bot.note = "";
      streaming.value = false;
      streamNote.value = "";
      controller = null;
      await onSettled?.(chatId);
    }
  }

  async function stop() {
    if (controller) controller.abort();
    const chatId = getChatId();
    if (!chatId) return;
    try {
      await apiFetch("/api/chat/stop", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ chat_id: chatId }),
      });
    } catch {
      /* the local abort is enough */
    }
  }

  return { streaming, streamNote, send, stop };
}
