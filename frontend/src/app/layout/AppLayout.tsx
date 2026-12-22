import { Outlet } from "react-router-dom";
import { DesktopShell } from "./DesktopShell";
import { MobileShell } from "./MobileShell";
import { useIsMobile } from "@/hooks/useIsMobile";

export function AppLayout() {
  const isMobile = useIsMobile();
  const Shell = isMobile ? MobileShell : DesktopShell;
  return (
    <Shell>
      <Outlet />
    </Shell>
  );
}
