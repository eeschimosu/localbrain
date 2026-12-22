# Swift 6 / SwiftUI Companion Specification (macOS Menu-Bar + iOS)

## Product Goals

Give LocalBrain users a zero-friction native Apple experience without weakening local-first privacy:
- **macOS Menu-Bar App (`LocalBrainBar`):** Lives quietly in the menu bar (`MenuBarExtra`), watches the vault via `FSEvents`, displays git sync & gitleaks health, monitors the local ONNX Unix-socket daemon, and opens a Spotlight-style `Cmd+Shift+B` hybrid recall palette.
- **iOS Companion (`LocalBrainPocket`):** Connects exclusively to a user-owned thin-scope HTTPS MCP endpoint (Tailscale Serve or Cloudflare Access SSO), provides offline-cached read search and 1-tap voice/text `propose` into `inbox/`, and stores **zero secrets** on the device.

## Shared Swift 6 Package (`companion/swift`)

Starter package included at [`companion/swift/Package.swift`](../companion/swift/Package.swift):
- Targets macOS 15+ and iOS 18+ with Swift 6 strict concurrency (`StrictConcurrency`).
- `BrainModels.swift`: `Sendable` `Codable` structs (`BrainSearchHit`, `BrainHealthSummary`, `BrainProposalRequest`).
- `LocalBrainClient.swift`: Swift 6 `actor` speaking to either `http://127.0.0.1:4317` (local macOS Hono Explorer API) or an authenticated remote thin-scope HTTPS endpoint (iOS).

## macOS Menu-Bar Architecture

| Surface | SwiftUI API | Behavior |
|---|---|---|
| Status icon | `MenuBarExtra("LocalBrain", systemImage: "brain.head.profile")` | Monochrome icon; dot badge turns amber on WARN or vermilion on FAIL/secret-guard block |
| Quick recall HUD | `NSPanel` floating window (`Cmd+Shift+B`) | Instant debounced `LocalBrainClient.search(query:)`, arrow-key navigation, `Enter` opens note in `$EDITOR` or copies path+line |
| Vault watcher | `FSEventStreamCreate` on `~/brain` | Debounces 800 ms, triggers `localbrain index update` |
| Sync scheduler | `NSBackgroundActivityScheduler` (15 min) | Runs `localbrain sync push`; surfaces notification if gitleaks blocks a secret |
| Daemon manager | `SMAppService` LaunchAgent | Keeps `localbrain embed-serve` warm on `~/.cache/localbrain/<hash>/embed.sock` |

## iOS Companion Architecture

| Surface | iOS API | Security Boundary |
|---|---|---|
| Quick capture | `AppIntents` + Lock Screen / Action Button widget | Sends text/dictated note to `POST /api/propose` (`inbox/` quarantine only) |
| Read search | `NavigationSplitView` + `.searchable` | Thin scope hides `private/`, `raw/`, `ledger/`; never exposes task leases or direct wiki writes |
| Transport | Tailscale private HTTPS or Cloudflare Access OIDC | Short-lived session token in Keychain (`kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`) |

## Build & Verification Note

SwiftUI apps require Xcode 16+ on macOS (`swift build` / `xcodebuild`). On Linux CI and dev hosts, the Swift 6 source package is staged and versioned cleanly in `companion/swift/` ready for macOS Xcode verification and TestFlight packaging.
