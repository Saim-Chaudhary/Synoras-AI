"use client";

// All the state of the chat screen and the sidebar list, in one place. It sits above the pages
// (in the (app) layout), so a reply that is streaming keeps running when the address changes
// from /chat to /chat/12 after the first message.
//
// Anything inside the shell reads it with useChat().

import { usePathname, useRouter } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { moveScope, readScope, scopeBody } from "@/components/chat/use-scope";
import { watchMemoryActivity } from "@/components/memory/memory-activity";
import { useMemoryState } from "@/components/memory/memory-provider";
import type { MascotTier } from "@/components/mascot/mascot";
import { cancelTask, type AgentStep, type PlanItem, type TaskSummary } from "@/lib/agents";
import { ApiError } from "@/lib/api";
import {
  createChat,
  deleteChat as deleteChatApi,
  getChat,
  listChats,
  pinChat as pinChatApi,
  renameChat as renameChatApi,
  type ChatSummary,
  type ProjectRef,
  type Retrieval,
  type Routing,
  type ServerMessage,
} from "@/lib/chats";
import { tierLabel } from "@/lib/format";
import { emitMascotEvent } from "@/lib/mascot-life";
import { deleteMemory, type UsedMemory } from "@/lib/memories";
import type { GraphTrace } from "@/lib/graph";
import { createProjectChat } from "@/lib/projects";
import type { PlanInfo, WebInfo } from "@/lib/web";
import { SIGNING_OUT_EVENT } from "@/lib/session";
import { streamMessage, type SendAction, type ServerEvent } from "@/lib/stream";

const NEW_CHAT_TITLE = "New chat";

// What a Task mode reply did. After a reload only `summary` is known: the Steps panel fetches
// the rest when it is opened.
export type UiTask = {
  runId: number;
  localOnly: boolean;
  plan: PlanItem[];
  steps: AgentStep[];
  summary: TaskSummary | null; // the totals, once the answer is saved
};

// A message as the screen shows it. A reply that is still arriving has pending = true.
export type UiMessage = {
  key: string; // a stable key for React ("m12" for saved messages, "t3" for ones not saved yet)
  id: number | null; // the database id, once known
  sender: "user" | "assistant";
  text: string;
  routing: Routing | null; // tier, time and estimated cost (replies only)
  retrieval: Retrieval | null; // sources, for a reply from the knowledge base
  memoriesUsed: UsedMemory[]; // the memories the model was given for this reply (live and after a reload)
  projectNotesUsed: number | null; // the project whose state the model was given (live only, not kept after a reload)
  pending: boolean; // the reply is still being written
  stopped: boolean; // the user pressed Stop
  failed: boolean; // the user's message could not be sent
  notice: string | null; // for example "Local is unavailable, using Small cloud..."
  error: string | null; // the reply was cut short
  task: UiTask | null; // set for a Task mode reply
  web: WebInfo | null; // the web search of this reply
  plan: PlanInfo | null; // the project offered under a plan answer
};

type Phase = "idle" | "loading" | "streaming";

// What the mascot is doing in the open chat (null = nothing was sent since it was opened).
export type ChatMascotState = { state: "idle" | "thinking" | "routing" | "error" | "saved" | "conflict"; tier?: MascotTier };
const MASCOT_ERROR_MS = 6000;
const MASCOT_FLASH_MS = 4000; // "saved" and "conflict" last a short moment, then idle

// What the background memory job did after a reply (decisions A59): memories it saved, conflicts it
// noticed, and how many saved ones the person took back with Undo.
export type MemoryNotice = { saved: { memory_id: number; text: string }[]; conflicts: number; removed: number };

// A new chat's title is written after the reply (title_service.py), so we ask for it a few times:
// often at first, then slowly, for about three minutes (a local model can be that slow).
const TITLE_WAITS_MS = [1000, 1500, 2000, 3000, 4000, 6000, 8000, ...Array<number>(16).fill(10000)];

