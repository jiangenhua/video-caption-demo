# Video Caption Demo

A zero-backend, static viewer for **video + action/caption segmentation** data.
It auto-loads a CSV from the repo, renders a click-through gallery of demo
clips, and syncs per-segment captions with a scrubbable timeline.

Upstream UI template: [`jiangenhua.github.io/video-caption-visualizer/csv-viewer.html`](https://jiangenhua.github.io/video-caption-visualizer/csv-viewer.html).
This fork keeps the same layout but swaps the "upload a CSV" flow for a
pre-packaged demo experience suitable for open-source hosting.

## What's different from the upstream

- **No upload required.** The page fetches `data/demo.csv` on load and shows
  its records as a demo gallery. The upload zone is still there as an
  "advanced" fallback so you can drop in another CSV at any time.
- **Self-contained.** All you need to publish is this folder — no server, no
  build step, no framework.
- **Local-video friendly.** Relative `video_url`s in the CSV resolve against
  the page origin, so you can bundle clips in `videos/` and point at them
  with `videos/clip_01.mp4` etc.
- **Mixed-content safe.** Any bare `http://` URL is upgraded to `https://`
  automatically when the page is served over HTTPS (e.g. on GitHub Pages).

## Folder layout

```
video-caption-demo/
├── index.html              # the viewer (open this in a browser)
├── data/
│   └── demo.csv            # the CSV the viewer auto-loads on page load
├── videos/                 # (optional) local .mp4 clips referenced by CSV
├── scripts/
│   └── make_demo_csv.py    # helper to sample rows from a larger CSV
├── .nojekyll               # tell GitHub Pages to skip Jekyll processing
├── .gitignore
├── LICENSE
└── README.md
```

## CSV format

The viewer expects the same schema as the upstream tool. Required columns:

| column           | type    | description                                              |
|------------------|---------|----------------------------------------------------------|
| `filename`       | string  | stable id (used as a chip label)                         |
| `video_url`      | string  | absolute URL or path **relative to the page** (see below)|
| `video_path`     | string  | optional; only used for display                          |
| `duration`       | float   | clip length in seconds (optional, timeline falls back)   |
| `caption_result` | JSON    | per-clip caption object (see below)                      |

`caption_result` is a JSON string (or a 1-element array) with this shape:

```jsonc
{
  "global_caption": "A man in a dark suit and fedora navigates a snow-covered rooftop…",
  "control_agent":  "A male figure wears a dark suit, grey fedora, black shoes…",
  "segments": [
    {
      "segment_id": 1,
      "start_time": 0.0,
      "end_time":   4.5,
      "action_label": "Walk along the snowy rooftop towards the metal railing",
      "caption": {
        "caption_abs":   "…full description of the scene…",
        "caption_delta": "…what changed since the previous segment…",
        "end_state":     "…state at the end of this segment…"
      }
    }
    // …more segments…
  ]
}
```

## Running it locally

Because `index.html` uses `fetch()` to load `data/demo.csv`, you must open
it through an HTTP server (file:// URLs block cross-origin fetches).

```bash
cd video-caption-demo
python3 -m http.server 8000
# then open http://localhost:8000 in your browser
```

You can also swap the CSV at runtime with `?csv=` — e.g.
`http://localhost:8000/?csv=data/my_other_run.csv`.

## Swapping in your own data

You have three ways to bring video + caption data into the demo, in order of
"least work to start" → "most polished for an open-source release":

1. **Just replace `data/demo.csv`** — same columns as above, with publicly
   reachable `video_url`s. Reload the page.
2. **Bundle local clips** — drop small mp4s into `videos/` and point each
   row's `video_url` at `videos/<name>.mp4`. See
   [`scripts/make_demo_csv.py`](#slicing-a-sample-from-a-larger-csv).
3. **Host videos on GitHub Releases** (recommended for public demos) — lets
   the repo stay small while still being fully self-contained. See
   [`scripts/upload_to_github_release.py`](#hosting-videos-on-github-releases-cdn).

If the CSV itself is large (tens of MB), prefer hosting it elsewhere and
passing it with `?csv=https://…` instead of committing it.

### Slicing a sample from a larger CSV

`scripts/make_demo_csv.py` slices a smaller demo out of a full CSV:

```bash
# take the first 10 valid rows of a big CSV, write to data/demo.csv
python3 scripts/make_demo_csv.py \
    --src "/path/to/video_action_caption_AAAGames_merged.csv" \
    --dst data/demo.csv \
    --n 10 \
    --skip-empty-caption
```

Add `--rewrite-urls-from videos/` to rewrite each `video_url` to
`videos/<filename>.mp4` — useful when you want the viewer to play local
clips that you've copied into `videos/`.

### Hosting videos on GitHub Releases (CDN)

The source CSV's `video_url`s may not be publicly reachable (e.g. Tencent's
`cos-internal.*` URLs are internal-only and return 403 to the open web).
For a public demo, re-host the clips on GitHub Releases — free, HTTPS, no
CORS preflight needed for `<video src>`, 2 GB per asset.

**Prereqs** (one-time):

```bash
brew install gh   # or: see https://cli.github.com/
gh auth login     # pick github.com → HTTPS → authenticate
```

Make sure the repo you're deploying to already exists on GitHub (public, so
the asset URLs are reachable by visitors).

**Step 1 — find out which mp4s the demo needs.**
The script can print the expected filenames without touching GitHub:

```bash
python3 scripts/upload_to_github_release.py \
    --src-csv "/path/to/video_action_caption_AAAGames_merged.csv" \
    --n 10 --skip-empty-caption --list-needed
# prints something like
#   ✗  b423bcfae0e2e77ed6141a5d7f09ca68.mp4
#   ✗  f58bed0dd4ebe84a2f43ef2198bbccc6.mp4
#   …
```

**Step 2 — put the matching mp4s in `videos/`.**
Either copy them off your internal network (scp from the cephfs path in the
CSV's `video_path` column), or download from a source you control. File
names must be `<filename>.mp4` by default (override with `--file-pattern`).

Re-run `--list-needed` to verify every row is now `✓`.

**Step 3 — upload and rewrite the CSV with one command.**

```bash
# dry-run first to see what would happen
python3 scripts/upload_to_github_release.py \
    --src-csv "/path/to/video_action_caption_AAAGames_merged.csv" \
    --repo    jiangenhua/video-caption-demo \
    --tag     demo-assets-v1 \
    --n 10 --skip-empty-caption --dry-run

# then for real
python3 scripts/upload_to_github_release.py \
    --src-csv "/path/to/video_action_caption_AAAGames_merged.csv" \
    --repo    jiangenhua/video-caption-demo \
    --tag     demo-assets-v1 \
    --n 10 --skip-empty-caption
```

What happens:

- If the release `demo-assets-v1` doesn't exist, it's created.
- Each local `videos/<filename>.mp4` is uploaded with
  `gh release upload --clobber`.
- `data/demo.csv` is rewritten so every `video_url` becomes
  `https://github.com/<repo>/releases/download/<tag>/<filename>.mp4`.

Commit `data/demo.csv` and push — the next GitHub Pages build will serve
videos off the release assets, no secrets, no expiring signed URLs.

> **Adding more clips later:** just drop more mp4s into `videos/`, re-run
> the same command (optionally bump `--n`). The script is idempotent because
> it uses `--clobber` on upload and rewrites the CSV from scratch each time.

## Deploying to GitHub Pages

1. Create a new public repo on GitHub (e.g. `video-caption-demo`).
2. Copy this folder into the repo root and push.
3. In the repo settings → **Pages**, pick the `main` branch / `/ (root)` as
   the source, then **Save**.
4. Your site will be served at
   `https://<your-username>.github.io/<repo-name>/`.

Because `.nojekyll` is present, GitHub Pages will serve every file as-is
(important for the `data/` and `videos/` folders).

### Keep in mind

- **Video URLs must be reachable by the browser.** If you keep Tencent COS
  URLs they need to be publicly accessible and CORS-permissive; internal
  `cos-internal…` URLs won't play for visitors outside your network.
- **Mixed content.** HTTPS pages (all GitHub Pages sites) can't load plain
  `http://` video. The viewer upgrades bare `http://` to `https://`
  automatically, but the target server must actually serve HTTPS.
- **File-size limits.** GitHub blocks pushes over 100 MB per file and
  recommends keeping repos under 1 GB. For large video corpora, store
  the clips on a CDN / object store and point the CSV there.

## Keyboard shortcuts

| Key                  | Action                                 |
|----------------------|----------------------------------------|
| `Space`              | Play / pause the video                 |
| `← / →`              | Skip 2 s back / forward                |
| `Shift + ↑ / ↓`      | Previous / next record                 |
| `⌘/Ctrl + D`         | Toggle the dashboard panel             |

## License

MIT — see [`LICENSE`](./LICENSE).
