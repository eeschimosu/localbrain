import Foundation

/// Swift 6 actor talking to either the local Hono Explorer API (macOS) or a thin-scope HTTPS MCP gateway (iOS).
public actor LocalBrainClient {
    private let baseURL: URL
    private let session: URLSession
    private let bearerToken: String?

    public init(
        baseURL: URL = URL(string: "http://127.0.0.1:4317")!,
        bearerToken: String? = nil,
        session: URLSession = .shared
    ) {
        self.baseURL = baseURL
        self.bearerToken = bearerToken
        self.session = session
    }

    public func search(query: String, asOf: String? = nil) async throws -> [BrainSearchHit] {
        var components = URLComponents(url: baseURL.appendingPathComponent("api/search"), resolvingAgainstBaseURL: false)!
        var items = [URLQueryItem(name: "q", value: query)]
        if let asOf, !asOf.isEmpty {
            items.append(URLQueryItem(name: "as_of", value: asOf))
        }
        components.queryItems = items
        let (data, response) = try await session.data(for: makeRequest(url: components.url!))
        try validate(response)
        struct Wrapper: Decodable { let hits: [BrainSearchHit] }
        return try JSONDecoder().decode(Wrapper.self, from: data).hits
    }

    public func health() async throws -> BrainHealthSummary {
        let url = baseURL.appendingPathComponent("api/health")
        let (data, response) = try await session.data(for: makeRequest(url: url))
        try validate(response)
        return try JSONDecoder().decode(BrainHealthSummary.self, from: data)
    }

    public func propose(_ proposal: BrainProposalRequest) async throws -> String {
        var req = makeRequest(url: baseURL.appendingPathComponent("api/propose"), method: "POST")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try JSONEncoder().encode(proposal)
        let (data, response) = try await session.data(for: req)
        try validate(response)
        struct Resp: Decodable { let path: String }
        return try JSONDecoder().decode(Resp.self, from: data).path
    }

    private func makeRequest(url: URL, method: String = "GET") -> URLRequest {
        var req = URLRequest(url: url)
        req.httpMethod = method
        if let bearerToken {
            req.setValue("Bearer \(bearerToken)", forHTTPHeaderField: "Authorization")
        }
        return req
    }

    private func validate(_ response: URLResponse) throws {
        guard let http = response as? HTTPURLResponse, (200 ..< 300).contains(http.statusCode) else {
            throw URLError(.badServerResponse)
        }
    }
}
