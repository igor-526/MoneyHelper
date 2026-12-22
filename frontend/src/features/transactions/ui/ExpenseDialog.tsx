import { Drawer, Modal } from "antd";
import type { ReactNode } from "react";
import { useIsMobile } from "@/hooks/useIsMobile";

export function ExpenseDialog({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const isMobile = useIsMobile();
  return isMobile ? (
    <Drawer placement="bottom" size="85dvh" open title={title} onClose={onClose}>
      {children}
    </Drawer>
  ) : (
    <Modal open title={title} onCancel={onClose} footer={null} width={720}>
      {children}
    </Modal>
  );
}
