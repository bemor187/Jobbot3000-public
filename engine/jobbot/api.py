"""HTTP handoff. Bind to localhost unless a review host is requested."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import shutil
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from jobbot import CONTRACT_VERSION, accounts, legal, billing, generate, jobpool, mailer, parse, payments, schema, store
from jobbot.limits import BodyLimit
from jobbot.match import decide
from jobbot.paths import WEB, data_dir
from jobbot.pdf import pdf_bytes

app = FastAPI(title="Jobbot3000", version=CONTRACT_VERSION)
app.add_middleware(BodyLimit)


class ProfileBody(BaseModel):
    profile: dict
    tier: str | None = None


class AccountBody(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=accounts.MAX_PASSWORD)


class CheckoutBody(BaseModel):
    profile_id: str
    plan: str
    consent: bool = False


class PortalBody(BaseModel):
    profile_id: str


class SignupBody(AccountBody):
    agree: bool = False
    adult: bool = False


class PasswordBody(BaseModel):
    password: str = Field(max_length=accounts.MAX_PASSWORD)


class TierBody(BaseModel):
    tier: str


MAX_QUESTION_CHARS = 500
MAX_NOTE_CHARS = 1000


def _check_length(text: str, limit: int, what: str) -> None:
    if len(text.strip()) > limit:
        raise HTTPException(422, f"{what} is longer than {limit} characters")


class AskBody(BaseModel):
    profile_id: str
    question: str
    options: dict = Field(default_factory=dict)


class MatchBody(BaseModel):
    profile_id: str
    jobs: list[dict]


class GenerateBody(BaseModel):
    contract_version: str | None = None
    profile: dict | None = None
    profile_id: str | None = None
    job: dict
    options: dict = Field(default_factory=dict)


class ApplicationBody(BaseModel):
    profile_id: str
    job: dict


class ConfirmBody(BaseModel):
    note: str


class RefundBody(BaseModel):
    note: str = "Refund sent by the operator."


class PoolBody(BaseModel):
    jobs: list | None = None
    csv: str | None = None


class PaymentBody(BaseModel):
    profile_id: str
    period: str
    plan: str
    amount: float = Field(ge=0, le=100000)
    note: str = ""


def _tier(value: str) -> str:
    if value not in billing.TIERS:
        raise HTTPException(422, "tier must be free, self_serve, or premium")
    return value


PAID_TIERS = ("self_serve", "premium")


def _paid_change(request: Request, current: str | None, new: str) -> None:
    """Moving a profile onto a paid tier needs the operator token when one is set."""
    if new in PAID_TIERS and new != current:
        _operator(request)


def _period(period: str) -> str:
    """A billing month as YYYY-MM with a month from 01 to 12."""
    ok = (
        len(period) == 7
        and period[4] == "-"
        and period[:4].isdigit()
        and period[5:].isdigit()
        and 1 <= int(period[5:]) <= 12
    )
    if not ok:
        raise HTTPException(422, "Period must be YYYY-MM")
    return period


TIER_RANK = {"free": 0, "self_serve": 1, "premium": 2}


def _request_tier(request: Request, stored: str, asked: object) -> str:
    """The tier one generate call runs at. Asking above the stored tier is an operator step."""
    if not asked:
        return stored
    tier = _tier(str(asked))
    if TIER_RANK[tier] > TIER_RANK.get(stored, 0):
        _operator(request)
    return tier


def _account(request: Request) -> dict | None:
    """The signed-in account, when accounts are on."""
    if not accounts.enabled():
        return None
    return accounts.session_account(request.cookies.get(accounts.COOKIE))


def _signed_in(request: Request) -> dict:
    found = _account(request)
    if found is None:
        raise HTTPException(401, "Sign in first.")
    return found


def _guard(request: Request, profile_id: str) -> None:
    """With accounts on, only the signed-in owner or the operator reaches a profile and its rows."""
    if not accounts.enabled() or _is_operator(request):
        return
    if _signed_in(request)["profile_id"] != profile_id:
        raise HTTPException(404, "Unknown profile")


def _document_or_404(document_id: str, request: Request) -> dict:
    found = store.get_document(document_id)
    if found is None:
        raise HTTPException(404, "Unknown document")
    try:
        _guard(request, found["profile_id"])
    except HTTPException as exc:
        if exc.status_code == 404:
            raise HTTPException(404, "Unknown document") from None
        raise
    return found


def _profile_or_404(profile_id: str, request: Request) -> dict:
    _guard(request, profile_id)
    found = store.get_profile(profile_id)
    if found is None:
        raise HTTPException(404, "Unknown profile")
    return found


def _operator(request: Request) -> None:
    expected = os.environ.get("JOBBOT_OPERATOR_TOKEN")
    if not expected:
        if accounts.enabled():
            # Hosted: without a token nobody is the operator.
            raise HTTPException(401, "Operator token required (JOBBOT_OPERATOR_TOKEN is not set)")
        return
    given = request.headers.get("x-jobbot-token", "")
    if not hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(401, "Operator token required")


def _is_operator(request: Request) -> bool:
    """True only when a token is set and the request carries it."""
    expected = os.environ.get("JOBBOT_OPERATOR_TOKEN")
    if not expected:
        return False
    given = request.headers.get("x-jobbot-token", "")
    return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


def _client_address(request: Request) -> str:
    """The socket address, or the first X-Forwarded-For entry when JOBBOT_TRUST_PROXY=1."""
    if os.environ.get("JOBBOT_TRUST_PROXY") == "1":
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if forwarded:
            return forwarded
    return request.client.host if request.client else "unknown"


def _signup_or_raise(request: Request) -> str | None:
    """Stop one address from making unlimited profiles, each with a fresh free limit."""
    if _is_operator(request):
        return None
    client = store.client_hash(_client_address(request))
    limit = billing.new_profile_limit()
    if store.get_signups(client, store.today()) >= limit:
        raise HTTPException(
            429,
            f"This connection has made {limit} new profiles today, the most allowed. Use a saved profile or try again tomorrow.",
        )
    return client


def _job_key(job: dict) -> str:
    blob = json.dumps(
        {key: job.get(key) for key in ("title", "company", "location", "description")},
        sort_keys=True,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:20]


def _stored(packet: dict, job: dict) -> dict:
    """Packet plus the job's title and company, so a saved list can name it. Encrypted like the rest."""
    payload = dict(packet)
    payload["job"] = {"title": job.get("title") or "", "company": job.get("company") or ""}
    return payload


