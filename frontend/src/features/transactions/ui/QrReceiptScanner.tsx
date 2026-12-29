import { Alert, Button, Flex, Spin, Typography } from "antd";
import { useEffect, useRef, useState } from "react";
import { ExpenseDialog } from "./ExpenseDialog";
import { useValidateQrReceipt } from "@/features/transactions/hooks/useExpenseJobs";
import { useReceiptCamera } from "@/features/transactions/hooks/useReceiptCamera";
import { useToast } from "@/hooks/useToast";
import { resolveErrorMessage, toApiError } from "@/lib/errors";
import type { QrReceipt } from "@/types/api/expenseJobs";

interface Props {
  onClose: () => void;
  onValidated: (qrraw: string, receipt: QrReceipt) => void;
}

export function QrReceiptScanner({ onClose, onValidated }: Props) {
  const validation = useRef<AbortController>(null);
  const [captured, setCaptured] = useState(false);
  const [error, setError] = useState<string>();
  const validate = useValidateQrReceipt();
  const toast = useToast();

  useEffect(() => () => validation.current?.abort(), []);

  function report(message: string) {
    setError(message);
    toast.error(message);
  }

  async function read(qrraw: string) {
    if (validation.current) return;
    const controller = new AbortController();
    validation.current = controller;
    setCaptured(true);
    try {
      const receipt = await validate.mutateAsync({ qrraw, signal: controller.signal });
      if (!controller.signal.aborted) onValidated(qrraw, receipt);
    } catch (error) {
      if (controller.signal.aborted) return;
      const apiError = toApiError(error);
      report(
        apiError.status === 400
          ? "QR-код российского чека прихода некорректен."
          : resolveErrorMessage(apiError),
      );
    } finally {
      validation.current = null;
    }
  }

  function rescan() {
    setCaptured(false);
    setError(undefined);
  }

  // validate.isPending обновляется с задержкой, поэтому камеру держит выключенной captured
  const scanning = !captured && !validate.isPending && !error;
  const videoRef = useReceiptCamera(scanning, (qrraw) => void read(qrraw), report);

  return (
    <ExpenseDialog title="Сканировать QR (Россия)" onClose={onClose}>
      <Flex vertical gap={12}>
        {scanning && <Typography.Text>Наведите камеру на QR-код чека.</Typography.Text>}
        <video
          ref={videoRef}
          playsInline
          muted
          hidden={!scanning}
          style={{ width: "100%", maxHeight: "56dvh", objectFit: "contain" }}
          aria-label="Изображение с камеры"
        />
        {validate.isPending && (
          <Spin tip="Проверяем QR-код">
            <div style={{ minHeight: 64 }} />
          </Spin>
        )}
        {error && (
          <>
            <Alert type="error" title={error} />
            <Button type="primary" block onClick={rescan}>
              Сканировать снова
            </Button>
          </>
        )}
        <Button block onClick={onClose}>
          Отмена
        </Button>
      </Flex>
    </ExpenseDialog>
  );
}
