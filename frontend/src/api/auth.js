import { api } from './client';

export const login = (username, password) => api.post('/api/auth/login', { username, password });
export const register = (data) => api.post('/api/auth/register', data);
export const logout = async () => {
  try {
    return await api.post('/api/auth/logout', {});
  } finally {
    localStorage.removeItem('hot_session_token');
  }
};
export const getMe = () => api.get('/api/auth/me');
export const getProfile = () => api.get('/api/auth/profile');
export const getAppMeta = () => api.get('/api/app/meta');
export const changePassword = (current_password, new_password, confirm_password) =>
  api.post('/api/auth/change-password', { current_password, new_password, confirm_password });
