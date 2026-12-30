import type { ExpenseJob, ExpensePreviewJobError } from "@/types/api/expenseJobs";

type Context = ExpenseJob["job_type"] | "refine";
type ErrorMessage = string | Record<Context, string>;

const reasons: Record<ExpensePreviewJobError, ErrorMessage> = {
  no_prices: "На фото не найдены цены",
  no_receipt: "На фото не найден чек",
  invalid_response: "Модель вернула неполный или недопустимый ответ",
  provider_error: "Сервис распознавания временно недоступен",
  timeout: {
    photo: "Распознавание заняло слишком много времени",
    qr: "Сервис не ответил вовремя",
    refine: "Доработка заняла слишком много времени",
  },
  interrupted: "Обработка прервана",
  unavailable: {
    photo: "Результат распознавания недоступен",
    qr: "Сервис обработки временно недоступен",
    refine: "Не удалось доработать результат",
  },
  qr_pending: "Данные чека ещё не готовы",
  qr_rate_limit: "Сервис проверки чеков достиг лимита",
  qr_rejected: "Сервис проверки отклонил чек",
  qr_invalid: "Фискальные данные чека некорректны или расходятся с QR",
};

const retryLater: Record<Context, string> = {
  photo: "Повторите отправку фото позже",
  qr: "Повторите позже",
  refine: "Повторите отправку замечания позже",
};
const hints: Partial<Record<ExpensePreviewJobError, ErrorMessage>> = {
  no_prices: "Переснимите чек или загрузите другое фото",
  no_receipt: "Переснимите чек или загрузите другое фото",
  interrupted: {
    photo: "Повторите отправку фото",
    qr: "Повторите QR-задание",
    refine: "Повторите отправку замечания",
  },
  qr_rejected: "",
  qr_invalid: "",
};

const retryableQrErrors = new Set<ExpensePreviewJobError>([
  "qr_pending",
  "qr_rate_limit",
  "timeout",
  "unavailable",
  "interrupted",
  "invalid_response",
  "provider_error",
]);

function isKnownError(code: string | null): code is ExpensePreviewJobError {
  return code !== null && Object.hasOwn(reasons, code);
}

function resolveMessage(message: ErrorMessage, context: Context) {
  return typeof message === "string" ? message : message[context];
}

export function expenseJobErrorMessage(code: string | null, context: Context) {
  const known = isKnownError(code) ? code : undefined;
  const fallback = context === "refine" ? "Не удалось доработать результат" : "Сбой распознавания";
  const reason = known ? resolveMessage(reasons[known], context) : fallback;
  const hint = known ? hints[known] : undefined;
  const action = hint === undefined ? retryLater[context] : resolveMessage(hint, context);
  return action ? `${reason}. ${action}` : reason;
}

export function canRetryQrExpenseJob({ job_type, status, error_code }: ExpenseJob) {
  return (
    job_type === "qr" &&
    status === "failed" &&
    isKnownError(error_code) &&
    retryableQrErrors.has(error_code)
  );
}
