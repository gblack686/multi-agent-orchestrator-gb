"""
Log Viewer - Standalone FastAPI application for browsing orchestrator logs.

This app provides a read-only interface to browse, filter, and search logs
organized by session, project, ADW, and agent.

Port: 5998
"""

import os
import json
from datetime import datetime, timedelta
from typing import Optional, List, Any, Dict
from contextlib import asynccontextmanager

import asyncpg
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

# Load environment from parent orchestrator_3_stream directory
parent_env = os.path.join(os.path.dirname(__file__), "..", ".env")
if os.path.exists(parent_env):
    load_dotenv(parent_env)
    print(f"[Log Viewer] Loaded .env from: {parent_env}")

# Database configuration
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/orchestrator_db")

# Global connection pool
_pool: Optional[asyncpg.Pool] = None


async def get_pool() -> asyncpg.Pool:
    """Get the database connection pool."""
    global _pool
    if _pool is None:
        raise RuntimeError("Database pool not initialized")
    return _pool


@asynccontextmanager
async def get_connection():
    """Context manager for database connections."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        yield conn


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup/shutdown."""
    global _pool
    print(f"[Log Viewer] Connecting to database...")
    _pool = await asyncpg.create_pool(
        DATABASE_URL,
        min_size=2,
        max_size=10,
        command_timeout=60
    )
    print(f"[Log Viewer] Database connected successfully")
    yield
    if _pool:
        await _pool.close()
        print(f"[Log Viewer] Database connection closed")


# Create FastAPI app
app = FastAPI(
    title="Log Viewer",
    description="Browse, filter, and search orchestrator logs",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Templates and static files
templates_dir = os.path.join(os.path.dirname(__file__), "templates")
static_dir = os.path.join(os.path.dirname(__file__), "static")

templates = Jinja2Templates(directory=templates_dir)
app.mount("/static", StaticFiles(directory=static_dir), name="static")


# ============================================================================
# Pydantic Models
# ============================================================================

class LogEntry(BaseModel):
    id: str
    source: str  # 'agent_logs' or 'system_logs'
    timestamp: datetime
    event_type: Optional[str] = None
    event_category: Optional[str] = None
    level: Optional[str] = None
    content: Optional[str] = None
    message: Optional[str] = None
    agent_id: Optional[str] = None
    agent_name: Optional[str] = None
    session_id: Optional[str] = None
    adw_id: Optional[str] = None
    adw_step: Optional[str] = None
    task_slug: Optional[str] = None
    payload: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None


class StatsResponse(BaseModel):
    total_agent_logs: int
    total_system_logs: int
    unique_sessions: int
    unique_adws: int
    unique_agents: int
    recent_errors: int
    logs_last_hour: int
    logs_last_24h: int


# ============================================================================
# Helper Functions
# ============================================================================

def serialize_record(record: asyncpg.Record) -> Dict[str, Any]:
    """Convert asyncpg Record to JSON-serializable dict."""
    result = dict(record)
    for key, value in result.items():
        if isinstance(value, datetime):
            result[key] = value.isoformat()
        elif isinstance(value, (bytes, bytearray)):
            result[key] = value.decode('utf-8', errors='replace')
        elif hasattr(value, '__str__') and not isinstance(value, (str, int, float, bool, list, dict, type(None))):
            result[key] = str(value)
    return result


# ============================================================================
# API Endpoints
# ============================================================================

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """Serve the main log viewer page."""
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/api/health")
async def health():
    """Health check endpoint."""
    try:
        async with get_connection() as conn:
            await conn.fetchval("SELECT 1")
        return {"status": "healthy", "database": "connected"}
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "database": "disconnected", "error": str(e)}
        )


