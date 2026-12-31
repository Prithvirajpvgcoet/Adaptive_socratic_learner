import { useState } from "react";
import { TokenResponse } from "../api/client";

export interface AuthUser {
  userId: number;
  name: string;
  email: string;
  token: string;
}

function readStoredUser(): AuthUser | null {
  const raw = localStorage.getItem("socratic_user");
  const token = localStorage.getItem("socratic_token");
  if (!raw || !token) return null;
  try {
    return { ...JSON.parse(raw), token };
  } catch {
    return null;
  }
}

export function useAuthState() {
  const [user, setUser] = useState<AuthUser | null>(readStoredUser);

  const loginSuccess = (res: TokenResponse) => {
    const next: AuthUser = {
      userId: res.user_id,
      name: res.name,
      email: res.email,
      token: res.access_token,
    };
    localStorage.setItem("socratic_token", res.access_token);
    localStorage.setItem("socratic_user", JSON.stringify(next));
    setUser(next);
  };

  const logout = () => {
    localStorage.removeItem("socratic_token");
    localStorage.removeItem("socratic_user");
    setUser(null);
  };

  return { user, loginSuccess, logout };
}
