import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

const getPublicConfigMock = vi.hoisted(() => vi.fn())
const registerMock = vi.hoisted(() => vi.fn())
const pushMock = vi.hoisted(() => vi.fn())

vi.mock('@/api/config', () => ({
  getPublicConfig: getPublicConfigMock,
}))

vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    loading: false,
    register: registerMock,
  }),
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: pushMock }),
}))

import RegisterView from '@/views/RegisterView.vue'

describe('RegisterView public configuration', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  it('renders the mail domain supplied by the backend', async () => {
    getPublicConfigMock.mockResolvedValue({
      app_name: 'Mail',
      mail_domain: 'mail.example.test',
    })

    const wrapper = mount(RegisterView, {
      global: {
        stubs: { RouterLink: true },
      },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('Get your @mail.example.test email address')
    expect(wrapper.find('.field-hint').text()).toBe('username@mail.example.test')
    wrapper.unmount()
  })

  it('keeps an anonymous fallback when public configuration is unavailable', async () => {
    getPublicConfigMock.mockRejectedValue(new Error('offline'))

    const wrapper = mount(RegisterView, {
      global: {
        stubs: { RouterLink: true },
      },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('Get your @example.com email address')
    wrapper.unmount()
  })
})
