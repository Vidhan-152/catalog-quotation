import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { App } from "./app/App";
import { BasketProvider, OrderSessionProvider } from "./app/context";
import { ToastProvider } from "./components/ui";
import { ThemeProvider } from "./app/theme";
import "./styles/global.css";

const client = new QueryClient({
  defaultOptions: { queries: { staleTime: 10_000, refetchOnWindowFocus: true }, mutations: { retry: false } },
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ThemeProvider>
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <ToastProvider>
          <BasketProvider>
            <OrderSessionProvider>
              <App />
            </OrderSessionProvider>
          </BasketProvider>
        </ToastProvider>
      </BrowserRouter>
    </QueryClientProvider>
    </ThemeProvider>
  </React.StrictMode>,
);
