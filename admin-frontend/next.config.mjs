/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  trailingSlash: false,
  productionBrowserSourceMaps: false,
  /**
   * La console n'a **aucune** redirection métier : ses routes sont stables et
   * son périmètre est volontairement réduit. Toute redirection ajoutée ici
   * devrait être justifiée par un changement de nomenclature de la console.
   */
  experimental: {
    /**
     * Le worker de build webpack est désactivé : sur Windows, Next 15.5 échoue
     * au moment de la génération des pages (`spawn UNKNOWN`) quand les
     * sous-processus de build sont activés. On force également un seul worker
     * et on désactive les threads : le build reste identique, seulement plus
     * lent de quelques secondes — la CI (Linux) n'est pas concernée, mais un
     * poste de développement doit pouvoir construire.
     */
    webpackBuildWorker: false,
    cpus: 1,
    workerThreads: false,
  },
  /**
   * En-têtes appliqués par le serveur Next lui-même : ils restent valables en
   * développement (hors nginx) et doublent la configuration du vhost.
   * `X-Robots-Tag` interdit l'indexation ; `frame-ancestors 'none'` interdit
   * l'intégration de la console dans une iframe tierce.
   */
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Robots-Tag", value: "noindex, nofollow, noarchive" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "no-referrer" },
        ],
      },
    ];
  },
};

export default nextConfig;
