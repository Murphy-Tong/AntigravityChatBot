import { reactive, ref } from "vue";
import { apiFetch, apiJson, readSse } from "../api";

const RECONNECT_DELAYS = [2000, 3000, 4000, 6000, 8000, 10000, 15000, 15000];

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export function useChatStream({ messages, getChatId, ensureChat, onSettled, notify }) {
  const streaming = ref(false);
  const streamNote = ref("");
  let controller = null;

  // 连接中途断开（锁屏、切后台、Wi-Fi 抖动、Safari 长连接超时）时，
  // 服务端仍会把 agent 跑完并落库。这里轮询会话，把后台生成的回复补回来，
  // 而不是给用户亮一个吓人的红字“发送失败”。
  async function resyncReply(chatId, sinceIndex, bot, signal) {
    for (const delay of RECONNECT_DELAYS) {
      await sleep(delay);
      // 用户点了“停止”就别再轮询了
      if (signal?.aborted) return false;
      let chat;
      try {
        chat = await apiJson(`/api/chats/${encodeURIComponent(chatId)}`);
      } catch {
        continue;
      }
      const list = Array.isArray(chat?.messages) ? chat.messages : [];
      const fresh = list.slice(sinceIndex).find((m) => m.role === "assistant");
      if (fresh && typeof fresh.content === "string" && fresh.content) {
        bot.content = fresh.content;
        if (Array.isArray(fresh.attachments)) bot.attachments = fresh.attachments;
        bot.note = "";
        bot.error = false;
        streamNote.value = "";
        return true;
      }
    }
    return false;
  }

  async function send({ prompt, attachments = [] }) {
    if (streaming.value) return;
    const text = String(prompt || "").trim();
    if (!text && !attachments.length) return;

    const chatId = getChatId() || (await ensureChat());
    if (!chatId) return;

    // 记录发送前已有的消息数，断连后据此判断后台是否补上了回复
    const baseCount = messages.value.length;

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
      } else if (!bot.content) {
        // 网络层断连：不直接判失败，先告诉用户正在后台同步
        bot.note = "连接中断，正在后台同步回复…";
        streamNote.value = bot.note;
        const recovered = await resyncReply(chatId, baseCount, bot, controller?.signal);
        if (!recovered) {
          // 不亮红字：请求已送达服务端，只是本地丢了流
          bot.note = "";
          bot.content = `连接已断开，回复仍在后台生成中。重新进入本会话即可查看结果。`;
          streamNote.value = "";
          notify?.("连接中断，回复仍在后台生成");
        }
      } else {
        // 已有部分内容时断开，也尝试补齐后台结果
        await resyncReply(chatId, baseCount, bot, controller?.signal);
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
