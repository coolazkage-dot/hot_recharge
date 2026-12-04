import { api } from './client';

export const getChain = () => api.get('/api/app/blockchain/chain');
export const verifyChain = () => api.get('/api/app/blockchain/verify');
export const getLatestBlock = () => api.get('/api/app/blockchain/latest');
