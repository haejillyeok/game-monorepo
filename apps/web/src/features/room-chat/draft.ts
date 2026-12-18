import { createStore } from "zustand/vanilla";

export function createChatDraft() {
  return createStore(() => ({ owner: "", text: "" }));
}

export type ChatDraft = ReturnType<typeof createChatDraft>;
