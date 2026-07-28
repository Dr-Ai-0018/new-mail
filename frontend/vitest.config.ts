import { mergeConfig, defineConfig } from 'vitest/config'
import { createViteConfig } from './vite.config'

export default mergeConfig(
  createViteConfig('test'),
  defineConfig({
    test: {
      environment: 'happy-dom',
      include: ['src/**/__tests__/**/*.spec.ts'],
      globals: true,
      setupFiles: ['src/__tests__/setup.ts'],
    },
  }),
)
