"""HTTP API."""
from __future__ import annotations

import copy
import hmac
import math
import logging
import mimetypes
import os
import random
import re
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, StrictBool, StrictFloat, StrictInt, StrictStr, field_validator, model_validator

from app.admin import admin_row_view, filter_admin_rows, summarize_validation_errors
from app.auth import AuthUser, EmailTaken, InvalidCredentials
from app.compress import STORED_CONTENT_TYPE, STORED_EXTENSION
from app.comparison import COMPARABLE_STATUSES, compare_earlier_fault, measurement_comparison
from app.faults import METRICS, FaultCatalog, FaultError, FaultExists, new_fault, threshold_range
from app.feedback import find_previous_cue_prompt
from app.deletion import delete_upload_with_media
from app.grading import (MAX_SAMPLE, NO_FAULT, STATUS_LABELS, VERDICTS, assignment_status, eligible_for_grading,
                         fault_choice, our_feedback, our_top_fault, sample_for_grading)
from app.history import history_item, status_label
from app.lifts import LIFT_LABELS, LIFTS
from app.metrics import build_metrics, seven_day_return
from app.moderation import MAX_REMOVAL_NOTE_LENGTH, REMOVAL_REASONS, daily_usage, removed_detail
from app.pricing import AttemptUsage, summarize_costs
from app.privacy import FACE_BLUR_MESSAGE
from app.repository import AdminAnalysisRow
from app.safety import MAX_NOTE_LENGTH
from app.services import Services
from app.uploads import (BLURRED_REUPLOAD_MESSAGE, DURATION_MESSAGE, MAX_DURATION_SECONDS, SIZE_MESSAGE,
                         STORAGE_MESSAGE, TYPE_MESSAGE, UNREADABLE_MESSAGE, VIDEO_TYPES, PreparedPoses,
                         process_analysis, read_poses, rep_measurements_view, video_extension)
from app.video import VideoUnreadable

log = logging.getLogger(__name__)

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
FINAL_STATUSES = ("passed_first_try", "passed_after_retry", "fallback", "unanalyzable")
EMPTY_RESULT = {
    "final_status": None, "camera_angle": None, "rep_count": None, "unanalyzable_reason": None, "top_fix": None,
    "cue": None, "explanation": None, "no_major_issues": False, "other_faults": [], "not_measured": [],
    "rep_breakdown": None, "measurements": [], "annotated_frame": None, "professional_message": None,
    "fallback_note": None, "pose_overlay": None, "measurement_columns": [],
}
CHUNK = 1024 * 1024
_GRADING_RNG = random.SystemRandom()  # US-22: which analyses a trainer is sent
COST_RANGE_DAYS = 30  # US-26/US-27: the default report range, ending today (UTC)
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _iso_date(value: str | None, name: str) -> date | None:
    if value is None:
        return None
    try:
        if not ISO_DATE.match(value):
            raise ValueError
        return date.fromisoformat(value)
    except ValueError:
        raise HTTPException(422, f"{name} must be a date like 2026-11-01")


def _report_range(start: str | None, end: str | None, default_days: int | None = COST_RANGE_DAYS):
    """Inclusive UTC dates -> (first, last, start of first, start of the day after last).
    With default_days=None and no dates, the range is unbounded."""
    last = _iso_date(end, "end")
    first = _iso_date(start, "start")
    if default_days is None and first is None and last is None:
        return None, None, datetime.min.replace(tzinfo=timezone.utc), datetime.max.replace(tzinfo=timezone.utc)
    last = last or datetime.now(timezone.utc).date()
    first = first or (last - timedelta(days=(default_days or COST_RANGE_DAYS) - 1))
    if first > last:
        raise HTTPException(422, "The start date must be on or before the end date")
    return (first, last, datetime.combine(first, time.min, timezone.utc),
            datetime.combine(last + timedelta(days=1), time.min, timezone.utc))


