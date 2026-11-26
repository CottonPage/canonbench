# CanonBench results site

A static page (`index.html`, `app.js`, `style.css`) and the JSON it reads from `data/`. No build step, no framework,
no external requests. Every path is relative, so the folder works at a domain root or in a subfolder.

## Rebuild the data

From the repository root:

```bash
python3 scripts/build_site.py
```

It reads `results/v0.1` (books, judgments, `run.json`), scores them with `canonbench.score` (counting decided by
`canonbench.judge.is_counted`), and writes `site/data/`. It takes a minute or two, most of it spent in the text
measures of `canonbench.metrics`. It is safe to run while a run is still writing or judging: unfinished books show as
unfinished, and the scores use books both judges have finished, exactly like `canonbench report`. Rerun it whenever
the results change; files for books that no longer exist are removed.

Options: `--results <folder>` (default `results/v0.1`) and `--out <folder>` (default `site/data`).

## Look at it locally

```bash
python3 -m http.server 8000 --directory site
```

Then open http://localhost:8000/. Opening `index.html` straight from disk does not work, because browsers do not let a
page read JSON from a `file://` address.

## Host it

Copy the whole `site/` folder, `data/` included.

- **GitHub Pages**: publish `site/`, for example with a Pages workflow that uploads `site/` as the artifact, so it
  is served at `https://<user>.github.io/canonbench/`.
- **Behind a Next.js site at `/canonbench`**: proxy `/canonbench` and `/canonbench/:path*` to the Pages copy with
  rewrites in `next.config.js`, or copy `site/` into `public/canonbench/` and rewrite `/canonbench` to
  `/canonbench/index.html`.
- **Any other static host** (Netlify, Cloudflare Pages, S3, nginx): upload the folder as it is.

Next.js removes the trailing slash, so the page can load at `/canonbench`, where relative paths would point at the
site root. The first line of the page head handles that: when the address has neither a trailing slash nor a file
name, it adds `<base href="/canonbench/">`, and the script follows in-page links itself so they do not reload the
page. Data files are fetched relative to `document.baseURI`.

Before publishing, check the placeholders in `index.html`: the GitHub address
(`https://github.com/thomastruong158/canonbench`, also used for the method and licence links), the canonical and
Open Graph address (`https://www.infinitelibrary.ai/canonbench/`), the share image `og.png` (1200 by 630, to be added
next to `index.html`) and the `url` in the Dataset JSON-LD.

## The data files

- `data/leaderboard.json`: run facts, one cell per model and mode (`canonbench.score.cells`), contradictions by
  chapter position, judge agreement, progress counts and the three headline numbers.
- `data/index.json`: every book that exists, with chapters written and judged.
- `data/examples.json`: plot holes both judges agree on (in the same chapter, both judges counted a contradiction
  whose quotes share at least half their words), most vivid first.
- `data/books/<model>/<mode>/<brief>.json`: the chapter texts and, for each chapter, each judge's counted
  contradictions with their character offsets in the text, grouped into passages, plus the brief's facts.

Like everything under `results/`, the data files are under CC BY 4.0.
