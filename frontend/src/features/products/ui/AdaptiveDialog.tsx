import { Drawer, Modal } from "antd";
import type { ReactNode } from "react";
import { useIsMobile } from "@/hooks/useIsMobile";

export function AdaptiveDialog({
  open,
  title,
  onClose,
  children,
  fullHeight = false,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  fullHeight?: boolean;
}) {
  const isMobile = useIsMobile();
  if (isMobile) {
    return (
      <Drawer
        placement="bottom"
        size={fullHeight ? "100dvh" : "auto"}
        open={open}
        onClose={onClose}
        title={title}
        destroyOnHidden
      >
        {children}
      </Drawer>
    );
  }
  return (
    <Modal open={open} onCancel={onClose} footer={null} width={560} title={title} destroyOnHidden>
      {children}
    </Modal>
  );
}
