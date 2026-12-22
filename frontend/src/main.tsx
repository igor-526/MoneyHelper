import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter } from "react-router-dom";
import "./index.css";
import { createSingleFlightRefresh, FetchApiClient } from "./api";
import { App } from "./app/App";
import { routes } from "./app/routes";
import { API_URL } from "./lib/env";
import { startInstallPromptCapture } from "./lib/pwa/installPrompt";

// Событие установки PWA приходит один раз и рано: перехватываем его при старте
startInstallPromptCapture();

const router = createBrowserRouter(routes);
const apiClient = new FetchApiClient({
  baseUrl: API_URL,
  onUnauthorized: createSingleFlightRefresh(API_URL),
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App apiClient={apiClient} router={router} />
  </StrictMode>,
);
