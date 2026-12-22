import React, { createContext, useContext, useEffect, useState, useCallback } from 'react';
import { apiRequest, setCsrfToken } from '../api/client';
import type { Role, UserProfile } from '../types';

interface AuthContextValue {
  user: UserProfile | null;
  loading: boolean;
  refreshUser: () => Promise<UserProfile | null>;
  login: (role: Role, username: string, password: string) => Promise<{ user: UserProfile; mustChangePassword: boolean }>;
  logout: () => Promise<void>;
  setUser: (u: UserProfile | null) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async (): Promise<UserProfile | null> => {
    try {
      const res = await apiRequest<{ user: UserProfile; csrf_token?: string }>('/auth/me');
      if (res.csrf_token) setCsrfToken(res.csrf_token);
      setUser(res.user);
      return res.user;
    } catch {
      setUser(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const login = async (role: Role, username: string, password: string) => {
    const endpoint =
      role === 'ADMIN'
        ? '/auth/admin/login'
        : role === 'TEACHER'
        ? '/auth/teacher/login'
        : '/auth/student/login';
    const res = await apiRequest<{
      user: UserProfile;
      must_change_password: boolean;
      csrf_token?: string;
    }>(endpoint, {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    });
    if (res.csrf_token) setCsrfToken(res.csrf_token);
    setUser(res.user);
    return { user: res.user, mustChangePassword: res.must_change_password };
  };

  const logout = async () => {
    try {
      await apiRequest('/auth/logout', { method: 'POST' });
    } catch {
      // ignore
    }
    setCsrfToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, refreshUser, login, logout, setUser }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
