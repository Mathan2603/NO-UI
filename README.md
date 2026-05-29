# Personal Finance & Net Worth Tracker

A mobile-first personal finance application for Android, iOS, and web. The first version is optimized for personal offline use through Guest Mode and is structured so Google/email authentication and SaaS backends can be added later.

## Features

- **Login paths:** Google Login, Email Login, and active Guest Mode.
- **Offline local storage:** Guest records are persisted on-device with AsyncStorage.
- **Dashboard:** Assets, liabilities, net worth, income this month, expenses this month, savings, and savings rate.
- **Fast entry:** Quick actions and compact forms for income, expenses, assets, liabilities, and goals.
- **Editable date/time:** New income and expense records auto-fill the current system date and time, while allowing manual edits for older transactions.
- **Soft delete:** Records can be deleted and restored; they are not immediately destroyed.
- **Automatic calculations:** Net worth, cash flow, category reports, source reports, and goal completion are recalculated from active records.
- **Monthly reports:** Expense report, income report, and a simple net-worth growth bar for the selected month.

## Data Model

The app uses the same entities as the product specification:

- `users`: id, name, email, mode, created_at
- `income`: id, user_id, date, time, source, amount, notes
- `expenses`: id, user_id, date, time, category, amount, notes
- `assets`: id, user_id, asset_type, name, current_value, created_at
- `liabilities`: id, user_id, liability_type, name, balance, emi, interest_rate, start_date, end_date
- `goals`: id, user_id, goal_name, target_amount, current_amount

Each persisted record also has `updatedAt` and optional `deletedAt` fields to support editing, deletion, and restoration.

## Development

```bash
npm install
npm run web
npm run android
npm run ios
npm test
npm run typecheck
```

## Product Notes

Guest Mode stores data locally for offline use. For commercial SaaS expansion, replace the local storage adapter with a remote API or sync layer while keeping the domain types and calculation engine intact.
