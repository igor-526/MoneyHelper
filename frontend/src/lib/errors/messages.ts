import { applyFieldErrors } from "./fieldErrors";
import type { ApiError } from "@/api/ApiError";
import type { ApiErrorKind } from "@/types/ApiError";
import type { ErrorMeta } from "@/types/meta";

type MessageBuilder = (error: ApiError) => string;

/** Сообщения по умолчанию: новый вид ошибки — новая строка таблицы, без цепочек `if`. */
const MESSAGE_BUILDERS: Record<ApiErrorKind, MessageBuilder> = {
  validation: (error) => {
    if (Object.keys(error.fieldErrors).length === 0 && error.detail) return error.detail;
    if (error.status === 413) return "Превышен допустимый размер файла";
    return applyFieldErrors(error, []).toastMessage;
  },
  unauthorized: () => "Сессия истекла, войдите снова",
  forbidden: () => "Недостаточно прав для этого действия",
  not_found: (error) => error.detail ?? "Не найдено",
  conflict: (error) => error.detail ?? "Конфликт данных, обновите страницу",
  server: (error) => {
    if ((error.status === 502 || error.status === 503) && error.detail) return error.detail;
    if (error.status === 503) return "Сервис временно недоступен, попробуйте позже";
    if (error.status === 502) return "Ошибка внешнего сервиса, попробуйте позже";
    return "Ошибка сервера, попробуйте позже";
  },
  network: () => "Нет соединения с сервером",
  timeout: () => "Сервер не отвечает, попробуйте позже",
  unknown: () => "Что-то пошло не так",
};

export function resolveErrorMessage(
  error: ApiError,
  overrides?: ErrorMeta["errorMessages"],
): string {
  if (typeof overrides === "string") return overrides;
  return overrides?.[error.kind] ?? MESSAGE_BUILDERS[error.kind](error);
}
