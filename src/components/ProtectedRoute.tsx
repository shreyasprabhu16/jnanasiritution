import React from 'react';
import { Navigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import type { Role } from '../types';

interface ProtectedRouteProps {
  allowedRoles: Role[];
  children: React.ReactNode;
  allowMustChange?: boolean;
}

export const ProtectedRoute: React.FC<ProtectedRouteProps> = ({
  allowedRoles,
  children,
  allowMustChange = false,
}) => {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="flex flex-col items-center gap-3">
          <div className="w-10 h-10 border-4 border-royal-600 border-t-transparent rounded-full animate-spin" />
          <p className="text-sm font-medium text-slate-600">Verifying secure session...</p>
        </div>
      </div>
    );
  }

  if (!user) {
    if (allowedRoles.includes('ADMIN') && allowedRoles.length === 1) return <Navigate to="/admin/login" replace />;
    if (allowedRoles.includes('TEACHER') && allowedRoles.length === 1) return <Navigate to="/teacher/login" replace />;
    return <Navigate to="/student/login" replace />;
  }

  if (!allowedRoles.includes(user.role)) {
    if (user.role === 'ADMIN') return <Navigate to="/admin/dashboard" replace />;
    if (user.role === 'TEACHER') return <Navigate to="/teacher/dashboard" replace />;
    return <Navigate to="/student/dashboard" replace />;
  }

  if (!allowMustChange && user.must_change_password) {
    return <Navigate to="/change-password" replace />;
  }

  return <>{children}</>;
};
