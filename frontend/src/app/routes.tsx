import { Navigate, type RouteObject } from "react-router-dom";
import { NotFoundPage } from "./NotFoundPage";
import { RouteErrorElement } from "./RouteErrorElement";
import { AppLayout } from "./layout/AppLayout";
import { AnalyticsPage } from "@/features/analytics/app/AnalyticsPage";
import { GuestOnly } from "@/features/auth/app/GuestOnly";
import { LoginPage } from "@/features/auth/app/LoginPage";
import { RegisterPage } from "@/features/auth/app/RegisterPage";
import { RequireAuth } from "@/features/auth/app/RequireAuth";
import { useSession } from "@/features/auth/hooks/session";
import { CategoriesPage } from "@/features/categories/app/CategoriesPage";
import { ProductsPage } from "@/features/products/app/ProductsPage";
import { ExchangeRatesPage } from "@/features/exchange-rates/app/ExchangeRatesPage";
import { SettingsPage } from "@/features/settings/app/SettingsPage";
import { TransactionsPage } from "@/features/transactions/app/TransactionsPage";
import { ExpenseDraftProvider } from "@/features/transactions/hooks/ExpenseDraftProvider";
import { WalletsPage } from "@/features/wallets/app/WalletsPage";
import { RequireWorkspace } from "@/features/workspaces/app/RequireWorkspace";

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
      { path: "products", element: <ProductsPage /> },
      { path: "transactions", element: <TransactionsPage /> },
      { path: "analytics", element: <AnalyticsPage /> },
      { path: "exchange-rates", element: <ExchangeRatesPage /> },
      {
        path: "exchange-rates/fixed-rates",
        element: <Navigate to="/exchange-rates?tab=fixed-rates" replace />,
      },
      { path: "settings", element: <SettingsPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
