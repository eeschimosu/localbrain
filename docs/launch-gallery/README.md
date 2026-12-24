# Launch gallery

> **Drafts.** Nothing here has been uploaded or posted. Captions and the go/no-go list are in [`LAUNCH_PACK.md`](../LAUNCH_PACK.md).

Five 1270×760 WebP slides for Product Hunt, in upload order. If the upload form rejects WebP, convert them to PNG first. Show HN has no gallery; link to the site instead.

| File | Alt text |
|---|---|
| `01-current-decision-first.webp` | Terminal search for "hosted vector database". ADR-002 is first and ADR-001 is marked as superseded. |
| `02-time-travel.webp` | The same search as of 1 September 2026 returns only ADR-001. |
| `03-deleted-lines-stay-deleted.webp` | Two merges of the same files. Git's union merge brings back a deleted line; merge=lines does not. |
| `04-secret-guard.webp` | A proposed note containing a gitleaks bypass marker is refused. |
| `05-explorer.webp` | The Explorer's graph of links between the 11 sample notes. |

The terminal text is real command output from the sample vault; the colours, line wrapping and headlines are added. Times shown are for 11 notes, so quote the 1,000-note benchmark instead.

Rebuild the slides and the site's demo video:

```bash
pnpm --filter @localbrain/explorer build
node scripts/render-launch-media.mjs          # or: gallery, video
```
