/** Метаданные загруженного вложения (`FileAttachmentOut` backend). */
export interface FileAttachment {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  url: string;
  is_image: boolean;
}

/** Максимальный размер одного файла по умолчанию (совпадает с `FILE_MAX_BYTES` на backend). */
export const MAX_FILE_BYTES = 10_485_760;

/** Форматирует размер файла в байтах для отображения в UI (Б / КБ / МБ). */
export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} Б`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb >= 100 ? Math.round(kb) : kb.toFixed(1).replace(/\.0$/, "")} КБ`;
  const mb = kb / 1024;
  return `${mb >= 100 ? Math.round(mb) : mb.toFixed(1).replace(/\.0$/, "")} МБ`;
}
