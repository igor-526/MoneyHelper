import { Drawer, Flex, Image, Modal, Typography, theme } from "antd";
import { useIsMobile } from "@/hooks/useIsMobile";
import { formatFileSize } from "@/lib/fileSize";
import type { FileAttachment } from "@/types/api/files";
import { Icon } from "@/ui";

export interface FileAttachmentsViewerProps {
  open: boolean;
  onClose: () => void;
  files: FileAttachment[];
}

/** Быстрый просмотр вложений операции: фото во встроенном просмотрщике, документы по ссылке. */
export function FileAttachmentsViewer({ open, onClose, files }: FileAttachmentsViewerProps) {
  const isMobile = useIsMobile();
  const { token } = theme.useToken();

  const images = files.filter((file) => file.is_image);
  const documents = files.filter((file) => !file.is_image);

  const content = (
    <Flex vertical gap={16}>
      {images.length > 0 ? (
        <Image.PreviewGroup>
          <Flex gap={12} wrap>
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
                  width={80}
                  height={80}
                  style={{ objectFit: "cover", borderRadius: token.borderRadiusSM }}
                />
                <Typography.Text
                  ellipsis={{ tooltip: file.filename }}
                  style={{ maxWidth: 96, fontSize: 12 }}
                >
                  {file.filename}
                </Typography.Text>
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
            </Flex>
          ))}
        </Flex>
      ) : null}
    </Flex>
  );

  return isMobile ? (
    <Drawer placement="bottom" size="75dvh" open={open} onClose={onClose} title="Вложения">
      {content}
    </Drawer>
  ) : (
    <Modal
      open={open}
      onCancel={onClose}
      footer={null}
      width={640}
      title="Вложения"
      destroyOnHidden
    >
      {content}
    </Modal>
  );
}
