declare namespace React {
  type ReactNode = unknown;
  interface ComponentProps<T> extends Record<string, unknown> {}
}

declare module 'react' {
  export type ReactNode = unknown;
  export function useEffect(effect: () => void | (() => void), deps?: unknown[]): void;
  export function useMemo<T>(factory: () => T, deps?: unknown[]): T;
  export function useState<T>(initial: T | (() => T)): [T, (value: T | ((current: T) => T)) => void];
  const React: { useEffect: typeof useEffect; useMemo: typeof useMemo; useState: typeof useState };
  export default React;
}

declare module 'react-native' {
  export const Alert: { alert: (title: string, message?: string, buttons?: unknown[]) => void };
  export const Platform: { OS: 'android' | 'ios' | 'web' | string };
  export const Pressable: (props: Record<string, unknown>) => unknown;
  export const SafeAreaView: (props: Record<string, unknown>) => unknown;
  export const ScrollView: (props: Record<string, unknown>) => unknown;
  export const StyleSheet: { create: <T extends Record<string, unknown>>(styles: T) => T };
  export const Text: (props: Record<string, unknown>) => unknown;
  export const TextInput: (props: Record<string, unknown>) => unknown;
  export const View: (props: Record<string, unknown>) => unknown;
}

declare module 'expo-status-bar' {
  export const StatusBar: (props: Record<string, unknown>) => unknown;
}

declare module '@react-native-async-storage/async-storage' {
  const AsyncStorage: {
    getItem: (key: string) => Promise<string | null>;
    setItem: (key: string, value: string) => Promise<void>;
  };
  export default AsyncStorage;
}

declare module 'vitest' {
  export const describe: (name: string, fn: () => void) => void;
  export const it: (name: string, fn: () => void) => void;
  export const expect: (actual: unknown) => { toEqual: (expected: unknown) => void; toBe: (expected: unknown) => void };
}

declare namespace JSX {
  interface IntrinsicAttributes {
    key?: string | number;
  }
}

declare module 'node:assert/strict' {
  const assert: {
    deepEqual: (actual: unknown, expected: unknown) => void;
    equal: (actual: unknown, expected: unknown) => void;
  };
  export default assert;
}

declare module 'node:test' {
  export const describe: (name: string, fn: () => void) => void;
  export const it: (name: string, fn: () => void) => void;
}
