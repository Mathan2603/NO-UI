import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { calculateTotals, goalCompletion, groupExpensesByCategory, groupIncomeBySource } from '../src/domain/calculations.ts';
import type { Asset, Expense, Goal, Income, Liability } from '../src/domain/types.ts';

const base = { createdAt: '2026-05-01T00:00:00.000Z', updatedAt: '2026-05-01T00:00:00.000Z', userId: 'u1' };

describe('finance calculations', () => {
  it('calculates assets, liabilities, monthly cash flow, net worth, and savings rate', () => {
    const incomes: Income[] = [
      { ...base, id: 'i1', date: '2026-05-10', time: '10:00', source: 'Salary', amount: 100000, notes: '' },
      { ...base, id: 'i2', date: '2026-04-10', time: '10:00', source: 'Business', amount: 50000, notes: '' },
    ];
    const expenses: Expense[] = [
      { ...base, id: 'e1', date: '2026-05-11', time: '11:00', category: 'Food', amount: 10000, notes: '' },
      { ...base, id: 'e2', date: '2026-05-12', time: '12:00', category: 'EMI', amount: 30000, notes: '' },
    ];
    const assets: Asset[] = [
      { ...base, id: 'a1', assetType: 'Bank', name: 'Savings', currentValue: 250000 },
      { ...base, id: 'a2', assetType: 'Gold', name: 'Gold', currentValue: 150000 },
    ];
    const liabilities: Liability[] = [
      {
        ...base,
        id: 'l1',
        liabilityType: 'Home Loan',
        name: 'Flat loan',
        balance: 100000,
        emi: 30000,
        interestRate: 8.5,
        startDate: '2026-01-01',
        endDate: '2036-01-01',
      },
    ];

    assert.deepEqual(calculateTotals(incomes, expenses, assets, liabilities, '2026-05'), {
      totalAssets: 400000,
      totalLiabilities: 100000,
      netWorth: 300000,
      monthlyIncome: 100000,
      monthlyExpenses: 40000,
      savings: 60000,
      savingsRate: 60,
    });
  });

  it('groups reports and excludes soft-deleted records', () => {
    const expenses: Expense[] = [
      { ...base, id: 'e1', date: '2026-05-01', time: '10:00', category: 'Food', amount: 500, notes: '' },
      { ...base, id: 'e2', date: '2026-05-02', time: '10:00', category: 'Food', amount: 700, notes: '', deletedAt: '2026-05-03' },
      { ...base, id: 'e3', date: '2026-05-03', time: '10:00', category: 'Fuel', amount: 300, notes: '' },
    ];
    const incomes: Income[] = [
      { ...base, id: 'i1', date: '2026-05-01', time: '10:00', source: 'Salary', amount: 1000, notes: '' },
      { ...base, id: 'i2', date: '2026-05-02', time: '10:00', source: 'Trading', amount: 2000, notes: '' },
    ];

    assert.deepEqual(groupExpensesByCategory(expenses, '2026-05'), { Food: 500, Fuel: 300 });
    assert.deepEqual(groupIncomeBySource(incomes, '2026-05'), { Salary: 1000, Trading: 2000 });
  });

  it('caps goal completion at 100%', () => {
    const goal: Goal = { ...base, id: 'g1', goalName: 'Emergency Fund', targetAmount: 500000, currentAmount: 600000 };
    assert.equal(goalCompletion(goal), 100);
  });
});
