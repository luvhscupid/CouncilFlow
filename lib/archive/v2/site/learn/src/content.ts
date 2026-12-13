// All deterministic content lives here. Pure data: no DOM, no storage, erasable TypeScript only.

export type Tag = 'subject-verb' | 'article' | 'past-tense' | 'word-order' | 'word-meaning' | 'naturalness' | 'tone' | 'pronunciation'
export type Area = 'grammar' | 'vocabulary' | 'construction' | 'expression' | 'articulation' | 'confidence'
export type ExerciseId = 'conversation' | 'builder' | 'wordContext' | 'natural' | 'tone' | 'articulation'

export const TAGS: Tag[] = ['subject-verb', 'article', 'past-tense', 'word-order', 'word-meaning', 'naturalness', 'tone', 'pronunciation']

// Fixed order: it is also the tie-break order for the recommendation.
export const AREAS: Area[] = ['grammar', 'vocabulary', 'construction', 'expression', 'articulation', 'confidence']

export const TAG_AREA: Record<Tag, Area> = {
  'subject-verb': 'grammar',
  article: 'grammar',
  'past-tense': 'grammar',
  'word-order': 'construction',
  'word-meaning': 'vocabulary',
  naturalness: 'expression',
  tone: 'confidence',
  pronunciation: 'articulation',
}

export const AREA_LABEL: Record<Area, string> = {
  grammar: 'Grammar',
  vocabulary: 'Vocabulary',
  construction: 'Sentence construction',
  expression: 'Expression',
  articulation: 'Articulation',
  confidence: 'Confidence',
}

export const AREA_EXERCISE: Record<Area, ExerciseId> = {
  grammar: 'conversation',
  vocabulary: 'wordContext',
  construction: 'builder',
  expression: 'natural',
  articulation: 'articulation',
  confidence: 'tone',
}

export const EXERCISE_NAME: Record<ExerciseId, string> = {
  conversation: 'Conversation',
  builder: 'Sentence builder',
  wordContext: 'Word in context',
  natural: 'Natural or not',
  tone: 'Tone and wording',
  articulation: 'Say it aloud',
}

export const EXERCISES: ExerciseId[] = ['conversation', 'builder', 'wordContext', 'natural', 'tone', 'articulation']

// ---- Engine tables (closed lexicon: a word outside these tables is never judged) ----

// [base, third-person singular, past]. Verbs whose past equals the base are left out on purpose.
export const VERBS: [string, string, string][] = [
  ['go', 'goes', 'went'], ['eat', 'eats', 'ate'], ['buy', 'buys', 'bought'], ['see', 'sees', 'saw'],
  ['have', 'has', 'had'], ['do', 'does', 'did'], ['make', 'makes', 'made'], ['take', 'takes', 'took'],
  ['come', 'comes', 'came'], ['get', 'gets', 'got'], ['give', 'gives', 'gave'], ['say', 'says', 'said'],
  ['think', 'thinks', 'thought'], ['write', 'writes', 'wrote'], ['drink', 'drinks', 'drank'],
  ['meet', 'meets', 'met'], ['run', 'runs', 'ran'], ['sleep', 'sleeps', 'slept'], ['speak', 'speaks', 'spoke'],
  ['bring', 'brings', 'brought'], ['know', 'knows', 'knew'], ['find', 'finds', 'found'], ['tell', 'tells', 'told'],
  ['leave', 'leaves', 'left'], ['teach', 'teaches', 'taught'],
  ['play', 'plays', 'played'], ['watch', 'watches', 'watched'], ['want', 'wants', 'wanted'],
  ['like', 'likes', 'liked'], ['work', 'works', 'worked'], ['study', 'studies', 'studied'],
  ['walk', 'walks', 'walked'], ['visit', 'visits', 'visited'], ['need', 'needs', 'needed'],
  ['love', 'loves', 'loved'], ['live', 'lives', 'lived'], ['help', 'helps', 'helped'], ['call', 'calls', 'called'],
  ['cook', 'cooks', 'cooked'], ['clean', 'cleans', 'cleaned'], ['talk', 'talks', 'talked'],
  ['listen', 'listens', 'listened'], ['open', 'opens', 'opened'], ['start', 'starts', 'started'],
  ['finish', 'finishes', 'finished'], ['learn', 'learns', 'learned'],
]

