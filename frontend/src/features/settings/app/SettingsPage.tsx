import { Button, Card, Flex, Typography } from "antd";
import { useNavigate } from "react-router-dom";
import styles from "./SettingsPage.module.css";
import { ChangePasswordForm } from "@/features/settings/ui/ChangePasswordForm";
import { hasInstallUi, InstallSection } from "@/features/settings/ui/InstallSection";
import { LogoutButton } from "@/features/settings/ui/LogoutButton";
import { ThemeSwitch } from "@/features/settings/ui/ThemeSwitch";
import { WorkspacesSection } from "@/features/workspaces/ui/WorkspacesSection";
import { useInstallPrompt } from "@/hooks/useInstallPrompt";

export function SettingsPage() {
  const navigate = useNavigate();
  const installPrompt = useInstallPrompt();
  const showInstall = hasInstallUi(installPrompt);

  return (
    <Flex vertical gap={16}>
      <Typography.Title level={3} style={{ margin: 0 }}>
        Настройки
      </Typography.Title>
      <WorkspacesSection
        actions={
          <>
            <Button onClick={() => void navigate("/wallets")}>Кошельки</Button>
            <Button onClick={() => void navigate("/categories")}>Категории</Button>
            <Button onClick={() => void navigate("/products")}>Товары</Button>
          </>
        }
      />
      <Card
        title={
          <Typography.Title level={4} style={{ margin: 0 }}>
            Общие
          </Typography.Title>
        }
      >
        <Flex vertical gap={12}>
          <div className={styles.actions}>
            <div className={showInstall ? styles.theme : styles.themeFull}>
              <ThemeSwitch />
            </div>
            {showInstall ? <InstallSection /> : null}
            <ChangePasswordForm />
            <LogoutButton />
          </div>
          <Typography.Text type="secondary">Версия {__APP_VERSION__}</Typography.Text>
        </Flex>
      </Card>
    </Flex>
  );
}
