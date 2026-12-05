// Text another page wants in the message box (for example "Ask about this"). Used once.

const KEY = "synoras_chat_draft";

export function setChatDraft(text: string): void {
  try {
    window.sessionStorage.setItem(KEY, text);
  } catch {
    // storage blocked: the box simply starts empty
  }
}

export function takeChatDraft(): string {
  try {
    const text = window.sessionStorage.getItem(KEY) ?? "";
    window.sessionStorage.removeItem(KEY);
    return text;
  } catch {
    return "";
  }
}
