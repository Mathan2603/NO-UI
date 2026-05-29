import AsyncStorage from '@react-native-async-storage/async-storage';
import type { FinanceState } from '../domain/types';

const STORAGE_KEY = 'finance-tracker-state-v1';

const now = () => new Date().toISOString();

export const createInitialState = (): FinanceState => {
  const userId = 'guest-user';
  return {
    users: [
      {
        id: userId,
        userId,
        name: 'Guest User',
        mode: 'guest',
        createdAt: now(),
        updatedAt: now(),
      },
    ],
    activeUserId: userId,
    incomes: [],
    expenses: [],
    assets: [],
    liabilities: [],
    goals: [],
  };
};

export const loadFinanceState = async (): Promise<FinanceState> => {
  const saved = await AsyncStorage.getItem(STORAGE_KEY);
  if (!saved) return createInitialState();
  return JSON.parse(saved) as FinanceState;
};

export const saveFinanceState = (state: FinanceState) => AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(state));
