// ESLint flat config for the orchestrator web UI (Vite + React + TypeScript).
//
// Run with `npm run lint` after `npm ci`; CI runs exactly that in the `web-lint`
// job of .github/workflows/ci.yml, documented in docs/ci-gates.md. Every package
// this file imports is a pinned devDependency in package-lock.json, so the gate
// runs offline from the lockfile.
//
// The rule set is the stock Vite React-TS template: eslint's recommended rules,
// typescript-eslint's recommended (non-type-aware) rules, and the React hooks
// and react-refresh plugins. Type-aware rules are not enabled: `tsc -b` already
// type-checks this tree in `npm run build`. `npm run lint` passes
// --max-warnings 0, so a warning fails the gate as an error does.
//
// First-lint baseline (2026-12-08, 27 .ts/.tsx files): 10 findings. Resolved:
//   - 2 x no-unused-vars on `catch (_)`: `_`-prefixed names are exempted below,
//     matching tsc's noUnusedParameters, which already allows them.
//   - 1 x exhaustive-deps in TaskDetailModal: deliberate, now annotated inline.
//   - 1 x unused eslint-disable directive in TerminalPane: removed.
// Switched off, not fixed — 6 findings from React Compiler rules that
// eslint-plugin-react-hooks 6+ puts in `recommended`: set-state-in-effect (5)
// and refs (1, the latest-callback ref in useWebSocket). This app is React 18
// without the compiler, and orchestrator/ is dormant (docs/layers.json), so
// rewriting those effects is a behaviour change nobody would verify. Turn them
// back on with the code changes that satisfy them, never one at a time silently.
import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import tseslint from 'typescript-eslint'

export default tseslint.config(
  { ignores: ['dist', 'test-results', 'playwright-report'] },
  {
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    files: ['**/*.{ts,tsx}'],
    languageOptions: {
      ecmaVersion: 2020,
      globals: globals.browser,
    },
    plugins: {
      'react-hooks': reactHooks,
      'react-refresh': reactRefresh,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      'react-hooks/set-state-in-effect': 'off',
      'react-hooks/refs': 'off',
      'react-refresh/only-export-components': ['warn', { allowConstantExport: true }],
      '@typescript-eslint/no-unused-vars': [
        'error',
        { argsIgnorePattern: '^_', varsIgnorePattern: '^_', caughtErrorsIgnorePattern: '^_' },
      ],
    },
  },
)