def _public(packet: dict, document_id: str | None = None, cached: bool = False, usage: dict | None = None) -> dict:
    body = {
        "contract_version": packet["contract_version"],
        "generator": packet["generator"],
        "model": packet["model"],
        "ollama_rejected": bool(packet.get("ollama_rejected")),
        "honesty": packet["honesty"],
        "keyword_map": packet.get("keyword_map") or [],
        "decision": packet["decision"],
        "documents": packet["documents"],
        "cached": cached,
    }
    if document_id:
        body["id"] = document_id
    if usage:
        body["usage"] = usage
    return body


def _limit_or_raise(profile_id: str, tier: str) -> dict:
    limit = billing.rate_limit(tier)
    used = store.get_usage(profile_id, store.today())
    if used >= limit:
        raise HTTPException(
            429,
            f"Daily limit reached ({used}/{limit} on the {tier} tier). The free tier is the slow funnel.",
        )
    monthly = billing.monthly_limit(tier)
    month_used = store.get_month_usage(profile_id, store.current_period())
    if month_used >= monthly:
        raise HTTPException(429, f"Monthly limit reached ({month_used}/{monthly} on the {tier} tier).")
    return {"tier": tier, "used": used, "limit": limit}


@app.get("/api/v1/health")
def health() -> dict:
    return {
        "ok": True,
        "contract_version": CONTRACT_VERSION,
        "ollama": generate.ollama_up(),
        "model_api": generate.model_api(),
        "storage": "encrypted-sqlite",
        "operator_token_required": bool(os.environ.get("JOBBOT_OPERATOR_TOKEN")),
        "email": mailer.configured(),
        "accounts": accounts.enabled(),
        "payments": payments.status()["enabled"],
    }


@app.get("/api/v1/ready")
def ready() -> JSONResponse:
    """For monitors and service managers: 200 when the database and key work, else 503.
    The model is reported but does not fail the check, because packets fall back to the template."""
    checks = {}
    try:
        checks["database"] = store.ready_check()
    except Exception as exc:  # any storage failure means not ready
        checks["database"] = f"failed: {type(exc).__name__}"
    try:
        free = shutil.disk_usage(data_dir()).free
        checks["disk_free_mb"] = free // (1024 * 1024)
        checks["disk"] = "ok" if free > 100 * 1024 * 1024 else "low"
    except OSError:
        checks["disk"] = "unknown"
    checks["model"] = "up" if generate.ollama_up() else "down (template only)"
    ok = checks["database"] == "ok" and checks["disk"] != "low"
    return JSONResponse({"ready": ok, "checks": checks}, status_code=200 if ok else 503)


