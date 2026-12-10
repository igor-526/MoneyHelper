import { Button, Card, Flex, Typography } from "antd";
import { useNavigate } from "react-router-dom";
import { WorkspacesSection } from "@/features/workspaces/WorkspacesSection";
import { useInstallPrompt } from "@/shared/pwa/installPrompt";
import { ChangePasswordForm } from "./ChangePasswordForm";
import { hasInstallUi, InstallSection } from "./InstallSection";
import { LogoutButton } from "./LogoutButton";
import { ThemeSwitch } from "./ThemeSwitch";
import styles from "./SettingsPage.module.css";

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
