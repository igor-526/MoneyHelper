import { Button, Flex, Image, Spin, Typography, theme } from "antd";
import { useEffect, useRef, useState } from "react";
import { useUploadFile } from "@/features/files/hooks/useUploadFile";
import { useToast } from "@/hooks/useToast";
import { resolveErrorMessage, toApiError } from "@/lib/errors";
import { formatFileSize, MAX_FILE_BYTES } from "@/lib/fileSize";
import type { FileAttachment } from "@/types/api/files";
import { Icon } from "@/ui";

const MAX_ATTACHMENTS = 20;

interface PendingUpload {
  key: string;
  name: string;
}

export interface FileAttachmentsFieldProps {
  files?: FileAttachment[];
  onChange?: (files: FileAttachment[]) => void;
  onUploadingChange?: (isUploading: boolean) => void;
  disabled?: boolean;
}

/**
 * Управляемый блок вложений: немедленная загрузка при выборе файлов, превью фотографий во встроенном
 * просмотрщике, ссылки на документы в новой вкладке и локальное открепление без DELETE в API.
 */
export function FileAttachmentsField({
  files = [],
  onChange,
  onUploadingChange,
  disabled = false,
}: FileAttachmentsFieldProps) {
  const { token } = theme.useToken();
  const toast = useToast();
  const uploadFile = useUploadFile();
  const inputRef = useRef<HTMLInputElement>(null);
  const [pendingUploads, setPendingUploads] = useState<PendingUpload[]>([]);

  const filesRef = useRef(files);
  const onChangeRef = useRef(onChange);
  const onUploadingChangeRef = useRef(onUploadingChange);
  const mountedRef = useRef(true);

  useEffect(() => {
    filesRef.current = files;
  }, [files]);

  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);

  useEffect(() => {
    onUploadingChangeRef.current = onUploadingChange;
  }, [onUploadingChange]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      onUploadingChangeRef.current?.(false);
    };
  }, []);

  useEffect(() => {
    onUploadingChangeRef.current?.(pendingUploads.length > 0);
  }, [pendingUploads.length]);

  const handleSelectFiles = (fileList: FileList | null) => {
    if (!fileList?.length) return;
    const selected = Array.from(fileList);

    if (filesRef.current.length + pendingUploads.length + selected.length > MAX_ATTACHMENTS) {
      toast.error(`Можно прикрепить не более ${MAX_ATTACHMENTS} файлов`);
      return;
    }

    const validFiles: File[] = [];
    for (const file of selected) {
      if (file.size === 0) {
        toast.error(`Файл «${file.name}» пустой`);
        continue;
      }
      if (file.size > MAX_FILE_BYTES) {
        toast.error(`Файл «${file.name}» превышает допустимый размер 10 МБ`);
        continue;
      }
      validFiles.push(file);
    }

    if (validFiles.length === 0) return;

    const entries = validFiles.map((file) => ({
      file,
      pending: { key: crypto.randomUUID(), name: file.name },
    }));

    setPendingUploads((prev) => [...prev, ...entries.map((entry) => entry.pending)]);

    for (const { file, pending } of entries) {
      void uploadFile
        .mutateAsync(file)
        .then((uploaded) => {
          if (!mountedRef.current) return;
          const next = [...filesRef.current, uploaded];
          filesRef.current = next;
          onChangeRef.current?.(next);
        })
        .catch((error) => {
          if (!mountedRef.current) return;
          toast.error(resolveErrorMessage(toApiError(error)));
        })
        .finally(() => {
          if (!mountedRef.current) return;
          setPendingUploads((prev) => prev.filter((item) => item.key !== pending.key));
        });
    }
  };

  const handleDetach = (id: string) => {
    const next = filesRef.current.filter((file) => file.id !== id);
    filesRef.current = next;
    onChange?.(next);
  };

  const images = files.filter((file) => file.is_image);
  const documents = files.filter((file) => !file.is_image);
  const limitReached = files.length + pendingUploads.length >= MAX_ATTACHMENTS;

  return (
    <Flex vertical gap={12}>
      <input
        ref={inputRef}
        type="file"
        multiple
        hidden
        style={{ display: "none" }}
        aria-label="Прикрепить файл"
        disabled={disabled || limitReached}
        onChange={(event) => {
          handleSelectFiles(event.currentTarget.files);
          event.currentTarget.value = "";
        }}
      />
      <div>
        <Button
          icon={<Icon name="upload" />}
          disabled={disabled || limitReached}
          onClick={() => inputRef.current?.click()}
          style={{ minHeight: 44 }}
        >
          Прикрепить файл
        </Button>
      </div>

      {pendingUploads.length > 0 ? (
        <Flex vertical gap={8}>
          {pendingUploads.map((item) => (
            <Flex key={item.key} align="center" gap={8}>
              <Spin size="small" />
              <Typography.Text type="secondary" ellipsis>
                {item.name}
              </Typography.Text>
            </Flex>
          ))}
        </Flex>
      ) : null}

      {images.length > 0 ? (
        <Image.PreviewGroup>
          <Flex gap={8} wrap>
            {images.map((file) => (
              <Flex
                key={file.id}
                vertical
                align="center"
                gap={6}
                style={{
                  padding: 8,
                  borderRadius: token.borderRadius,
                  border: `1px solid ${token.colorBorderSecondary}`,
                  background: token.colorFillQuaternary,
                  width: 112,
                }}
              >
                <Image
                  src={file.url}
                  alt={file.filename}
                  width={64}
                  height={64}
                  style={{ objectFit: "cover", borderRadius: token.borderRadiusSM }}
                />
                <Typography.Text
                  ellipsis={{ tooltip: file.filename }}
                  style={{ maxWidth: 96, fontSize: 12 }}
                >
                  {file.filename}
                </Typography.Text>
                <Button
                  type="text"
                  icon={<Icon name="x" />}
                  aria-label={`Открепить файл ${file.filename}`}
                  disabled={disabled}
                  onClick={() => handleDetach(file.id)}
                  style={{ minWidth: 44, minHeight: 44 }}
                />
              </Flex>
            ))}
          </Flex>
        </Image.PreviewGroup>
      ) : null}

      {documents.length > 0 ? (
        <Flex vertical gap={8}>
          {documents.map((file) => (
            <Flex
              key={file.id}
              align="center"
              justify="space-between"
              gap={8}
              style={{
                padding: "8px 12px",
                borderRadius: token.borderRadius,
                border: `1px solid ${token.colorBorderSecondary}`,
                background: token.colorFillQuaternary,
              }}
            >
              <Flex align="center" gap={8} style={{ minWidth: 0, flex: 1 }}>
                <Icon name="file-text" />
                <Flex vertical style={{ minWidth: 0 }}>
                  <Typography.Text ellipsis={{ tooltip: file.filename }}>
                    {file.filename}
                  </Typography.Text>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    {formatFileSize(file.size_bytes)}
                  </Typography.Text>
                </Flex>
              </Flex>
              <Flex align="center" gap={8}>
                <a
                  href={file.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  aria-label={`Открыть файл ${file.filename}`}
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    justifyContent: "center",
                    minWidth: 44,
                    minHeight: 44,
                    color: token.colorPrimary,
                  }}
                >
                  <Icon name="external-link" />
                </a>
                <Button
                  type="text"
                  icon={<Icon name="x" />}
                  aria-label={`Открепить файл ${file.filename}`}
                  disabled={disabled}
                  onClick={() => handleDetach(file.id)}
                  style={{ minWidth: 44, minHeight: 44 }}
                />
              </Flex>
            </Flex>
          ))}
        </Flex>
      ) : null}
    </Flex>
  );
}