@app.get("/api/v1/legal/{name}", response_class=PlainTextResponse)
def legal_text(name: str) -> PlainTextResponse:
    """The draft terms or privacy policy (docs/legal), as text, with its version. Open to everyone."""
    if name not in legal.DOCUMENTS and name != legal.NOTICES:
        raise HTTPException(404, "Unknown document")
    return PlainTextResponse(legal.text(name), headers={"X-Legal-Version": legal.version(name)})


@app.get("/api/v1/plans")
def list_plans() -> dict:
    return {"currency": "USD", "plans": billing.plans()}


@app.get("/api/v1/demo-profile")
def demo_profile() -> dict:
    return schema.example_profile()


@app.get("/api/v1/sample-jobs")
def sample_jobs() -> list[dict]:
    return schema.sample_jobs()


@app.post("/api/v1/parse")
async def parse_upload(request: Request, file: UploadFile = File(...)) -> dict:
    if accounts.enabled():
        _signed_in(request)
    data = await file.read()
    if len(data) > 8_000_000:
        raise HTTPException(413, "File is larger than 8 MB")
    if not data:
        raise HTTPException(422, "Empty file")
    try:
        text = parse.extract_text(data, file.filename or "upload.txt")
    except parse.FileTooLarge as exc:
        raise HTTPException(413, f"{exc} Save it as a smaller file or paste the text.") from exc
    except parse.UnreadableFile as exc:
        raise HTTPException(422, f"{exc} Try another copy of the file or paste the text.") from exc
    draft = parse.draft_profile(text)
    try:
        schema.validate_profile(draft)
    except schema.ContractError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {
        "text": text[:20000],
        "suggestions": parse.suggestion_lines(text),
        "roles": parse.split_roles(text),
        "draft_profile": draft,
    }


@app.post("/api/v1/profiles")
def create_profile(body: ProfileBody, request: Request) -> dict:
    try:
        profile = schema.validate_profile(body.profile)
    except schema.ContractError as exc:
        raise HTTPException(422, str(exc)) from exc
    tier = _tier(body.tier or "free")
    _paid_change(request, None, tier)
    owner = _signed_in(request) if accounts.enabled() else None
    if owner and owner["profile_id"] and store.get_profile(owner["profile_id"]):
        raise HTTPException(409, "This account already has a profile. Change it instead of making another.")
    client = _signup_or_raise(request)
    profile_id = store.save_profile(profile, tier)
    if client:
        store.bump_signups(client, store.today())
    if owner:
        accounts.link_profile(owner["id"], profile_id)
    return {"id": profile_id, "tier": tier}


@app.get("/api/v1/profiles/{profile_id}")
def read_profile(profile_id: str, request: Request) -> dict:
    return _profile_or_404(profile_id, request)


@app.put("/api/v1/profiles/{profile_id}")
def replace_profile(profile_id: str, body: ProfileBody, request: Request) -> dict:
    current = _profile_or_404(profile_id, request)
    try:
        profile = schema.validate_profile(body.profile)
    except schema.ContractError as exc:
        raise HTTPException(422, str(exc)) from exc
    if body.tier:
        _paid_change(request, current["tier"], _tier(body.tier))
    store.update_profile(profile_id, profile)
    if body.tier:
        store.set_tier(profile_id, _tier(body.tier))
    return _profile_or_404(profile_id, request)


@app.patch("/api/v1/profiles/{profile_id}/tier")
def patch_tier(profile_id: str, body: TierBody, request: Request) -> dict:
    current = _profile_or_404(profile_id, request)
    tier = _tier(body.tier)
    _paid_change(request, current["tier"], tier)
    store.set_tier(profile_id, tier)
    return {"id": profile_id, "tier": body.tier}


@app.get("/api/v1/profiles/{profile_id}/export")
def export_profile(profile_id: str, request: Request) -> JSONResponse:
    _guard(request, profile_id)
    exported = store.export_profile(profile_id)
    if exported is None:
        raise HTTPException(404, "Unknown profile")
    return JSONResponse(
        exported,
        headers={"Content-Disposition": f'attachment; filename="jobbot-profile-{profile_id}.json"'},
    )