// Forms like "goed" are never words, so they are flagged wherever they appear.
export const OVERGENERALISED: Record<string, string> = {
  goed: 'went', buyed: 'bought', eated: 'ate', taked: 'took', maked: 'made', comed: 'came', gived: 'gave',
  thinked: 'thought', runned: 'ran', sleeped: 'slept', speaked: 'spoke', knowed: 'knew', finded: 'found',
  teached: 'taught', writed: 'wrote', drinked: 'drank', haved: 'had', bringed: 'brought', telled: 'told',
  leaved: 'left', meeted: 'met', getted: 'got',
}

export const PRONOUN_SG = ['he', 'she', 'it']
export const PRONOUN_PL = ['you', 'we', 'they']
export const SG_NOUNS = ['student', 'teacher', 'dog', 'cat', 'friend', 'brother', 'sister', 'mother', 'father', 'man', 'woman', 'child', 'boy', 'girl', 'doctor', 'baby']
export const PL_NOUNS = ['students', 'teachers', 'dogs', 'cats', 'friends', 'brothers', 'sisters', 'mothers', 'fathers', 'men', 'women', 'children', 'boys', 'girls', 'doctors', 'people', 'parents']
export const DETERMINERS = ['the', 'my', 'your', 'his', 'her', 'our', 'their', 'this', 'that', 'these', 'those', 'a', 'an']
export const ADVERBS = ['always', 'usually', 'never', 'often', 'sometimes', 'really', 'also', 'just', 'already']
// Words after which "he/she/it" is an object ("let it go"), so agreement is not judged.
export const OBJECT_CUES = ['let', 'lets', 'make', 'makes', 'made', 'help', 'helps', 'watch', 'see', 'saw', 'hear', 'heard']
// Words that open a new clause, so the next noun phrase is a subject.
export const CLAUSE_OPENERS = ['yesterday', 'today', 'tomorrow', 'then', 'but', 'because', 'when', 'if', 'while', 'so', 'that']
export const PAST_UNITS = ['week', 'night', 'year', 'month', 'summer', 'winter', 'weekend', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday', 'time']
export const MASS_NOUNS = ['advice', 'information', 'furniture', 'homework', 'news', 'luggage', 'equipment']
// A mass noun is flagged only when one of these (or the end of the text) follows, so "a homework assignment" is left alone.
export const MASS_FOLLOW = ['is', 'was', 'are', 'for', 'to', 'about', 'from', 'and', 'but', 'that', 'on', 'in', 'at', 'with', 'please', 'today', 'now', 'yesterday', 'of', 'as', 'you', 'me', 'him', 'her', 'us', 'them', 'too', 'so', 'because']
// Starts with a vowel letter but a consonant sound, and the reverse.
export const CONSONANT_SOUND = /^(uni|use|usu|uti|eu|ewe|one|once)/
export const VOWEL_SOUND = /^(hour|honest|honou?r|heir)/

// ---- Exercise content ----

export type Intent = {
  id: string
  prompt: string
  tag: Tag
  must: string[][]
  accepts: string[]
}

export const INTENTS: Intent[] = [
  {
    id: 'sister-school',
    prompt: 'A classmate asks about your sister Mia. Tell them that she goes to school every day.',
    tag: 'subject-verb',
    must: [['she', 'my sister', 'mia'], ['goes to school', 'walks to school', 'takes the bus to school', 'attends school', 'goes to the school']],
    accepts: ['She goes to school every day', 'My sister goes to school every day', 'Mia goes to school every day', 'She goes to school each day', 'Every day she goes to school'],
  },
  {
    id: 'market-yesterday',
    prompt: 'Your friend asks what you did yesterday. Say that you went to the market.',
    tag: 'past-tense',
    must: [['i', 'we'], ['went', 'visited', 'walked', 'bought', 'saw']],
    accepts: ['I went to the market yesterday', 'Yesterday I went to the market', 'We went to the market yesterday', 'I visited the market yesterday'],
  },
  {
    id: 'zoo-elephant',
    prompt: 'You are at the zoo and spot something huge. Say that you see an elephant.',
    tag: 'article',
    must: [['i', 'we', 'there is', 'there'], ['elephant']],
    accepts: ['I see an elephant', 'I can see an elephant', 'There is an elephant', 'Look, an elephant', 'We see an elephant at the zoo'],
  },
]

export type BuilderItem = { id: string; prompt: string; bank: string[]; accepted: string[] }

export const BUILDER_ITEMS: BuilderItem[] = [
  { id: 'football', prompt: 'Say that Tom plays football, and when: on Sundays.', bank: ['on', 'Sundays', 'plays', 'football', 'Tom'], accepted: ['Tom plays football on Sundays', 'On Sundays Tom plays football'] },
  { id: 'station', prompt: 'Ask where the station is.', bank: ['is', 'where', 'the', 'station'], accepted: ['Where is the station'] },
  { id: 'coffee', prompt: 'Say that she always drinks coffee in the morning.', bank: ['coffee', 'in', 'drinks', 'the', 'She', 'morning', 'always'], accepted: ['She always drinks coffee in the morning', 'In the morning she always drinks coffee'] },
]

export type ContextSet = {
  id: string
  word: string
  contexts: { sentence: string; meaning: string }[]
  question: { sentence: string; options: string[]; answer: number }
}

export const CONTEXT_SETS: ContextSet[] = [
  {
    id: 'light',
    word: 'light',
    contexts: [
      { sentence: 'The room was full of light.', meaning: 'brightness' },
      { sentence: 'This bag is very light.', meaning: 'not heavy' },
      { sentence: 'Please light the candle.', meaning: 'set on fire' },
    ],
    question: { sentence: 'He wore a light jacket on the warm day.', options: ['brightness', 'not heavy', 'set on fire'], answer: 1 },
  },
  {
    id: 'close',
    word: 'close',
    contexts: [
      { sentence: 'Please close the door.', meaning: 'shut' },
      { sentence: 'The shop is close to my house.', meaning: 'near' },
      { sentence: 'She is a close friend.', meaning: 'very friendly' },
    ],
    question: { sentence: 'The bank is close to the station.', options: ['shut', 'near', 'very friendly'], answer: 1 },
  },
]

export type NaturalPair = { id: string; options: [string, string]; natural: 0 | 1; reason: string }

export const NATURAL_PAIRS: NaturalPair[] = [
  { id: 'agree', options: ['I am agree with you.', 'I agree with you.'], natural: 1, reason: '"Agree" is already a verb, so English does not add "am".' },
  { id: 'lend', options: ['Can you lend me a pen?', 'Can you borrow me a pen?'], natural: 0, reason: 'You lend to someone and borrow from someone; "lend me" is the natural direction.' },
  { id: 'mistake', options: ['He did a mistake.', 'He made a mistake.'], natural: 1, reason: 'English pairs "make" with "mistake".' },
  { id: 'old', options: ['I have twenty years.', 'I am twenty years old.'], natural: 1, reason: 'English gives age with "be", not "have".' },
]

export type ToneLevel = 'blunt' | 'neutral' | 'polite'
export type ToneSet = { id: string; situation: string; options: { text: string; level: ToneLevel }[]; best: ToneLevel }

export const TONE_SETS: ToneSet[] = [
  {
    id: 'file',
    situation: 'You ask a colleague you do not know well to send you a file.',
    options: [{ text: 'Send me the file.', level: 'blunt' }, { text: 'Can you send me the file?', level: 'neutral' }, { text: 'Could you please send me the file?', level: 'polite' }],
    best: 'polite',
  },
  {
    id: 'cafe',
    situation: 'You order a coffee from a stranger at a cafe.',
    options: [{ text: 'Give me a coffee.', level: 'blunt' }, { text: 'I want a coffee.', level: 'neutral' }, { text: 'Could I have a coffee, please?', level: 'polite' }],
    best: 'polite',
  },
  {
    id: 'wait',
    situation: 'You text a close friend to ask them to wait for you.',
    options: [{ text: 'Wait.', level: 'blunt' }, { text: 'Wait for me a sec.', level: 'neutral' }, { text: 'Would you mind waiting for me, please?', level: 'polite' }],
    best: 'neutral',
  },
]

export const POLITENESS_MARKERS = ['please', 'could', 'would', 'may', 'mind']

export const ARTICULATION_PHRASES = ['I would like a glass of water please', 'She sells sea shells by the sea shore', 'The weather is nice today']

export const TONE_REASON: Record<ToneLevel, string> = {
  blunt: 'A bare command sounds like an order.',
  neutral: 'Between people who know each other, a plain line sounds natural; heavier politeness can sound stiff.',
  polite: 'With someone you do not know well, softeners such as could and please keep the request respectful.',
}
