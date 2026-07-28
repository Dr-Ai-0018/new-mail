import { api } from './client'

export interface PublicConfig {
  app_name: string
  mail_domain: string
}

export function getPublicConfig(): Promise<PublicConfig> {
  return api.get<PublicConfig>('/config/public')
}
