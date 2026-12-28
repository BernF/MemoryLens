# Recording indicator

The mark uses graphite `#23282F` and cyan `#00C2CE`.

| Asset | Use |
|---|---|
| `favicon.svg` | Scalable browser icon |
| `favicon-32.png` and `favicon-16.png` | Older browsers |
| `apple-touch-icon.png` (180×180) | iOS home screen |
| `favicon-512.png` | App manifest and source for other sizes |
| `mark-rec-mono.svg` | Single-color print and documentation |

## Links in `frontend/index.html`

```html
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32.png">
<link rel="icon" type="image/png" sizes="16x16" href="/favicon-16.png">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
```

Place the linked assets in `frontend/`, the nginx document root.
