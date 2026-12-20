/** @type {import('jest').Config} */
const config = {
  coverageProvider: 'v8',
  // axe over screens with many controls (RGB-29) takes several seconds with a shared CPU.
  testTimeout: 20000,
  testEnvironment: 'jsdom',
  // The app serves a Madrid studio: every run uses Europe/Madrid regardless of the machine TZ.
  globalSetup: '<rootDir>/jest.global-setup.js',
  setupFilesAfterEnv: ['<rootDir>/jest.setup.ts'],
  moduleNameMapper: {
    '^@/(.*)$': '<rootDir>/$1',
    '^.+\\.(css|sass|scss)$': 'identity-obj-proxy',
  },
  transform: {
    '^.+\\.(t|j)sx?$': ['@swc/jest', {
      jsc: {
        parser: {
          syntax: 'typescript',
          tsx: true,
        },
        transform: {
          react: {
            runtime: 'automatic',
          },
        },
      },
    }],
  },
  // three is published as ESM: it is transformed so the scene can be tested with a fake renderer.
  transformIgnorePatterns: ['/node_modules/(?!three/)'],
  // The Playwright smoke test runs against staging with `npm run test:staging`, not with Jest.
  testPathIgnorePatterns: ['/node_modules/', '<rootDir>/e2e/'],
  testMatch: [
    '**/__tests__/**/*.test.[jt]s?(x)',
    '**/?(*.)+(spec|test).[jt]s?(x)',
  ],
  collectCoverageFrom: [
    'app/**/*.{js,jsx,ts,tsx}',
    'components/**/*.{js,jsx,ts,tsx}',
    'lib/**/*.{js,jsx,ts,tsx}',
    '!**/*.d.ts',
    '!**/node_modules/**',
    '!**/.next/**',
  ],
}

module.exports = config
