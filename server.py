"""Streamlit server lifecycle: compile SURE before reporting readiness."""
from contextlib import asynccontextmanager
import logging
from pathlib import Path

import anyio
import streamlit as st
from starlette.responses import RedirectResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app):
    # Streamlit 1.64 otherwise treats pages/ as a legacy multipage app until
    # st.navigation runs. A first visit via a deep link would skip app.py
    # entirely, including the contact button and shared navigation.
    from streamlit.runtime.pages_manager import PagesManager
    PagesManager.uses_pages_directory = False

    # Import after Streamlit's runtime is started. The page imports this exact
    # cached factory, so it reuses the warmed worker across browser sessions.
    import sure_backend as backend
    from sure_live import get_engine

    try:
        await anyio.to_thread.run_sync(lambda: get_engine(backend.engine_identity()))
        yield
    finally:
        get_engine.clear()


# Only expose the published book. Source files and build directories stay private.
site = Path(__file__).resolve().parent / "documentation" / "_site"


async def documentation_index(request):
    return RedirectResponse("/docs/")


routes = []
if (site / "index.html").is_file():
    routes = [
        Route("/docs", documentation_index),
        Mount("/docs", app=StaticFiles(directory=site, html=True)),
    ]

app = st.App(Path(__file__).with_name("app.py"), lifespan=lifespan, routes=routes)
