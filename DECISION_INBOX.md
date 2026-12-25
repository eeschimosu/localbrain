# Decision Inbox: LocalBrain

Open decisions for the maintainer. Steps and drafts are in [`docs/LAUNCH_PACK.md`](docs/LAUNCH_PACK.md) and [`docs/DIRECTORIES_AND_BACKLINKS.md`](docs/DIRECTORIES_AND_BACKLINKS.md). Nothing is posted, submitted or published without a yes here.

## Open
- [ ] **Open the Pro sale?** The site shows Free and Pro with prices, and says Pro is not on sale. Before opening: build what the Pro rows promise, publish signed builds, confirm the VAT treatment and that the contact address in the Pro section receives mail. Then create an Ed25519 key pair and set `STRIPE_SECRET_KEY`, `PRO_SIGNING_KEY` (private key, PKCS#8, base64) and `PRO_SALES=open` on the Worker (`apps/web`). `PRO_SALES=test` with a Stripe test key tries it without real money. On the day it opens, send the one email we promised to the addresses in table `pro_waitlist` of the D1 database `localbrain-waitlist`, then delete them.
- [ ] **Publish `localbrain` on PyPI?** The name had no PyPI project on 24 December 2026. The GitHub Release, the Homebrew tap and the official MCP Registry all wait for this.
- [ ] **Then tag `v0.1.0`** on the same commit and publish the GitHub Release?
- [ ] **Publish the Homebrew formula in our own tap?** It needs the release tarball's checksum, and no `brew` test run is on record.
- [ ] **Submit to Glama?** `awesome-mcp-servers` requires that listing.
- [ ] **Launch date:** the pack suggests Show HN on day 1, the X thread on day 2 and Product Hunt on day 11. The Show HN comment has to be written by hand.
- [ ] **Buy a dedicated domain,** or stay on `localbrain.iglustar.io`? Availability has not been checked.

## Done
- [x] The site lives at `https://localbrain.iglustar.io`; `localbrain.anvilwolf.com` redirects to it.
- [x] `GET /api/health` added to the website's Worker (24 December 2026).
