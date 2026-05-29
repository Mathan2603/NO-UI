export type LoginMode = 'guest' | 'email' | 'google';

export type IncomeSource = 'Salary' | 'Business' | 'Trading' | 'Rental' | 'Interest' | 'Other';
export type ExpenseCategory =
  | 'Food'
  | 'Fuel'
  | 'Rent'
  | 'EMI'
  | 'Shopping'
  | 'Medical'
  | 'Travel'
  | 'Utilities'
  | 'Entertainment'
  | 'Other';
export type AssetType = 'Bank' | 'Cash' | 'Gold' | 'Stock' | 'Mutual Fund' | 'Property' | 'Vehicle';
export type LiabilityType = 'Personal Loan' | 'Home Loan' | 'Vehicle Loan' | 'Credit Card' | 'Business Loan';

export interface BaseRecord {
  id: string;
  userId: string;
  createdAt: string;
  updatedAt: string;
  deletedAt?: string;
}

export interface User extends BaseRecord {
  name: string;
  email?: string;
  mode: LoginMode;
}

export interface Income extends BaseRecord {
  date: string;
  time: string;
  source: IncomeSource;
  amount: number;
  notes: string;
}

export interface Expense extends BaseRecord {
  date: string;
  time: string;
  category: ExpenseCategory;
  amount: number;
  notes: string;
}

export interface Asset extends BaseRecord {
  assetType: AssetType;
  name: string;
  currentValue: number;
  metadata?: Record<string, string | number>;
}

export interface Liability extends BaseRecord {
  liabilityType: LiabilityType;
  name: string;
  balance: number;
  emi: number;
  interestRate: number;
  startDate: string;
  endDate: string;
}

export interface Goal extends BaseRecord {
  goalName: string;
  targetAmount: number;
  currentAmount: number;
}

export interface FinanceState {
  users: User[];
  activeUserId: string;
  incomes: Income[];
  expenses: Expense[];
  assets: Asset[];
  liabilities: Liability[];
  goals: Goal[];
}
