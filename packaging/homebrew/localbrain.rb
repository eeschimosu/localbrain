class Localbrain < Formula
  desc "Local-first, git-synced AI memory appliance (SQLite FTS5 + ONNX + MCP)"
  homepage "https://localbrain.anvilwolf.com"
  url "https://github.com/eeschimosu/localbrain/archive/refs/tags/v0.1.0.tar.gz"
  sha256 "REPLACE_WITH_RELEASE_TARBALL_SHA256"
  license "MIT"

  depends_on "python@3.14"
  depends_on "git"
  depends_on "gitleaks"

  def install
    virtualenv_install_with_resources(using: "python3.14")
  end

  test do
    system bin/"localbrain", "--version"
    system bin/"localbrain", "init", testpath/"vault"
    assert_predicate testpath/"vault/brain.toml", :exist?
  end
end
