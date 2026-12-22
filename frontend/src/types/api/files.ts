/** Метаданные загруженного вложения (`FileAttachmentOut` backend). */
export interface FileAttachment {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  url: string;
  is_image: boolean;
}
