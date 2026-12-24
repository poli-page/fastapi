import { defineConfig } from 'astro/config';
import { fileURLToPath } from 'node:url';
import mdx from '@astrojs/mdx';
import starlight from '@astrojs/starlight';
import { unified } from '@astrojs/markdown-remark';

import {
  polipagePreset,
  enforcePageShape,
  canonicalSlugs,
} from './src/preset/index.js';
import { PROFILES } from './src/preset/profiles.js';
import { withTheme } from './src/preset/theme/with-theme.js';
import { rehypeInlineCodeBreaks } from './src/preset/theme/inline-code-breaks.js';

// The preset lives at docs/src/preset/. It's vendored from the
// sdk-docs-preset reference repo; see docs/src/preset/README.md.
// The `@preset` alias is what every MDX file uses to import shared
// components (e.g. `@preset/components/ApiKeyCallout.astro`) and the
// shared CSS path (`@preset/theme/poli-page.css`, set by `withTheme`).
const presetRoot = fileURLToPath(new URL('./src/preset', import.meta.url));

// This site has no home page (`/` redirects to the Install page, see
// `redirects` below), but the vendored preset's integration profile lists
// `index.mdx` as a required page. The preset is never edited here, so the
// requirement is dropped from the profile in memory instead.
PROFILES.integration.requiredPages = PROFILES.integration.requiredPages.filter(
  (page) => page !== 'index.mdx',
);

// Pages embed their code from the example app's files: `@example-app/…?raw`.
const exampleAppRoot = fileURLToPath(new URL('../example-app', import.meta.url));

// The page-set lint, with the integration profile. It goes in both places:
// `markdown.processor` lints `.md` pages, `mdx()` lints `.mdx` pages.
const lint = [enforcePageShape, [canonicalSlugs, { profile: 'integration' }]];

// Run `astro build` from this folder (`npm run build` in docs/): the preset
// and the lint read the pages from the working directory.
export default defineConfig({
  site: 'https://poli-page.github.io',
  base: '/fastapi',
  // The site has no home page: `/` goes to the Install page.
  redirects: { '/': '/fastapi/getting-started/install/' },
  vite: {
    resolve: {
      alias: { '@preset': presetRoot, '@example-app': exampleAppRoot },
    },
  },
  markdown: {
    // The theme's chip breaks go here only: `mdx()` inherits them. A
    // `rehypePlugins` on `mdx()` would replace the list Starlight and
    // Expressive Code add to, so `.mdx` pages would lose code highlighting
    // and heading links.
    processor: unified({
      remarkPlugins: lint,
      rehypePlugins: [rehypeInlineCodeBreaks],
    }),
  },
  integrations: [
    starlight(
      withTheme(
        polipagePreset({
          profile: 'integration',
          framework: 'FastAPI',
          repo: 'poli-page/fastapi',
        }),
      ),
    ),
    // After starlight(), so Starlight uses this mdx() instead of its own.
    // `gfm: true`: a standalone mdx() gets no GFM default under Astro 6, so
    // Markdown tables would build as raw text.
    mdx({ optimize: true, gfm: true, remarkPlugins: lint }),
  ],
});