type State = {
  chats: ChatSummary[];
  chatsStatus: "loading" | "ready" | "error";
  chatsError: string | null;
  search: string;
  activeChatId: number | null;
  title: string;
  project: ProjectRef | null; // the project of the open chat (or of the new chat about to start)
  messages: UiMessage[];
  phase: Phase;
  loadError: string | null; // the open chat could not be loaded
  banner: string | null; // the last send failed (shown under the messages)
  mascot: ChatMascotState | null;
  memoryNotice: MemoryNotice | null;
  graphTrace: GraphTrace | null; // what the latest knowledge base answer used (for the graph panel)
  graphMessageId: number | null; // an older answer picked with "Show in graph"
  taskMode: boolean; // the toggle in the composer (off by default)
  suggestTask: boolean; // the last message looked complex: offer Task mode
  webMode: boolean; // the "Web" chip in the composer (off for each new chat)
  webBeforeTask: boolean; // what it was before Task mode switched it on
  suggestWeb: boolean; // the last message sounded time-sensitive: offer the web
  stopping: boolean; // Stop was pressed on a task: it ends after the current step
};

const INITIAL: State = {
  chats: [],
  chatsStatus: "loading",
  chatsError: null,
  search: "",
  activeChatId: null,
  title: NEW_CHAT_TITLE,
  project: null,
  messages: [],
  phase: "idle",
  loadError: null,
  banner: null,
  mascot: null,
  memoryNotice: null,
  graphTrace: null,
  graphMessageId: null,
  taskMode: false,
  suggestTask: false,
  stopping: false,
  webMode: false,
  webBeforeTask: false,
  suggestWeb: false,
};

type Chat = State & {
  send: (text: string) => Promise<void>;
  stop: () => void;
  setTaskMode: (on: boolean) => void;
  runAsTask: () => Promise<void>; // answer the last message again, as a multi-step task
  dismissSuggestion: () => void;
  setWebMode: (on: boolean) => void;
  runWithWeb: () => Promise<void>; // answer the last message again, searching the web
  dismissWebSuggestion: () => void;
  planCreated: (messageId: number, plan: PlanInfo, movedAs: string | null) => void;
  regenerate: () => Promise<void>;
  editLast: (text: string) => Promise<void>;
  newChat: () => void; // a new personal chat (clears the project)
  startProjectChat: (project: ProjectRef) => void; // a new chat inside a project
  retryOpen: () => void;
  retryChats: () => void;
  showAnswerGraph: (messageId: number) => void;
  dismissMemoryNotice: () => void;
  undoSavedMemory: (memoryId: number) => Promise<string | null>; // null = done, or what went wrong
  setSearch: (query: string) => void;
  renameChat: (chatId: number, title: string) => Promise<string | null>;
  deleteChat: (chatId: number) => Promise<string | null>;
  pinChat: (chatId: number, pinned: boolean) => Promise<string | null>;
};

const ChatContext = createContext<Chat | null>(null);

let temporaryKeys = 0;
function temporaryKey(): string {
  temporaryKeys += 1;
  return `t${temporaryKeys}`;
}

function fromServer(message: ServerMessage): UiMessage {
  return {
    key: `m${message.message_id}`,
    id: message.message_id,
    sender: message.sender,
    text: message.text,
    routing: message.routing,
    retrieval: message.retrieval,
    memoriesUsed: message.memories_used ?? [],
    projectNotesUsed: null,
    pending: false,
    stopped: false,
    failed: false,
    notice: null,
    error: null,
    task: message.task
      ? { runId: message.task.run_id, localOnly: message.task.local_only, plan: [], steps: [], summary: message.task }
      : null,
    web: message.web ?? null,
    plan: message.plan ?? null,
  };
}

function blank(sender: "user" | "assistant", text: string, pending: boolean): UiMessage {
  return {
    key: temporaryKey(),
    id: null,
    sender,
    text,
    routing: null,
    retrieval: null,
    memoriesUsed: [],
    projectNotesUsed: null,
    pending,
    stopped: false,
    failed: false,
    notice: null,
    error: null,
    task: null,
    web: null,
    plan: null,
  };
}

// What the screen shows the moment the user acts, before the server answers.
function prepareMessages(messages: UiMessage[], action: SendAction, text?: string): UiMessage[] {
  const placeholder = blank("assistant", "", true);
  if (action === "send") return [...messages, blank("user", text ?? "", false), placeholder];

  const lastUser = messages.map((m) => m.sender).lastIndexOf("user");
  if (action === "edit" && lastUser >= 0) {
    const edited = { ...messages[lastUser], text: text ?? "", failed: false };
    return [...messages.slice(0, lastUser), edited, placeholder];
  }
  // regenerate: drop the old reply (everything after the last user message)
  return [...messages.slice(0, lastUser + 1), placeholder];
}

