import type {NextConfig} from 'next';
import {resolve} from 'node:path';
import createNextIntlPlugin from 'next-intl/plugin';

const withNextIntl = createNextIntlPlugin('./src/i18n/request.ts');
const workspacePort = process.env.HISSIYAT_WORKSPACE_WEB_PORT;
const workspaceDir = `.next-workspaces/${workspacePort && /^\d{4,5}$/.test(workspacePort) ? workspacePort : 'default'}`;

const nextConfig: NextConfig = {
  turbopack: {root: resolve(__dirname, '..')},
  // A production build cleans .next while the local workspace can be serving Chrome.
  distDir: process.env.NODE_ENV === 'development' && process.env.HISSIYAT_WORKSPACE_DEV === '1' ? workspaceDir : '.next',
};

export default withNextIntl(nextConfig);
