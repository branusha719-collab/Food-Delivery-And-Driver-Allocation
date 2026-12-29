/**
 * The facts behind a dispatch decision, in the driver's language.
 * The server sends facts (see fairness_service.py); every sentence is made here.
 * ponytail: two languages in one file; move to an i18n library if the whole app is translated.
 */
const en = {
  tag: 'en-IN',
  title: 'How orders are shared',
  why: 'Why this order?',
  listen: 'Read aloud',
  stop: 'Stop',
  got: 'You got this order',
  missed: 'Another driver got it',
  declined: 'You declined this order',
  you: 'You',
  empty: 'After your first order, the reason you did or didn’t get it shows here.',
  share: ({ compared, got }) => `You got ${got} of the ${compared} ${compared === 1 ? 'order' : 'orders'} you were compared for in the last 7 days.`,
  shareDeclined: ({ declined }) => `You declined ${declined} of them.`,
  even: ({ evenSplit }) => `An even split would be ${evenSplit}.`,
  place: ({ rank, compared }) => `Place ${rank} of ${compared}`,
  away: ({ pickupKm, pickupMinutes }) => `The restaurant was about ${pickupKm.toFixed(1)} km from you, ${Math.round(pickupMinutes)} minutes by road.`,
  best: ({ compared }) => (compared === 1
    ? 'You were the only free driver sharing a location.'
    : `You were the best match of ${compared} free drivers.`),
  factor: {
    distance: 'The other driver was closer to the restaurant.',
    vehicle: 'The other driver’s vehicle suited this trip better.',
    rating: 'You were about equally close, and the other driver has a higher rating.',
    workload: 'The other driver had fewer orders to deliver.',
    tie: 'You and the other driver scored the same, so the system’s fixed order decided.',
    score: 'The other driver’s overall score was better.',
  },
  closer: ({ kmCloser }) => `You would have got it if you were ${kmCloser.toFixed(1)} km closer.`,
  notDistance: 'Being closer would not have been enough to change this.',
  area: 'Only your area was known, not your exact position. Sharing your live location makes this more accurate.',
  method: {
    no_location: 'You were not compared, because your location was missing or too old. Share your location to be considered.',
    manual: 'An admin gave you this order.',
    queue: 'You were the next free driver in the list. Distance was not used this time.',
    other: 'The system chose you with a simpler rule this time.',
  },
  counts: 'What counts',
  countsText: 'Travel time and distance to the restaurant, orders you already carry, your vehicle, busy areas and your rating. Distance counts more when the order may be late.',
  ignored: 'What doesn’t count',
  ignoredText: 'Your name, your language and orders you declined before. A declined order is only not offered to you again.',
  ask: 'Question this decision',
  topics: {
    I_WAS_CLOSER: 'I was closer', LOCATION_WRONG: 'My location was wrong',
    FEW_ORDERS: 'I get too few orders', OTHER: 'Something else',
  },
  note: 'Add details (optional)',
  send: 'Send to an admin',
  cancel: 'Cancel',
  waiting: 'You asked about this. An admin will reply here.',
  reply: 'Reply from the admin',
};