function updateLast(messages: UiMessage[], change: (message: UiMessage) => UiMessage | null): UiMessage[] {
  if (messages.length === 0) return messages;
  const last = messages[messages.length - 1];
  const changed = change(last);
  return changed === null ? messages.slice(0, -1) : [...messages.slice(0, -1), changed];
}

function updateTask(messages: UiMessage[], change: (task: UiTask) => UiTask): UiMessage[] {
  return updateLast(messages, (m) => (m.task ? { ...m, task: change(m.task) } : m));
}

function updateStep(task: UiTask, position: number, change: Partial<AgentStep>): UiTask {
  return { ...task, steps: task.steps.map((step) => (step.position === position ? { ...step, ...change } : step)) };
}

const WORKING: Record<AgentStep["agent"], string> = {
  planner: "Planning...",
  web_search: "Searching the web",
  researcher: "Researching",
  reviewer: "Checking",
  responder: "Writing the answer...",
};

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

// Same wording as the backend's routing note, so a reply looks the same live and after a reload.
function fallbackNote(planned: string, used: string, reason: string | null): string {
  return `Planned ${planned}, answered by ${used}. Unavailable: ${reason ?? ""}`;
}

export function ChatProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [state, setState] = useState<State>(INITIAL);
  const { enabled: memoryOn, refreshSummary } = useMemoryState();
  const memoryOnRef = useRef(memoryOn);
  const stopWatchingRef = useRef<(() => void) | null>(null); // stops the look for a saved memory

  // The functions below run later (after a request returns), so they read the CURRENT state
  // through this ref instead of the value from the render that created them.
  const stateRef = useRef(state);
  useEffect(() => {
    stateRef.current = state;
    memoryOnRef.current = memoryOn;
  });
  useEffect(() => () => stopWatchingRef.current?.(), []);
  const abortRef = useRef<AbortController | null>(null);
  // Logging out stops a reply that is still being written.
  useEffect(() => {
    const stopStreaming = () => abortRef.current?.abort();
    window.addEventListener(SIGNING_OUT_EVENT, stopStreaming);
    return () => window.removeEventListener(SIGNING_OUT_EVENT, stopStreaming);
  }, []);
  const busyRef = useRef(false); // blocks a second send while one is running
  const taskRunRef = useRef<number | null>(null); // the task that is running now
  const listRequestRef = useRef(0); // to ignore the answer of an older chat-list request

  const goToLogin = useCallback(() => router.replace("/login"), [router]);

  // ---------- the chat list (sidebar) ----------

  const loadChats = useCallback(
    async (query: string) => {
      const request = ++listRequestRef.current;
      try {
        const chats = await listChats(query);
        if (request !== listRequestRef.current) return;
        setState((s) => ({ ...s, chats, chatsStatus: "ready", chatsError: null }));
      } catch (error) {
        if (request !== listRequestRef.current) return;
        if (error instanceof ApiError && error.status === 401) return goToLogin();
        setState((s) => ({ ...s, chatsStatus: "error", chatsError: errorText(error) }));
      }
    },
    [goToLogin],
  );

  // Load the list when the screen opens, and again (after a short pause) whenever the search changes.
  useEffect(() => {
    const timer = setTimeout(() => void loadChats(state.search), state.search ? 250 : 0);
    return () => clearTimeout(timer);
  }, [state.search, loadChats]);

  const showAnswerGraph = useCallback((graphMessageId: number) => setState((s) => ({ ...s, graphMessageId })), []);
  const dismissMemoryNotice = useCallback(() => setState((s) => ({ ...s, memoryNotice: null })), []);
  const undoSavedMemory = useCallback(
    async (memoryId: number): Promise<string | null> => {
      try {
        await deleteMemory(memoryId);
      } catch (error) {
        return errorText(error);
      }
      setState((s) =>
        s.memoryNotice
          ? {
              ...s,
              memoryNotice: {
                ...s.memoryNotice,
                saved: s.memoryNotice.saved.filter((m) => m.memory_id !== memoryId),
                removed: s.memoryNotice.removed + 1,
              },
            }
          : s,
      );
      void refreshSummary();
      return null;
    },
    [refreshSummary],
  );
  const setSearch = useCallback((search: string) => setState((s) => ({ ...s, search })), []);
  const retryChats = useCallback(() => {
    setState((s) => ({ ...s, chatsStatus: "loading", chatsError: null }));
    void loadChats(stateRef.current.search);
  }, [loadChats]);

  // ---------- opening a chat ----------

  const openChat = useCallback(
    async (chatId: number | null) => {
      abortRef.current?.abort(); // leaving a chat stops its stream (what was written is already saved)
      stopWatchingRef.current?.();
      if (chatId === null) {
        setState((s) => ({
          ...s,
          activeChatId: null,
          title: NEW_CHAT_TITLE,
          project: null,
          messages: [],
          phase: "idle",
          loadError: null,
          banner: null,
          mascot: null,
          memoryNotice: null,
          graphTrace: null,
          graphMessageId: null,
          taskMode: false,
          suggestTask: false,
          webMode: false,
          webBeforeTask: false,
          suggestWeb: false,
        }));
        return;
      }
      setState((s) => ({
        ...s,
        activeChatId: chatId,
        title: s.chats.find((c) => c.chat_id === chatId)?.title ?? "",
        project: null,
        messages: [],
        phase: "loading",
        loadError: null,
        banner: null,
        mascot: null,
        memoryNotice: null,
        graphTrace: null,
        graphMessageId: null,
        taskMode: false,
        suggestTask: false,
        webMode: false,
        webBeforeTask: false,
        suggestWeb: false,
      }));
      try {
        const chat = await getChat(chatId);
        if (stateRef.current.activeChatId !== chatId) return;
        setState((s) => ({
          ...s,
          title: chat.title,
          project: chat.project,
          messages: chat.messages.map(fromServer),
          phase: "idle",
        }));
      } catch (error) {
        if (stateRef.current.activeChatId !== chatId) return;
        if (error instanceof ApiError && error.status === 401) return goToLogin();
        const message =
          error instanceof ApiError && error.status === 404
            ? "This chat does not exist (it may have been deleted)."
            : errorText(error);
        setState((s) => ({ ...s, phase: "idle", loadError: message }));
      }
    },
    [goToLogin],
  );

  // The address decides which chat is open: /chat is a new chat, /chat/12 is chat 12.
  // (After the first message the address changes to /chat/12 by itself: then nothing is reloaded.)
  useEffect(() => {
    const match = pathname.match(/^\/chat(?:\/(\d+))?\/?$/);
    if (!match) return;
    const id = match[1] ? Number(match[1]) : null;
    if (id !== stateRef.current.activeChatId) void openChat(id);
  }, [pathname, openChat]);

  const retryOpen = useCallback(() => {
    const id = stateRef.current.activeChatId;
    if (id !== null) void openChat(id);
  }, [openChat]);

  // ---------- sending, stopping, regenerating, editing ----------

  // After an error the mascot looks sorry for a few seconds, and after "saved" or "conflict" it
  // reacts for a moment, then goes back to idle.
  useEffect(() => {
    const mood = state.mascot?.state;
    if (mood !== "error" && mood !== "saved" && mood !== "conflict") return;
    const timer = setTimeout(
      () => setState((s) => ({ ...s, mascot: { state: "idle" } })),
      mood === "error" ? MASCOT_ERROR_MS : MASCOT_FLASH_MS,
    );
    return () => clearTimeout(timer);
  }, [state.mascot]);

  // Runs on its own, next to everything else: the old title stays until the new one arrives.
  const watchTitle = useCallback(async (chatId: number) => {
    for (const wait of TITLE_WAITS_MS) {
      await new Promise((resolve) => setTimeout(resolve, wait));
      let title: string;
      try {
        title = (await getChat(chatId)).title;
      } catch (error) {
        // deleted or logged out: stop asking. Anything else may pass, so try again.
        if (error instanceof ApiError && (error.status === 404 || error.status === 401)) return;
        continue;
      }
      if (title === NEW_CHAT_TITLE) continue;
      setState((s) => ({
        ...s,
        title: s.activeChatId === chatId ? title : s.title,
        chats: s.chats.map((c) => (c.chat_id === chatId ? { ...c, title } : c)),
      }));
      return;
    }
  }, []);

  const runStream = useCallback(
    async (
      chatId: number,
      action: SendAction,
      text?: string,
      asTask = stateRef.current.taskMode,
      asWeb = stateRef.current.webMode,
    ) => {
      const controller = new AbortController();
      abortRef.current = controller;
      const isActive = () => stateRef.current.activeChatId === chatId;
      stopWatchingRef.current?.(); // the look for the last reply's memory is over
      setState((s) => ({
        ...s,
        phase: "streaming",
        banner: null,
        memoryNotice: null,
        mascot: { state: "thinking" },
        graphTrace: null,
        graphMessageId: null,
        suggestTask: false,
        suggestWeb: false,
        stopping: false,
        messages: prepareMessages(s.messages, action, text),
      }));

      let started = false; // the server has accepted the message
      let finished = false; // a "done" or "error" event arrived

      let plannedTier: MascotTier = "local";
      let suggest = false;
      let offerWeb = false;
      let isTask = false;
      let userMessageId: number | null = null;
      // While the knowledge base is searched, the reply says what is happening.
      const searching = (notice: string) =>
        setState((s) => ({
          ...s,
          mascot: { state: "thinking" },
          messages: updateLast(s.messages, (m) => ({ ...m, notice })),
        }));

      const interrupted = (message: string) => {
        emitMascotEvent("send_failed");
        setState((s) => ({
          ...s,
          banner: message,
          mascot: { state: "error" },
          messages: updateLast(s.messages, (m) =>
            m.pending ? (m.text ? { ...m, pending: false, error: message } : null) : m,
          ),
        }));
      };

      const handle = (event: ServerEvent) => {
        if (!isActive()) return;

        if (event.event === "start") {
          started = true;
          // the user's message is saved now: remember its id (it can be edited from here on)
          userMessageId = event.data.user_message_id;
          const savedId = userMessageId;
          setState((s) => {
            const lastUser = s.messages.map((m) => m.sender).lastIndexOf("user");
            if (lastUser < 0 || s.messages[lastUser].id !== null) return s;
            const messages = [...s.messages];
            messages[lastUser] = { ...messages[lastUser], id: savedId };
            return { ...s, messages };
          });
          const tier = event.data.planned_tier as MascotTier;
          plannedTier = tier;
          suggest = event.data.suggest_task === true;
          offerWeb = event.data.suggest_web === true;
          if (event.data.task) {
            // a task: the mascot keeps thinking while the agents work
            isTask = true;
            const runId = event.data.run_id!;
            taskRunRef.current = runId;
            const task: UiTask = { runId, localOnly: event.data.local_only === true, plan: [], steps: [], summary: null };
            setState((s) => ({ ...s, messages: updateLast(s.messages, (m) => ({ ...m, task, notice: "Planning..." })) }));
          } else {
            setState((s) => ({ ...s, mascot: { state: "routing", tier } }));
          }
        } else if (event.event === "web_searching") {
          searching("Searching the web...");
        } else if (event.event === "web") {
          const web = event.data;
          setState((s) => ({ ...s, messages: updateLast(s.messages, (m) => ({ ...m, web, notice: null })) }));
        } else if (event.event === "replace") {
          const finalText = event.data.text;
          setState((s) => ({ ...s, messages: updateLast(s.messages, (m) => ({ ...m, text: finalText, notice: null })) }));
        } else if (event.event === "plan") {
          const plan = event.data.subtasks;
          setState((s) => ({ ...s, messages: updateTask(s.messages, (t) => ({ ...t, plan })) }));
        } else if (event.event === "step_start") {
          const step: AgentStep = { ...event.data, model: null, seconds: null, cost: null, retries: 0, status: "running", note: null, error: null };
          const doing = WORKING[step.agent] + (step.agent === "researcher" || step.agent === "reviewer" ? `: ${step.subtask}` : "");
          setState((s) => ({
            ...s,
            messages: updateLast(updateTask(s.messages, (t) => ({ ...t, steps: [...t.steps, step] })), (m) => ({ ...m, notice: doing })),
          }));
        } else if (event.event === "retry") {
          emitMascotEvent("step_retry");
          const { position, attempt, reason } = event.data;
          setState((s) => ({
            ...s,
            messages: updateTask(s.messages, (t) => updateStep(t, position, { retries: attempt, note: `Retrying: ${reason}` })),
          }));
        } else if (event.event === "step_done") {
          const done = event.data;
          setState((s) => ({ ...s, messages: updateTask(s.messages, (t) => updateStep(t, done.position, done)) }));
        } else if (event.event === "partial") {
          const partialText = event.data.text;
          if (partialText !== null) {
            setState((s) => ({ ...s, messages: updateLast(s.messages, (m) => ({ ...m, text: partialText, notice: null })) }));
          }
        } else if (event.event === "memories_used") {
          const used = event.data.memories;
          setState((s) => ({ ...s, messages: updateLast(s.messages, (m) => ({ ...m, memoriesUsed: used })) }));
        } else if (event.event === "project_state_used") {
          const projectId = event.data.project_id;
          setState((s) => ({ ...s, messages: updateLast(s.messages, (m) => ({ ...m, projectNotesUsed: projectId })) }));
        } else if (event.event === "retrieval_started") {
          searching("Searching your documents...");
        } else if (event.event === "entities_found") {
          searching(`Found ${event.data.entities.length} related entities...`);
          const found = event.data.entities;
          setState((s) => ({
            ...s,
            graphTrace: {
              seeds: found.map((e) => e.entity_id),
              entities: found.map((e) => ({ ...e, hop: 0 })),
              relations: [],
            },
          }));
        } else if (event.event === "graph_expanded") {
          searching(`Following ${event.data.relations.length} relations...`);
          const { entities, relations } = event.data;
          setState((s) => ({ ...s, graphTrace: { seeds: s.graphTrace?.seeds ?? [], entities, relations } }));
        } else if (event.event === "chunks_collected") {
          const count = event.data.chunks.length;
          setState((s) => ({
            ...s,
            mascot: { state: "routing", tier: plannedTier },
            messages: updateLast(s.messages, (m) => ({ ...m, notice: `Reading ${count} sections...` })),
          }));
        } else if (event.event === "sources") {
          const { text, ...retrieval } = event.data;
          setState((s) => ({ ...s, messages: updateLast(s.messages, (m) => ({ ...m, text, retrieval })) }));
        } else if (event.event === "fallback") {
          const note = `${tierLabel(event.data.from_tier)} is unavailable, using ${tierLabel(event.data.to_tier)}...`;
          const tier = event.data.to_tier as MascotTier;
          setState((s) => ({
            ...s,
            mascot: { state: "routing", tier },
            messages: updateLast(s.messages, (m) => ({ ...m, notice: note })),
          }));
        } else if (event.event === "token") {
          setState((s) => ({
            ...s,
            messages: updateLast(s.messages, (m) => ({ ...m, text: m.text + event.data.text, notice: null })),
          }));
        } else if (event.event === "done") {
          finished = true;
          const taskStatus = event.data.task?.status;
          if (taskStatus === "partial" || taskStatus === "failed") emitMascotEvent("task_failed");
          else if (taskStatus !== "cancelled") emitMascotEvent("answer_done");
          if (stateRef.current.title === NEW_CHAT_TITLE) void watchTitle(chatId);
          // Memory is written by a background job after the reply: look at most three times.
          if (memoryOnRef.current && userMessageId !== null) {
            stopWatchingRef.current = watchMemoryActivity(
              chatId,
              userMessageId,
              (found) => {
                setState((s) => ({
                  ...s,
                  memoryNotice: { saved: found.saved, conflicts: found.conflicts.length, removed: 0 },
                  mascot: { state: found.conflicts.length > 0 ? "conflict" : "saved" },
                }));
                void refreshSummary();
              },
              isActive,
            );
          }
          const d = event.data;
          // A task has its own totals line instead of the routing note.
          const routing: Routing | null = d.task
            ? null
            : {
                complexity: d.complexity,
                tier: d.tier,
                model: d.model,
                seconds: d.seconds,
                estimated_cost_usd: d.estimated_cost_usd,
                note: d.fallback_used ? fallbackNote(d.planned_tier, d.tier, d.fallback_reason) : null,
              };
          setState((s) => ({
            ...s,
            mascot: { state: "idle" },
            suggestTask: suggest,
            suggestWeb: offerWeb,
            // the chat moves to the top of the list
            chats: [
              ...s.chats.filter((c) => c.chat_id === chatId).map((c) => ({ ...c, updated_at: new Date().toISOString() })),
              ...s.chats.filter((c) => c.chat_id !== chatId),
            ],
            messages: updateLast(s.messages, (m) => ({
              ...m,
              key: `m${d.message_id}`,
              id: d.message_id,
              pending: false,
              notice: null,
              routing,
              task: m.task && d.task ? { ...m.task, summary: d.task } : m.task,
              web: d.web ?? m.web,
              plan: d.plan ?? m.plan,
            })),
          }));
        } else if (event.event === "error") {
          finished = true;
          emitMascotEvent("send_failed");
          const e = event.data;
          setState((s) => ({
            ...s,
            banner: e.message,
            mascot: { state: "error" },
            messages: updateLast(s.messages, (m) =>
              !m.pending ? m : e.partial_saved && m.text ? { ...m, pending: false, error: e.message, id: e.message_id ?? null } : null,
            ),
          }));
        }
      };

      try {
        const body = { action, text, scope: scopeBody(readScope(chatId, stateRef.current.project !== null)), task_mode: asTask, web: asWeb };
        await streamMessage(chatId, body, handle, controller.signal);
        if (isActive() && !finished) interrupted("The connection closed before the reply was finished.");
      } catch (error) {
        if (!isActive()) return;
        if (controller.signal.aborted) {
          // The user pressed Stop: keep what was written, so far.
          setState((s) => ({
            ...s,
            mascot: { state: "idle" },
            messages: updateLast(s.messages, (m) =>
              m.pending ? (m.text ? { ...m, pending: false, stopped: true } : null) : m,
            ),
          }));
        } else if (error instanceof ApiError && error.status === 401) {
          goToLogin();
        } else if (started) {
          interrupted(errorText(error));
        } else {
          // The server never accepted the message: show it as "not sent", with a retry.
          emitMascotEvent("send_failed");
          setState((s) => ({
            ...s,
            banner: errorText(error),
            mascot: { state: "error" },
            messages: s.messages
              .filter((m) => !(m.pending && m.sender === "assistant"))
              .map((m, index, all) => (action === "send" && index === all.length - 1 ? { ...m, failed: true } : m)),
          }));
        }
      } finally {
        if (abortRef.current === controller) abortRef.current = null;
        if (isTask) taskRunRef.current = null;
        if (isActive()) setState((s) => (s.phase === "streaming" ? { ...s, phase: "idle" } : s));
      }
    },
    [goToLogin, watchTitle, refreshSummary],
  );

  const send = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || busyRef.current || stateRef.current.phase !== "idle") return;
      busyRef.current = true;
      try {
        let chatId = stateRef.current.activeChatId;
        if (chatId === null) {
          // The first message of a new chat: create the chat, then put its number in the address.
          // Inside a project the chat is created in that project (the model then knows about it).
          const project = stateRef.current.project;
          const created = project ? createProjectChat(project.project_id) : createChat();
          const chat = await created.catch((error: unknown) => {
            if (error instanceof ApiError && error.status === 401) goToLogin();
            setState((s) => ({ ...s, banner: errorText(error) }));
            return null;
          });
          if (!chat) return;
          chatId = chat.chat_id;
          moveScope(chat.chat_id);
          setState((s) => ({
            ...s,
            activeChatId: chat.chat_id,
            title: chat.title,
            // a project chat is listed inside its project, not in the sidebar
            chats: chat.project_id === null ? [chat, ...s.chats] : s.chats,
          }));
          window.history.replaceState(null, "", `/chat/${chat.chat_id}`);
        }
        await runStream(chatId, "send", trimmed);
      } finally {
        busyRef.current = false;
      }
    },
    [goToLogin, runStream],
  );

  const regenerate = useCallback(async () => {
    const chatId = stateRef.current.activeChatId;
    if (chatId === null || busyRef.current || stateRef.current.phase !== "idle") return;
    busyRef.current = true;
    try {
      await runStream(chatId, "regenerate");
    } finally {
      busyRef.current = false;
    }
  }, [runStream]);

  const editLast = useCallback(
    async (text: string) => {
      const chatId = stateRef.current.activeChatId;
      if (chatId === null || !text.trim() || busyRef.current || stateRef.current.phase !== "idle") return;
      busyRef.current = true;
      try {
        await runStream(chatId, "edit", text.trim());
      } finally {
        busyRef.current = false;
      }
    },
    [runStream],
  );

  // Stop: a task is asked to end after its current step, so what is finished is kept and shown.
  // A normal reply (or a second press) just stops listening.
  const stop = useCallback(() => {
    const runId = taskRunRef.current;
    if (runId === null || stateRef.current.stopping) {
      abortRef.current?.abort();
      return;
    }
    setState((s) => ({ ...s, stopping: true }));
    cancelTask(runId).catch(() => abortRef.current?.abort());
  }, []);

  // Task mode switches the web on (it can be switched off again); leaving it restores the choice.
  const setTaskMode = useCallback(
    (taskMode: boolean) =>
      setState((s) => ({
        ...s,
        taskMode,
        suggestTask: false,
        webBeforeTask: taskMode ? s.webMode : s.webBeforeTask,
        webMode: taskMode ? true : s.webBeforeTask,
      })),
    [],
  );
  const setWebMode = useCallback((webMode: boolean) => setState((s) => ({ ...s, webMode, suggestWeb: false })), []);
  const dismissWebSuggestion = useCallback(() => setState((s) => ({ ...s, suggestWeb: false })), []);
  // A chat that moved into the new project leaves the sidebar list and shows the project's name.
  const planCreated = useCallback(
    (messageId: number, plan: PlanInfo, movedAs: string | null) =>
      setState((s) => ({
        ...s,
        messages: s.messages.map((m) => (m.id === messageId ? { ...m, plan } : m)),
        project: movedAs !== null && plan.project_id !== null ? { project_id: plan.project_id, title: movedAs } : s.project,
        chats: movedAs !== null ? s.chats.filter((c) => c.chat_id !== s.activeChatId) : s.chats,
      })),
    [],
  );
  const runWithWeb = useCallback(async () => {
    const chatId = stateRef.current.activeChatId;
    if (chatId === null || busyRef.current || stateRef.current.phase !== "idle") return;
    busyRef.current = true;
    setState((s) => ({ ...s, webMode: true }));
    try {
      await runStream(chatId, "regenerate", undefined, false, true);
    } finally {
      busyRef.current = false;
    }
  }, [runStream]);
  const dismissSuggestion = useCallback(() => setState((s) => ({ ...s, suggestTask: false })), []);

  const runAsTask = useCallback(async () => {
    const chatId = stateRef.current.activeChatId;
    if (chatId === null || busyRef.current || stateRef.current.phase !== "idle") return;
    busyRef.current = true;
    try {
      await runStream(chatId, "regenerate", undefined, true);
    } finally {
      busyRef.current = false;
    }
  }, [runStream]);

  // ---------- starting a new chat ----------

  const newChat = useCallback(() => {
    void openChat(null);
  }, [openChat]);

  const startProjectChat = useCallback(
    (project: ProjectRef) => {
      void openChat(null); // stops a running reply and empties the screen
      setState((s) => ({ ...s, project }));
      router.push("/chat");
    },
    [openChat, router],
  );

  // ---------- rename and delete (they return an error message, or null when it worked) ----------

  const renameChat = useCallback(
    async (chatId: number, title: string): Promise<string | null> => {
      try {
        const chat = await renameChatApi(chatId, title);
        setState((s) => ({
          ...s,
          title: s.activeChatId === chatId ? chat.title : s.title,
          chats: s.chats.map((c) => (c.chat_id === chatId ? chat : c)),
        }));
        return null;
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) goToLogin();
        return errorText(error);
      }
    },
    [goToLogin],
  );

  const pinChat = useCallback(
    async (chatId: number, pinned: boolean): Promise<string | null> => {
      try {
        await pinChatApi(chatId, pinned);
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) goToLogin();
        return errorText(error);
      }
      await loadChats(stateRef.current.search); // the server decides the order
      return null;
    },
    [goToLogin, loadChats],
  );

  const deleteChat = useCallback(
    async (chatId: number): Promise<string | null> => {
      try {
        await deleteChatApi(chatId);
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) goToLogin();
        return errorText(error);
      }
      setState((s) => ({ ...s, chats: s.chats.filter((c) => c.chat_id !== chatId) }));
      if (stateRef.current.activeChatId === chatId) router.replace("/chat");
      return null;
    },
    [goToLogin, router],
  );

  const value = useMemo<Chat>(
    () => ({
      ...state,
      send,
      stop,
      setTaskMode,
      runAsTask,
      dismissSuggestion,
      setWebMode,
      runWithWeb,
      dismissWebSuggestion,
      planCreated,
      regenerate,
      editLast,
      newChat,
      startProjectChat,
      retryOpen,
      retryChats,
      showAnswerGraph,
      dismissMemoryNotice,
      undoSavedMemory,
      setSearch,
      renameChat,
      deleteChat,
      pinChat,
    }),
    [state, send, stop, setTaskMode, runAsTask, dismissSuggestion, setWebMode, runWithWeb, dismissWebSuggestion, planCreated, regenerate, editLast, newChat, startProjectChat, retryOpen, retryChats, showAnswerGraph, dismissMemoryNotice, undoSavedMemory, setSearch, renameChat, deleteChat, pinChat],
  );

  return <ChatContext value={value}>{children}</ChatContext>;
}

export function useChat(): Chat {
  const value = useContext(ChatContext);
  if (!value) throw new Error("useChat must be used inside the chat provider");
  return value;
}