@app.get("/api/stats")
async def get_stats():
    """Get dashboard statistics."""
    async with get_connection() as conn:
        # Get counts
        total_agent_logs = await conn.fetchval("SELECT COUNT(*) FROM agent_logs")
        total_system_logs = await conn.fetchval("SELECT COUNT(*) FROM system_logs")
        unique_sessions = await conn.fetchval("SELECT COUNT(DISTINCT session_id) FROM agent_logs WHERE session_id IS NOT NULL")
        unique_adws = await conn.fetchval("SELECT COUNT(DISTINCT adw_id) FROM agent_logs WHERE adw_id IS NOT NULL")
        unique_agents = await conn.fetchval("SELECT COUNT(DISTINCT agent_id) FROM agent_logs")

        # Recent errors
        recent_errors = await conn.fetchval("""
            SELECT COUNT(*) FROM system_logs
            WHERE level = 'ERROR' AND timestamp > NOW() - INTERVAL '24 hours'
        """)

        # Time-based counts
        logs_last_hour = await conn.fetchval("""
            SELECT COUNT(*) FROM agent_logs
            WHERE timestamp > NOW() - INTERVAL '1 hour'
        """)
        logs_last_24h = await conn.fetchval("""
            SELECT COUNT(*) FROM agent_logs
            WHERE timestamp > NOW() - INTERVAL '24 hours'
        """)

        return {
            "total_agent_logs": total_agent_logs or 0,
            "total_system_logs": total_system_logs or 0,
            "unique_sessions": unique_sessions or 0,
            "unique_adws": unique_adws or 0,
            "unique_agents": unique_agents or 0,
            "recent_errors": recent_errors or 0,
            "logs_last_hour": logs_last_hour or 0,
            "logs_last_24h": logs_last_24h or 0
        }


@app.get("/api/sessions")
async def get_sessions():
    """Get list of unique sessions."""
    async with get_connection() as conn:
        rows = await conn.fetch("""
            SELECT DISTINCT session_id,
                   MIN(timestamp) as first_seen,
                   MAX(timestamp) as last_seen,
                   COUNT(*) as log_count
            FROM agent_logs
            WHERE session_id IS NOT NULL
            GROUP BY session_id
            ORDER BY last_seen DESC
            LIMIT 100
        """)
        return [serialize_record(r) for r in rows]


@app.get("/api/adws")
async def get_adws():
    """Get list of all ADWs with status."""
    async with get_connection() as conn:
        # First try to get from ai_developer_workflows table
        rows = await conn.fetch("""
            SELECT id, adw_name, workflow_type, status,
                   current_step, total_steps, completed_steps,
                   started_at, completed_at, created_at
            FROM ai_developer_workflows
            ORDER BY created_at DESC
            LIMIT 100
        """)

        if rows:
            return [serialize_record(r) for r in rows]

        # Fallback: aggregate from agent_logs
        rows = await conn.fetch("""
            SELECT DISTINCT adw_id,
                   MIN(timestamp) as started_at,
                   MAX(timestamp) as last_activity,
                   COUNT(*) as log_count,
                   COUNT(DISTINCT adw_step) as step_count
            FROM agent_logs
            WHERE adw_id IS NOT NULL
            GROUP BY adw_id
            ORDER BY last_activity DESC
            LIMIT 100
        """)
        return [serialize_record(r) for r in rows]


@app.get("/api/agents")
async def get_agents():
    """Get list of all agents."""
    async with get_connection() as conn:
        rows = await conn.fetch("""
            SELECT a.id, a.name, a.model, a.status, a.created_at,
                   COUNT(al.id) as log_count
            FROM agents a
            LEFT JOIN agent_logs al ON al.agent_id = a.id
            GROUP BY a.id, a.name, a.model, a.status, a.created_at
            ORDER BY a.created_at DESC
            LIMIT 100
        """)
        return [serialize_record(r) for r in rows]


@app.get("/api/event-types")
async def get_event_types():
    """Get list of unique event types."""
    async with get_connection() as conn:
        rows = await conn.fetch("""
            SELECT event_type, event_category, COUNT(*) as count
            FROM agent_logs
            WHERE event_type IS NOT NULL
            GROUP BY event_type, event_category
            ORDER BY count DESC
        """)
        return [serialize_record(r) for r in rows]


