import { createRoot } from 'react-dom/client';
import { useState } from 'react';
import { ArrowUpRight, RotateCcw, SquareCode } from 'lucide-react';
import meta from './meta.json';
import App, { Logo, brand } from './App';
function Shell() {
  const [version, reset] = useState(0);
  return (
    <>
      <header className="bar">
        <nav className="wrap">
          <div className="brand">
            <div className="mark">
              <Logo size={23} strokeWidth={2.3} />
            </div>
            {brand}
          </div>
          <span className="sandbox">Demo</span>
          <div className="navlinks">
            <button aria-label="Reset demo" title="Reset demo" onClick={() => reset((n) => n + 1)}>
              <RotateCcw size={16} />
              <span>Reset</span>
            </button>
            <a
              href={'https://github.com/soulrahulrk/' + meta.repo}
              target="_blank"
              rel="noopener noreferrer"
              aria-label="GitHub source"
            >
              <SquareCode size={17} />
              <span>Source</span>
            </a>
            <a href={'https://portfoliork-gamma.vercel.app/projects/' + meta.id}>
              Case study
              <ArrowUpRight size={15} />
            </a>
          </div>
        </nav>
      </header>
      <main className="wrap">
        <App key={version} />
      </main>
      <footer className="wrap">
        <span>
          Built by <a href="https://portfoliork-gamma.vercel.app/">Rahul Kadyan</a>
        </span>
        <span>Browser demo · Changes reset on reload</span>
      </footer>
    </>
  );
}
createRoot(document.getElementById('root')).render(<Shell />);
