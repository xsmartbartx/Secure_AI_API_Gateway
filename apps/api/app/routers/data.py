import asyncio
import datetime as dt
import hashlib
import json
import logging
import time
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.anthropic_adapter import AnthropicAdapter
from app.adapters.mock_adapter import MockAdapter
from app.adapters.openai_adapter import OpenAIAdapter
from app.config import settings
from app import alerts, policy, providers
from app.db import ApiKey, Organization, ProviderConnection, RequestLog, SecurityEvent, SessionLocal, get_session, lock_org
from app.deps import get_api_key
from app.usage import billable_this_month, key_month_usage
from app.errors import GatewayError
from app.ratelimit import limiter
from app.schemas import ChatMessage, StreamEvent, UnifiedChatRequest, UnifiedChatResponse

router = APIRouter()
log = logging.getLogger("gateway.data")
FLAG_CODES = {"provider_auth_failed", "provider_credentials_unreadable"}  # errors that mean a saved key no longer works
# Every call has an end-to-end deadline, and both are well under retention.STALE_PENDING_MINUTES (15 min). A call still running is
# therefore never mistaken for an abandoned one when stale reservations are settled.
MAX_CALL_SECONDS = 300      # a non-streaming call, or the first chunk of a stream
MAX_STREAM_SECONDS = 540    # a whole stream

ADAPTERS = {"anthropic": AnthropicAdapter(), "openai": OpenAIAdapter(), "mock": MockAdapter()}
DEFAULT_MODEL = {"anthropic": "claude-haiku-5-5", "openai": "gpt-4o", "mock": "mock-1"}


def pick_provider(req: UnifiedChatRequest) -> str:
    if req.provider:
        p = req.provider.lower()
        if p not in ADAPTERS or (p == "mock" and settings.ENV == "prod"):
            raise GatewayError(422, "unknown_provider", f"Provider '{req.provider}' is not available.")
        return p
    if settings.ANTHROPIC_API_KEY:
        return "anthropic"
    if settings.OPENAI_API_KEY:
        return "openai"
    if settings.ALLOW_MOCK_UPSTREAM and settings.ENV != "prod":
        return "mock"
    raise GatewayError(502, "upstream_not_configured", "No model provider is configured. Add your own API key under Providers.")


@router.get("/v1/health")
async def health():
    return {"status": "operational"}


def _upstream_timeout() -> GatewayError:
    return GatewayError(504, "upstream_timeout", "The provider took too long to answer. The call was not counted.")


def _invalid_upstream() -> GatewayError:
    return GatewayError(502, "upstream_invalid_response", "The provider answered in a way Gateway could not read. The call was not counted.")


async def _flag_connection(conn_id: str | None, code: str) -> None:
    """A saved provider key stopped working (revoked, expired, unreadable): show it as failing on the Providers page."""
    if conn_id and code in FLAG_CODES:
        async with SessionLocal() as s:
            c = await s.get(ProviderConnection, conn_id)
            if c:
                c.status = "failing"
                await s.commit()


async def _resolve_upstream(session: AsyncSession, org_id: str, body: UnifiedChatRequest) -> tuple[str, str | None, str | None]:
    """(provider, credential, connection id): the org's own key if it has one, else the shared platform key (or the dev mock)."""
    conn = await providers.resolve_connection(session, org_id, body.provider)
    if conn is None:
        return pick_provider(body), None, None
    try:
        return conn.provider, providers.decrypt_credential(conn.credential_enc, providers.aad_for(conn)), conn.id
    except (ValueError, InvalidTag):  # corrupted, or encrypted under a key that is no longer configured
        await _flag_connection(conn.id, "provider_credentials_unreadable")
        raise GatewayError(502, "provider_credentials_unreadable", "Your saved provider key can't be read any more. Add it again under Providers.") from None


def _key_limit_error(what: str) -> GatewayError:
    return GatewayError(429, "key_limit_reached", f"This API key reached its monthly {what} limit.", {"Retry-After": "3600"})


def _key_over(key: ApiKey, calls: int, tokens: int) -> GatewayError | None:
    """Per-key caps, checked before this call is counted. Tokens are only known after a call, so the token cap can be passed by
    the call that crosses it (and by calls already in flight)."""
    if key.monthly_call_limit and calls >= key.monthly_call_limit:
        return _key_limit_error("call")
    if key.monthly_token_limit and tokens >= key.monthly_token_limit:
        return _key_limit_error("token")
    return None


def _quota_error() -> GatewayError:
    return GatewayError(429, "quota_exceeded", "Monthly call quota reached. Upgrade your plan to continue.", {"Retry-After": "3600"})


