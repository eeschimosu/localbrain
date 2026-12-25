// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "LocalBrainKit",
    platforms: [
        .macOS(.v15),
        .iOS(.v18),
    ],
    products: [
        .library(name: "LocalBrainKit", targets: ["LocalBrainKit"]),
    ],
    targets: [
        .target(
            name: "LocalBrainKit",
            resources: [
                .process("PrivacyInfo.xcprivacy"),
            ],
            swiftSettings: [
                .enableExperimentalFeature("StrictConcurrency"),
            ]
        ),
    ]
)
