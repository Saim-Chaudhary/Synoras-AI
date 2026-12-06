// "Later" on an "Is this still true?" card: the memory is not shown again in that chat, even after
// a reload (decisions A59). Kept in this browser, per chat. Storage can be blocked, so every
// call is wrapped and a failure only means the card may come back.

const key = (chatId: number) => `synoras_recheck_later_${chatId}`;

export function readLater(chatId: number): number[] {
  try {
    const value = JSON.parse(window.localStorage.getItem(key(chatId)) ?? "[]");
    return Array.isArray(value) ? value.filter((id): id is number => typeof id === "number") : [];
  } catch {
    return [];
  }
}

export function addLater(chatId: number, memoryId: number): void {
  try {
    window.localStorage.setItem(key(chatId), JSON.stringify([...new Set([...readLater(chatId), memoryId])]));
  } catch {
    // blocked storage: nothing to do
  }
}