@dataclass
class Prepared:
    """A call that passed every check and is reserved: the log row, the credential to use, and what to settle at the end."""
    entry: RequestLog
    credential: str | None
    conn_id: str | None
    flagged: bool  # a monitor-mode policy would have blocked it

    @property
    def final_decision(self) -> str:
        return "flag" if self.flagged else "allow"


async def _block_by_policy(session: AsyncSession, entry: RequestLog, events: list[policy.EventSpec], error: GatewayError, score: int = 0) -> GatewayError:
    """Record a call the org's policy refused (nothing was sent upstream, so it is neither billed nor counted toward quota)."""
    entry.decision, entry.status_code, entry.latency_ms = "block", 403, 0
    entry.risk_score = score or None
    session.add(entry)
    await session.flush()
    session.add_all(SecurityEvent(org_id=entry.org_id, log_id=entry.id, type=e.type, severity=e.severity, rule_id=e.rule_id,
                                  redacted_excerpt=e.excerpt) for e in events)
    await session.commit()
    return error


def _limit_shared_key_call(provider: str, body: UnifiedChatRequest) -> None:
    """Bound what one call on the shared key can cost: which model, how much output, how much input. Sets the output cap when
    the caller names none, because OpenAI would otherwise generate up to the model's own maximum."""
    own_key = "Add your own provider key under Providers to lift this limit."
    allowed = settings.shared_key_models or {DEFAULT_MODEL[provider]}
    if body.model not in allowed:
        raise GatewayError(403, "model_not_included", f"The model '{body.model}' is not available on the shared key. Available: {', '.join(sorted(allowed))}. {own_key}")
    cap = settings.SHARED_KEY_MAX_OUTPUT_TOKENS
    if body.max_tokens is None:
        body.max_tokens = cap
    elif body.max_tokens > cap:
        raise GatewayError(422, "max_tokens_too_large", f"max_tokens can be at most {cap} on the shared key. {own_key}")
    if sum(len(m.content) for m in body.messages) > settings.SHARED_KEY_MAX_INPUT_CHARS:
        raise GatewayError(413, "input_too_large", f"Messages can total at most {settings.SHARED_KEY_MAX_INPUT_CHARS} characters on the shared key. {own_key}")


def _model_events(verdict: policy.Verdict, model: str, outcome: str) -> list[policy.EventSpec]:
    if verdict.action == "allow":
        return []
    return [policy.EventSpec("policy_denied" if outcome == "blocked" else "policy_would_deny", "medium" if outcome == "blocked" else "low", verdict.rule or "", f"model: {model}")]


async def _preflight(request: Request, body: UnifiedChatRequest, key: ApiKey, session: AsyncSession, track_key: bool) -> Prepared:
    """Rate limit, quota, provider and policy checks, then reserve the call. Raises GatewayError before anything is sent upstream."""
    ok, retry = await limiter.allow(key.id, key.rpm_limit)
    if not ok:
        raise GatewayError(429, "rate_limited", "Too many requests for this key.", {"Retry-After": str(retry)})
    org = await session.get(Organization, key.org_id)
    if await billable_this_month(key.org_id, s=session) >= org.monthly_call_quota:  # cheap early exit
        raise _quota_error()
    if key.monthly_call_limit or key.monthly_token_limit:  # cheap early exit, no lock; _reserve re-checks under the org lock
        calls, tokens = (await key_month_usage(session, key.org_id, key.id)).get(key.id, (0, 0))
        if (early := _key_over(key, calls, tokens)) is not None:
            raise early
    provider, credential, conn_id = await _resolve_upstream(session, key.org_id, body)
    body.model = body.model or DEFAULT_MODEL[provider]  # the effective model is what the policy judges
    policies = await policy.load_policies(session, key.org_id)
    model_verdict = policy.check_model(policies, body.model)
    content = policy.check_content(policies, [(m.role, m.content) for m in body.messages])
    if content.masked is not None:  # DLP in mask mode: what goes upstream is the redacted text
        body.messages = [ChatMessage(role=m.role, content=text) for m, text in zip(body.messages, content.masked)]
    # the hash is of what is actually sent: a hash of raw sensitive text could be brute-forced
    prompt_hash = hashlib.sha256("\n".join(m.content for m in body.messages).encode()).hexdigest()
    entry = RequestLog(org_id=key.org_id, key_id=key.id if track_key else None, request_id=request.state.request_id,
                       provider=provider, model=body.model, status_code=200, decision="pending", prompt_hash=prompt_hash,
                       risk_score=content.score or None)
    if model_verdict.action == "block":
        raise await _block_by_policy(session, entry, _model_events(model_verdict, body.model, "blocked"),
                                     GatewayError(403, "model_not_allowed", f"The model '{body.model}' is not allowed by your organization's policy."))
    if content.action == "block":
        raise await _block_by_policy(session, entry, content.events, GatewayError(403, "policy_violation", content.message), content.score)
    # after the policy, so a call it blocks is still recorded, and on the masked text, because that is what the shared key pays for
    if credential is None and provider != "mock":
        _limit_shared_key_call(provider, body)
    flagged = model_verdict.action == "flag" or content.action == "flag"
    events = _model_events(model_verdict, body.model, "flagged") + content.events
    used = await _reserve(session, key, org, entry, events)
    alerts.schedule(alerts.maybe_alert(key.org_id, used, org.monthly_call_quota))
    return Prepared(entry, credential, conn_id, flagged)


