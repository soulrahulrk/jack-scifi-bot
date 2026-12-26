import { useState } from 'react';
import { Orbit, MessageCircle, ScanLine, Check, X, ShieldCheck, Film } from 'lucide-react';
import { StarsBackground } from './stars-background';
import data from './data.json';
export const brand = 'Jack',
  Logo = Orbit;
export default function App() {
  const [value, type] = useState('What are some movies like Interstellar?'),
    [s, adjust] = useState(72);
  const q = value.toLowerCase().replace(/[^a-z0-9 -]/g, ' '),
    matches = data.filter((k) => (' ' + q + ' ').includes(' ' + k + ' ')),
    score = s / 100;
  const pass = matches.length > 0 && score >= 0.35;
  return (
    <>
      <StarsBackground starDensity={0.00035} />
      <div className="sky">
        <div className="planet" />
        <div className="eyebrow flex">
          <Film size={15} />
          Sci-fi assistant
        </div>
        <h1>Would Jack answer?</h1>
        <p>Test two of Jack’s guardrails before a question reaches the language model.</p>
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
            <div className="between">
              <label htmlFor="score">Simulated similarity</label>
              <b>{score.toFixed(2)}</b>
            </div>
            <input
              id="score"
              type="range"
              min="0"
              max="100"
              value={s}
              onChange={(e) => adjust(+e.target.value)}
            />
            <div className="between">
              <small>0.00 · Unrelated</small>
              <small>1.00 · Exact</small>
            </div>
          </div>
        </section>
        <section className="panel stack">
          <h2 className="flex">
            <ScanLine size={21} />
            Decision trace
          </h2>
          <div className="gate flex">
            <span className={matches.length ? 'ok' : 'fail'}>
              {matches.length ? <Check /> : <X />}
            </span>
            <div>
              <b>Keyword match</b>
              <p>{matches.join(', ') || 'No sci-fi terms found'}</p>
            </div>
          </div>
          <div className="gate flex">
            <span className={score >= 0.35 ? 'ok' : 'fail'}>
              {score >= 0.35 ? <Check /> : <X />}
            </span>
            <div>
              <b>Relevance threshold</b>
              <p>
                {score.toFixed(2)} {score >= 0.35 ? '≥' : '<'} 0.35
              </p>
            </div>
          </div>
          <div aria-live="polite" className={'result flex ' + (pass ? 'ok' : 'fail')}>
            <ShieldCheck size={24} />
            <b>
              {!matches.length
                ? 'No keyword match'
                : score < 0.35
                  ? 'Low relevance'
                  : 'Both checks passed'}
            </b>
          </div>
          <small>
            This simulation uses the project’s keyword list. The full assistant also checks titles
            and embeddings.
          </small>
        </section>
      </div>
    </>
  );
}
