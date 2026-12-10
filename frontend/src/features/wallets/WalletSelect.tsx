import { Button, Divider, Flex, Select, type SelectProps } from "antd";
import { useState } from "react";
import type { Wallet } from "./Wallet";
import { AttachWalletForm } from "./AttachWalletForm";
import { WalletForm } from "./WalletForm";

export function WalletSelect(props: SelectProps<string>) {
  const [mode, setMode] = useState<"create" | "attach">();
  const [open, setOpen] = useState(false);
  const selectWallet = (wallet: Wallet) =>
    props.onChange?.(wallet.id, { value: wallet.id, label: wallet.name });
  const start = (nextMode: "create" | "attach") => {
    setOpen(false);
    setMode(nextMode);
  };

  return (
    <>
      <Select
        {...props}
        open={open}
        onOpenChange={setOpen}
        popupRender={(menu) => (
          <>
            {menu}
            <Divider style={{ marginBlock: 8 }} />
            <Flex vertical>
              <Button type="text" onClick={() => start("create")}>
                Создать кошелёк
              </Button>
              <Button type="text" onClick={() => start("attach")}>
                Подключить существующий кошелёк
              </Button>
            </Flex>
          </>
        )}
      />
      {mode === "create" ? (
        <WalletForm open onClose={() => setMode(undefined)} onSaved={selectWallet} />
      ) : null}
      {mode === "attach" ? (
        <AttachWalletForm onClose={() => setMode(undefined)} onAttached={selectWallet} />
      ) : null}
    </>
  );
}
