import Foundation

public struct BrainSearchHit: Codable, Sendable, Identifiable, Hashable {
    public var id: String { path }
    public let path: String
    public let line: Int?
    public let scope: String
    public let title: String
    public let description: String
    public let updated: String
    public let score: Double
    public let arms: [String]
    public let supersededBy: String?
    public let snippet: String

    enum CodingKeys: String, CodingKey {
        case path, line, scope, title, description, updated, score, arms, snippet
        case supersededBy = "superseded_by"
    }
}

public struct BrainHealthSummary: Codable, Sendable {
    public let verdict: String
    public let name: String
    public let inboxPending: Int
    public let embedDaemonAlive: Bool

    enum CodingKeys: String, CodingKey {
        case verdict, name
        case inboxPending = "inbox_pending"
        case embedDaemonAlive = "embed_daemon_alive"
    }
}

public struct BrainProposalRequest: Codable, Sendable {
    public let title: String
    public let body: String
    public let kind: String

    public init(title: String, body: String, kind: String = "note") {
        self.title = title
        self.body = body
        self.kind = kind
    }
}
