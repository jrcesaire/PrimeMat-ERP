/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  trailingSlash: false,
  productionBrowserSourceMaps: false,
  experimental: {
    /**
     * Désactivé : avec Next 15.5, le worker de build fait échouer la génération
     * des pages sur Windows (`spawn UNKNOWN`). Le build est identique, un peu
     * plus lent ; la CI (Linux) n'est pas concernée, mais un poste Windows doit
     * pouvoir produire un build. Même réglage dans `admin-frontend/`.
     */
    webpackBuildWorker: false,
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
