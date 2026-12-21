import { z } from "zod";

import { apiRequest, apiStream } from "@/lib/api/client";
import type { Strategy } from "@/lib/strategy";

import { chatPageSchema, chatSchema, messagePageSchema } from "./schemas";

const listPath = (projectId: string) => `/projects/${encodeURIComponent(projectId)}/chat-sessions`;
const chatPath = (chatId: string) => `/chat-sessions/${encodeURIComponent(chatId)}`;

export function listChats(projectId: string, cursor: string | null, signal: AbortSignal) {
  const query = cursor === null ? "" : `?${new URLSearchParams({ cursor }).toString()}`;
  return apiRequest(`${listPath(projectId)}${query}`, chatPageSchema, { signal });
}

export function getChat(chatId: string, signal: AbortSignal) {
  return apiRequest(chatPath(chatId), chatSchema, { signal });
}

export function createChat(projectId: string) {
  return apiRequest(listPath(projectId), chatSchema, { method: "POST", body: {} });
}

export function setChatStrategy(chatId: string, strategy: Strategy) {
  return apiRequest(chatPath(chatId), chatSchema, { method: "PATCH", body: { strategy } });
}

export function renameChat(chatId: string, title: string) {
  return apiRequest(chatPath(chatId), chatSchema, { method: "PATCH", body: { title } });
}

export function deleteChat(chatId: string) {
  return apiRequest(chatPath(chatId), z.undefined(), { method: "DELETE" });
}

export function listMessages(chatId: string, cursor: string | null, signal: AbortSignal) {
  const query = cursor === null ? "" : `?${new URLSearchParams({ cursor }).toString()}`;
  return apiRequest(`${chatPath(chatId)}/messages${query}`, messagePageSchema, { signal });
}

export function askQuestion(chatId: string, content: string, signal: AbortSignal) {
  return apiStream(`${chatPath(chatId)}/messages`, { content }, signal);
}
