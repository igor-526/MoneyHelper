import { Button, Card, Flex, Typography } from "antd";
import { useNavigate } from "react-router-dom";
import { WorkspacesSection } from "@/features/workspaces/WorkspacesSection";
import { ChangePasswordForm } from "./ChangePasswordForm";
import { InstallSection } from "./InstallSection";
import { LogoutButton } from "./LogoutButton";
import { ThemeSwitch } from "./ThemeSwitch";
import styles from "./SettingsPage.module.css";

export function SettingsPage() {
  const navigate = useNavigate();

  return (
    <Flex vertical gap={16}>
      <Typography.Title level={3} style={{ margin: 0 }}>
        Настройки
      </Typography.Title>
      <Card
        title={
          <Typography.Title level={4} style={{ margin: 0 }}>
            Воркспейсы
          </Typography.Title>
        }
      >
        <WorkspacesSection
          actions={<Button onClick={() => void navigate("/categories")}>Категории</Button>}
        />
      </Card>
      <Card
        title={
          <Typography.Title level={4} style={{ margin: 0 }}>
            Общие
          </Typography.Title>
        }
      >
        <Flex vertical gap={12}>
          <div className={styles.actions}>
            <ChangePasswordForm />
            <LogoutButton />
            <InstallSection />
            <div className={styles.theme}>
              <ThemeSwitch />
            </div>
          </div>
          <Typography.Text type="secondary">Версия {__APP_VERSION__}</Typography.Text>
        </Flex>
      </Card>
    </Flex>
  );
}
