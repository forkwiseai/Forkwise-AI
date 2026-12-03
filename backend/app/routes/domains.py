"""Domains: prove a domain is yours, see its DNS health, check a live site. The owner's side of Forkwise Ship."""
from fastapi import Request, HTTPException
from pydantic import BaseModel

from app import db
from app.agent import ship
from app.routes.auth import current_user


class DomainBody(BaseModel):
    domain: str = ""


class PlanBody(BaseModel):
    domain: str = ""
    provider: str = ""
    hosts: list = None
    target: str = ""


def fail(problem):
    raise HTTPException(status_code=400, detail=str(problem))


def list_domains(request: Request):
    user = current_user(request)
    rows = db.all_rows("SELECT * FROM domains WHERE user_id = ? ORDER BY created_at DESC", (user["id"],))
    return {"domains": [ship.public_domain(row) for row in rows]}


def add_domain(body: DomainBody, request: Request):
    user = current_user(request)
    try:
        return ship.start_verify(user["id"], body.domain)
    except ValueError as problem:
        fail(problem)


async def verify_domain(body: DomainBody, request: Request):
    user = current_user(request)
    try:
        return await ship.check_verify(user["id"], body.domain)
    except ValueError as problem:
        fail(problem)


def remove_domain(domain_id: str, request: Request):
    user = current_user(request)
    row = db.one_row("SELECT id FROM domains WHERE id = ? AND user_id = ?", (domain_id, user["id"]))
    if row is None:
        raise HTTPException(status_code=404, detail="Domain not found.")
    db.execute("DELETE FROM domains WHERE id = ?", (domain_id,))
    return {"ok": True}


async def inspect_domain(body: DomainBody, request: Request):
    current_user(request)
    try:
        return await ship.inspect(body.domain)
    except ValueError as problem:
        fail(problem)


def plan_domain(body: PlanBody, request: Request):
    current_user(request)
    try:
        return ship.plan_records(body.domain, body.provider, body.hosts, body.target)
    except ValueError as problem:
        fail(problem)


async def live_domain(body: DomainBody, request: Request):
    user = current_user(request)
    try:
        if not ship.is_verified(user["id"], body.domain):
            raise ValueError("Verify that you own this domain first (add it, then add the TXT record). Live checks only run on domains you have proved.")
        return await ship.live_check(body.domain)
    except ValueError as problem:
        fail(problem)


def register_routes(app):
    app.add_api_route("/api/domains", list_domains, methods=["GET"])
    app.add_api_route("/api/domains", add_domain, methods=["POST"])
    app.add_api_route("/api/domains/verify", verify_domain, methods=["POST"])
    app.add_api_route("/api/domains/inspect", inspect_domain, methods=["POST"])
    app.add_api_route("/api/domains/plan", plan_domain, methods=["POST"])
    app.add_api_route("/api/domains/live", live_domain, methods=["POST"])
    app.add_api_route("/api/domains/{domain_id}", remove_domain, methods=["DELETE"])
