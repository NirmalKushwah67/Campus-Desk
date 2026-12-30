from pathlib import Path


def test_no_unsafe_innerhtml_or_inline_onclick_in_js():
    """Ensure all frontend JS files avoid innerHTML interpolation and inline onclick handlers."""
    js_dir = Path(__file__).resolve().parents[1] / "app" / "static" / "js"
    js_files = list(js_dir.glob("*.js"))
    assert len(js_files) >= 8

    for js_file in js_files:
        text = js_file.read_text(encoding="utf-8")
        assert "innerHTML" not in text, f"Unsafe innerHTML found in {js_file.name}"
        assert "onclick=" not in text, f"Inline onclick= found in {js_file.name}"

    api_js = (js_dir / "api.js").read_text(encoding="utf-8")
    assert "function escapeHtml(" in api_js
    assert "function createEl(" in api_js
    assert "function formatErrorDetail(" in api_js

    admission_js = (js_dir / "admission.js").read_text(encoding="utf-8")
    assert "formatErrorDetail(" in admission_js
