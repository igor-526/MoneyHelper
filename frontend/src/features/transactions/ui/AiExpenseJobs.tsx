import { Alert, Button, Card, Flex, Pagination, Popconfirm, Tag, Typography } from "antd";
import { useState } from "react";
import {
  usePendingExpenseConfirmations,
  useRemoveExpenseReview,
} from "@/features/transactions/hooks/ExpenseDraftProvider";
import { useDeleteExpenseJob, useExpenseJobs } from "@/features/transactions/hooks/useExpenseJobs";
import { JOB_PAGE_SIZE } from "@/features/transactions/services/expenseJobs";
import { useToast } from "@/hooks/useToast";
import type { ExpenseJob } from "@/types/api/expenseJobs";
import type { Wallet } from "@/types/api/wallets";
import { Icon } from "@/ui";

const statusLabels = {
  queued: "Ожидает в очереди",
  running: "Распознаём",
  succeeded: "Готово к проверке",
  failed: "Ошибка распознавания",
} satisfies Record<ExpenseJob["status"], string>;

const errorLabels: Record<string, string> = {
  timeout: "Распознавание заняло слишком много времени.",
  interrupted: "Распознавание прервано.",
  unavailable: "Результат распознавания недоступен.",
};

export function AiExpenseJobs({
  wallets,
  onOpen,
}: {
  wallets: Wallet[];
  onOpen: (jobId: string) => void;
}) {
  const [page, setPage] = useState(1);
  const query = useExpenseJobs(page);
  const remove = useDeleteExpenseJob();
  const clearReview = useRemoveExpenseReview();
  const toast = useToast();
  const pendingConfirmations = usePendingExpenseConfirmations();
  const jobs = query.data?.items ?? [];
  const hiddenConfirmations = pendingConfirmations.filter(
    (jobId) => !jobs.some((job) => job.job_id === jobId),
  );
  const total = query.data?.total ?? 0;
  const lastPage = Math.max(1, Math.ceil(total / JOB_PAGE_SIZE));
  if (query.data && !query.isPlaceholderData && page > lastPage) setPage(lastPage);
  if (!total && !query.isError && !hiddenConfirmations.length) return null;

  async function deleteJob(jobId: string) {
    try {
      await remove.mutateAsync(jobId);
      if (clearReview(jobId)) toast.success("Задание удалено");
    } catch {
      // Ошибка отображается общим обработчиком API.
    }
  }

  return (
    <Card size="small" title="AI чек">
      <Flex vertical gap={12}>
        {query.isError && (
          <Alert
            type="warning"
            title="Не удалось обновить задания"
            action={
              <Button onClick={() => void query.refetch()} loading={query.isFetching}>
                Повторить
              </Button>
            }
          />
        )}
        {hiddenConfirmations.map((jobId) => (
          <Flex key={jobId} gap={8} justify="space-between" align="center" wrap>
            <Typography.Text>Ожидает подтверждения сохранения</Typography.Text>
            <Button onClick={() => onOpen(jobId)}>Проверить</Button>
          </Flex>
        ))}
        {jobs.map((job) => (
          <Flex key={job.job_id} gap={8} justify="space-between" align="center" wrap>
            <Flex vertical gap={4}>
              <Typography.Text>
                {wallets.find(({ id }) => id === job.wallet_id)?.name ?? "Кошелёк"}
              </Typography.Text>
              <Typography.Text type="secondary">
                {new Date(job.created_at).toLocaleString("ru-RU", {
                  dateStyle: "short",
                  timeStyle: "short",
                })}
              </Typography.Text>
              <Tag
                color={
                  job.status === "succeeded"
                    ? "success"
                    : job.status === "failed"
                      ? "error"
                      : "processing"
                }
              >
                {statusLabels[job.status]}
              </Tag>
              {job.error_code && (
                <Typography.Text type="secondary">
                  {errorLabels[job.error_code] ?? errorLabels.unavailable}
                </Typography.Text>
              )}
            </Flex>
            <Flex gap={8} wrap>
              {job.status === "succeeded" && (
                <Button onClick={() => onOpen(job.job_id)}>Проверить</Button>
              )}
              <Popconfirm
                title="Удалить задание распознавания?"
                okText="Удалить"
                cancelText="Отмена"
                onConfirm={() => deleteJob(job.job_id)}
              >
                <Button
                  danger
                  icon={<Icon name="trash-2" />}
                  aria-label="Удалить задание"
                  disabled={remove.isPending}
                />
              </Popconfirm>
            </Flex>
          </Flex>
        ))}
        {total > JOB_PAGE_SIZE && (
          <Pagination
            current={Math.min(page, lastPage)}
            pageSize={JOB_PAGE_SIZE}
            total={total}
            onChange={setPage}
            showSizeChanger={false}
          />
        )}
      </Flex>
    </Card>
  );
}
