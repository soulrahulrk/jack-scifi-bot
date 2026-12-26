import { build } from 'esbuild';
import fs from 'node:fs';
const read = (file) => fs.readFileSync(file, 'utf8');
const meta = JSON.parse(read('meta.json'));
const { font, title } = meta;

const woff = fs
  .readFileSync(
    new URL(
      'files/' + font + '-latin-wght-normal.woff2',
      import.meta.resolve('@fontsource-variable/' + font + '/index.css')
    )
  )
  .toString('base64');
const css = read('base.css') + '\n' + read('theme.css');
const { outputFiles } = await build({
  entryPoints: ['main.jsx'],
  bundle: true,
  minify: true,
  write: false,
  jsx: 'automatic',
  define: { 'process.env.NODE_ENV': '"production"' },
  legalComments: 'inline',
  target: 'es2020',
});
const js = outputFiles[0].text.replace(/<\/script/gi, '<\\/script');
fs.writeFileSync(
  'index.html',
  `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${title} · Rahul Kadyan</title><style>@font-face{font-family:Studio;src:url(data:font/woff2;base64,${woff});font-weight:100 900;font-display:swap}${css}</style></head><body><div id="root"></div><noscript>Enable JavaScript for this interactive demo.</noscript><script>${js}</script></body></html>`
);