async def _reserve(session: AsyncSession, key: ApiKey, org: Organization, entry: RequestLog, events: list[policy.EventSpec]) -> int:
    """Take a slot for this call under the organization's quota and the key's limits, then commit the reservation as `pending`.

    The check and the write happen while holding a row lock on the organization, so concurrent calls run through here one at a
    time: every count sees every committed reservation, the quota is exact, and a burst larger than the remaining quota admits
    exactly as many calls as there is room for (the others get 429). Returns the month's usage including this call."""
    quota, org_id = org.monthly_call_quota, key.org_id
    await lock_org(session, org_id)
    used = await billable_this_month(org_id, s=session)
    over = _quota_error() if used >= quota else None
    if over is None and (key.monthly_call_limit or key.monthly_token_limit):
        calls, tokens = (await key_month_usage(session, org_id, key.id)).get(key.id, (0, 0))
        over = _key_over(key, calls, tokens)
    if over is not None:
        await session.rollback()  # ends the transaction and releases the lock
        raise over
    session.add(entry)
    await session.flush()
    session.add_all(SecurityEvent(org_id=entry.org_id, log_id=entry.id, type=e.type, severity=e.severity, rule_id=e.rule_id, redacted_excerpt=e.excerpt)
                    for e in events)
    await session.commit()
    return used + 1


async def _chat(request: Request, body: UnifiedChatRequest, key: ApiKey, session: AsyncSession, track_key: bool = True) -> UnifiedChatResponse:
    prep = await _preflight(request, body, key, session, track_key)
    entry, started = prep.entry, time.monotonic()
    try:
        result = await asyncio.wait_for(ADAPTERS[entry.provider].execute_chat(body, prep.credential), MAX_CALL_SECONDS)
        entry.tokens_in, entry.tokens_out, entry.decision = result.usage.prompt_tokens, result.usage.completion_tokens, prep.final_decision
        return result
    except GatewayError as e:
        entry.status_code, entry.decision = e.status, "error"
        await _flag_connection(prep.conn_id, e.code)
        raise
    except TimeoutError:
        entry.status_code, entry.decision = 504, "error"
        raise _upstream_timeout() from None
    except Exception as e:  # a malformed upstream response must not be logged, or billed, as a success
        log.exception("could not process the %s response", entry.provider)
        entry.status_code, entry.decision = 502, "error"
        raise _invalid_upstream() from e
    finally:
        entry.latency_ms = int((time.monotonic() - started) * 1000)
        if track_key:
            key.last_used_at = dt.datetime.now(dt.timezone.utc)
            session.add(key)
        session.add(entry)
        await session.commit()


# ---------- streaming ----------

