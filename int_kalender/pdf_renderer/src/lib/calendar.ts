export interface CalendarEntry {
  date: string;
  category: 'holiday' | 'birthday' | 'event';
  column: 'left' | 'middle' | 'right';
  text: string;
  detail?: string;
  /** The last day of an event of several days, as an ISO date. */
  until?: string;
  /** Set for an event of the brotherhood; every other event belongs to the congregation. */
  kind?: 'brotherhood';
  compact?: boolean;
  /** Set for the change between winter and summer time. */
  timeChange?: 'forward' | 'back';
}

export interface CalendarMonth {
  month: number;
  theme: string;
  verse: { lines: string[]; reference: string };
  motto: string;
  media: { background: string; photo: string; photoAlt: string };
  thanksgiving: string[];
  prayers: string[];
  entries: CalendarEntry[];
  /** School holidays that touch the month, each with its whole period as ISO dates. */
  vacations?: { name: string; from: string; to: string }[];
}

export interface CalendarExport {
  schemaVersion: number;
  year: number;
  labels?: { thanksgiving?: string; prayers?: string };
  cover: { title: string; organization: string; image: string; imageAlt: string; printTitle?: boolean };
  months: CalendarMonth[];
}

const weekdays = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa'];
const monthFormat = new Intl.DateTimeFormat('de-DE', { month: 'long', timeZone: 'UTC' });
const millisecondsPerDay = 86_400_000;

function isoWeek(date: Date) {
  const thursday = new Date(date);
  const weekday = date.getUTCDay() || 7;
  thursday.setUTCDate(date.getUTCDate() + 4 - weekday);
  const startOfYear = Date.UTC(thursday.getUTCFullYear(), 0, 1);
  return Math.floor((thursday.getTime() - startOfYear) / (7 * millisecondsPerDay)) + 1;
}

export function getOrderedMonths(data: CalendarExport) {
  if (data.schemaVersion !== 2) throw new Error('Unbekannte Version des Kalenderexports.');
  if (!Number.isInteger(data.year) || data.year < 1000 || data.year > 9999) {
    throw new Error('Ungültiges Kalenderjahr.');
  }
  const months = [...data.months].sort((a, b) => a.month - b.month);
  if (months.length !== 12 || months.some((item, index) => item.month !== index + 1)) {
    throw new Error('Der Jahreskalender benötigt genau einen Datensatz für jeden der zwölf Monate.');
  }
  return months;
}

export function makeMonth(year: number, data: CalendarMonth, showOpeningWeek: boolean) {
  const { month, entries } = data;
  const dayCount = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const days = Array.from({ length: dayCount }, (_, index) => {
    const date = new Date(Date.UTC(year, month - 1, index + 1));
    const weekday = date.getUTCDay();
    return {
      date: date.toISOString().slice(0, 10),
      number: String(index + 1).padStart(2, '0'),
      weekday: weekdays[weekday],
      weekend: weekday === 6 ? 'saturday' : weekday === 0 ? 'sunday' : undefined,
      week: weekday === 1 || (index === 0 && showOpeningWeek) ? isoWeek(date) : undefined,
      left: [] as CalendarEntry[],
      middle: [] as CalendarEntry[],
      right: [] as CalendarEntry[],
    };
  });

  const daysByDate = new Map(days.map((day) => [day.date, day]));
  for (const entry of entries) {
    const day = daysByDate.get(entry.date);
    if (!day) throw new Error(`Eintrag außerhalb des Monats oder ungültiges Datum: ${entry.date}`);
    if (!['left', 'middle', 'right'].includes(entry.column) ||
        !['event', 'birthday', 'holiday'].includes(entry.category) || !entry.text?.trim()) {
      throw new Error(`Ungültiger Kalendereintrag am ${entry.date}.`);
    }
    day[entry.column].push(entry);
  }

  return { name: monthFormat.format(Date.UTC(year, month - 1, 1)), days };
}

export type CalendarDay = ReturnType<typeof makeMonth>['days'][number];

export function getCalendarWeeks(days: CalendarDay[]) {
  const firstDay = new Date(`${days[0].date}T00:00:00Z`);
  const offset = (firstDay.getUTCDay() + 6) % 7;
  const cells: (CalendarDay | null)[] = [...Array<null>(offset).fill(null), ...days];
  return Array.from({ length: Math.ceil(cells.length / 7) }, (_, index) => {
    const week = cells.slice(index * 7, index * 7 + 7);
    const present = week.filter((day): day is CalendarDay => day !== null);
    const first = new Date(`${present[0].date}T00:00:00Z`);
    return {
      number: isoWeek(first),
      cells: [...week, ...Array<null>(7 - week.length).fill(null)],
      days: present,
    };
  });
}
