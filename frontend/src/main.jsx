import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import { AuthProvider } from './context/AuthContext';
import { ThemeProvider } from './context/ThemeContext';
import { FeedbackProvider } from './context/ToastContext';
import './styles/global.css';

// Auto-enable lightweight low-RAM mode on <=2GB RAM devices (e.g., Android 7.0 API 24)
if (
  typeof window !== 'undefined' &&
  (localStorage.getItem('hot_low_ram') === 'true' ||
    (typeof navigator !== 'undefined' && navigator.deviceMemory && navigator.deviceMemory <= 2))
) {
  document.documentElement.classList.add('low-ram');
}

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ThemeProvider>
      <FeedbackProvider>
        <AuthProvider>
          <App />
        </AuthProvider>
      </FeedbackProvider>
    </ThemeProvider>
  </React.StrictMode>
);