@app.get("/api/logs")
async def get_logs(
    session_id: Optional[str] = Query(None, description="Filter by session ID"),
    adw_id: Optional[str] = Query(None, description="Filter by ADW ID"),
    agent_id: Optional[str] = Query(None, description="Filter by agent ID"),
    event_type: Optional[str] = Query(None, description="Filter by event type"),
    event_category: Optional[str] = Query(None, description="Filter by event category"),
    level: Optional[str] = Query(None, description="Filter by log level (for system_logs)"),
    source: Optional[str] = Query(None, description="Filter by source: agent_logs, system_logs, or all"),
    date_from: Optional[str] = Query(None, description="Start date (ISO format)"),
    date_to: Optional[str] = Query(None, description="End date (ISO format)"),
    search: Optional[str] = Query(None, description="Search in content/message"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0)
):
    """
    Get logs with filtering and pagination.
    Combines agent_logs and system_logs into a unified view.
    """
    async with get_connection() as conn:
        results = []

        # Build agent_logs query if not filtering only system_logs
        if source != "system_logs":
            agent_query = """
                SELECT
                    al.id::text as id,
                    'agent_logs' as source,
                    al.timestamp,
                    al.event_type,
                    al.event_category,
                    NULL as level,
                    al.content,
                    NULL as message,
                    al.agent_id::text,
                    a.name as agent_name,
                    al.session_id,
                    al.adw_id,
                    al.adw_step,
                    al.task_slug,
                    al.payload,
                    NULL::jsonb as metadata
                FROM agent_logs al
                LEFT JOIN agents a ON a.id = al.agent_id
                WHERE 1=1
            """
            agent_params = []
            param_idx = 1

            if session_id:
                agent_query += f" AND al.session_id = ${param_idx}"
                agent_params.append(session_id)
                param_idx += 1

            if adw_id:
                agent_query += f" AND al.adw_id = ${param_idx}"
                agent_params.append(adw_id)
                param_idx += 1

            if agent_id:
                agent_query += f" AND al.agent_id::text = ${param_idx}"
                agent_params.append(agent_id)
                param_idx += 1

            if event_type:
                agent_query += f" AND al.event_type = ${param_idx}"
                agent_params.append(event_type)
                param_idx += 1

            if event_category:
                agent_query += f" AND al.event_category = ${param_idx}"
                agent_params.append(event_category)
                param_idx += 1

            if date_from:
                agent_query += f" AND al.timestamp >= ${param_idx}"
                agent_params.append(datetime.fromisoformat(date_from.replace('Z', '+00:00')))
                param_idx += 1

            if date_to:
                agent_query += f" AND al.timestamp <= ${param_idx}"
                agent_params.append(datetime.fromisoformat(date_to.replace('Z', '+00:00')))
                param_idx += 1

            if search:
                agent_query += f" AND al.content ILIKE ${param_idx}"
                agent_params.append(f"%{search}%")
                param_idx += 1

            rows = await conn.fetch(agent_query, *agent_params)
            results.extend([serialize_record(r) for r in rows])

        # Build system_logs query if not filtering only agent_logs
        if source != "agent_logs" and not event_type and not event_category and not agent_id:
            system_query = """
                SELECT
                    id::text as id,
                    'system_logs' as source,
                    timestamp,
                    NULL as event_type,
                    NULL as event_category,
                    level,
                    NULL as content,
                    message,
                    NULL as agent_id,
                    NULL as agent_name,
                    NULL as session_id,
                    adw_id,
                    adw_step,
                    NULL as task_slug,
                    NULL::jsonb as payload,
                    metadata
                FROM system_logs
                WHERE 1=1
            """
            system_params = []
            param_idx = 1

            if adw_id:
                system_query += f" AND adw_id = ${param_idx}"
                system_params.append(adw_id)
                param_idx += 1

            if level:
                system_query += f" AND level = ${param_idx}"
                system_params.append(level)
                param_idx += 1

            if date_from:
                system_query += f" AND timestamp >= ${param_idx}"
                system_params.append(datetime.fromisoformat(date_from.replace('Z', '+00:00')))
                param_idx += 1

            if date_to:
                system_query += f" AND timestamp <= ${param_idx}"
                system_params.append(datetime.fromisoformat(date_to.replace('Z', '+00:00')))
                param_idx += 1

            if search:
                system_query += f" AND message ILIKE ${param_idx}"
                system_params.append(f"%{search}%")
                param_idx += 1

            rows = await conn.fetch(system_query, *system_params)
            results.extend([serialize_record(r) for r in rows])

        # Sort by timestamp descending
        results.sort(key=lambda x: x.get('timestamp', ''), reverse=True)

        # Get total count before pagination
        total = len(results)

        # Apply pagination
        results = results[offset:offset + limit]

        return {
            "logs": results,
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": offset + limit < total
        }


