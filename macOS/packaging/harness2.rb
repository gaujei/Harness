# DRAFT ONLY. Not published, not tested with `brew install`.
# The source repository is private and must stay private: this file holds no real URL, owner,
# token or checksum. The owner fills in the archive path (or a private tap with a private
# download strategy) and the sha256 of an archive that also holds a `wheelhouse/` directory
# with the build wheels (setuptools, wheel and packaging, which wheel needs;
# an offline build failed without packaging, see packaging/產物清單-0.1.3.md 3l, 3m). Credentials never go into this file.
class Harness2 < Formula
  desc "Private CLI harness package"
  homepage "https://example.invalid/harness2"
  url "file:///ABSOLUTE_PATH/harness2-0.1.3.tar.gz"
  sha256 "0000000000000000000000000000000000000000000000000000000000000000"
  license "Apache-2.0"

  depends_on :macos
  depends_on "python@3.13"

  def install
    python = Formula["python@3.13"].opt_bin/"python3.13"
    system python, "-m", "venv", libexec
    system libexec/"bin/python", "-m", "pip", "install",
           "--no-deps", "--no-index", "--find-links", buildpath/"wheelhouse", "."

    %w[
      harness2
      harness2-demo
      harness2-judge
      harness2-report
      harness2-setup
      harness2-check
      harness2-bridge
    ].each do |command|
      bin.install_symlink libexec/"bin"/command
    end
  end

  test do
    system bin/"harness2", "--help"
    assert_match "harness2-mac", shell_output("#{bin}/harness2 --version")
  end
end
