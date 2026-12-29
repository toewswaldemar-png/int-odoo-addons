import { readFileSync } from 'node:fs';

const exportFile = new URL('./src/data/odoo-export.json', import.meta.url);
const { cover, year } = JSON.parse(readFileSync(exportFile, 'utf8'));
const optionsFile = new URL('./src/data/render-options.json', import.meta.url);
const { layoutLabel, previewMonth } = JSON.parse(readFileSync(optionsFile, 'utf8'));
const monthTitle = new Intl.DateTimeFormat('de-DE', {
  month: 'long', year: 'numeric', timeZone: 'UTC',
});

export default {
  title: previewMonth === null ? cover.title :
    `${monthTitle.format(Date.UTC(year, previewMonth - 1, 1))} · ${layoutLabel}`,
  language: 'de',
  static: { '/': 'dist' },
  entry: ['/index.html'],
  output: `Gemeindekalender-${year}.pdf`,
};