@app.get("/api/logs/{log_id}")
async def get_log_detail(log_id: str, source: str = Query("agent_logs")):
    """Get detailed information about a specific log entry."""
    async with get_connection() as conn:
        if source == "agent_logs":
            row = await conn.fetchrow("""
                SELECT al.*, a.name as agent_name
                FROM agent_logs al
                LEFT JOIN agents a ON a.id = al.agent_id
                WHERE al.id::text = $1
            """, log_id)
        else:
            row = await conn.fetchrow("""
                SELECT * FROM system_logs WHERE id::text = $1
            """, log_id)

        if not row:
            raise HTTPException(status_code=404, detail="Log entry not found")

        return serialize_record(row)


@app.get("/api/chat")
async def get_chat_history(
    orchestrator_agent_id: Optional[str] = Query(None),
    agent_id: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0)
):
    """Get orchestrator chat history."""
    async with get_connection() as conn:
        query = """
            SELECT oc.*, a.name as agent_name
            FROM orchestrator_chat oc
            LEFT JOIN agents a ON a.id = oc.agent_id
            WHERE 1=1
        """
        params = []
        param_idx = 1

        if orchestrator_agent_id:
            query += f" AND oc.orchestrator_agent_id::text = ${param_idx}"
            params.append(orchestrator_agent_id)
            param_idx += 1

        if agent_id:
            query += f" AND oc.agent_id::text = ${param_idx}"
            params.append(agent_id)
            param_idx += 1

        query += f" ORDER BY oc.created_at DESC LIMIT ${param_idx} OFFSET ${param_idx + 1}"
        params.extend([limit, offset])

        rows = await conn.fetch(query, *params)

        # Get total count
        count_query = "SELECT COUNT(*) FROM orchestrator_chat WHERE 1=1"
        count_params = []
        param_idx = 1
        if orchestrator_agent_id:
            count_query += f" AND orchestrator_agent_id::text = ${param_idx}"
            count_params.append(orchestrator_agent_id)
            param_idx += 1
        if agent_id:
            count_query += f" AND agent_id::text = ${param_idx}"
            count_params.append(agent_id)

        total = await conn.fetchval(count_query, *count_params)

        return {
            "messages": [serialize_record(r) for r in rows],
            "total": total,
            "limit": limit,
            "offset": offset
        }


@app.get("/api/export")
async def export_logs(
    format: str = Query("json", description="Export format: json or csv"),
    session_id: Optional[str] = None,
    adw_id: Optional[str] = None,
    agent_id: Optional[str] = None,
    source: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(1000, ge=1, le=10000)
):
    """Export filtered logs as JSON or CSV."""
    # Reuse get_logs logic with higher limit
    logs_response = await get_logs(
        session_id=session_id,
        adw_id=adw_id,
        agent_id=agent_id,
        source=source,
        date_from=date_from,
        date_to=date_to,
        search=search,
        limit=limit,
        offset=0
    )

    logs = logs_response["logs"]

    if format == "csv":
        import csv
        import io

        output = io.StringIO()
        if logs:
            writer = csv.DictWriter(output, fieldnames=logs[0].keys())
            writer.writeheader()
            for log in logs:
                # Flatten nested dicts for CSV
                flat_log = {k: json.dumps(v) if isinstance(v, (dict, list)) else v for k, v in log.items()}
                writer.writerow(flat_log)

        return JSONResponse(
            content={"csv": output.getvalue(), "count": len(logs)},
            headers={"Content-Type": "application/json"}
        )

    return {"logs": logs, "count": len(logs)}


# ============================================================================
# Main Entry Point
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=5998)
