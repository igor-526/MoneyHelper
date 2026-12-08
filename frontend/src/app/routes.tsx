import { Navigate, type RouteObject } from "react-router-dom";
import { AnalyticsPage } from "@/features/analytics/AnalyticsPage";
import { GuestOnly } from "@/features/auth/GuestOnly";
import { LoginPage } from "@/features/auth/LoginPage";
import { RegisterPage } from "@/features/auth/RegisterPage";
import { useSession } from "@/features/auth/session";
import { RequireAuth } from "@/features/auth/RequireAuth";
import { CategoriesPage } from "@/features/categories/CategoriesPage";
import { ExchangeRatesPage } from "@/features/exchange-rates/ExchangeRatesPage";
import { FixedRatesPage } from "@/features/fixed-rates/FixedRatesPage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { ExpenseDraftProvider } from "@/features/transactions/ai/ExpenseDraftProvider";
import { TransactionsPage } from "@/features/transactions/TransactionsPage";
import { WalletsPage } from "@/features/wallets/WalletsPage";
import { RequireWorkspace } from "@/features/workspaces/RequireWorkspace";
import { AppLayout } from "./layout/AppLayout";
import { NotFoundPage } from "./NotFoundPage";
import { RouteErrorElement } from "./RouteErrorElement";

function AuthenticatedLayout() {
  const { user } = useSession();
  return (
    <ExpenseDraftProvider key={user?.id}>
      <RequireWorkspace>
        <AppLayout />
      </RequireWorkspace>
    </ExpenseDraftProvider>
  );
}

export const routes: RouteObject[] = [
  {
    // Публичные маршруты: авторизованный пользователь сюда не попадает (GuestOnly уводит на «/»).
    element: <GuestOnly />,
    children: [
      { path: "login", element: <LoginPage /> },
      { path: "register", element: <RegisterPage /> },
    ],
  },
  {
    // Все остальные маршруты, включая неизвестные, требуют активную сессию.
    element: (
      <RequireAuth>
        <AuthenticatedLayout />
      </RequireAuth>
    ),
    errorElement: <RouteErrorElement />,
    children: [
      { index: true, element: <Navigate to="/transactions" replace /> },
      { path: "wallets", element: <WalletsPage /> },
      { path: "categories", element: <CategoriesPage /> },
      { path: "transactions", element: <TransactionsPage /> },
      { path: "analytics", element: <AnalyticsPage /> },
      { path: "exchange-rates", element: <ExchangeRatesPage /> },
      { path: "exchange-rates/fixed-rates", element: <FixedRatesPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
