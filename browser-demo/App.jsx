import { useState } from 'react';
import { Orbit, MessageCircle, ScanLine, Film } from 'lucide-react';
import { StarsBackground } from './stars-background';
import data from './data.json';
export const brand = 'Jack',
  Logo = Orbit;
const movies = [
  [
    'Interstellar',
    'space,time,family',
    'A pilot leaves his children behind to look for a home beyond Earth.',
  ],
  [
    'Arrival',
    'aliens,time,language,family',
    'A linguist learns to communicate with visitors whose experience of time is unfamiliar.',
  ],
  [
    'Contact',
    'space,aliens,language',
    'An astronomer traces a radio signal to a possible invitation.',
  ],
  [
    'The Martian',
    'space,survival,mars',
    'A stranded astronaut grows food and improvises a way to reach Earth.',
  ],
  ['Gravity', 'space,survival', 'Two astronauts face dwindling oxygen and orbital debris.'],
  ['Moon', 'space,robots,identity', 'A lunar worker questions his memories as his contract ends.'],
  [
    'Ad Astra',
    'space,family',
    'An astronaut searches for his father near the edge of the solar system.',
  ],
  [
    'WALL-E',
    'robots,space,environment',
    'A cleanup robot discovers a sign of life on an abandoned Earth.',
  ],
  [
    'Ex Machina',
    'robots,ai,identity',
    'A programmer is asked to evaluate an android in an isolated lab.',
  ],
  [
    'Her',
    'ai,relationships',
    'A writer develops a relationship with a conversational operating system.',
  ],
  [
    'Blade Runner',
    'robots,identity,memory',
    'A detective hunts synthetic humans who want longer lives.',
  ],
  [
    'The Matrix',
    'ai,simulation,identity',
    'A programmer questions the reality of his everyday world.',
  ],
  [
    'Edge of Tomorrow',
    'aliens,time,action',
    'A soldier relives the same day in a war against alien invaders.',
  ],
  [
    'Source Code',
    'time,simulation,memory',
    'A soldier repeatedly explores a short interval before a train disaster.',
  ],
  [
    'Gattaca',
    'genetics,identity,space',
    'A prospective astronaut tries to escape a society ruled by genetic selection.',
  ],
  [
    'Annihilation',
    'aliens,environment,genetics',
    'An expedition enters a zone where living things are changing.',
  ],
  [
    'The Iron Giant',
    'robots,family,aliens',
    'A boy befriends a machine that can choose what it becomes.',
  ],
  [
    'Solaris',
    'space,memory,relationships',
    'A psychologist investigates a space station haunted by memories.',
  ],
].map(([name, tags, note]) => ({ name, tags: tags.split(','), note }));
const aliases = {
  android: 'robots',
  robot: 'robots',
  alien: 'aliens',
  spaceship: 'space',
  astronaut: 'space',
  astronauts: 'space',
  'artificial intelligence': 'ai',
  'time travel': 'time',
  'time loop': 'time',
  romance: 'relationships',
  dystopia: 'simulation',
};
const clean = (s) =>
  ' ' +
  s
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim() +
  ' ';
const themes = [...new Set(movies.flatMap((m) => m.tags))];
export default function App() {
  const [value, type] = useState('What are some movies like Interstellar?');
  const [favorites, keep] = useState([]);
  const has = (x) => clean(value).includes(clean(x));
  const seeds = movies.filter(
    (m) => has(m.name) && !(m.name === 'Her' && !/\\bHer\\b/.test(value))
  );
  const terms = [
    ...new Set([
      ...themes.filter(has),
      ...Object.keys(aliases)
        .filter(has)
        .map((k) => aliases[k]),
    ]),
  ];
  const keywords = data.filter(has);
  const requested = [...new Set([...terms, ...seeds.flatMap((m) => m.tags)])];
  const hits = movies
    .filter((m) => !seeds.includes(m))
    .map((m) => {
      const shared = m.tags.filter((k) => requested.includes(k));
      const score = shared.reduce((sum, k) => sum + (terms.includes(k) ? 2 : 1), 0);
      return { ...m, score, shared };
    })
    .filter((m) => m.score)
    .sort((a, b) => b.score - a.score)
    .slice(0, 4);
  return (
    <>
      <StarsBackground starDensity={0.00035} />
      <div className="sky">
        <div className="planet" />
        <div className="eyebrow flex">
          <Film size={15} />
          Sci-fi assistant
        </div>
        <h1>Find your next sci-fi film</h1>
        <p>
          Name a film you like or describe a theme. Jack compares a small library and explains each
          match.
        </p>
      </div>
      <div className="grid jack">
        <section className="panel stack">
          <h2 className="flex">
            <MessageCircle size={20} />
            Question
          </h2>
          <textarea
            id="query"
            aria-label="Question"
            value={value}
            onChange={(e) => type(e.target.value)}
          />
          <div className="flex prompts">
            {[
              ['Space travel', 'Which films feature space travel?'],
              ['Robots', 'Show me films about robots'],
              ['Off topic', 'How do I bake sourdough?'],
            ].map(([label, text]) => (
              <button key={label} onClick={() => type(text)}>
                {label}
              </button>
            ))}
          </div>
          <div className="line" />
          <div>
            <small>Matched titles and themes</small>
            <p>{[...seeds.map((m) => m.name), ...requested].join(' · ') || 'None yet'}</p>
          </div>
          <small>
            Local search across {movies.length} hand-picked films. The demo ranks shared themes and
            gives extra weight to themes you type.
          </small>
          {favorites.length > 0 && (
            <div className="watch">
              <h2>Watchlist · {favorites.length}</h2>
              {favorites.map((title) => (
                <div className="between" key={title}>
                  <b>{title}</b>
                  <button onClick={() => keep(favorites.filter((t) => t !== title))}>Remove</button>
                </div>
              ))}
            </div>
          )}
        </section>
        <section className="panel stack" aria-live="polite">
          <h2 className="flex">
            <ScanLine size={21} />
            {hits.length ? 'Recommended films' : 'No matching films'}
          </h2>
          {!hits.length && (
            <div className="result fail">
              <b>
                {keywords.length
                  ? 'No theme in this collection matched.'
                  : 'Try a sci-fi title or theme.'}
              </b>
              <p>Try “Arrival”, “robots” or “time travel”.</p>
            </div>
          )}
          {hits.map((m) => (
            <article className="film" key={m.name}>
              <div className="between">
                <h3>{m.name}</h3>
                <button
                  aria-pressed={favorites.includes(m.name)}
                  onClick={() =>
                    keep(
                      favorites.includes(m.name)
                        ? favorites.filter((t) => t !== m.name)
                        : [...favorites, m.name]
                    )
                  }
                >
                  {favorites.includes(m.name) ? '✓ Saved' : '+ Save'}
                </button>
              </div>
              <p>{m.note}</p>
              <div className="between">
                <small>{m.shared.join(' · ')}</small>
                <button onClick={() => type('More like ' + m.name)}>More like this →</button>
              </div>
            </article>
          ))}
        </section>
      </div>
    </>
  );
}
