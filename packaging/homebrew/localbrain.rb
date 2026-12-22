class Localbrain < Formula
  include Language::Python::Virtualenv

  desc "Local-first, git-synced AI memory appliance (SQLite FTS5 + ONNX + MCP)"
  homepage "https://localbrain.iglustar.io"
  url "https://github.com/eeschimosu/localbrain/archive/refs/tags/v0.1.0.tar.gz"
  sha256 "REPLACE_WITH_RELEASE_TARBALL_SHA256"
  license "MIT"

  depends_on "python@3.14"
  depends_on "git"
  depends_on "gitleaks"

  def install
    venv = virtualenv_create(libexec, "python3.14")
    venv.pip_install buildpath/"packages/engine"
    bin.install_symlink libexec/"bin/localbrain", libexec/"bin/localbrain-mcp"
  end

  test do
    assert_match "localbrain 0.1.0", shell_output("#{bin}/localbrain --version")
    system bin/"localbrain", "init", testpath/"vault"
    assert_predicate testpath/"vault/brain.toml", :exist?
    system bin/"localbrain", "--root", testpath/"vault", "health"
    assert_match "search", shell_output("#{bin}/localbrain --root #{testpath}/vault mcp --list")
  end
end