const kn = {
  tag: 'kn-IN',
  title: 'ಆರ್ಡರ್‌ಗಳನ್ನು ಹೇಗೆ ಹಂಚಲಾಗುತ್ತದೆ',
  why: 'ಈ ಆರ್ಡರ್ ನನಗೆ ಏಕೆ?',
  listen: 'ಓದಿ ಹೇಳಿ',
  stop: 'ನಿಲ್ಲಿಸಿ',
  got: 'ಈ ಆರ್ಡರ್ ನಿಮಗೆ ಸಿಕ್ಕಿದೆ',
  missed: 'ಈ ಆರ್ಡರ್ ಬೇರೆ ಚಾಲಕರಿಗೆ ಸಿಕ್ಕಿದೆ',
  declined: 'ಈ ಆರ್ಡರ್ ಅನ್ನು ನೀವು ನಿರಾಕರಿಸಿದ್ದೀರಿ',
  you: 'ನೀವು',
  empty: 'ನಿಮ್ಮ ಮೊದಲ ಆರ್ಡರ್ ನಂತರ, ಅದು ನಿಮಗೆ ಏಕೆ ಸಿಕ್ಕಿತು ಅಥವಾ ಸಿಗಲಿಲ್ಲ ಎಂಬ ಕಾರಣ ಇಲ್ಲಿ ಕಾಣಿಸುತ್ತದೆ.',
  share: ({ compared, got }) => `ಕಳೆದ 7 ದಿನಗಳಲ್ಲಿ ನಿಮ್ಮನ್ನು ಪರಿಗಣಿಸಿದ ${compared} ಆರ್ಡರ್‌ಗಳಲ್ಲಿ ${got} ನಿಮಗೆ ಸಿಕ್ಕಿವೆ.`,
  shareDeclined: ({ declined }) => `ಅವುಗಳಲ್ಲಿ ${declined} ನೀವು ನಿರಾಕರಿಸಿದ್ದೀರಿ.`,
  even: ({ evenSplit }) => `ಸಮನಾಗಿ ಹಂಚಿದರೆ ${evenSplit} ಸಿಗುತ್ತಿತ್ತು.`,
  place: ({ rank, compared }) => `${compared} ಚಾಲಕರಲ್ಲಿ ${rank}ನೇ ಸ್ಥಾನ`,
  away: ({ pickupKm, pickupMinutes }) => `ರೆಸ್ಟೋರೆಂಟ್ ನಿಮ್ಮಿಂದ ಸುಮಾರು ${pickupKm.toFixed(1)} ಕಿ.ಮೀ. ದೂರದಲ್ಲಿತ್ತು, ರಸ್ತೆಯಲ್ಲಿ ${Math.round(pickupMinutes)} ನಿಮಿಷ.`,
  best: ({ compared }) => (compared === 1
    ? 'ಸ್ಥಳವನ್ನು ಹಂಚಿಕೊಂಡಿದ್ದ ಏಕೈಕ ಲಭ್ಯ ಚಾಲಕರು ನೀವು.'
    : `ಲಭ್ಯವಿದ್ದ ${compared} ಚಾಲಕರಲ್ಲಿ ನೀವು ಅತ್ಯಂತ ಸೂಕ್ತರಾಗಿದ್ದಿರಿ.`),
  factor: {
    distance: 'ಬೇರೆ ಚಾಲಕರು ರೆಸ್ಟೋರೆಂಟ್‌ಗೆ ಹೆಚ್ಚು ಹತ್ತಿರದಲ್ಲಿದ್ದರು.',
    vehicle: 'ಈ ಪ್ರಯಾಣಕ್ಕೆ ಬೇರೆ ಚಾಲಕರ ವಾಹನ ಹೆಚ್ಚು ಸೂಕ್ತವಾಗಿತ್ತು.',
    rating: 'ಇಬ್ಬರೂ ಬಹುತೇಕ ಒಂದೇ ದೂರದಲ್ಲಿದ್ದಿರಿ, ಬೇರೆ ಚಾಲಕರ ರೇಟಿಂಗ್ ಹೆಚ್ಚಿದೆ.',
    workload: 'ಬೇರೆ ಚಾಲಕರ ಬಳಿ ಕಡಿಮೆ ಆರ್ಡರ್‌ಗಳಿದ್ದವು.',
    tie: 'ಇಬ್ಬರ ಅಂಕಗಳೂ ಒಂದೇ ಆಗಿದ್ದವು, ಆದ್ದರಿಂದ ವ್ಯವಸ್ಥೆಯ ನಿಗದಿತ ಕ್ರಮದಂತೆ ಆಯ್ಕೆ ಮಾಡಲಾಯಿತು.',
    score: 'ಬೇರೆ ಚಾಲಕರ ಒಟ್ಟು ಅಂಕ ಉತ್ತಮವಾಗಿತ್ತು.',
  },
  closer: ({ kmCloser }) => `ನೀವು ${kmCloser.toFixed(1)} ಕಿ.ಮೀ. ಹೆಚ್ಚು ಹತ್ತಿರದಲ್ಲಿದ್ದರೆ ಈ ಆರ್ಡರ್ ನಿಮಗೆ ಸಿಗುತ್ತಿತ್ತು.`,
  notDistance: 'ಹತ್ತಿರದಲ್ಲಿದ್ದರೂ ಈ ನಿರ್ಧಾರ ಬದಲಾಗುತ್ತಿರಲಿಲ್ಲ.',
  area: 'ನಿಮ್ಮ ಪ್ರದೇಶ ಮಾತ್ರ ತಿಳಿದಿತ್ತು, ನಿಖರವಾದ ಸ್ಥಳವಲ್ಲ. ಲೈವ್ ಸ್ಥಳ ಹಂಚಿಕೊಂಡರೆ ಇದು ಹೆಚ್ಚು ನಿಖರವಾಗುತ್ತದೆ.',
  method: {
    no_location: 'ನಿಮ್ಮ ಸ್ಥಳದ ಮಾಹಿತಿ ಇರಲಿಲ್ಲ ಅಥವಾ ಹಳೆಯದಾಗಿತ್ತು, ಆದ್ದರಿಂದ ನಿಮ್ಮನ್ನು ಪರಿಗಣಿಸಲಿಲ್ಲ. ಪರಿಗಣಿಸಲು ನಿಮ್ಮ ಸ್ಥಳವನ್ನು ಹಂಚಿಕೊಳ್ಳಿ.',
    manual: 'ನಿರ್ವಾಹಕರು ಈ ಆರ್ಡರ್ ಅನ್ನು ನಿಮಗೆ ನೀಡಿದ್ದಾರೆ.',
    queue: 'ಪಟ್ಟಿಯಲ್ಲಿ ಮುಂದಿನ ಲಭ್ಯ ಚಾಲಕರು ನೀವಾಗಿದ್ದಿರಿ. ಈ ಬಾರಿ ದೂರವನ್ನು ಪರಿಗಣಿಸಿಲ್ಲ.',
    other: 'ಈ ಬಾರಿ ವ್ಯವಸ್ಥೆ ಸರಳ ನಿಯಮದಿಂದ ನಿಮ್ಮನ್ನು ಆಯ್ಕೆ ಮಾಡಿದೆ.',
  },
  counts: 'ಯಾವುದನ್ನು ಪರಿಗಣಿಸಲಾಗುತ್ತದೆ',
  countsText: 'ರೆಸ್ಟೋರೆಂಟ್‌ಗೆ ಇರುವ ದೂರ ಮತ್ತು ಪ್ರಯಾಣದ ಸಮಯ, ನಿಮ್ಮ ಬಳಿ ಈಗಾಗಲೇ ಇರುವ ಆರ್ಡರ್‌ಗಳು, ನಿಮ್ಮ ವಾಹನ, ಹೆಚ್ಚು ಆರ್ಡರ್ ಬರುವ ಪ್ರದೇಶಗಳು ಮತ್ತು ನಿಮ್ಮ ರೇಟಿಂಗ್. ಆರ್ಡರ್ ತಡವಾಗುವ ಸಾಧ್ಯತೆ ಇದ್ದರೆ ದೂರಕ್ಕೆ ಹೆಚ್ಚು ಮಹತ್ವ.',
  ignored: 'ಯಾವುದನ್ನು ಪರಿಗಣಿಸುವುದಿಲ್ಲ',
  ignoredText: 'ನಿಮ್ಮ ಹೆಸರು, ನಿಮ್ಮ ಭಾಷೆ ಮತ್ತು ನೀವು ಹಿಂದೆ ನಿರಾಕರಿಸಿದ ಆರ್ಡರ್‌ಗಳು. ನಿರಾಕರಿಸಿದ ಆರ್ಡರ್ ಅನ್ನು ಮಾತ್ರ ನಿಮಗೆ ಮತ್ತೆ ನೀಡುವುದಿಲ್ಲ.',
  ask: 'ಈ ನಿರ್ಧಾರವನ್ನು ಪ್ರಶ್ನಿಸಿ',
  topics: {
    I_WAS_CLOSER: 'ನಾನು ಹತ್ತಿರದಲ್ಲಿದ್ದೆ', LOCATION_WRONG: 'ನನ್ನ ಸ್ಥಳ ತಪ್ಪಾಗಿತ್ತು',
    FEW_ORDERS: 'ನನಗೆ ಕಡಿಮೆ ಆರ್ಡರ್ ಸಿಗುತ್ತಿವೆ', OTHER: 'ಬೇರೆ ಕಾರಣ',
  },
  note: 'ವಿವರ ಸೇರಿಸಿ (ಐಚ್ಛಿಕ)',
  send: 'ನಿರ್ವಾಹಕರಿಗೆ ಕಳುಹಿಸಿ',
  cancel: 'ರದ್ದುಮಾಡಿ',
  waiting: 'ನೀವು ಇದರ ಬಗ್ಗೆ ಕೇಳಿದ್ದೀರಿ. ನಿರ್ವಾಹಕರು ಇಲ್ಲಿ ಉತ್ತರಿಸುತ್ತಾರೆ.',
  reply: 'ನಿರ್ವಾಹಕರ ಉತ್ತರ',
};

export const WORDS = { en, kn };

/** The decision as a list of sentences, the most important first. */
export function sentences(d, words) {
  if (d.method !== 'scored') return [words.method[d.method] ?? words.method.other];
  const area = d.areaOnly ? [words.area] : [];
  if (d.got) return [words.best(d), words.away(d), ...area];
  // kmCloser: a number, null when distance alone can't change it, missing when we can't tell.
  const change = d.factor === 'tie' || d.kmCloser === undefined ? []
    : [d.kmCloser === null ? words.notDistance : words.closer(d)];
  return [words.factor[d.factor], ...change, words.away(d), ...area];
}
