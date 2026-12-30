module.exports = { preset: 'jest-expo', testTimeout: 20000,
  // Something in the suite keeps a handle open (true before S24 too); without this CI never ends.
  forceExit: true,
  testMatch: ['<rootDir>/tests/**/*.test.ts?(x)'] };
