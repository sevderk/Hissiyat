import type {NextConfig} from 'next';
import createNextIntlPlugin from 'next-intl/plugin';

const withNextIntl = createNextIntlPlugin('./src/i18n/request.ts');

const nextConfig: NextConfig = {
  // Keep a workspace session independent of an existing default Next dev server.
  distDir: process.env.NODE_ENV === 'development' && process.env.HISSIYAT_WORKSPACE_DEV === '1' ? '.next/workspace' : '.next',
};

export default withNextIntl(nextConfig);
