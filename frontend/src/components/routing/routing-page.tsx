"use client";

// /routing: what each model call cost, how long it took, and what routing saved (SRS FR-23).
// The scope can come from the address: /routing?chat=12 or /routing?project=3.

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { buttonClass } from "@/components/button";
import { EmptyState, PageFrame, PageHeader } from "@/components/page/page-frame";
import { useProjects } from "@/components/projects/projects-provider";
import { listAllChats, type ChatSummary } from "@/lib/chats";
import { formatCost, formatSeconds, tierLabel } from "@/lib/format";
import {
  downloadLogCsv,
  getLog,
  getLogModels,
  getLogSummary,
  PAGE_SIZE,
  type LogFilters,
  type LogPage,
  type LogSort,
  type LogSummary,
} from "@/lib/routing-log";
import { useLoad } from "@/lib/use-load";

import BarChart from "./bar-chart";
import LogTable from "./log-table";

type Scope = "all" | "chat" | "project";

const SELECT =
  "block h-10 w-full rounded-control border border-line-strong bg-raised px-2 text-base text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/40";

// A date in the person's own time zone, as the backend expects it.
function day(daysAgo: number): string {
  const date = new Date();
  date.setDate(date.getDate() - daysAgo);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

const RANGES = [
  { id: "all", label: "All time" },
  { id: "today", label: "Today", days: 0 },
  { id: "7", label: "Last 7 days", days: 6 },
  { id: "30", label: "Last 30 days", days: 29 },
  { id: "custom", label: "Custom" },
];

function Card({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="min-w-0 rounded-card border border-line bg-raised p-4">
      <p className="text-sm text-ink-muted">{label}</p>
      <p className="mt-1 break-words font-display text-2xl font-bold text-ink">{value}</p>
      {note && <p className="mt-1 text-sm text-ink-muted">{note}</p>}
    </div>
  );
}

export default function RoutingPage() {
  const params = useSearchParams();
  const startChat = Number(params.get("chat")) || undefined;
  const startProject = Number(params.get("project")) || undefined;

  const { projects } = useProjects();
  const [scope, setScope] = useState<Scope>(startChat ? "chat" : startProject ? "project" : "all");
  const [chatId, setChatId] = useState(startChat);
  const [projectId, setProjectId] = useState(startProject);
  const [range, setRange] = useState("all");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [complexity, setComplexity] = useState("");
  const [model, setModel] = useState("");
  const [source, setSource] = useState("");
  const [sort, setSort] = useState<LogSort>("time");
  const [order, setOrder] = useState<"asc" | "desc">("desc");
  const [offset, setOffset] = useState(0);

  const [chats, setChats] = useState<ChatSummary[]>([]);
  const [models, setModels] = useState<string[]>([]);
  const [page, setPage] = useState<LogPage | null>(null);
  const [summary, setSummary] = useState<LogSummary | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [csvProblem, setCsvProblem] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [attempt, setAttempt] = useState(0); // "Try again" loads once more

  useLoad(
    useCallback(async () => {
      try {
        const [foundChats, foundModels] = await Promise.all([listAllChats(), getLogModels()]);
        setChats(foundChats);
        setModels(foundModels);
      } catch {
        // the lists only fill the filters; the log itself reports its own error
      }
    }, []),
  );

  useEffect(() => {
    let stale = false; // a newer filter was chosen while this one was loading
    const timer = setTimeout(async () => {
      const filters: LogFilters = {
        chat_id: scope === "chat" ? chatId : undefined,
        project_id: scope === "project" ? projectId : undefined,
        from: from || undefined,
        to: to || undefined,
        complexity: complexity || undefined,
        model: model || undefined,
        source: source || undefined,
      };
      setLoading(true);
      try {
        const [foundPage, foundSummary] = await Promise.all([getLog(filters, sort, order, offset), getLogSummary(filters)]);
        if (stale) return;
        setPage(foundPage);
        setSummary(foundSummary);
        setProblem(null);
      } catch (error) {
        if (!stale) setProblem(error instanceof Error ? error.message : "Could not load the log.");
      } finally {
        if (!stale) setLoading(false);
      }
    }, 0);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [scope, chatId, projectId, from, to, complexity, model, source, sort, order, offset, attempt]);

  // every change of a filter goes back to the first page
  const change =
    <T,>(set: (value: T) => void) =>
    (value: T) => {
      set(value);
      setOffset(0);
    };

  function chooseRange(id: string) {
    setRange(id);
    setOffset(0);
    const chosen = RANGES.find((r) => r.id === id);
    if (id === "all") {
      setFrom("");
      setTo("");
    } else if (chosen?.days !== undefined) {
      setFrom(day(chosen.days));
      setTo(day(0));
    }
  }

  function changeSort(next: LogSort) {
    if (next === sort) setOrder(order === "desc" ? "asc" : "desc");
    else {
      setSort(next);
      setOrder("desc");
    }
    setOffset(0);
  }

  async function download() {
    setDownloading(true);
    setCsvProblem(null);
    try {
      await downloadLogCsv({
        chat_id: scope === "chat" ? chatId : undefined,
        project_id: scope === "project" ? projectId : undefined,
        from: from || undefined,
        to: to || undefined,
        complexity: complexity || undefined,
        model: model || undefined,
        source: source || undefined,
      });
    } catch (error) {
      setCsvProblem(error instanceof Error ? error.message : "The download failed.");
    } finally {
      setDownloading(false);
    }
  }

  const filtered = Boolean(from || to || complexity || model || source || (scope === "chat" && chatId) || (scope === "project" && projectId));

  return (
    <PageFrame width="wide">
      <PageHeader
        title="Routing log"
        description="Which model answered, how long it took, what it is estimated to have cost, and what routing saved."
        actions={
          <button type="button" disabled={downloading || !page?.total} onClick={() => void download()} className={buttonClass("secondary")}>
            {downloading ? "Preparing..." : "Download CSV"}
          </button>
        }
      />
      {csvProblem && <p role="alert" className="mb-3 text-sm text-danger">{csvProblem}</p>}

      <form aria-label="Filters" onSubmit={(event) => event.preventDefault()} className="grid gap-3 border-y border-line py-4 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-sm text-ink-muted">
          Show
          <select value={scope} onChange={(e) => change(setScope)(e.target.value as Scope)} className={SELECT}>
            <option value="all">Everything</option>
            <option value="chat">One chat</option>
            <option value="project">One project</option>
          </select>
        </label>
        {scope === "chat" && (
          <label className="text-sm text-ink-muted">
            Chat
            <select value={chatId ?? ""} onChange={(e) => change(setChatId)(Number(e.target.value) || undefined)} className={SELECT}>
              <option value="">Choose a chat</option>
              {chats.map((chat) => (
                <option key={chat.chat_id} value={chat.chat_id}>{chat.title}</option>
              ))}
            </select>
          </label>
        )}
        {scope === "project" && (
          <label className="text-sm text-ink-muted">
            Project
            <select value={projectId ?? ""} onChange={(e) => change(setProjectId)(Number(e.target.value) || undefined)} className={SELECT}>
              <option value="">Choose a project</option>
              {projects.map((project) => (
                <option key={project.project_id} value={project.project_id}>{project.title}</option>
              ))}
            </select>
          </label>
        )}
        <label className="text-sm text-ink-muted">
          Date
          <select value={range} onChange={(e) => chooseRange(e.target.value)} className={SELECT}>
            {RANGES.map((r) => (
              <option key={r.id} value={r.id}>{r.label}</option>
            ))}
          </select>
        </label>
        {range === "custom" && (
          <>
            <label className="text-sm text-ink-muted">
              From
              <input type="date" value={from} onChange={(e) => change(setFrom)(e.target.value)} className={SELECT} />
            </label>
            <label className="text-sm text-ink-muted">
              To
              <input type="date" value={to} onChange={(e) => change(setTo)(e.target.value)} className={SELECT} />
            </label>
          </>
        )}
        <label className="text-sm text-ink-muted">
          Complexity
          <select value={complexity} onChange={(e) => change(setComplexity)(e.target.value)} className={SELECT}>
            <option value="">Any</option>
            <option>Low</option>
            <option>Medium</option>
            <option>High</option>
          </select>
        </label>
        <label className="text-sm text-ink-muted">
          Model
          <select value={model} onChange={(e) => change(setModel)(e.target.value)} className={SELECT}>
            <option value="">Any</option>
            {models.map((name) => (
              <option key={name} value={name}>{name}</option>
            ))}
          </select>
        </label>
        <label className="text-sm text-ink-muted">
          Source
          <select value={source} onChange={(e) => change(setSource)(e.target.value)} className={SELECT}>
            <option value="">Any</option>
            <option value="reply">Chat replies</option>
            <option value="task_step">Task steps</option>
            <option value="web_search">Web searches</option>
          </select>
        </label>
      </form>

      {problem ? (
        <div role="alert" className="mt-6 rounded-card border border-danger-line bg-danger-soft p-4 text-danger">
          <p>{problem}</p>
          <button type="button" onClick={() => setAttempt(attempt + 1)} className={buttonClass("secondary", "mt-3")}>
            Try again
          </button>
        </div>
      ) : !page || !summary ? (
        <p role="status" className="py-12 text-center text-ink-muted">Loading the log...</p>
      ) : summary.calls === 0 ? (
        <div className="mt-6">
          <EmptyState title="No entries">
            {filtered ? "No model calls match these filters." : "Nothing has been logged yet. Send a message in a chat and it will appear here."}
          </EmptyState>
        </div>
      ) : (
        <div aria-busy={loading} className={loading ? "opacity-70" : ""}>
          <p role="status" className="sr-only">{loading ? "Updating" : `${summary.calls} calls`}</p>
          <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Card
              label="Calls"
              value={String(summary.calls)}
              note={summary.web_searches ? `${summary.web_searches} web searches, ${summary.web_credits} credits` : "model calls"}
            />
            <Card label="Total cost (estimated)" value={formatCost(summary.total_cost)} />
            <Card label="Average response time" value={summary.average_seconds === null ? "-" : formatSeconds(summary.average_seconds)} />
            <Card
              label="Estimated saving"
              value={summary.strongest_model ? formatCost(summary.saving) : "not known"}
              note={
                !summary.strongest_model
                  ? "No configured model has a known price."
                  : summary.saving_percent === null
                    ? "Nothing to compare."
                    : `${summary.saving_percent}% less than always using ${summary.strongest_model}`
              }
            />
          </div>

          <div className="mt-3 grid gap-3 lg:grid-cols-3">
            <BarChart
              title="Cost by model"
              valueName="Cost"
              bars={summary.by_model.map((b) => ({ label: b.key, value: b.cost, text: formatCost(b.cost), detail: `${b.calls} calls` }))}
            />
            <BarChart
              title="Calls by complexity"
              valueName="Calls"
              bars={summary.by_complexity.map((b) => ({ label: b.key, value: b.calls, text: String(b.calls), detail: formatCost(b.cost) }))}
            />
            <BarChart
              title="Calls per day"
              valueName="Calls"
              bars={summary.per_day.map((b) => ({ label: b.key, value: b.calls, text: String(b.calls), detail: formatCost(b.cost) }))}
            />
          </div>

          <h2 className="mt-8 text-lg font-semibold text-ink">All calls</h2>
          <div className="mt-2">
            <LogTable rows={page.items} sort={sort} order={order} onSort={changeSort} />
          </div>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-ink-muted">
              {page.total === 0 ? "No rows" : `${offset + 1} to ${offset + page.items.length} of ${page.total}`}
            </p>
            <div className="flex gap-2">
              <button type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(offset - PAGE_SIZE, 0))} className={buttonClass("secondary")}>
                Previous
              </button>
              <button type="button" disabled={offset + PAGE_SIZE >= page.total} onClick={() => setOffset(offset + PAGE_SIZE)} className={buttonClass("secondary")}>
                Next
              </button>
            </div>
          </div>
        </div>
      )}

      <details className="mt-8 border-t border-line pt-4 text-sm text-ink-muted">
        <summary className="min-h-10 cursor-pointer font-semibold text-ink">How this is calculated</summary>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          <li>Cost is an estimate: tokens times the published price of the model. On free plans nothing is charged.</li>
          <li>The {tierLabel("local").toLowerCase()} model runs on your computer and counts as $0.</li>
          <li>Saving: the same tokens priced on the strongest configured model, minus the estimated cost. Web searches are left out of this comparison.</li>
          <li>Rows marked Estimated had no token counts, so tokens were guessed from the text length (about 4 characters each).</li>
          <li>Background work (memory, project tracking, document graphs) is not listed here.</li>
          <li>A deleted chat takes its rows with it.</li>
        </ul>
      </details>
    </PageFrame>
  );
}
