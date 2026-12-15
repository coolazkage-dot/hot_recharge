import React from 'react';
import { BrowserRouter, HashRouter, Routes, Route, Navigate } from 'react-router-dom';
import { useAuth } from './context/AuthContext';
import Login from './pages/Login';
import Register from './pages/Register';
import Recharge from './pages/Recharge';
import ZesaPage from './pages/ZesaPage';
import Payments from './pages/Payments';
import Wallet from './pages/Wallet';
import VirtualCards from './pages/VirtualCards';
import Security from './pages/Security';
import BlockchainExplorer from './pages/BlockchainExplorer';
import History from './pages/History';
import Wallpapers from './pages/Wallpapers';
import SendMoney from './pages/SendMoney';
import ReceiveMoney from './pages/ReceiveMoney';
import AppLockGate from './components/Security/AppLockGate';

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100vh', color: 'var(--text-main)' }}>
        Loading HOT Recharge...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <AppLockGate>{children}</AppLockGate>;
}

function PublicRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (user) {
    return <Navigate to="/" replace />;
  }
  return children;
}

const isStandaloneMobile =
  typeof window !== 'undefined' &&
  (window.location.protocol === 'capacitor:' ||
    window.location.protocol === 'file:' ||
    import.meta.env.MODE === 'mobile');

export default function App() {
  const Router = isStandaloneMobile ? HashRouter : BrowserRouter;
  const routerProps = isStandaloneMobile ? {} : { basename: '/app' };

  return (
    <Router {...routerProps}>
      <Routes>
        <Route path="/login" element={<PublicRoute><Login /></PublicRoute>} />
        <Route path="/register" element={<PublicRoute><Register /></PublicRoute>} />

        <Route path="/" element={<ProtectedRoute><Recharge /></ProtectedRoute>} />
        <Route path="/send" element={<ProtectedRoute><SendMoney /></ProtectedRoute>} />
        <Route path="/receive" element={<ProtectedRoute><ReceiveMoney /></ProtectedRoute>} />
        <Route path="/zesa" element={<ProtectedRoute><ZesaPage /></ProtectedRoute>} />
        <Route path="/payments" element={<ProtectedRoute><Payments /></ProtectedRoute>} />
        <Route path="/wallet" element={<ProtectedRoute><Wallet /></ProtectedRoute>} />
        <Route path="/cards" element={<ProtectedRoute><VirtualCards /></ProtectedRoute>} />
        <Route path="/security" element={<ProtectedRoute><Security /></ProtectedRoute>} />
        <Route path="/chain" element={<ProtectedRoute><BlockchainExplorer /></ProtectedRoute>} />
        <Route path="/history" element={<ProtectedRoute><History /></ProtectedRoute>} />
        <Route path="/wallpapers" element={<ProtectedRoute><Wallpapers /></ProtectedRoute>} />

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Router>
  );
}