def _chunk(rid: str, model: str, delta: dict, finish: str | None = None, usage: dict | None = None) -> str:
    obj = {"id": rid, "object": "chat.completion.chunk", "model": model,
           "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
    if usage is not None:
        obj["usage"] = usage
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"


async def _write_log(log: RequestLog, key_id: str | None) -> None:
    """The request's DB session is gone once the response has started, so streams log through their own."""
    async with SessionLocal() as s:
        await s.merge(log)  # the call was reserved as a row by the request's own session; update it
        if key_id:
            k = await s.get(ApiKey, key_id)
            if k:
                k.last_used_at = dt.datetime.now(dt.timezone.utc)
        await s.commit()


def _error_event(rid: str, err: GatewayError) -> str:
    return f"data: {json.dumps({'error': {'code': err.code, 'message': err.message, 'request_id': rid}})}\n\n"


class _StreamTally:
    """What a stream has told us so far: token counts, characters sent and why it finished."""

    def __init__(self) -> None:
        self.prompt: int | None = None
        self.completion: int | None = None
        self.emitted = 0
        self.finish: str | None = None

    def take(self, ev: StreamEvent) -> str | None:
        """Record one event; returns the text to forward to the caller, if the event carried any."""
        if ev.type == "delta":
            self.emitted += len(ev.text)
            return ev.text
        if ev.type == "usage":
            self.prompt = self.prompt if ev.prompt_tokens is None else ev.prompt_tokens
            self.completion = self.completion if ev.completion_tokens is None else ev.completion_tokens
        elif ev.type == "finish":
            self.finish = ev.finish_reason
        return None


def _stream_error(e: Exception, provider: str, *, first_chunk: bool) -> GatewayError:
    """Whatever went wrong with a stream, as a GatewayError. Unexpected failures are logged (call this from the except block)."""
    if isinstance(e, GatewayError):
        return e
    if isinstance(e, TimeoutError):
        return _upstream_timeout() if first_chunk else GatewayError(504, "stream_timeout", "The response took too long and was stopped.")
    log.exception("could not process the %s stream", provider)
    return _invalid_upstream()


def _settle_stream(entry: RequestLog, body: UnifiedChatRequest, started: float, tally: _StreamTally, final: str) -> None:
    """Final numbers for a stream's log row. Token counts are the provider's when it reported them, else an estimate (chars / 4)."""
    est_in = sum(len(m.content) for m in body.messages) // 4 + 1
    entry.tokens_in = tally.prompt if tally.prompt is not None else est_in
    entry.tokens_out = tally.completion if tally.completion is not None else tally.emitted // 4 + (1 if tally.emitted else 0)
    entry.latency_ms = int((time.monotonic() - started) * 1000)
    if entry.decision == "pending":  # finished normally, or the client left: the call happened and counts
        entry.decision = final


async def _sse(first: StreamEvent | None, gen, body: UnifiedChatRequest, entry: RequestLog, key_id: str | None, started: float, final: str = "allow"):
    """Yields OpenAI-style chunks. Always settles exactly one log row, even if the client disconnects mid-stream."""
    rid, tally = entry.request_id, _StreamTally()
    try:
        yield _chunk(rid, entry.model, {"role": "assistant"})
        pending = [first] if first is not None else []
        while True:
            left = MAX_STREAM_SECONDS - (time.monotonic() - started)
            ev = pending.pop() if pending else await asyncio.wait_for(gen.__anext__(), max(left, 0.001))
            text = tally.take(ev)
            if text:
                yield _chunk(rid, entry.model, {"content": text})
    except StopAsyncIteration:
        pass
    except Exception as e:  # upstream failed after the stream began: say so in-band, then close
        err = _stream_error(e, entry.provider, first_chunk=False)
        entry.status_code, entry.decision = err.status, "error"
        yield _error_event(rid, err)
        return
    except (asyncio.CancelledError, GeneratorExit):  # client went away
        entry.status_code = 499
        raise
    finally:
        _settle_stream(entry, body, started, tally, final)
        await asyncio.shield(_write_log(entry, key_id))
        try:
            await gen.aclose()
        except Exception:
            pass
    usage = {"prompt_tokens": entry.tokens_in, "completion_tokens": entry.tokens_out, "total_tokens": entry.tokens_in + entry.tokens_out}
    yield _chunk(rid, entry.model, {}, tally.finish or "stop", usage)
    yield "data: [DONE]\n\n"


async def _chat_stream(request: Request, body: UnifiedChatRequest, key: ApiKey, session: AsyncSession, track_key: bool = True):
    prep = await _preflight(request, body, key, session, track_key)
    entry, started = prep.entry, time.monotonic()
    gen = ADAPTERS[entry.provider].stream_chat(body, prep.credential)
    key_id = key.id if track_key else None
    try:
        first = await asyncio.wait_for(gen.__anext__(), MAX_CALL_SECONDS)  # surfaces upstream refusals as a normal HTTP error before any byte is sent
    except StopAsyncIteration:
        first = None
    except Exception as e:
        err = _stream_error(e, entry.provider, first_chunk=True)
        entry.status_code, entry.decision = err.status, "error"
        entry.latency_ms = int((time.monotonic() - started) * 1000)
        await _flag_connection(prep.conn_id, err.code)
        await _write_log(entry, key_id)
        if err is e:
            raise
        raise err from e
    return StreamingResponse(_sse(first, gen, body, entry, key_id, started, prep.final_decision), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/v1/chat")
async def chat(request: Request, body: UnifiedChatRequest, key: ApiKey = Depends(get_api_key),
               session: AsyncSession = Depends(get_session)):
    if body.stream:
        return await _chat_stream(request, body, key, session)
    return await _chat(request, body, key, session)


@router.post("/v1/chat/completions")
async def chat_completions(request: Request, body: UnifiedChatRequest, key: ApiKey = Depends(get_api_key),
                           session: AsyncSession = Depends(get_session)):
    if body.stream:
        return await _chat_stream(request, body, key, session)
    r = await _chat(request, body, key, session)
    return {
        "id": r.id, "object": "chat.completion", "model": r.model,
        "choices": [{"index": c.index, "message": c.message.model_dump(), "finish_reason": c.finish_reason} for c in r.choices],
        "usage": r.usage.model_dump(),
    }
