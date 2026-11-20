import type {NextConfig} from 'next';
import createNextIntlPlugin from 'next-intl/plugin';

const withNextIntl = createNextIntlPlugin('./src/i18n/request.ts');
const workspacePort = process.env.HISSIYAT_WORKSPACE_WEB_PORT;
const workspaceDir = workspacePort && /^\d{4,5}$/.test(workspacePort) && workspacePort !== '3084'
  ? `.next/workspace-${workspacePort}` : '.next/workspace';

const nextConfig: NextConfig = {
  // Isolate local development ports so switching workspace modes needs no service takeover.
  distDir: process.env.NODE_ENV === 'development' && process.env.HISSIYAT_WORKSPACE_DEV === '1' ? workspaceDir : '.next',
};

export default withNextIntl(nextConfig);
