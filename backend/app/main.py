from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI

from app.api.v1.demo import router as demo_router
from app.api.v1.router import router
from app.core.config import Settings
from app.core.database import Database


def create_app(settings: Settings | None = None, *, trends_preview: dict | None = None,
               workspace_profile=None, workspace_fixture_transport=None, workspace_civil_pilot=None,
               workspace_related_approval=None) -> FastAPI:
    configuration = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        import asyncio
        from concurrent.futures import ThreadPoolExecutor
        import anyio.to_thread

        # Expand both asyncio's default executor (used by asyncio.to_thread) and AnyIO's limiter
        # so concurrent research/discourse/geo tasks never starve worker threads, and shutdown never hangs.
        io_executor = ThreadPoolExecutor(max_workers=64, thread_name_prefix="hissiyat-io")
        asyncio.get_running_loop().set_default_executor(io_executor)
        limiter = anyio.to_thread.current_default_thread_limiter()
        if limiter.total_tokens < 64:
            limiter.total_tokens = 64
        # Creating an engine is lazy: startup does not require PostgreSQL to be online.
        database = Database(configuration) if configuration.database_is_configured else None
        application.state.database = database
        # Pre-load local RTX GPU Qwen2.5 weights asynchronously on startup so Run 1 has zero cold-start timeout.
        if (
            configuration.environment == "development"
            and configuration.local_research == "1"
            and configuration.nlp_engine in ("hybrid_gpu", "auto")
        ):
            from app.core.hybrid_nlp import start_background_gpu_warmup

            start_background_gpu_warmup(configuration.hybrid_model_id)
        try:
            yield
        finally:
            if database is not None:
                database.close()
            application.state.database = None
            io_executor.shutdown(wait=False, cancel_futures=True)

    application = FastAPI(
        title=configuration.service_name, version="0.1.0", lifespan=lifespan
    )
    application.state.settings = configuration
    application.include_router(router)
    if configuration.environment in ("development", "test"):
        application.include_router(demo_router, prefix=router.prefix)
    if configuration.environment == "development" and configuration.local_text_analysis == "1":
        from app.api.v1.local_text_analysis import router as local_text_analysis_router

        application.include_router(local_text_analysis_router, prefix=router.prefix)
    if (configuration.environment == "development" and trends_preview is not None
            and trends_preview.get("source") == "fictional_fixture"):
        from app.api.v1.trends_preview import router as trends_preview_router

        application.state.trends_preview = trends_preview
        application.include_router(trends_preview_router, prefix=router.prefix)
    if configuration.environment == "development" and configuration.local_research == "1":
        from app.api.v1.local_research import get_approved_request, router as local_research_router
        from app.api.v1.research_workspace import router as workspace_router
        from app.core.research_workspace import LIVE_TRENDS_PROFILE, Workspace

        approvals = (("bluesky", configuration.bluesky_approved_request), ("lemmy", configuration.lemmy_approved_request),
                     ("wikimedia", configuration.wikimedia_approved_request),
                     ("civil_comments", configuration.civil_approved_request),
                     ("google_trends", configuration.google_trends_approved_request))
        configured = [(source, value) for source, value in approvals if value is not None]
        application.state.approved_research = get_approved_request(*configured[0]) if len(configured) == 1 else None
        application.include_router(local_research_router, prefix=router.prefix)
        application.state.research_workspace = Workspace(workspace_profile or LIVE_TRENDS_PROFILE, workspace_fixture_transport,
                                                         workspace_civil_pilot, workspace_related_approval)
        application.state.workspace_instance = uuid4().hex
        application.include_router(workspace_router, prefix=router.prefix)
        if configuration.local_interpretation == "1":
            from app.api.v1.local_interpretation import router as local_interpretation_router

            application.state.interpretation_evidence = None
            application.include_router(local_interpretation_router, prefix=router.prefix)
    return application


app = create_app()
