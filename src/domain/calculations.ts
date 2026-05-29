import type { Asset, Expense, Goal, Income, Liability } from './types';

const isActive = <T extends { deletedAt?: string }>(record: T) => !record.deletedAt;
const sum = (values: number[]) => values.reduce((total, value) => total + value, 0);

export const monthKey = (date: Date = new Date()) => date.toISOString().slice(0, 7);

export const isInMonth = (date: string, selectedMonth: string) => date.startsWith(selectedMonth);

export const calculateTotals = (
  incomes: Income[],
  expenses: Expense[],
  assets: Asset[],
  liabilities: Liability[],
  selectedMonth = monthKey(),
) => {
  const activeIncomes = incomes.filter(isActive);
  const activeExpenses = expenses.filter(isActive);
  const activeAssets = assets.filter(isActive);
  const activeLiabilities = liabilities.filter(isActive);

  const totalAssets = sum(activeAssets.map((asset) => asset.currentValue));
  const totalLiabilities = sum(activeLiabilities.map((liability) => liability.balance));
  const monthlyIncome = sum(
    activeIncomes.filter((income) => isInMonth(income.date, selectedMonth)).map((income) => income.amount),
  );
  const monthlyExpenses = sum(
    activeExpenses.filter((expense) => isInMonth(expense.date, selectedMonth)).map((expense) => expense.amount),
  );
  const savings = monthlyIncome - monthlyExpenses;
  const savingsRate = monthlyIncome === 0 ? 0 : (savings / monthlyIncome) * 100;

  return {
    totalAssets,
    totalLiabilities,
    netWorth: totalAssets - totalLiabilities,
    monthlyIncome,
    monthlyExpenses,
    savings,
    savingsRate,
  };
};

export const groupExpensesByCategory = (expenses: Expense[], selectedMonth = monthKey()) =>
  expenses.filter(isActive).filter((expense) => isInMonth(expense.date, selectedMonth)).reduce<Record<string, number>>(
    (groups, expense) => ({ ...groups, [expense.category]: (groups[expense.category] ?? 0) + expense.amount }),
    {},
  );

export const groupIncomeBySource = (incomes: Income[], selectedMonth = monthKey()) =>
  incomes.filter(isActive).filter((income) => isInMonth(income.date, selectedMonth)).reduce<Record<string, number>>(
    (groups, income) => ({ ...groups, [income.source]: (groups[income.source] ?? 0) + income.amount }),
    {},
  );

export const goalCompletion = (goal: Goal) => {
  if (goal.targetAmount <= 0) return 0;
  return Math.min(100, (goal.currentAmount / goal.targetAmount) * 100);
};
