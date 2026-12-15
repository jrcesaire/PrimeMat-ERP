/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  trailingSlash: false,
  productionBrowserSourceMaps: false,
  experimental: {
    /**
     * Avec Next 15.5, les workers de build font échouer la génération des
     * pages sur Windows (`spawn UNKNOWN`, errno -4094). On force un seul
     * worker et on désactive les threads : le build reste identique, un peu
     * plus lent, et reste parallélisable sur la CI Linux. Même réglage dans
     * `admin-frontend/`.
     */
    webpackBuildWorker: false,
    cpus: 1,
    workerThreads: false,
  },
  /**
   * Réglages métier rapatriés dans le module Paramètres : les anciennes routes
   * restent valides pour les signets et les liens partagés.
   *
   * Redirections **temporaires** (307) : le cache des navigateurs ne fige pas la
   * nouvelle destination si la nomenclature évolue encore.
   */
  async redirects() {
    return [
      {
        source: "/dashboard/accounting/setup",
        destination: "/dashboard/settings/comptabilite/assistant",
        permanent: false,
      },
      {
        source: "/dashboard/accounting/settings",
        destination: "/dashboard/settings/comptabilite/parametres",
        permanent: false,
      },
    ];
  },
};

export default nextConfig;
