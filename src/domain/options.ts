import type { AssetType, ExpenseCategory, IncomeSource, LiabilityType } from './types';

export const incomeSources: IncomeSource[] = ['Salary', 'Business', 'Trading', 'Rental', 'Interest', 'Other'];

export const expenseCategories: ExpenseCategory[] = [
  'Food',
  'Fuel',
  'Rent',
  'EMI',
  'Shopping',
  'Medical',
  'Travel',
  'Utilities',
  'Entertainment',
  'Other',
];

export const assetTypes: AssetType[] = ['Bank', 'Cash', 'Gold', 'Stock', 'Mutual Fund', 'Property', 'Vehicle'];

export const liabilityTypes: LiabilityType[] = [
  'Personal Loan',
  'Home Loan',
  'Vehicle Loan',
  'Credit Card',
  'Business Loan',
];
