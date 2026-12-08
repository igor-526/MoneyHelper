import { Button, Flex, Image, Typography } from "antd";
import { useRef } from "react";
import { Icon, useToast } from "@/shared/ui";

const MAX_PHOTOS = 3;
const MAX_PHOTO_BYTES = 10_000_000;
const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];

export interface ReceiptPhoto {
  id: string;
  file: File;
  url?: string;
}

interface ReceiptPhotosProps {
  photos: ReceiptPhoto[];
  onChange: (photos: ReceiptPhoto[]) => void;
  disabled: boolean;
}

export function ReceiptPhotos({ photos, onChange, disabled }: ReceiptPhotosProps) {
  const input = useRef<HTMLInputElement>(null);
  const toast = useToast();

  function selectPhotos(files: FileList | null) {
    if (!files?.length) return;
    if (photos.length + files.length > MAX_PHOTOS) {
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
    const additions = selected.map((file) => ({
      id: crypto.randomUUID(),
      file,
      url: URL.createObjectURL?.(file),
    }));
    onChange([...photos, ...additions]);
  }

  return (
    <Flex vertical gap={8}>
      <input
        ref={input}
        type="file"
        aria-label="Фотографии чеков"
        accept={PHOTO_TYPES.join(",")}
        hidden
        multiple
        disabled={disabled || photos.length === MAX_PHOTOS}
        onChange={(event) => {
          selectPhotos(event.currentTarget.files);
          event.currentTarget.value = "";
        }}
      />
      <Image.PreviewGroup>
        <Flex gap={8} wrap>
          {photos.map((photo, index) => (
            <Flex key={photo.id} vertical gap={8} align="center">
              <Image
                src={photo.url}
                width={64}
                height={64}
                style={{ objectFit: "cover" }}
                alt={`Фото ${index + 1}: ${photo.file.name}`}
              />
              <Button
                icon={<Icon name="trash-2" />}
                aria-label={`Удалить фото ${index + 1}`}
                disabled={disabled}
                onClick={() => onChange(photos.filter((item) => item.id !== photo.id))}
              />
            </Flex>
          ))}
        </Flex>
      </Image.PreviewGroup>
      <Button
        icon={<Icon name="plus" />}
        disabled={disabled || photos.length === MAX_PHOTOS}
        onClick={() => input.current?.click()}
      >
        Добавить фото
      </Button>
      <Typography.Text type="secondary">До 3 изображений по 10 МБ</Typography.Text>
    </Flex>
  );
}

export function readPhoto(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const data = String(reader.result);
      resolve(data.slice(data.indexOf(",") + 1));
    };
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}
