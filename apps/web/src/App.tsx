import React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LoginCard } from "./components/auth/LoginCard";
import { WorkspacePage } from "./pages/WorkspacePage";
import { useAuthState } from "./stores/authStore";

const queryClient = new QueryClient();

export const App: React.FC = () => {
  const { user, loginSuccess, logout } = useAuthState();

  return (
    <QueryClientProvider client={queryClient}>
      {user ? (
        <WorkspacePage user={user} onLogout={logout} />
      ) : (
        <LoginCard onSuccess={loginSuccess} />
      )}
    </QueryClientProvider>
  );
};

export default App;
