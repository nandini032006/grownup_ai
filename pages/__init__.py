"""Page renderers for GrowAgain AI.

This is intentionally a normal Python package, not Streamlit's legacy
auto-discovered multipage folder. ``.streamlit/config.toml`` disables the
native sidebar navigation and app.py routes pages manually through its own
custom sidebar, avoiding page-name conflicts with these modules.
"""