@app.delete("/api/v1/profiles/{profile_id}")
def remove_profile(profile_id: str, request: Request) -> dict:
    _guard(request, profile_id)
    if store.get_profile(profile_id) is None:
        raise HTTPException(404, "Unknown profile")
    warnings = payments.cancel_for_profile(profile_id)
    store.delete_profile(profile_id)
    owner = accounts.account_for_profile(profile_id) if accounts.enabled() else None
    if owner:
        accounts.link_profile(owner, None)
    return {"deleted": True, "id": profile_id, "warnings": warnings}


@app.post("/api/v1/ask")
def ask(body: AskBody, request: Request) -> dict:
    found = _profile_or_404(body.profile_id, request)
    if not body.question.strip():
        raise HTTPException(422, "Question is empty")
    _check_length(body.question, MAX_QUESTION_CHARS, "Question")
    use_model = bool(body.options.get("use_model", False))
    if not use_model:
        return generate.answer_question(found["profile"], body.question.strip())
    # Model-worded answers have their own daily limit, with the same numbers as packets.
    tier = found["tier"]
    limit = billing.rate_limit(tier)
    day = store.today()
    used = store.get_ask_usage(body.profile_id, day)
    if used >= limit:
        result = generate.answer_question(found["profile"], body.question.strip())
        return {**result, "model_limit_reached": True, "model_usage": {"tier": tier, "used": used, "limit": limit}}
    result = generate.answer_question(found["profile"], body.question.strip(), use_model=True, tier=tier)
    if result.get("generator") == "model" or result.get("model_rejected"):
        used = store.bump_ask_usage(body.profile_id, day)
    return {**result, "model_usage": {"tier": tier, "used": used, "limit": limit}}


@app.post("/api/v1/match")
def match_jobs(body: MatchBody, request: Request) -> dict:
    found = _profile_or_404(body.profile_id, request)
    results = []
    period = store.current_period()
    for raw in body.jobs[:20]:
        try:
            job = schema.validate_job(raw)
        except schema.ContractError as exc:
            raise HTTPException(422, str(exc)) from exc
        decision = decide(found["profile"], job)
        store.record_match(body.profile_id, period, job, decision)
        results.append({"job": job, "decision": decision})
    return {"results": results}


@app.post("/api/v1/generate")
def generate_materials(body: GenerateBody, request: Request) -> dict:
    try:
        job = schema.validate_job(body.job)
    except schema.ContractError as exc:
        raise HTTPException(422, str(exc)) from exc
    use_ollama = bool(body.options.get("use_ollama", True))
    refresh = bool(body.options.get("refresh", False))
    if body.profile_id:
        found = _profile_or_404(body.profile_id, request)
        profile = found["profile"]
        tier = _request_tier(request, found["tier"], body.options.get("tier"))
        usage = _limit_or_raise(body.profile_id, tier)
        cached = None if refresh else store.find_cached(body.profile_id, _job_key(job), found["updated_at"])
        if cached and cached.get("decision", {}).get("status") != "skipped":
            used = store.get_usage(body.profile_id, store.today())
            return _public(cached, cached.get("id"), cached=True, usage={"tier": tier, "used": used, "limit": usage["limit"]})
        try:
            packet = generate.build_packet(profile, job, use_ollama=use_ollama, tier=tier)
        except RuntimeError as exc:
            raise HTTPException(500, str(exc)) from exc
        store.record_match(body.profile_id, store.current_period(), job, packet["decision"])
        document_id = None
        if packet["decision"]["status"] != "skipped":
            used_now = store.bump_usage(body.profile_id, store.today())
            usage = {"tier": tier, "used": used_now, "limit": usage["limit"]}
            document_id = store.save_document(body.profile_id, _job_key(job), _stored(packet, job))
        return _public(packet, document_id, usage=usage)
    if body.profile is None:
        raise HTTPException(422, "Provide profile or profile_id")
    if accounts.enabled():
        _signed_in(request)
    try:
        profile = schema.validate_profile(body.profile)
    except schema.ContractError as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        # A stateless call has no account behind it, so it waits like the free tier.
        packet = generate.build_packet(profile, job, use_ollama=use_ollama, tier="free")
    except RuntimeError as exc:
        raise HTTPException(500, str(exc)) from exc
    return _public(packet)


