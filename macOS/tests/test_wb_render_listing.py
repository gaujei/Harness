from harness2.benchmarks.wb_render import listing, render


def test_listing_only_includes_files(tmp_path):
    (tmp_path / "README.md").mkdir()
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "index.md").write_text("index", encoding="utf-8")
    assert listing(tmp_path, "docs") == ["docs/index.md"]
    assert render(tmp_path, "docs") == {"docs/index.md": "index"}
    assert listing(tmp_path, "unknown") == []
