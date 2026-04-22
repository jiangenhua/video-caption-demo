# videos/

Drop locally-bundled clips here (e.g. `videos/my_clip.mp4`).

When a CSV row's `video_url` is a relative path like `videos/my_clip.mp4`,
the viewer resolves it against the page origin, so everything works offline.

To rewrite your CSV to point at this folder in one go, use:

```bash
python3 ../scripts/make_demo_csv.py \
    --src /path/to/full.csv \
    --dst ../data/demo.csv \
    --n 10 \
    --rewrite-urls-from videos/
```

Then copy the corresponding `<filename>.mp4` files into this folder.

> **Note:** GitHub blocks pushes larger than 100 MB per file and
> recommends keeping the repo under 1 GB. For bigger corpora, host
> clips on an object store / CDN and keep only the CSV here.