@app.get("/api/v1/documents")
def list_documents(profile_id: str, request: Request) -> dict:
    _profile_or_404(profile_id, request)
    return {"documents": store.list_documents(profile_id)}


@app.get("/api/v1/documents/{document_id}")
def read_document(document_id: str, request: Request) -> dict:
    found = _document_or_404(document_id, request)
    return _public(found, document_id)


@app.get("/api/v1/documents/{document_id}/resume.pdf")
def resume_pdf(document_id: str, request: Request) -> Response:
    return _pdf(document_id, "resume_markdown", "resume_pdf_name", request)


@app.get("/api/v1/documents/{document_id}/cover-letter.pdf")
def letter_pdf(document_id: str, request: Request) -> Response:
    return _pdf(document_id, "cover_letter_markdown", "cover_letter_pdf_name", request)


def _pdf(document_id: str, markdown_key: str, name_key: str, request: Request) -> Response:
    found = _document_or_404(document_id, request)
    documents = found.get("documents") or {}
    markdown = documents.get(markdown_key) or ""
    if not markdown.strip():
        raise HTTPException(404, "No document was generated for this decision")
    filename = documents.get(name_key) or "document.pdf"
    return Response(
        content=pdf_bytes(markdown),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/v1/applications")
def queue_application(body: ApplicationBody, request: Request) -> dict:
    found = _profile_or_404(body.profile_id, request)
    if found["tier"] != "premium":
        raise HTTPException(409, "The manual queue is the premium tier. Switch tier before queueing.")
    try:
        job = schema.validate_job(body.job)
    except schema.ContractError as exc:
        raise HTTPException(422, str(exc)) from exc
    period = store.current_period()
    if store.premium_load(period) >= billing.capacity():
        raise HTTPException(409, "Premium capacity for this month is full. Do not oversell.")
    _limit_or_raise(body.profile_id, "premium")
    try:
        packet = generate.build_packet(found["profile"], job, use_ollama=True, tier="premium")
    except RuntimeError as exc:
        raise HTTPException(500, str(exc)) from exc
    if packet["decision"]["status"] == "skipped":
        store.record_match(body.profile_id, period, job, packet["decision"])
        raise HTTPException(422, f"Not queued. {packet['decision']['reason']}")
    store.bump_usage(body.profile_id, store.today())
    store.record_match(body.profile_id, period, job, packet["decision"])
    document_id = store.save_document(body.profile_id, _job_key(job), _stored(packet, job))
    application_id = store.create_application(body.profile_id, period, job, packet["decision"], document_id)
    record = store.get_application(application_id)
    return {"application": record, "packet": _public(packet, document_id)}


@app.get("/api/v1/applications")
def applications(profile_id: str, request: Request) -> dict:
    _profile_or_404(profile_id, request)
    return {"applications": store.list_applications(profile_id)}


def _one_line(value: object) -> str:
    """Job fields come from postings. Keep each on one line in the outbox file and the email subject."""
    return " ".join(str(value or "").split())


@app.post("/api/v1/applications/{application_id}/confirm")
def confirm(application_id: str, body: ConfirmBody, request: Request) -> dict:
    _operator(request)
    if len(body.note.strip()) < 3:
        raise HTTPException(422, "Describe the confirmation you saw. This does not submit the application.")
    _check_length(body.note, MAX_NOTE_CHARS, "Confirmation note")
    current = store.get_application(application_id)
    if current is None:
        raise HTTPException(404, "Unknown application")
    if current.get("status") != "package_ready":
        raise HTTPException(409, "Only a package_ready row can be marked applied.")
    document = store.get_document(current["document_id"])
    if document is None:
        raise HTTPException(404, "Packet missing")
    docs = document["documents"]
    email = "\n".join(
        [
            f"Subject: Application submitted: {_one_line(current['title'])} at {_one_line(current['company'])}",
            "",
            "A person submitted this application. This file is the confirmation record.",
            f"Job URL: {_one_line(current['url']) or '(none)'}",
            f"Confirmation note: {body.note.strip()}",
            "",
            "The exact resume used:",
            "",
            docs.get("resume_markdown") or "",
            "",
            "The exact cover letter used:",
            "",
            docs.get("cover_letter_markdown") or "",
        ]
    )
    relative = Path("outbox") / f"{application_id}.md"
    target = data_dir() / relative
    target.write_text(email, encoding="utf-8")
    updated = store.confirm_application(application_id, body.note.strip(), relative.as_posix())
    if updated is None:
        raise HTTPException(409, "Only a package_ready row can be marked applied.")
    updated, email_status = _send_confirmation(updated)
    return {"application": updated, "email_status": email_status}


def _send_confirmation(record: dict) -> tuple[dict, dict]:
    """Email the outbox file to the profile's own address. A failure never undoes applied."""
    found = store.get_profile(record["profile_id"])
    recipient = ((found or {}).get("profile") or {}).get("identity", {}).get("email")
    path = data_dir() / (record.get("email_path") or "")
    status = mailer.send_outbox(path, recipient)
    if mailer.settings() == (None, None):
        # Email is off. The row stays exactly as it was before sending existed.
        return record, status
    updated = store.record_email(record["id"], status["sent"], status["detail"])
    return updated or record, status


@app.post("/api/v1/applications/{application_id}/send-email")
def send_email(application_id: str, request: Request) -> dict:
    _operator(request)
    current = store.get_application(application_id)
    if current is None:
        raise HTTPException(404, "Unknown application")
    if current["status"] != "applied":
        raise HTTPException(409, "Only an applied row has a confirmation to send.")
    if not current.get("email_path") or not (data_dir() / current["email_path"]).is_file():
        raise HTTPException(409, "No outbox file for this application.")
    if current.get("email_sent_at"):
        raise HTTPException(409, f"Already sent at {current['email_sent_at']}.")
    updated, email_status = _send_confirmation(current)
    return {"application": updated, "email_status": email_status}


@app.get("/api/v1/operator/queue")
def operator_queue(request: Request) -> dict:
    _operator(request)
    period = store.current_period()
    queue = store.operator_queue(period)
    return {
        "period": period,
        "capacity": billing.capacity(),
        "used": store.premium_load(period),
        "applied_this_period": queue["applied_this_period"],
        "package_ready": queue["package_ready"],
    }


@app.get("/api/v1/billing/{profile_id}/{period}")
def billing_period(profile_id: str, period: str, request: Request) -> dict:
    _profile_or_404(profile_id, request)
    _period(period)
    return billing.refund_evaluation(profile_id, period)


@app.post("/api/v1/billing/{profile_id}/{period}/mark-refund")
def mark_refund(profile_id: str, period: str, body: RefundBody, request: Request) -> dict:
    _operator(request)
    _profile_or_404(profile_id, request)
    _period(period)
    _check_length(body.note, MAX_NOTE_CHARS, "Refund note")
    if period > store.current_period():
        raise HTTPException(409, "That month has not started.")
    evaluation = billing.refund_evaluation(profile_id, period)
    if evaluation["status"] == "not_premium":
        raise HTTPException(409, "The refund guarantee is part of the premium plan.")
    if evaluation["status"] == "not_due":
        raise HTTPException(409, "Refund is not due for this period.")
    store.mark_refund(profile_id, period, body.note.strip() or "Refund sent by the operator.")
    return billing.refund_evaluation(profile_id, period)


@app.post("/api/v1/operator/jobs")
def add_jobs(body: PoolBody, request: Request) -> dict:
    """Postings the operator found by hand. No scraping. Bad rows are reported and skipped."""
    _operator(request)
    if (body.jobs is None) == (body.csv is None):
        raise HTTPException(422, "Send either jobs (a list) or csv (text), not both.")
    try:
        rows = jobpool.rows_from_csv(body.csv) if body.csv is not None else body.jobs
        good, errors = jobpool.validate_rows(rows or [])
    except jobpool.JobImportError as exc:
        raise HTTPException(422, str(exc)) from exc
    added, duplicates = store.add_pool_jobs([(_job_key(job), job) for job in good])
    return {"added": added, "duplicates": duplicates, "errors": errors, "total": len(store.pool_jobs())}


@app.get("/api/v1/operator/jobs")
def list_pool_jobs(request: Request) -> dict:
    _operator(request)
    jobs = store.pool_jobs()
    return {
        "total": len(jobs),
        "jobs": [
            {
                "id": entry["id"],
                "title": entry["job"].get("title") or "",
                "company": entry["job"].get("company") or "",
                "added_at": entry["added_at"],
            }
            for entry in jobs
        ],
    }


@app.delete("/api/v1/operator/jobs/{job_id}")
def remove_pool_job(job_id: str, request: Request) -> dict:
    _operator(request)
    if not store.delete_pool_job(job_id):
        raise HTTPException(404, "Unknown job")
    return {"deleted": job_id}


@app.get("/api/v1/operator/matches")
def operator_matches(request: Request, limit: int = 5) -> dict:
    """For each premium profile, the best loaded postings not yet queued for it. Records nothing."""
    _operator(request)
    limit = max(1, min(limit, 20))
    period = store.current_period()
    used = store.premium_load(period)
    room = max(0, billing.capacity() - used)
    pool = store.pool_jobs()
    profiles = []
    if room and pool:
        for profile_id in store.profile_ids():
            found = store.get_profile(profile_id)
            if not found or found["tier"] != "premium":
                continue
            picks = jobpool.best_for(found["profile"], pool, store.queued_jobs(profile_id), limit, decide)
            name = (found["profile"].get("identity") or {}).get("full_name") or ""
            profiles.append({"profile_id": profile_id, "profile_name": name, "matches": picks})
    return {"period": period, "capacity_left": room, "jobs_loaded": len(pool), "profiles": profiles}


@app.post("/api/v1/operator/payments")
def record_payment(body: PaymentBody, request: Request) -> dict:
    """Note a payment taken outside the app, for a profile and month. Nothing here moves money."""
    _operator(request)
    _profile_or_404(body.profile_id, request)
    _period(body.period)
    if body.plan not in PAID_TIERS:
        raise HTTPException(422, "plan must be self_serve or premium")
    _check_length(body.note, MAX_NOTE_CHARS, "Payment note")
    payment = store.record_payment(body.profile_id, body.period, body.plan, f"{body.amount:.2f}", body.note.strip())
    return {"payment": payment, "billing": billing.refund_evaluation(body.profile_id, body.period)}


@app.get("/api/v1/operator/payments/{profile_id}")
def list_payments(profile_id: str, request: Request) -> dict:
    _operator(request)
    _profile_or_404(profile_id, request)
    return {"payments": store.payments_for(profile_id, with_notes=True)}


@app.get("/api/v1/operator/refunds/{period}")
def operator_refunds(period: str, request: Request) -> dict:
    _operator(request)
    _period(period)
    rows = billing.refunds_for_period(period)
    return {
        "period": period,
        "rule": "Refund when no qualifying job was found and zero applications were submitted.",
        "due": sum(1 for row in rows if row["status"] == "due"),
        "profiles": rows,
    }


@app.get("/api/v1/usage/{profile_id}")
def usage(profile_id: str, request: Request) -> dict:
    found = _profile_or_404(profile_id, request)
    limit = billing.rate_limit(found["tier"])
    day = store.today()
    used = store.get_usage(profile_id, day)
    answers = store.get_ask_usage(profile_id, day)
    monthly = billing.monthly_limit(found["tier"])
    month_used = store.get_month_usage(profile_id, store.current_period())
    return {
        "tier": found["tier"],
        "used": used,
        "limit": limit,
        "remaining": max(0, limit - used),
        "month": {"used": month_used, "limit": monthly, "remaining": max(0, monthly - month_used)},
        "model_answers": {"used": answers, "limit": limit, "remaining": max(0, limit - answers)},
    }


def _accounts_on() -> None:
    if not accounts.enabled():
        raise HTTPException(404, "Accounts are off on this server (JOBBOT_ACCOUNTS).")


def _signin_failures_key(request: Request) -> str:
    return store.client_hash("signin:" + _client_address(request))


def _signin_limit() -> int:
    return max(1, int(os.environ.get("JOBBOT_MAX_SIGNIN_FAILURES_PER_DAY", "20")))


def _with_session(account: dict) -> JSONResponse:
    response = JSONResponse({"email": account["email"], "profile_id": account["profile_id"]})
    response.set_cookie(
        accounts.COOKIE,
        accounts.start_session(account["id"]),
        max_age=accounts.session_days() * 86400,
        httponly=True,
        secure=accounts.secure_cookie(),
        samesite="lax",
        path="/",
    )
    return response


@app.post("/api/v1/account/signup")
def account_signup(body: SignupBody, request: Request) -> JSONResponse:
    _accounts_on()
    client = _signup_or_raise(request)
    try:
        account = accounts.create(body.email, body.password, agreed=body.agree, adult=body.adult)
    except accounts.AccountError as exc:
        raise HTTPException(422, str(exc)) from exc
    if client:
        store.bump_signups(client, store.today())
    return _with_session(account)


@app.post("/api/v1/account/signin")
def account_signin(body: AccountBody, request: Request) -> JSONResponse:
    _accounts_on()
    key = _signin_failures_key(request)
    if store.get_signups(key, store.today()) >= _signin_limit():
        raise HTTPException(429, "Too many failed sign-ins from this connection today. Try again tomorrow.")
    try:
        account = accounts.authenticate(body.email, body.password)
    except accounts.AccountError as exc:
        store.bump_signups(key, store.today())
        raise HTTPException(401, str(exc)) from exc
    return _with_session(account)


@app.post("/api/v1/account/signout")
def account_signout(request: Request) -> JSONResponse:
    _accounts_on()
    accounts.end_session(request.cookies.get(accounts.COOKIE))
    response = JSONResponse({"signed_out": True})
    response.delete_cookie(accounts.COOKIE, path="/")
    return response


@app.get("/api/v1/account")
def account_info(request: Request) -> dict:
    _accounts_on()
    found = _signed_in(request)
    if found["profile_id"] and store.get_profile(found["profile_id"]) is None:
        accounts.link_profile(found["id"], None)
        found["profile_id"] = None
    return {
        "email": found["email"],
        "profile_id": found["profile_id"],
        "agreed_at": found["agreed_at"],
        "terms_version": found["terms_version"],
        "privacy_version": found["privacy_version"],
        "current_terms_version": legal.version("terms"),
        "current_privacy_version": legal.version("privacy"),
    }


@app.delete("/api/v1/account")
def account_delete(body: PasswordBody, request: Request) -> JSONResponse:
    """Delete the account, its sessions and its profile with every packet, application and record."""
    _accounts_on()
    found = _signed_in(request)
    if not accounts.password_ok(found["id"], body.password):
        raise HTTPException(401, "Password is wrong. Nothing was deleted.")
    warnings = payments.cancel_for_profile(found["profile_id"]) if found["profile_id"] else []
    accounts.delete(found["id"])
    response = JSONResponse({"deleted": True, "warnings": warnings})
    response.delete_cookie(accounts.COOKIE, path="/")
    return response


@app.post("/api/v1/checkout")
def start_checkout(body: CheckoutBody, request: Request) -> dict:
    """A Stripe Checkout page for a paid plan. The tier changes only when Stripe's webhook says it was paid."""
    _profile_or_404(body.profile_id, request)
    if body.plan not in PAID_TIERS:
        raise HTTPException(422, "plan must be self_serve or premium")
    if not billing.available(body.plan):
        raise HTTPException(409, "We apply is not available yet.")
    if not payments.status()["enabled"]:
        raise HTTPException(503, "Card payments are not set up on this server.")
    if not body.consent:
        raise HTTPException(422, "Tick the box to agree to the renewal terms before paying.")
    return_base = os.environ.get("JOBBOT_PUBLIC_URL") or str(request.base_url)
    try:
        return {"url": payments.checkout_url(body.profile_id, body.plan, return_base, store.now_stamp())}
    except payments.PaymentError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/v1/billing-portal")
def billing_portal(body: PortalBody, request: Request) -> dict:
    """Stripe's Customer Portal for the profile's plan: cancel online, change card, receipts (issue 170)."""
    _profile_or_404(body.profile_id, request)
    if not payments.status()["enabled"]:
        raise HTTPException(503, "Card payments are not set up on this server.")
    return_url = (os.environ.get("JOBBOT_PUBLIC_URL") or str(request.base_url)).rstrip("/") + "/"
    try:
        return {"url": payments.portal_url(body.profile_id, return_url)}
    except payments.PaymentError as exc:
        status = 409 if "no paid plan" in str(exc) else 502
        raise HTTPException(status, str(exc)) from exc


@app.post("/api/v1/stripe/webhook", include_in_schema=False)
async def stripe_webhook(request: Request) -> dict:
    payload = await request.body()
    try:
        event = payments.verify(payload, request.headers.get("stripe-signature", ""))
    except (payments.PaymentError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"received": True, "result": payments.handle(event)}


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)


def _mount_web() -> None:
    if WEB.exists():
        app.mount("/", StaticFiles(directory=str(WEB), html=True), name="web")


_mount_web()
