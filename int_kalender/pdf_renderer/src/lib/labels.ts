import exportData from '../data/odoo-export.json';

const labels = (exportData as { labels?: { thanksgiving?: string; prayers?: string } }).labels ?? {};

// The headings of the two text blocks of a month; an export without them gets the classic wording.
export const thanksgivingHeading = labels.thanksgiving?.trim() || 'Dank & Anbetung für';
export const prayerHeading = labels.prayers?.trim() || 'Gebet & Fürbitte um';
