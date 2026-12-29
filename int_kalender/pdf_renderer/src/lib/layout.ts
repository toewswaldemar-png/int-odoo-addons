const standardPhoto = [19.78, 136.36, 354.48, 194.64];
const insetPhoto = [20.94, 136.36, 353.28, 194.64];

const defaultLayout = {
  photo: standardPhoto,
  themeSize: 36,
  headingLeft: 545.16,
  gridTop: 99.22,
  thanksTop: 353.5,
  prayerOffset: 98.28,
  verseSpacing: 11,
  referenceRight: 345,
  inlineReference: false,
  showOpeningWeek: false,
};

type MonthLayout = typeof defaultLayout;

const adjustments: Partial<MonthLayout>[] = [
  { photo: [19.78, 148.85, 354.48, 169.68], referenceRight: 334.97, showOpeningWeek: true },
  { photo: [40.25, 125.41, 313.44, 194.64], themeSize: 34, gridTop: 108.61,
    thanksTop: 338.63, prayerOffset: 113.14, verseSpacing: 10, referenceRight: 309.05 },
  { referenceRight: 315.1 },
  { referenceRight: 325.57 },
  { themeSize: 28, prayerOffset: 103.19, verseSpacing: 10, referenceRight: 343.77 },
  { photo: [28.83, 136.36, 336.24, 194.64], prayerOffset: 82.67, verseSpacing: 10, referenceRight: 333.31 },
  { photo: insetPhoto, thanksTop: 361.69, prayerOffset: 74.48, inlineReference: true, showOpeningWeek: true },
  { thanksTop: 348.39, prayerOffset: 107.4, referenceRight: 348.39 },
  { themeSize: 26, thanksTop: 348.39, prayerOffset: 107.4, verseSpacing: 10,
    referenceRight: 363.05, showOpeningWeek: true },
  { photo: insetPhoto, themeSize: 25, thanksTop: 348.39, prayerOffset: 76.43,
    verseSpacing: 10, inlineReference: true },
  { thanksTop: 348.39, prayerOffset: 76.43, verseSpacing: 10, referenceRight: 362.41 },
  { thanksTop: 348.39, prayerOffset: 76.43, referenceRight: 345.83 },
];

export function getLayout(month: number): MonthLayout {
  return {
    ...defaultLayout,
    ...(month >= 9 ? { headingLeft: 517.77, gridTop: 99.46 } : {}),
    ...adjustments[month - 1],
  };
}
