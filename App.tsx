import React, { useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Platform,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { calculateTotals, goalCompletion, groupExpensesByCategory, groupIncomeBySource } from './src/domain/calculations';
import { assetTypes, expenseCategories, incomeSources, liabilityTypes } from './src/domain/options';
import { displayDate, formatINR, timeInput, todayInput } from './src/domain/format';
import { createInitialState, loadFinanceState, saveFinanceState } from './src/storage/localStore';
import type {
  Asset,
  AssetType,
  Expense,
  ExpenseCategory,
  FinanceState,
  Goal,
  Income,
  IncomeSource,
  Liability,
  LiabilityType,
} from './src/domain/types';

type Section = 'dashboard' | 'income' | 'expenses' | 'assets' | 'liabilities' | 'goals' | 'reports';
type EditableRecord = Income | Expense | Asset | Liability | Goal;

const userId = 'guest-user';
const nowIso = () => new Date().toISOString();
const newId = () => `${Date.now()}-${Math.random().toString(36).slice(2)}`;
const parseAmount = (value: string) => Number(value.replace(/,/g, '')) || 0;

const defaultIncome = () => ({ date: todayInput(), time: timeInput(), source: 'Salary' as IncomeSource, amount: '', notes: '' });
const defaultExpense = () => ({ date: todayInput(), time: timeInput(), category: 'Food' as ExpenseCategory, amount: '', notes: '' });
const defaultAsset = () => ({ assetType: 'Bank' as AssetType, name: '', currentValue: '', extraLabel: 'Bank Name' });
const defaultLiability = () => ({
  liabilityType: 'Personal Loan' as LiabilityType,
  name: '',
  balance: '',
  emi: '',
  interestRate: '',
  startDate: todayInput(),
  endDate: todayInput(),
});
const defaultGoal = () => ({ goalName: '', targetAmount: '', currentAmount: '' });

export default function App() {
  const [state, setState] = useState<FinanceState>(createInitialState());
  const [section, setSection] = useState<Section>('dashboard');
  const [selectedMonth, setSelectedMonth] = useState(todayInput().slice(0, 7));
  const [editing, setEditing] = useState<{ type: Section; id: string } | null>(null);
  const [incomeForm, setIncomeForm] = useState(defaultIncome());
  const [expenseForm, setExpenseForm] = useState(defaultExpense());
  const [assetForm, setAssetForm] = useState(defaultAsset());
  const [liabilityForm, setLiabilityForm] = useState(defaultLiability());
  const [goalForm, setGoalForm] = useState(defaultGoal());

  useEffect(() => {
    loadFinanceState().then(setState).catch(() => setState(createInitialState()));
  }, []);

  useEffect(() => {
    saveFinanceState(state).catch(() => undefined);
  }, [state]);

  const totals = useMemo(
    () => calculateTotals(state.incomes, state.expenses, state.assets, state.liabilities, selectedMonth),
    [state, selectedMonth],
  );
  const expenseReport = useMemo(() => groupExpensesByCategory(state.expenses, selectedMonth), [state.expenses, selectedMonth]);
  const incomeReport = useMemo(() => groupIncomeBySource(state.incomes, selectedMonth), [state.incomes, selectedMonth]);

  const upsert = <T extends EditableRecord>(collection: keyof FinanceState, record: T) => {
    setState((current) => {
      const records = current[collection] as T[];
      const exists = records.some((item) => item.id === record.id);
      return {
        ...current,
        [collection]: exists ? records.map((item) => (item.id === record.id ? record : item)) : [record, ...records],
      };
    });
    setEditing(null);
  };

  const softDelete = (collection: keyof FinanceState, id: string) => {
    setState((current) => ({
      ...current,
      [collection]: (current[collection] as EditableRecord[]).map((record) =>
        record.id === id ? { ...record, deletedAt: nowIso(), updatedAt: nowIso() } : record,
      ),
    }));
  };

  const restore = (collection: keyof FinanceState, id: string) => {
    setState((current) => ({
      ...current,
      [collection]: (current[collection] as EditableRecord[]).map((record) => {
        if (record.id !== id) return record;
        const { deletedAt, ...restored } = record;
        return { ...restored, updatedAt: nowIso() };
      }),
    }));
  };

  const confirmDelete = (collection: keyof FinanceState, id: string) => {
    if (Platform.OS === 'web') {
      softDelete(collection, id);
      return;
    }
    Alert.alert('Move to trash?', 'You can restore this record later.', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Delete', style: 'destructive', onPress: () => softDelete(collection, id) },
    ]);
  };

  const startEditIncome = (record: Income) => {
    setIncomeForm({ date: record.date, time: record.time, source: record.source, amount: String(record.amount), notes: record.notes });
    setEditing({ type: 'income', id: record.id });
    setSection('income');
  };
  const startEditExpense = (record: Expense) => {
    setExpenseForm({ date: record.date, time: record.time, category: record.category, amount: String(record.amount), notes: record.notes });
    setEditing({ type: 'expenses', id: record.id });
    setSection('expenses');
  };
  const startEditAsset = (record: Asset) => {
    setAssetForm({ assetType: record.assetType, name: record.name, currentValue: String(record.currentValue), extraLabel: assetNameLabel(record.assetType) });
    setEditing({ type: 'assets', id: record.id });
    setSection('assets');
  };
  const startEditLiability = (record: Liability) => {
    setLiabilityForm({
      liabilityType: record.liabilityType,
      name: record.name,
      balance: String(record.balance),
      emi: String(record.emi),
      interestRate: String(record.interestRate),
      startDate: record.startDate,
      endDate: record.endDate,
    });
    setEditing({ type: 'liabilities', id: record.id });
    setSection('liabilities');
  };
  const startEditGoal = (record: Goal) => {
    setGoalForm({ goalName: record.goalName, targetAmount: String(record.targetAmount), currentAmount: String(record.currentAmount) });
    setEditing({ type: 'goals', id: record.id });
    setSection('goals');
  };

  const saveIncome = () => {
    const existing = state.incomes.find((item) => item.id === editing?.id);
    upsert('incomes', {
      id: existing?.id ?? newId(),
      userId,
      date: incomeForm.date,
      time: incomeForm.time,
      source: incomeForm.source,
      amount: parseAmount(incomeForm.amount),
      notes: incomeForm.notes,
      createdAt: existing?.createdAt ?? nowIso(),
      updatedAt: nowIso(),
      deletedAt: existing?.deletedAt,
    });
    setIncomeForm(defaultIncome());
  };

  const saveExpense = () => {
    const existing = state.expenses.find((item) => item.id === editing?.id);
    upsert('expenses', {
      id: existing?.id ?? newId(),
      userId,
      date: expenseForm.date,
      time: expenseForm.time,
      category: expenseForm.category,
      amount: parseAmount(expenseForm.amount),
      notes: expenseForm.notes,
      createdAt: existing?.createdAt ?? nowIso(),
      updatedAt: nowIso(),
      deletedAt: existing?.deletedAt,
    });
    setExpenseForm(defaultExpense());
  };

  const saveAsset = () => {
    const existing = state.assets.find((item) => item.id === editing?.id);
    upsert('assets', {
      id: existing?.id ?? newId(),
      userId,
      assetType: assetForm.assetType,
      name: assetForm.name || assetForm.assetType,
      currentValue: parseAmount(assetForm.currentValue),
      createdAt: existing?.createdAt ?? nowIso(),
      updatedAt: nowIso(),
      deletedAt: existing?.deletedAt,
    });
    setAssetForm(defaultAsset());
  };

  const saveLiability = () => {
    const existing = state.liabilities.find((item) => item.id === editing?.id);
    upsert('liabilities', {
      id: existing?.id ?? newId(),
      userId,
      liabilityType: liabilityForm.liabilityType,
      name: liabilityForm.name || liabilityForm.liabilityType,
      balance: parseAmount(liabilityForm.balance),
      emi: parseAmount(liabilityForm.emi),
      interestRate: parseAmount(liabilityForm.interestRate),
      startDate: liabilityForm.startDate,
      endDate: liabilityForm.endDate,
      createdAt: existing?.createdAt ?? nowIso(),
      updatedAt: nowIso(),
      deletedAt: existing?.deletedAt,
    });
    setLiabilityForm(defaultLiability());
  };

  const saveGoal = () => {
    const existing = state.goals.find((item) => item.id === editing?.id);
    upsert('goals', {
      id: existing?.id ?? newId(),
      userId,
      goalName: goalForm.goalName || 'Financial Goal',
      targetAmount: parseAmount(goalForm.targetAmount),
      currentAmount: parseAmount(goalForm.currentAmount),
      createdAt: existing?.createdAt ?? nowIso(),
      updatedAt: nowIso(),
      deletedAt: existing?.deletedAt,
    });
    setGoalForm(defaultGoal());
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar style="dark" />
      <ScrollView contentContainerStyle={styles.container}>
        <View style={styles.hero}>
          <Text style={styles.eyebrow}>Guest Mode • Offline local storage</Text>
          <Text style={styles.title}>Personal Finance & Net Worth Tracker</Text>
          <Text style={styles.subtitle}>Track income, expenses, assets, liabilities, goals, cash flow, and net worth.</Text>
        </View>

        <View style={styles.loginCard}>
          <Text style={styles.cardTitle}>Login</Text>
          <Text style={styles.muted}>Google Login and Email Login are ready product paths; Guest Mode is active for offline personal use.</Text>
          <View style={styles.rowWrap}>
            <Chip label="Google Login" />
            <Chip label="Email Login" />
            <Chip label="Guest Mode Active" active />
          </View>
        </View>

        <Nav active={section} onChange={setSection} />

        {section === 'dashboard' && (
          <View>
            <Text style={styles.sectionTitle}>Dashboard</Text>
            <View style={styles.dateCard}>
              <Text style={styles.muted}>Current Date & Time</Text>
              <Text style={styles.bigText}>{displayDate(todayInput())}</Text>
              <Text style={styles.bigText}>{timeInput()}</Text>
              <Text style={styles.muted}>New records auto-fill current system date and time; both fields are editable for older entries.</Text>
            </View>
            <View style={styles.metricGrid}>
              <Metric label="Assets" value={formatINR(totals.totalAssets)} />
              <Metric label="Liabilities" value={formatINR(totals.totalLiabilities)} />
              <Metric label="Net Worth" value={formatINR(totals.netWorth)} highlight />
              <Metric label="Income This Month" value={formatINR(totals.monthlyIncome)} />
              <Metric label="Expenses This Month" value={formatINR(totals.monthlyExpenses)} />
              <Metric label="Savings" value={formatINR(totals.savings)} />
              <Metric label="Savings Rate" value={`${totals.savingsRate.toFixed(1)}%`} />
            </View>
            <Text style={styles.sectionTitle}>Quick Actions</Text>
            <View style={styles.rowWrap}>
              <ActionButton label="Add Expense" onPress={() => setSection('expenses')} />
              <ActionButton label="Add Income" onPress={() => setSection('income')} />
              <ActionButton label="Add Asset" onPress={() => setSection('assets')} />
              <ActionButton label="Add Liability" onPress={() => setSection('liabilities')} />
            </View>
          </View>
        )}

        {section === 'income' && (
          <ModuleCard title={editing?.type === 'income' ? 'Edit Income' : 'Add Income'}>
            <DateTimeFields date={incomeForm.date} time={incomeForm.time} onDate={(date) => setIncomeForm({ ...incomeForm, date })} onTime={(time) => setIncomeForm({ ...incomeForm, time })} />
            <Select label="Source" options={incomeSources} value={incomeForm.source} onChange={(source) => setIncomeForm({ ...incomeForm, source: source as IncomeSource })} />
            <Field label="Amount" keyboardType="numeric" value={incomeForm.amount} onChangeText={(amount) => setIncomeForm({ ...incomeForm, amount })} />
            <Field label="Notes" value={incomeForm.notes} onChangeText={(notes) => setIncomeForm({ ...incomeForm, notes })} />
            <ActionButton label={editing?.type === 'income' ? 'Update Income' : 'Add Income'} onPress={saveIncome} />
            <RecordList records={state.incomes} renderTitle={(item) => `${item.source} • ${formatINR(item.amount)}`} renderMeta={(item) => `${displayDate(item.date)} ${item.time} ${item.notes}`} onEdit={startEditIncome} onDelete={(id) => confirmDelete('incomes', id)} onRestore={(id) => restore('incomes', id)} />
          </ModuleCard>
        )}

        {section === 'expenses' && (
          <ModuleCard title={editing?.type === 'expenses' ? 'Edit Expense' : 'Add Expense'}>
            <DateTimeFields date={expenseForm.date} time={expenseForm.time} onDate={(date) => setExpenseForm({ ...expenseForm, date })} onTime={(time) => setExpenseForm({ ...expenseForm, time })} />
            <Select label="Category" options={expenseCategories} value={expenseForm.category} onChange={(category) => setExpenseForm({ ...expenseForm, category: category as ExpenseCategory })} />
            <Field label="Amount" keyboardType="numeric" value={expenseForm.amount} onChangeText={(amount) => setExpenseForm({ ...expenseForm, amount })} />
            <Field label="Notes" value={expenseForm.notes} onChangeText={(notes) => setExpenseForm({ ...expenseForm, notes })} />
            <ActionButton label={editing?.type === 'expenses' ? 'Update Expense' : 'Add Expense'} onPress={saveExpense} />
            <RecordList records={state.expenses} renderTitle={(item) => `${item.category} • ${formatINR(item.amount)}`} renderMeta={(item) => `${displayDate(item.date)} ${item.time} ${item.notes}`} onEdit={startEditExpense} onDelete={(id) => confirmDelete('expenses', id)} onRestore={(id) => restore('expenses', id)} />
          </ModuleCard>
        )}

        {section === 'assets' && (
          <ModuleCard title={editing?.type === 'assets' ? 'Edit Asset' : 'Add Asset'}>
            <Select label="Asset Type" options={assetTypes} value={assetForm.assetType} onChange={(assetType) => setAssetForm({ ...assetForm, assetType: assetType as AssetType, extraLabel: assetNameLabel(assetType as AssetType) })} />
            <Field label={assetNameLabel(assetForm.assetType)} value={assetForm.name} onChangeText={(name) => setAssetForm({ ...assetForm, name })} />
            <Field label={assetForm.assetType === 'Gold' ? 'Current Value (enter weight details in name/notes)' : 'Current Value / Balance'} keyboardType="numeric" value={assetForm.currentValue} onChangeText={(currentValue) => setAssetForm({ ...assetForm, currentValue })} />
            <ActionButton label={editing?.type === 'assets' ? 'Update Asset' : 'Add Asset'} onPress={saveAsset} />
            <RecordList records={state.assets} renderTitle={(item) => `${item.assetType} • ${item.name}`} renderMeta={(item) => formatINR(item.currentValue)} onEdit={startEditAsset} onDelete={(id) => confirmDelete('assets', id)} onRestore={(id) => restore('assets', id)} />
          </ModuleCard>
        )}

        {section === 'liabilities' && (
          <ModuleCard title={editing?.type === 'liabilities' ? 'Edit Liability' : 'Add Liability'}>
            <Select label="Liability Type" options={liabilityTypes} value={liabilityForm.liabilityType} onChange={(liabilityType) => setLiabilityForm({ ...liabilityForm, liabilityType: liabilityType as LiabilityType })} />
            <Field label="Loan Name" value={liabilityForm.name} onChangeText={(name) => setLiabilityForm({ ...liabilityForm, name })} />
            <Field label="Outstanding Balance" keyboardType="numeric" value={liabilityForm.balance} onChangeText={(balance) => setLiabilityForm({ ...liabilityForm, balance })} />
            <Field label="EMI" keyboardType="numeric" value={liabilityForm.emi} onChangeText={(emi) => setLiabilityForm({ ...liabilityForm, emi })} />
            <Field label="Interest Rate" keyboardType="numeric" value={liabilityForm.interestRate} onChangeText={(interestRate) => setLiabilityForm({ ...liabilityForm, interestRate })} />
            <Field label="Start Date" value={liabilityForm.startDate} onChangeText={(startDate) => setLiabilityForm({ ...liabilityForm, startDate })} />
            <Field label="End Date" value={liabilityForm.endDate} onChangeText={(endDate) => setLiabilityForm({ ...liabilityForm, endDate })} />
            <ActionButton label={editing?.type === 'liabilities' ? 'Update Liability' : 'Add Liability'} onPress={saveLiability} />
            <RecordList records={state.liabilities} renderTitle={(item) => `${item.liabilityType} • ${item.name}`} renderMeta={(item) => `${formatINR(item.balance)} • EMI ${formatINR(item.emi)} • ${item.interestRate}%`} onEdit={startEditLiability} onDelete={(id) => confirmDelete('liabilities', id)} onRestore={(id) => restore('liabilities', id)} />
          </ModuleCard>
        )}

        {section === 'goals' && (
          <ModuleCard title={editing?.type === 'goals' ? 'Edit Financial Goal' : 'Add Financial Goal'}>
            <Field label="Goal Name" value={goalForm.goalName} onChangeText={(goalName) => setGoalForm({ ...goalForm, goalName })} placeholder="Emergency Fund" />
            <Field label="Target Amount" keyboardType="numeric" value={goalForm.targetAmount} onChangeText={(targetAmount) => setGoalForm({ ...goalForm, targetAmount })} />
            <Field label="Current Amount" keyboardType="numeric" value={goalForm.currentAmount} onChangeText={(currentAmount) => setGoalForm({ ...goalForm, currentAmount })} />
            <ActionButton label={editing?.type === 'goals' ? 'Update Goal' : 'Add Goal'} onPress={saveGoal} />
            <RecordList records={state.goals} renderTitle={(item) => `${item.goalName} • ${goalCompletion(item).toFixed(0)}%`} renderMeta={(item) => `${formatINR(item.currentAmount)} of ${formatINR(item.targetAmount)}`} onEdit={startEditGoal} onDelete={(id) => confirmDelete('goals', id)} onRestore={(id) => restore('goals', id)} />
          </ModuleCard>
        )}

        {section === 'reports' && (
          <ModuleCard title="Monthly Reports">
            <Field label="Report Month" value={selectedMonth} onChangeText={setSelectedMonth} placeholder="2026-05" />
            <Report title="Expense Report" rows={expenseReport} />
            <Report title="Income Report" rows={incomeReport} />
            <Text style={styles.cardTitle}>Net Worth Growth</Text>
            <View style={styles.chartBar}>
              <View style={[styles.chartFill, { width: `${Math.min(100, Math.max(6, Math.abs(totals.netWorth) / 10000))}%` }]} />
            </View>
            <Text style={styles.muted}>Current net worth for {selectedMonth}: {formatINR(totals.netWorth)}</Text>
          </ModuleCard>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

function assetNameLabel(type: AssetType) {
  switch (type) {
    case 'Bank':
      return 'Bank Name';
    case 'Cash':
      return 'Cash Label';
    case 'Gold':
      return 'Weight / Description';
    case 'Stock':
      return 'Stock Name / Quantity';
    case 'Mutual Fund':
      return 'Fund Name';
    case 'Property':
      return 'Property Name';
    case 'Vehicle':
      return 'Vehicle Name';
  }
}

function Nav({ active, onChange }: { active: Section; onChange: (section: Section) => void }) {
  const items: Section[] = ['dashboard', 'income', 'expenses', 'assets', 'liabilities', 'goals', 'reports'];
  return <View style={styles.nav}>{items.map((item) => <Chip key={item} label={item[0].toUpperCase() + item.slice(1)} active={active === item} onPress={() => onChange(item)} />)}</View>;
}

function Metric({ label, value, highlight }: { label: string; value: string; highlight?: boolean }) {
  return <View style={[styles.metric, highlight && styles.metricHighlight]}><Text style={styles.muted}>{label}</Text><Text style={styles.metricValue}>{value}</Text></View>;
}

function ModuleCard({ title, children }: { title: string; children?: React.ReactNode }) {
  return <View style={styles.card}><Text style={styles.sectionTitle}>{title}</Text>{children}</View>;
}

type FieldProps = { label: string; value?: string; placeholder?: string; keyboardType?: string; onChangeText?: (value: string) => void };

function Field(props: FieldProps) {
  const { label, ...inputProps } = props;
  return <View style={styles.field}><Text style={styles.label}>{label}</Text><TextInput {...inputProps} style={styles.input} placeholderTextColor="#94a3b8" /></View>;
}

function DateTimeFields({ date, time, onDate, onTime }: { date: string; time: string; onDate: (date: string) => void; onTime: (time: string) => void }) {
  return <View style={styles.twoColumns}><Field label="Date" value={date} onChangeText={onDate} placeholder="2026-05-29" /><Field label="Time" value={time} onChangeText={onTime} placeholder="14:35" /></View>;
}

function Select<T extends string>({ label, options, value, onChange }: { label: string; options: T[]; value: T; onChange: (value: T) => void }) {
  return <View style={styles.field}><Text style={styles.label}>{label}</Text><View style={styles.rowWrap}>{options.map((option) => <Chip key={option} label={option} active={value === option} onPress={() => onChange(option)} />)}</View></View>;
}

function Chip({ label, active, onPress }: { label: string; active?: boolean; onPress?: () => void }) {
  return <Pressable onPress={onPress} style={[styles.chip, active && styles.chipActive]}><Text style={[styles.chipText, active && styles.chipTextActive]}>{label}</Text></Pressable>;
}

function ActionButton({ label, onPress }: { label: string; onPress: () => void }) {
  return <Pressable onPress={onPress} style={styles.button}><Text style={styles.buttonText}>{label}</Text></Pressable>;
}

function RecordList<T extends EditableRecord>({ records, renderTitle, renderMeta, onEdit, onDelete, onRestore }: { records: T[]; renderTitle: (record: T) => string; renderMeta: (record: T) => string; onEdit: (record: T) => void; onDelete: (id: string) => void; onRestore: (id: string) => void }) {
  if (records.length === 0) return <Text style={styles.muted}>No records yet.</Text>;
  return <View style={styles.list}>{records.map((record) => <View key={record.id} style={[styles.record, record.deletedAt && styles.deletedRecord]}><View style={{ flex: 1 }}><Text style={styles.recordTitle}>{renderTitle(record)}</Text><Text style={styles.muted}>{renderMeta(record)}</Text>{record.deletedAt && <Text style={styles.deletedText}>Deleted • restorable</Text>}</View><View style={styles.recordActions}>{record.deletedAt ? <ActionButton label="Restore" onPress={() => onRestore(record.id)} /> : <><ActionButton label="Edit" onPress={() => onEdit(record)} /><ActionButton label="Delete" onPress={() => onDelete(record.id)} /></>}</View></View>)}</View>;
}

function Report({ title, rows }: { title: string; rows: Record<string, number> }) {
  const entries = Object.entries(rows);
  return <View style={styles.report}><Text style={styles.cardTitle}>{title}</Text>{entries.length === 0 ? <Text style={styles.muted}>No data for this month.</Text> : entries.map(([name, amount]) => <View key={name} style={styles.reportRow}><Text style={styles.recordTitle}>{name}</Text><Text style={styles.recordTitle}>{formatINR(amount)}</Text></View>)}</View>;
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: '#eef6ff' },
  container: { gap: 16, marginHorizontal: 'auto' as never, maxWidth: 980, padding: 16, paddingBottom: 48, width: '100%' },
  hero: { backgroundColor: '#0f172a', borderRadius: 28, gap: 8, padding: 24 },
  eyebrow: { color: '#93c5fd', fontSize: 13, fontWeight: '700', letterSpacing: 0.5, textTransform: 'uppercase' },
  title: { color: '#ffffff', fontSize: 30, fontWeight: '800' },
  subtitle: { color: '#cbd5e1', fontSize: 16, lineHeight: 24 },
  loginCard: { backgroundColor: '#ffffff', borderRadius: 24, gap: 12, padding: 16 },
  nav: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  card: { backgroundColor: '#ffffff', borderRadius: 24, gap: 14, padding: 16 },
  dateCard: { backgroundColor: '#dbeafe', borderRadius: 20, gap: 4, padding: 16 },
  sectionTitle: { color: '#0f172a', fontSize: 22, fontWeight: '800', marginBottom: 4 },
  cardTitle: { color: '#0f172a', fontSize: 18, fontWeight: '800' },
  bigText: { color: '#0f172a', fontSize: 24, fontWeight: '800' },
  muted: { color: '#64748b', fontSize: 14, lineHeight: 20 },
  metricGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 12 },
  metric: { backgroundColor: '#ffffff', borderRadius: 20, flexBasis: 150, flexGrow: 1, gap: 6, padding: 16 },
  metricHighlight: { backgroundColor: '#dcfce7' },
  metricValue: { color: '#0f172a', fontSize: 22, fontWeight: '800' },
  rowWrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { backgroundColor: '#e2e8f0', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 9 },
  chipActive: { backgroundColor: '#2563eb' },
  chipText: { color: '#334155', fontWeight: '700' },
  chipTextActive: { color: '#ffffff' },
  button: { alignItems: 'center', backgroundColor: '#0f172a', borderRadius: 14, paddingHorizontal: 14, paddingVertical: 12 },
  buttonText: { color: '#ffffff', fontWeight: '800' },
  field: { gap: 6 },
  label: { color: '#334155', fontWeight: '800' },
  input: { backgroundColor: '#f8fafc', borderColor: '#cbd5e1', borderRadius: 14, borderWidth: 1, color: '#0f172a', fontSize: 16, padding: 12 },
  twoColumns: { flexDirection: 'row', flexWrap: 'wrap', gap: 12 },
  list: { gap: 10 },
  record: { alignItems: 'center', backgroundColor: '#f8fafc', borderRadius: 16, flexDirection: 'row', gap: 10, padding: 12 },
  deletedRecord: { opacity: 0.72 },
  deletedText: { color: '#b91c1c', fontSize: 12, fontWeight: '800' },
  recordTitle: { color: '#0f172a', fontSize: 16, fontWeight: '800' },
  recordActions: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, justifyContent: 'flex-end' },
  report: { backgroundColor: '#f8fafc', borderRadius: 18, gap: 10, padding: 14 },
  reportRow: { borderBottomColor: '#e2e8f0', borderBottomWidth: 1, flexDirection: 'row', justifyContent: 'space-between', paddingBottom: 8 },
  chartBar: { backgroundColor: '#e2e8f0', borderRadius: 999, height: 22, overflow: 'hidden' },
  chartFill: { backgroundColor: '#22c55e', height: '100%' },
});
