import { defineConfig } from 'vitepress'

const repo = 'https://github.com/slgfire/ha-energie-auswertung'

export default defineConfig({
  title: 'Energie-Auswertung',
  base: '/ha-energie-auswertung/',
  cleanUrls: true,
  lastUpdated: true,
  head: [['link', { rel: 'icon', type: 'image/png', href: '/ha-energie-auswertung/favicon.png' }]],

  themeConfig: {
    logo: '/logo.png',
    socialLinks: [{ icon: 'github', link: repo }],
    search: {
      provider: 'local',
      options: {
        locales: {
          root: {
            translations: {
              button: { buttonText: 'Suchen', buttonAriaLabel: 'Suchen' },
              modal: {
                noResultsText: 'Keine Treffer für',
                resetButtonTitle: 'Suche zurücksetzen',
                footer: { selectText: 'auswählen', navigateText: 'wechseln', closeText: 'schließen' },
              },
            },
          },
        },
      },
    },
  },

  locales: {
    root: {
      label: 'Deutsch',
      lang: 'de-DE',
      description: 'Home-Assistant-Integration für Energiekosten, Verträge und Tarife',
      themeConfig: {
        nav: [
          { text: 'Anleitung', link: '/einrichtung' },
          { text: 'Häufige Fragen', link: '/faq' },
          { text: 'Releases', link: `${repo}/releases` },
        ],
        sidebar: [
          {
            text: 'Anleitung',
            items: [
              { text: 'Installation', link: '/installation' },
              { text: 'Einrichtung', link: '/einrichtung' },
              { text: 'Dashboard & Formulare', link: '/dashboard' },
              { text: 'Benachrichtigungen', link: '/benachrichtigungen' },
              { text: 'Paperless-ngx', link: '/paperless' },
              { text: 'Mit KI-Assistent', link: '/ki-assistent' },
            ],
          },
          { text: 'Hilfe', items: [{ text: 'Häufige Fragen', link: '/faq' }] },
        ],
        editLink: { pattern: `${repo}/edit/main/doku/:path`, text: 'Diese Seite auf GitHub bearbeiten' },
        outline: { label: 'Auf dieser Seite', level: [2, 3] },
        docFooter: { prev: 'Zurück', next: 'Weiter' },
        lastUpdated: { text: 'Zuletzt geändert' },
        langMenuLabel: 'Sprache',
        returnToTopLabel: 'Nach oben',
        sidebarMenuLabel: 'Menü',
        darkModeSwitchLabel: 'Darstellung',
        footer: {
          message: `MIT-Lizenz · <a href="${repo}" target="_blank" rel="noopener">GitHub</a>`,
          copyright: 'Copyright © 2026 Daniel Neudörfer · <a href="https://d-neudoerfer.de" target="_blank" rel="noopener">d-neudoerfer.de</a>',
        },
      },
    },
    en: {
      label: 'English',
      lang: 'en-US',
      link: '/en/',
      description: 'Home Assistant integration for energy costs, contracts and tariffs',
      themeConfig: {
        nav: [
          { text: 'Guide', link: '/en/setup' },
          { text: 'FAQ', link: '/en/faq' },
          { text: 'Releases', link: `${repo}/releases` },
        ],
        sidebar: [
          {
            text: 'Guide',
            items: [
              { text: 'Installation', link: '/en/installation' },
              { text: 'Setup', link: '/en/setup' },
              { text: 'Dashboard & forms', link: '/en/dashboard' },
              { text: 'Notifications', link: '/en/notifications' },
              { text: 'Paperless-ngx', link: '/en/paperless' },
              { text: 'AI assistant', link: '/en/ai-assistant' },
            ],
          },
          { text: 'Help', items: [{ text: 'FAQ', link: '/en/faq' }] },
        ],
        editLink: { pattern: `${repo}/edit/main/doku/:path`, text: 'Edit this page on GitHub' },
        outline: { level: [2, 3] },
        footer: {
          message: `MIT License · <a href="${repo}" target="_blank" rel="noopener">GitHub</a>`,
          copyright: 'Copyright © 2026 Daniel Neudörfer · <a href="https://d-neudoerfer.de" target="_blank" rel="noopener">d-neudoerfer.de</a>',
        },
      },
    },
  },
})
