from .routes import get_app, _report_store

app = get_app()

__all__ = ["app", "get_app", "_report_store"]
