import {
  createContext,
  type ReactNode,
  useContext,
  useEffect,
  useState,
  useSyncExternalStore,
} from "react";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type {
  ExpensePreview,
  ExpensePreviewBlock,
  ExpenseDraft,
  ExpensePreviewRequest,
  ExpenseSubmission,
} from "@/types/api/expenseJobs";
import type { FileAttachment } from "@/types/api/files";
import type { PositionDraft, PositionErrors } from "@/lib/transactions/expensePositions";

export interface ExpenseDraftState {
  walletId?: string;
  categoryIds: string[];
  photos: FileAttachment[];
  pendingPhotos?: { key: string; name: string }[];
  walletAmount: string;
  autoTopupAmount: string;
  comment?: string;
  upload?: { key: string; body: ExpensePreviewRequest };
  uploading?: boolean;
  completed?: string;
}

export interface ExpenseReviewState {
  preview?: ExpensePreview;
  blocks: EditableExpenseBlock[];
  dirty?: boolean;
  remark?: string;
  refinement?: "starting" | "running" | "result";
  positionErrors?: Partial<Record<string, PositionErrors>>;
  submission?: ExpenseSubmission;
  saving?: boolean;
  completed?: string;
}

export interface EditableExpenseItem extends Omit<ExpenseDraft, "comment"> {
  key: string;
  positions: PositionDraft[];
}

export interface EditableExpenseBlock extends Omit<ExpensePreviewBlock, "items"> {
  walletAmount: string;
  items: EditableExpenseItem[];
}

export function emptyDraft(): ExpenseDraftState {
  return { categoryIds: [], photos: [], walletAmount: "", autoTopupAmount: "" };
}

function emptyReview(): ExpenseReviewState {
  return { blocks: [] };
}

function createStore<T>() {
  let records = new Map<string, T>();
  const listeners = new Set<() => void>();
  let active = true;

  function get(key: string) {
    return records.get(key);
  }

  function update(key: string, previous: T | undefined, next: T | undefined) {
    if (!active || get(key) !== previous) return false;
    records = new Map(records);
    if (next === undefined) records.delete(key);
    else records.set(key, next);
    for (const listener of listeners) listener();
    return true;
  }

  return {
    get,
    getAll: () => records,
    update,
    remove: (key: string) => update(key, get(key), undefined),
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    activate() {
      active = true;
      return () => {
        active = false;
        records = new Map();
      };
    },
  };
}

function createDraftStores() {
  return {
    drafts: createStore<ExpenseDraftState>(),
    reviews: createStore<ExpenseReviewState>(),
  };
}

const ExpenseDraftContext = createContext<ReturnType<typeof createDraftStores> | null>(null);

export function ExpenseDraftProvider({ children }: { children: ReactNode }) {
  const [stores] = useState(createDraftStores);
  useEffect(() => {
    const disposeDrafts = stores.drafts.activate();
    const disposeReviews = stores.reviews.activate();
    return () => {
      disposeDrafts();
      disposeReviews();
    };
  }, [stores]);
  return <ExpenseDraftContext.Provider value={stores}>{children}</ExpenseDraftContext.Provider>;
}

function useDraftStores() {
  const stores = useContext(ExpenseDraftContext);
  if (!stores) throw new Error("Отсутствует провайдер черновиков расходов");
  return stores;
}

function useStore<T>(store: ReturnType<typeof createStore<T>>, key: string, initialValue: () => T) {
  const [initial] = useState(initialValue);
  const saved = useSyncExternalStore(store.subscribe, () => store.get(key));
  return {
    draft: saved ?? initial,
    get: () => store.get(key),
    update: (next: T | undefined) => store.update(key, saved, next),
    replace: (previous: T | undefined, next: T | undefined) => store.update(key, previous, next),
  };
}

export function useExpenseDraft() {
  const { drafts } = useDraftStores();
  const workspaceId = useCurrentWorkspaceId();
  return useStore(drafts, workspaceId, emptyDraft);
}

function reviewKey(workspaceId: string, jobId: string) {
  return `${workspaceId}:${jobId}`;
}

export function useExpenseReviewDraft(jobId: string) {
  const { reviews } = useDraftStores();
  const workspaceId = useCurrentWorkspaceId();
  return useStore(reviews, reviewKey(workspaceId, jobId), emptyReview);
}

export function useRemoveExpenseReview() {
  const { reviews } = useDraftStores();
  const workspaceId = useCurrentWorkspaceId();
  return (jobId: string) => reviews.remove(reviewKey(workspaceId, jobId));
}

export function usePendingExpenseConfirmations() {
  const { reviews } = useDraftStores();
  const workspaceId = useCurrentWorkspaceId();
  const prefix = `${workspaceId}:`;
  const records = useSyncExternalStore(reviews.subscribe, reviews.getAll);
  return [...records].flatMap(([key, draft]) =>
    key.startsWith(prefix) && draft.submission ? [key.slice(prefix.length)] : [],
  );
}
