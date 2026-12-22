import { Button, Flex, Image, Spin, Typography } from "antd";
import { useRef } from "react";
import { useToast } from "@/hooks/useToast";
import type { FileAttachment } from "@/types/api/files";
import { Icon } from "@/ui";

const MAX_PHOTOS = 3;
const MAX_PHOTO_BYTES = 10_000_000;
const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];

interface PendingUpload {
  key: string;
  name: string;
}

interface ReceiptPhotosProps {
  photos: FileAttachment[];
  pendingUploads: PendingUpload[];
  onChange: (photos: FileAttachment[]) => void;
  onSelectFiles: (files: File[]) => void;
  disabled: boolean;
}

export function ReceiptPhotos({
  photos,
  pendingUploads,
  onChange,
  onSelectFiles,
  disabled,
}: ReceiptPhotosProps) {
  const input = useRef<HTMLInputElement>(null);
  const toast = useToast();

  function selectPhotos(files: FileList | null) {
    if (!files?.length) return;
    if (photos.length + pendingUploads.length + files.length > MAX_PHOTOS) {
      toast.error("Можно добавить до трёх изображений");
      return;
    }
    const selected = Array.from(files);
    if (selected.some((file) => !PHOTO_TYPES.includes(file.type))) {
      toast.error("Выберите изображения JPEG, PNG или WebP");
      return;
    }
    if (selected.some((file) => file.size === 0 || file.size > MAX_PHOTO_BYTES)) {
      toast.error("Размер каждого изображения должен быть больше нуля и не превышать 10 МБ");
      return;
    }

    onSelectFiles(selected);
  }

  function removePhoto(id: string) {
    onChange(photos.filter((item) => item.id !== id));
  }

  const limitReached = photos.length + pendingUploads.length >= MAX_PHOTOS;

  return (
    <Flex vertical gap={8}>
      <input
        ref={input}
        type="file"
        aria-label="Фотографии чеков"
        accept={PHOTO_TYPES.join(",")}
        hidden
        style={{ display: "none" }}
        multiple
        disabled={disabled || limitReached}
        onChange={(event) => {
          selectPhotos(event.currentTarget.files);
          event.currentTarget.value = "";
        }}
      />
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
      <Image.PreviewGroup>
        <Flex gap={8} wrap>
          {photos.map((photo, index) => (
            <Flex key={photo.id} vertical gap={8} align="center">
              <Image
                src={photo.url}
                width={64}
                height={64}
                style={{ objectFit: "cover" }}
                alt={`Фото ${index + 1}: ${photo.filename}`}
              />
              <Button
                icon={<Icon name="trash-2" />}
                aria-label={`Удалить фото ${index + 1}`}
                disabled={disabled}
                onClick={() => removePhoto(photo.id)}
              />
            </Flex>
          ))}
        </Flex>
      </Image.PreviewGroup>
      <Button
        icon={<Icon name="plus" />}
        disabled={disabled || limitReached}
        onClick={() => input.current?.click()}
      >
        Добавить фото
      </Button>
      <Typography.Text type="secondary">До 3 изображений по 10 МБ</Typography.Text>
    </Flex>
  );
}