class SignupBody(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL.match(v):
            raise ValueError("enter a valid email address")
        return v

    @field_validator("password")
    @classmethod
    def _password(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("password must be at least 8 characters")
        return v


class LoginBody(BaseModel):
    email: str
    password: str


class DeleteBody(BaseModel):
    confirmed: StrictBool

    @field_validator("confirmed")
    @classmethod
    def _confirmed(cls, value):
        if not value:
            raise ValueError("Confirm deletion before continuing")
        return value


class RemoveBody(BaseModel):
    """US-27: an admin removal. Like DeleteBody it must be explicitly confirmed."""
    model_config = ConfigDict(extra="forbid")
    confirmed: StrictBool
    reason: Literal["off_topic", "inappropriate", "other"]
    note: str | None = None

    @field_validator("confirmed")
    @classmethod
    def _confirmed(cls, value):
        if not value:
            raise ValueError("Confirm the removal before continuing")
        return value

    @field_validator("note")
    @classmethod
    def _note(cls, value):
        value = (value or "").strip()
        if len(value) > MAX_REMOVAL_NOTE_LENGTH:
            raise ValueError(f"Notes can be at most {MAX_REMOVAL_NOTE_LENGTH} characters")
        return value or None


def moderation_view(m) -> dict:
    return {"id": m.id, "upload_id": m.upload_id, "analysis_ids": m.analysis_ids, "lift": m.lift,
            "owner_email": m.owner_email, "removed_by_email": m.removed_by_email, "reason": m.reason,
            "reason_label": REMOVAL_REASONS[m.reason], "note": m.note,
            "removed_at": m.removed_at.isoformat() if m.removed_at else None}


class FeedbackBody(BaseModel):
    rating: StrictInt | None = None
    tried_cue: Literal["yes", "no", "not_yet"] | None = None

    @model_validator(mode="before")
    @classmethod
    def _present(cls, data):
        if isinstance(data, dict) and "rating" in data and data["rating"] is None:
            raise ValueError("rating must be a number from 1 to 5")
        return data

    @field_validator("rating")
    @classmethod
    def _range(cls, v):
        if v is not None and not 1 <= v <= 5:
            raise ValueError("rating must be from 1 to 5")
        return v

    @model_validator(mode="after")
    def _something(self):
        if self.rating is None and self.tried_cue is None:
            raise ValueError("send a rating, an answer about the cue, or both")
        return self


def _session_body(session) -> dict:
    u = session.user
    return {"access_token": session.access_token,
            "user": {"id": u.id, "email": u.email, "is_admin": u.is_admin, "is_trainer": u.is_trainer}}


class AssignBody(BaseModel):
    """US-22: a random sample of `count` analyses for a trainer, optionally of one lift."""
    model_config = ConfigDict(extra="forbid")
    trainer_id: StrictStr
    count: StrictInt
    lift: str | None = None

    @field_validator("count")
    @classmethod
    def _count(cls, value):
        if not 1 <= value <= MAX_SAMPLE:
            raise ValueError(f"Choose a number from 1 to {MAX_SAMPLE}")
        return value

    @field_validator("lift")
    @classmethod
    def _lift(cls, value):
        if value is not None and value not in LIFTS:
            raise ValueError("Unknown lift")
        return value


class AnswerBody(BaseModel):
    """US-22: the trainer's own top fault; null is "No major issue". Required, so a missing answer is a 422."""
    model_config = ConfigDict(extra="forbid")
    fault_id: StrictStr | None


class VerdictBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    verdict: Literal["correct", "partly_correct", "wrong"]


class FaultEditBody(BaseModel):
    """US-25 edits (name, short description, enabled) and US-24 threshold changes. Only these fields."""
    model_config = ConfigDict(extra="forbid")
    name: str | None = None
    short_name: str | None = None
    enabled: StrictBool | None = None
    threshold: StrictInt | StrictFloat | None = None  # range-checked in app.faults.edit_fault

    @model_validator(mode="after")
    def _something(self):
        if not self.model_fields_set:
            raise ValueError("Send a name, short_name, enabled or threshold")
        return self


class NewFaultBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lift: str
    id: str
    name: str
    short_name: str
    category: str
    metric: str
    threshold: StrictInt | StrictFloat
    direction: str


def fault_view(fault) -> dict:
    low, high = threshold_range(fault)
    return {"lift": fault.lift, "id": fault.id, "name": fault.name, "short_name": fault.short_name,
            "category": fault.category, "safety": fault.safety, "metric": fault.metric, "metric_label": fault.metric_label,
            "threshold": fault.threshold, "direction": fault.direction, "unit": fault.unit, "enabled": fault.enabled,
            "threshold_min": low, "threshold_max": high}


def _utc_iso(when: datetime | None) -> str | None:
    return when.astimezone(timezone.utc).isoformat() if when else None


def _utc_iso(when: datetime | None) -> str | None:
    return when.astimezone(timezone.utc).isoformat() if when else None


def create_app(services: Services) -> FastAPI:
    app = FastAPI(title="Alibi API")
    app.state.services = services
    if services.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=list(services.cors_origins), allow_methods=["*"],
                           allow_headers=["*"])
    bearer = HTTPBearer(auto_error=False)

    def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> AuthUser:
        user = services.auth.get_user(creds.credentials) if creds else None
        if user is None:
            raise HTTPException(401, "Please log in")
        with services.repo.user_lock(user.id):
            # A request may have authenticated just before account deletion acquired its lock.
            if services.repo.get_user(user.id) is None and services.auth.get_user(creds.credentials) is None:
                raise HTTPException(401, "Please log in")
            services.repo.ensure_user(user.id, user.email, user.is_admin, user.is_trainer)
        return user

    def admin_user(user: AuthUser = Depends(current_user)) -> AuthUser:
        if not user.is_admin:
            raise HTTPException(403, "Admins only")
        return user

    def trainer_user(user: AuthUser = Depends(current_user)) -> AuthUser:
        if not user.is_trainer:
            raise HTTPException(403, "Trainers only")
        return user

    def absolute(request: Request, url: str) -> str:
        return str(request.base_url).rstrip("/") + url if url.startswith("/") else url

    def own_analysis(analysis_id: str, user: AuthUser):
        a = services.repo.get_analysis(analysis_id)
        if a is None or a.user_id != user.id:
            # US-27: tell the owner (only the owner) that a moderator removed it, instead of "not found".
            removal = services.repo.get_removal_for_analysis(analysis_id) if a is None else None
            if removal is not None and removal.owner_id == user.id:
                raise HTTPException(410, removed_detail(removal.reason))
            raise HTTPException(404, "Analysis not found")
        return a

    def analysis_view(request: Request, a, user_id: str) -> dict:
        upload = services.repo.get_upload(a.upload_id)
        view = {**EMPTY_RESULT, **copy.deepcopy(a.result or {})}
        requires_reupload = a.status == "failed" and a.error == BLURRED_REUPLOAD_MESSAGE
        view.update(analysis_id=a.id, created_at=a.created_at.isoformat() if a.created_at else None, status=a.status,
                    final_status=a.final_status, processing_stage=a.processing_stage,
                    lift=a.lift, lift_label=LIFT_LABELS[a.lift],
                    error="Analysis failed" if a.status == "failed" else None)
        if requires_reupload:
            view.update(error=BLURRED_REUPLOAD_MESSAGE, requires_reupload=True)
        view["video_url"] = absolute(request, services.storage.signed_url(upload.video_path))
        if view["annotated_frame"] and a.frame_path:
            view["annotated_frame"]["image_url"] = absolute(request, services.storage.signed_url(a.frame_path))
        view["previous_cue_prompt"] = (find_previous_cue_prompt(services.repo, user_id, a.lift, a.id)
                                       if a.status == "done" else None)
        fb = services.repo.get_feedback(a.id, user_id)
        view["feedback"] = {"rating": fb.rating, "tried_cue": fb.tried_cue} if fb else None
        return view

    # ------------------------------------------------------------------ health and auth

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/auth/signup", status_code=201)
    def signup(body: SignupBody):
        try:
            session = services.auth.sign_up(body.email, body.password)
        except EmailTaken:
            raise HTTPException(409, "An account with this email already exists")
        services.repo.ensure_user(session.user.id, session.user.email, session.user.is_admin, session.user.is_trainer)
        return _session_body(session)

    @app.post("/auth/login")
    def login(body: LoginBody):
        try:
            session = services.auth.sign_in(body.email.strip().lower(), body.password)
        except InvalidCredentials:
            raise HTTPException(401, "Incorrect email or password")
        return _session_body(session)

    @app.post("/auth/logout", status_code=204)
    def logout(creds: HTTPAuthorizationCredentials | None = Depends(bearer), user: AuthUser = Depends(current_user)):
        services.auth.sign_out(creds.credentials)
        return Response(status_code=204)

    @app.get("/auth/me")
    def me(user: AuthUser = Depends(current_user)):
        return {"id": user.id, "email": user.email, "is_admin": user.is_admin, "is_trainer": user.is_trainer}

    # ------------------------------------------------------------------ uploads and results

    @app.post("/uploads", status_code=201)
    def create_upload(background: BackgroundTasks, user: AuthUser = Depends(current_user),
                      file: UploadFile = File(...), lift: str = Form(...), note: str | None = Form(None),
                      trim_start: float | None = Form(None), trim_end: float | None = Form(None),
                      blur_faces: bool = Form(True)):
        with services.repo.user_lock(user.id):
            if services.repo.get_user(user.id) is None:
                raise HTTPException(401, "Please log in")
            return store_upload(background, user, file, lift, note, trim_start, trim_end, blur_faces)

    def store_upload(background, user, file, lift, note, trim_start, trim_end, blur_faces):
        if lift not in LIFTS:
            raise HTTPException(422, f"Choose one of: {', '.join(LIFTS)}")
        if note is not None and len(note) > MAX_NOTE_LENGTH:
            raise HTTPException(422, f"Notes can be at most {MAX_NOTE_LENGTH} characters")
        ext = video_extension(file.filename)
        if ext is None:
            raise HTTPException(415, TYPE_MESSAGE)

        tmp = tempfile.NamedTemporaryFile(suffix=ext, delete=False)
        compressed = tmp.name + ".stored.mp4"
        blurred = tmp.name + ".blurred.mp4"
        prepared = None
        local_copy = None  # handed to the analysis job once the upload is saved; every other file is removed here
        try:
            with tmp, file.file:
                size = 0
                while chunk := file.file.read(CHUNK):
                    size += len(chunk)
                    if size > services.max_upload_bytes:
                        break
                    tmp.write(chunk)
            if size > services.max_upload_bytes:
                raise HTTPException(413, SIZE_MESSAGE)
            try:
                info = services.video.probe(tmp.name)
            except VideoUnreadable:
                raise HTTPException(422, UNREADABLE_MESSAGE)
            if info.duration > MAX_DURATION_SECONDS:
                raise HTTPException(422, DURATION_MESSAGE)
            if (trim_start is not None or trim_end is not None) and not (
                trim_start is not None and trim_end is not None
                and math.isfinite(trim_start) and math.isfinite(trim_end)
                and 0 <= trim_start < trim_end <= info.duration
            ):
                raise HTTPException(422, "Choose a start and end within the video, with the end after the start.")
            stored, stored_ext, content_type = tmp.name, ext, VIDEO_TYPES[ext]
            if services.compressor is not None:
                stored, stored_ext, content_type = compressed, STORED_EXTENSION, STORED_CONTENT_TYPE
                try:
                    services.compressor.compress(tmp.name, compressed)
                except VideoUnreadable:
                    log.exception("compressing upload failed")
                    raise HTTPException(422, UNREADABLE_MESSAGE)
            if blur_faces:
                # Pose estimation and face blurring both read the unblurred video and don't depend on each other,
                # so they run at the same time. A pose failure is still reported first, as when they ran in order.
                blur_error = None
                with ThreadPoolExecutor(max_workers=1) as pool:
                    pose_job = pool.submit(read_poses, services.video, stored, file.filename, trim_start, trim_end)
                    try:
                        services.blur_video(stored, blurred)
                    except Exception as err:
                        blur_error = err
                    try:
                        poses = pose_job.result()
                    except Exception:
                        log.exception("preparing poses before face blurring failed")
                        raise HTTPException(422, "We couldn't prepare this video for analysis. Please try again.")
                try:
                    if blur_error is not None:
                        raise blur_error
                    prepared = PreparedPoses(poses.fps, services.video.match_blurred_frames(blurred, poses.frames))
                except Exception:
                    log.exception("blurring faces or matching blurred frames failed")
                    raise HTTPException(422, FACE_BLUR_MESSAGE)
                stored, stored_ext, content_type = blurred, STORED_EXTENSION, STORED_CONTENT_TYPE
            upload_id, analysis_id = str(uuid.uuid4()), str(uuid.uuid4())
            path = f"{user.id}/{upload_id}{stored_ext}"
            try:
                with open(stored, "rb") as f:
                    services.storage.upload(path, f, content_type)
            except httpx.HTTPError:
                log.exception("storing upload failed")
                raise HTTPException(502, STORAGE_MESSAGE)
            services.repo.create_upload(upload_id, user.id, lift, path, file.filename, note or None,
                                        trim_start=trim_start, trim_end=trim_end)
            services.repo.create_analysis(analysis_id, upload_id, user.id, lift)
            # The analysis job reads the stored bytes from this local copy instead of downloading them again.
            local_copy = stored
        finally:
            for leftover in (tmp.name, compressed, blurred):
                if leftover != local_copy and os.path.exists(leftover):
                    os.unlink(leftover)

        background.add_task(process_analysis, services, analysis_id, prepared, local_copy)
        return {"upload_id": upload_id, "analysis_id": analysis_id, "status": "queued"}

    @app.get("/analyses/{analysis_id}")
    def get_analysis(analysis_id: str, request: Request, user: AuthUser = Depends(current_user)):
        return analysis_view(request, own_analysis(analysis_id, user), user.id)

    @app.post("/analyses/{analysis_id}/retry", status_code=202)
    def retry_analysis(analysis_id: str, background: BackgroundTasks, user: AuthUser = Depends(current_user)):
        with services.repo.user_lock(user.id):
            if services.repo.get_user(user.id) is None:
                raise HTTPException(401, "Please log in")
            original = own_analysis(analysis_id, user)
            if original.status != "failed":
                raise HTTPException(409, "Only failed analyses can be retried")
            if original.error == BLURRED_REUPLOAD_MESSAGE:
                raise HTTPException(409, BLURRED_REUPLOAD_MESSAGE)
            # A fresh analysis preserves the failed attempt and avoids duplicate measurements/logs.
            new_id = str(uuid.uuid4())
            services.repo.create_analysis(new_id, original.upload_id, user.id, original.lift)
            background.add_task(process_analysis, services, new_id)
            return {"analysis_id": new_id, "status": "queued"}

    # ------------------------------------------------------------------ deletion

    def finished_before_deletion(analyses):
        if any(a.status in ("queued", "processing") for a in analyses):
            raise HTTPException(409, "Wait for analyses to finish before deleting. Then try again.")

    @app.delete("/uploads/{upload_id}", status_code=204)
    def delete_upload(upload_id: str, body: DeleteBody, user: AuthUser = Depends(current_user)):
        with services.repo.user_lock(user.id):
            upload = services.repo.get_upload(upload_id)
            if upload is None or upload.user_id != user.id:
                raise HTTPException(404, "Upload not found")
            analyses = [a for a in services.repo.list_analyses_for_user(user.id) if a.upload_id == upload_id]
            finished_before_deletion(analyses)
            try:
                delete_upload_with_media(services.repo, services.storage, upload, analyses)
            except Exception:
                log.exception("deleting upload %s failed", upload_id)
                raise HTTPException(502, "Couldn't delete the video completely. Please try again.")
        return Response(status_code=204)

    @app.delete("/account", status_code=204)
    def delete_account(body: DeleteBody, user: AuthUser = Depends(current_user)):
        with services.repo.user_lock(user.id):
            finished_before_deletion(services.repo.list_analyses_for_user(user.id))
            try:
                paths = services.storage.list_paths(f"{user.id}/") + services.storage.list_paths(f"frames/{user.id}/")
                services.storage.delete(paths)
                services.repo.delete_user(user.id)
                services.auth.delete_user(user.id)
            except Exception:
                log.exception("deleting account %s failed", user.id)
                raise HTTPException(502, "Couldn't delete your account completely. Please try again.")
        return Response(status_code=204)

    @app.post("/analyses/{analysis_id}/feedback")
    def post_feedback(analysis_id: str, body: FeedbackBody, user: AuthUser = Depends(current_user)):
        own_analysis(analysis_id, user)
        fb = services.repo.upsert_feedback(analysis_id, user.id, body.rating, body.tried_cue)
        return {"rating": fb.rating, "tried_cue": fb.tried_cue}

    @app.get("/history")
    def history(lift: str | None = Query(None), user: AuthUser = Depends(current_user)):
        if lift is not None and lift not in LIFTS:
            raise HTTPException(422, "Unknown lift")
        return {"items": [history_item(a) for a in services.repo.list_analyses_for_user(user.id, lift=lift)]}

    @app.get("/comparisons")
    def get_comparison(request: Request, first_id: str, second_id: str, user: AuthUser = Depends(current_user)):
        # Check both owners before validating the pair or creating private storage URLs.
        first, second = own_analysis(first_id, user), own_analysis(second_id, user)
        if first.upload_id == second.upload_id:
            raise HTTPException(422, "Choose two different uploads")
        actual_first = (first.result or {}).get("lift", first.lift)
        actual_second = (second.result or {}).get("lift", second.lift)
        if first.lift != second.lift or actual_first != actual_second or actual_first != first.lift:
            raise HTTPException(422, "Choose two uploads of the same lift, with matching analyzed movements")
        if any(a.status != "done" or a.final_status not in COMPARABLE_STATUSES for a in (first, second)):
            raise HTTPException(409, "Choose two completed uploads with measurable reps")
        ordered = sorted((first, second), key=lambda a: services.repo.get_upload(a.upload_id).created_at)
        older, newer = ordered
        catalog = FaultCatalog(services.repo.list_faults())
        old_reps = services.repo.list_rep_measurements(older.id)
        new_reps = services.repo.list_rep_measurements(newer.id)
        return {"older": analysis_view(request, older, user.id), "newer": analysis_view(request, newer, user.id),
                "metrics": measurement_comparison(older, newer, old_reps, new_reps, catalog),
                "fault_comparison": compare_earlier_fault(older, newer, new_reps, catalog)}

    # ------------------------------------------------------------------ admin

    @app.get("/admin/analyses")
    def admin_list(lift: str | None = None, final_status: str | None = None, user: AuthUser = Depends(admin_user)):
        if lift is not None and lift not in LIFTS:
            raise HTTPException(422, "Unknown lift")
        if final_status is not None and final_status not in FINAL_STATUSES:
            raise HTTPException(422, "Unknown final status")
        rows = filter_admin_rows(services.repo.list_admin_rows(), lift=lift, final_status=final_status)
        return {"items": [admin_row_view(r) for r in rows]}

    @app.get("/admin/analyses/{analysis_id}")
    def admin_detail(analysis_id: str, request: Request, user: AuthUser = Depends(admin_user)):
        a = services.repo.get_analysis(analysis_id)
        if a is None:
            raise HTTPException(404, "Analysis not found")
        attempts = services.repo.list_llm_attempts(a.id)
        owner = services.repo.get_user(a.user_id)
        prices = services.prices
        costs = [prices.cost(t.model, t.input_tokens, t.output_tokens) for t in attempts]
        usage = summarize_costs([AttemptUsage(a.id, a.created_at, t.attempt_number, t.input_tokens, t.output_tokens,
                                              t.provider, t.model) for t in attempts], prices)
        upload = services.repo.get_upload(a.upload_id)
        return {
            "analysis": admin_row_view(AdminAnalysisRow(a, len(attempts), owner.email if owner else "")),
            "video_url": absolute(request, services.storage.signed_url(upload.video_path)),
            "measurements": rep_measurements_view(services.repo.list_rep_measurements(a.id)),
            "attempts": [{"attempt_number": t.attempt_number, "output_text": t.output_text,
                          "input_tokens": t.input_tokens, "output_tokens": t.output_tokens, "passed": t.passed,
                          "errors": [i.to_dict() for i in t.issues],
                          "provider": t.provider, "model": t.model, "cost": cost}
                         for t, cost in zip(attempts, costs)],
            # US-26: the whole analysis. An unknown price makes the total unknown rather than understated.
            "usage": {"input_tokens": usage["input_tokens"], "output_tokens": usage["output_tokens"],
                      "cost": usage["total_cost"] if not usage["unknown_cost_attempts"] else None,
                      "unknown_cost_attempts": usage["unknown_cost_attempts"]},
            "result": a.result,
        }

    @app.get("/admin/costs")
    def admin_costs(start: str | None = None, end: str | None = None, user: AuthUser = Depends(admin_user)):
        """US-26: LLM cost of analyses created between start and end (inclusive UTC dates)."""
        first, last, since, until = _report_range(start, end)
        rows = services.repo.list_attempt_usage(since, until)
        return {"start": first.isoformat(), "end": last.isoformat(), **summarize_costs(rows, services.prices)}

    # ------------------------------------------------------------------ admin: usage and moderation (US-27)

    @app.get("/admin/usage")
    def admin_usage(start: str | None = None, end: str | None = None, user: AuthUser = Depends(admin_user)):
        first, last, since, until = _report_range(start, end)
        report = daily_usage(services.repo.list_signup_times(since, until),
                             [r.upload.created_at for r in services.repo.list_upload_rows(since, until)], first, last)
        removals = sum(1 for m in services.repo.list_moderation_entries()
                       if m.removed_at and since <= m.removed_at < until)
        return {"start": first.isoformat(), "end": last.isoformat(), **report, "removals": removals}

    @app.get("/admin/metrics")
    def admin_metrics(start: str | None = None, end: str | None = None, user: AuthUser = Depends(admin_user)):
        """US-23: the hypothesis metrics for analyses (and first uploads) between start and end (inclusive UTC dates)."""
        first, last, since, until = _report_range(start, end)
        feedback = services.repo.list_feedback_between(since, until)
        uploads = services.repo.list_upload_times()
        now = datetime.now(timezone.utc)
        items = build_metrics(verdicts=services.repo.list_graded_verdicts(since, until),
                              ratings=[f.rating for f in feedback], tried=[f.tried_cue for f in feedback],
                              uploads=uploads, since=since, until=until, now=now)
        return {"start": first.isoformat(), "end": last.isoformat(), "metrics": items,
                "pending_returns": seven_day_return(uploads, since, until, now)[2]}

    @app.get("/admin/uploads")
    def admin_uploads(start: str | None = None, end: str | None = None, lift: str | None = None,
                      user: AuthUser = Depends(admin_user)):
        if lift is not None and lift not in LIFTS:
            raise HTTPException(422, "Unknown lift")
        _, _, since, until = _report_range(start, end, default_days=None)  # no dates: every upload
        return {"items": [{
            "upload_id": r.upload.id, "created_at": r.upload.created_at.isoformat() if r.upload.created_at else None,
            "lift": r.upload.lift, "lift_label": LIFT_LABELS[r.upload.lift], "user_email": r.user_email,
            "filename": r.upload.filename, "analysis_id": r.analysis.id if r.analysis else None,
            "status_label": status_label(r.analysis) if r.analysis else "No analysis",
        } for r in services.repo.list_upload_rows(since, until, lift=lift)]}

    @app.post("/admin/uploads/{upload_id}/remove")
    def admin_remove_upload(upload_id: str, body: RemoveBody, user: AuthUser = Depends(admin_user)):
        upload = services.repo.get_upload(upload_id)
        if upload is None:
            raise HTTPException(404, "Upload not found")
        with services.repo.user_lock(upload.user_id):  # the owner's lock, as in US-21 deletion
            upload = services.repo.get_upload(upload_id)
            if upload is None:
                raise HTTPException(404, "Upload not found")
            analyses = [a for a in services.repo.list_analyses_for_user(upload.user_id) if a.upload_id == upload_id]
            finished_before_deletion(analyses)
            # Log first, so a removal is never done without a record; undo the record if deletion fails.
            entry = services.repo.create_moderation_entry(upload_id=upload.id, analysis_ids=[a.id for a in analyses],
                                                          lift=upload.lift, owner_id=upload.user_id,
                                                          removed_by=user.id, reason=body.reason, note=body.note)
            try:
                delete_upload_with_media(services.repo, services.storage, upload, analyses)
            except Exception:
                log.exception("removing upload %s failed", upload_id)
                services.repo.delete_moderation_entry(entry.id)
                raise HTTPException(502, "Couldn't remove the upload completely. Please try again.")
        return moderation_view(entry)

    @app.get("/admin/moderation-log")
    def admin_moderation_log(user: AuthUser = Depends(admin_user)):
        return {"items": [moderation_view(m) for m in services.repo.list_moderation_entries()]}

    @app.get("/admin/validator-errors")
    def admin_errors(user: AuthUser = Depends(admin_user)):
        return {"counts": summarize_validation_errors(services.repo.all_validation_issues())}

    # ------------------------------------------------------------------ admin: fault list (US-25)

    @app.get("/admin/faults")
    def admin_faults(user: AuthUser = Depends(admin_user)):
        catalog = FaultCatalog(services.repo.list_faults())
        return {"lifts": [{"lift": lift, "lift_label": LIFT_LABELS[lift],
                           "faults": [fault_view(f) for f in catalog.all_for(lift)],
                           "metrics": [{"metric": m.metric, "label": m.label, "unit": m.unit} for m in METRICS[lift].values()]}
                          for lift in LIFTS]}

    @app.patch("/admin/faults/{lift}/{fault_id}")
    def admin_edit_fault(lift: str, fault_id: str, body: FaultEditBody, user: AuthUser = Depends(admin_user)):
        if services.repo.get_fault(lift, fault_id) is None:
            raise HTTPException(404, "Fault not found")
        try:
            return fault_view(services.repo.update_fault(lift, fault_id, changed_by=user.id,
                                                         **body.model_dump(exclude_unset=True)))
        except FaultError as err:
            raise HTTPException(422, str(err))

    @app.get("/admin/faults/threshold-changes")
    def admin_threshold_changes(user: AuthUser = Depends(admin_user)):
        """US-24: every threshold change, newest first."""
        catalog = FaultCatalog(services.repo.list_faults())
        items = []
        for c in services.repo.list_threshold_changes():
            fault = catalog.get(c.lift, c.fault_id)
            items.append({"lift": c.lift, "lift_label": LIFT_LABELS[c.lift], "fault_id": c.fault_id,
                          "fault_name": fault.name if fault else c.fault_id, "unit": fault.unit if fault else "",
                          "old_threshold": c.old_threshold, "new_threshold": c.new_threshold,
                          "changed_by_email": c.changed_by_email, "changed_at": _utc_iso(c.changed_at)})
        return {"items": items}

    @app.post("/admin/faults", status_code=201)
    def admin_add_fault(body: NewFaultBody, user: AuthUser = Depends(admin_user)):
        try:
            fault = new_fault(**body.model_dump())
            return fault_view(services.repo.create_fault(fault))
        except FaultExists as err:
            raise HTTPException(409, str(err))
        except FaultError as err:
            raise HTTPException(422, str(err))

    # ------------------------------------------------------------------ trainer grading (US-22)

    def admin_assignment_view(g, catalog) -> dict:
        a = services.repo.get_analysis(g.analysis_id)
        status = assignment_status(g)
        return {"assignment_id": g.id, "analysis_id": g.analysis_id, "lift": a.lift, "lift_label": LIFT_LABELS[a.lift],
                "trainer_email": g.trainer_email, "assigned_at": _utc_iso(g.assigned_at), "graded_at": _utc_iso(g.graded_at),
                "status": status, "status_label": STATUS_LABELS[status],
                "trainer_answer": fault_choice(g.trainer_fault_id, a.lift, catalog) if g.answered_at else None,
                "our_fault": our_top_fault(a.result), "verdict": g.verdict, "verdict_label": VERDICTS.get(g.verdict)}

    def trainer_list_item(g) -> dict:
        a = services.repo.get_analysis(g.analysis_id)
        status = assignment_status(g)
        return {"assignment_id": g.id, "lift": a.lift, "lift_label": LIFT_LABELS[a.lift],
                "assigned_at": _utc_iso(g.assigned_at), "status": status, "status_label": STATUS_LABELS[status]}

    def trainer_detail(request: Request, g) -> dict:
        """Blind until answered: the video and the lift's faults, never the lifter, and our feedback only afterwards."""
        a = services.repo.get_analysis(g.analysis_id)
        upload = services.repo.get_upload(a.upload_id)
        catalog = FaultCatalog(services.repo.list_faults())
        answered = g.answered_at is not None
        return {**trainer_list_item(g),
                "video_url": absolute(request, services.storage.signed_url(upload.video_path)),
                "fault_options": [{"fault_id": f.id, "name": f.name} for f in catalog.faults_for(a.lift)]
                + [{"fault_id": None, "name": NO_FAULT}],
                "trainer_answer": fault_choice(g.trainer_fault_id, a.lift, catalog) if answered else None,
                "our_feedback": our_feedback(a.result) if answered else None,
                "verdict": g.verdict, "verdict_label": VERDICTS.get(g.verdict)}

    def own_assignment(assignment_id: str, user: AuthUser):
        g = services.repo.get_assignment(assignment_id)
        if g is None or g.trainer_id != user.id:
            raise HTTPException(404, "Assignment not found")
        return g

    @app.get("/admin/trainers")
    def admin_trainers(user: AuthUser = Depends(admin_user)):
        return {"items": [{"id": t.id, "email": t.email} for t in services.repo.list_trainers()]}

    @app.post("/admin/grading/assignments", status_code=201)
    def admin_assign(body: AssignBody, user: AuthUser = Depends(admin_user)):
        trainer = services.repo.get_user(body.trainer_id)
        if trainer is None or not trainer.is_trainer:
            raise HTTPException(422, "Choose a trainer account")
        already = {g.analysis_id for g in services.repo.list_assignments(trainer_id=trainer.id)}
        candidates = eligible_for_grading([r.analysis for r in services.repo.list_admin_rows()], trainer.id, already,
                                          lift=body.lift)
        if not candidates:
            raise HTTPException(409, "No analyses are left to assign to this trainer")
        picked = sample_for_grading(candidates, body.count, _GRADING_RNG)
        made = services.repo.create_assignments(trainer.id, [a.id for a in picked], assigned_by=user.id)
        catalog = FaultCatalog(services.repo.list_faults())
        return {"requested": body.count, "assigned": len(made), "items": [admin_assignment_view(g, catalog) for g in made]}

    @app.get("/admin/grading/assignments")
    def admin_assignments(user: AuthUser = Depends(admin_user)):
        catalog = FaultCatalog(services.repo.list_faults())
        return {"items": [admin_assignment_view(g, catalog) for g in services.repo.list_assignments()]}

    @app.get("/trainer/assignments")
    def trainer_assignments(user: AuthUser = Depends(trainer_user)):
        return {"items": [trainer_list_item(g) for g in services.repo.list_assignments(trainer_id=user.id)]}

    @app.get("/trainer/assignments/{assignment_id}")
    def trainer_assignment(assignment_id: str, request: Request, user: AuthUser = Depends(trainer_user)):
        return trainer_detail(request, own_assignment(assignment_id, user))

    @app.post("/trainer/assignments/{assignment_id}/answer")
    def trainer_answer(assignment_id: str, body: AnswerBody, request: Request, user: AuthUser = Depends(trainer_user)):
        g = own_assignment(assignment_id, user)
        if g.answered_at is not None:
            raise HTTPException(409, "Your answer is saved and can't be changed once our feedback is shown")
        lift = services.repo.get_analysis(g.analysis_id).lift
        if body.fault_id is not None and body.fault_id not in FaultCatalog(services.repo.list_faults()).fault_ids(lift):
            raise HTTPException(422, "Choose one of this lift's faults or No major issue")
        saved = services.repo.save_trainer_answer(g.id, body.fault_id)
        if saved is None:  # answered in another tab meanwhile
            raise HTTPException(409, "Your answer is saved and can't be changed once our feedback is shown")
        return trainer_detail(request, saved)

    @app.post("/trainer/assignments/{assignment_id}/verdict")
    def trainer_verdict(assignment_id: str, body: VerdictBody, request: Request, user: AuthUser = Depends(trainer_user)):
        g = own_assignment(assignment_id, user)
        saved = services.repo.save_verdict(g.id, body.verdict)
        if saved is None:
            raise HTTPException(409, "Record your own top fault first")
        return trainer_detail(request, saved)

    # ------------------------------------------------------------------ test mode only

    if services.test_mode:
        @app.get("/test-storage/{path:path}")
        def test_storage(path: str, request: Request, token: str = ""):
            storage = services.storage
            if not hmac.compare_digest(token, storage.token_for(path)) or path not in storage.objects:
                raise HTTPException(403, "Invalid or missing token")
            data = storage.objects[path]
            media = storage.content_types.get(path) or mimetypes.guess_type(path)[0] or "application/octet-stream"
            m = re.match(r"bytes=(\d*)-(\d*)", request.headers.get("range", ""))
            if not m:
                return Response(data, media_type=media, headers={"Accept-Ranges": "bytes"})
            start = int(m.group(1) or 0)
            end = min(int(m.group(2)) if m.group(2) else len(data) - 1, len(data) - 1)
            return Response(data[start:end + 1], status_code=206, media_type=media, headers={
                "Accept-Ranges": "bytes", "Content-Range": f"bytes {start}-{end}/{len(data)}"})

    return app

