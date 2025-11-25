# app/main.py
import random
from datetime import datetime, timezone
from typing import List, Dict

from fastapi import FastAPI, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, joinedload

from .db import get_db, init_db_with_retry
from . import models
from .schemas import (
    Team,
    TeamMember,
    User,
    SetIsActiveRequest,
    PullRequestCreateRequest,
    PullRequestMergeRequest,
    PullRequestReassignRequest,
    PullRequest,
    PullRequestShort,
    UserResponse,
    PullRequestResponse,
    PullRequestReassignResponse,
    UserReviewsResponse,
    ErrorResponse,
    Error,
    ErrorCode,
)


app = FastAPI(
    title="PR Reviewer Assignment Service (Test Task, Fall 2025)",
    version="1.0.0",
)


@app.on_event("startup")
def on_startup() -> None:
    init_db_with_retry()


def error_json(status: int, code: ErrorCode, message: str) -> JSONResponse:
    err = ErrorResponse(error=Error(code=code, message=message))
    return JSONResponse(status_code=status, content=err.dict())


def team_to_schema(team: models.Team, users: List[models.User]) -> Team:
    members = [
        TeamMember(
            user_id=u.user_id,
            username=u.username,
            is_active=u.is_active,
        )
        for u in users
    ]
    return Team(team_name=team.name, members=members)


def user_to_schema(u: models.User) -> User:
    return User(
        user_id=u.user_id,
        username=u.username,
        team_name=u.team.name,
        is_active=u.is_active,
    )


def pr_to_schema(pr: models.PullRequest) -> PullRequest:
    assigned_reviewers_ids = [r.reviewer.user_id for r in pr.reviewers]
    return PullRequest(
        pull_request_id=pr.pr_id,
        pull_request_name=pr.name,
        author_id=pr.author.user_id,
        status=pr.status,  # type: ignore[arg-type]
        assigned_reviewers=assigned_reviewers_ids,
        created_at=pr.created_at,
        merged_at=pr.merged_at,
    )


@app.post(
    "/team/add",
    response_model=Dict[str, Team],
    status_code=201,
    tags=["Teams"],
)
def create_team(team_in: Team, db: Session = Depends(get_db)):
    """
    Создать команду с участниками.
    Если команда уже существует — 400 TEAM_EXISTS.
    """
    existing = (
        db.query(models.Team).filter(models.Team.name == team_in.team_name).first()
    )
    if existing:
        return error_json(
            status=400,
            code=ErrorCode.TEAM_EXISTS,
            message="team_name already exists",
        )

    team = models.Team(name=team_in.team_name)
    db.add(team)
    db.flush()

    for m in team_in.members:
        user = db.query(models.User).filter(models.User.user_id == m.user_id).first()
        if not user:
            user = models.User(
                user_id=m.user_id,
                username=m.username,
                is_active=m.is_active,
                team=team,
            )
            db.add(user)
        else:
            user.username = m.username
            user.is_active = m.is_active
            user.team = team

    db.flush()

    users = (
        db.query(models.User)
        .filter(models.User.team_id == team.id)
        .order_by(models.User.id)
        .all()
    )
    team_schema = team_to_schema(team, users)
    return {"team": team_schema}


@app.get(
    "/team/get",
    response_model=Team,
    tags=["Teams"],
)
def get_team(
    team_name: str = Query(..., alias="team_name"),
    db: Session = Depends(get_db),
):
    team = db.query(models.Team).filter(models.Team.name == team_name).first()
    if not team:
        return error_json(
            status=404,
            code=ErrorCode.NOT_FOUND,
            message="team not found",
        )

    users = (
        db.query(models.User)
        .filter(models.User.team_id == team.id)
        .order_by(models.User.id)
        .all()
    )
    return team_to_schema(team, users)


@app.post(
    "/users/setIsActive",
    response_model=UserResponse,
    tags=["Users"],
)
def set_user_is_active(
    body: SetIsActiveRequest,
    db: Session = Depends(get_db),
):
    user = db.query(models.User).filter(models.User.user_id == body.user_id).first()
    if not user:
        return error_json(
            status=404,
            code=ErrorCode.NOT_FOUND,
            message="user not found",
        )

    user.is_active = body.is_active
    db.flush()
    return {"user": user_to_schema(user)}


@app.get(
    "/users/getReview",
    response_model=UserReviewsResponse,
    tags=["Users"],
)
def get_user_reviews(
    user_id: str = Query(..., alias="user_id"),
    db: Session = Depends(get_db),
):
    """
    Получить PR, где пользователь назначен ревьювером.
    """
    prs = (
        db.query(models.PullRequest)
        .join(models.PullRequestReviewer)
        .join(models.User)
        .filter(models.User.user_id == user_id)
        .options(joinedload(models.PullRequest.author))
        .all()
    )

    result_prs: List[PullRequestShort] = [
        PullRequestShort(
            pull_request_id=pr.pr_id,
            pull_request_name=pr.name,
            author_id=pr.author.user_id,
            status=pr.status,
        )
        for pr in prs
    ]

    return UserReviewsResponse(user_id=user_id, pull_requests=result_prs)


@app.post(
    "/pullRequest/create",
    response_model=PullRequestResponse,
    status_code=201,
    tags=["PullRequests"],
)
def create_pull_request(
    body: PullRequestCreateRequest,
    db: Session = Depends(get_db),
):

    existing = (
        db.query(models.PullRequest)
        .filter(models.PullRequest.pr_id == body.pull_request_id)
        .first()
    )
    if existing:
        return error_json(
            status=409,
            code=ErrorCode.PR_EXISTS,
            message="PR id already exists",
        )

    author = db.query(models.User).filter(models.User.user_id == body.author_id).first()
    if not author:
        return error_json(
            status=404,
            code=ErrorCode.NOT_FOUND,
            message="author not found",
        )

    team = author.team
    if not team:
        return error_json(
            status=404,
            code=ErrorCode.NOT_FOUND,
            message="author team not found",
        )

    candidates = (
        db.query(models.User)
        .filter(
            models.User.team_id == team.id,
            models.User.is_active.is_(True),
            models.User.id != author.id,
        )
        .all()
    )

    reviewers: List[models.User] = []
    if len(candidates) > 0:
        k = min(2, len(candidates))
        reviewers = random.sample(candidates, k=k)

    now = datetime.now(timezone.utc)
    pr = models.PullRequest(
        pr_id=body.pull_request_id,
        name=body.pull_request_name,
        author=author,
        status="OPEN",
        created_at=now,
    )
    db.add(pr)
    db.flush()

    for r in reviewers:
        db.add(models.PullRequestReviewer(pull_request=pr, reviewer=r))

    db.flush()

    pr = (
        db.query(models.PullRequest)
        .options(
            joinedload(models.PullRequest.author),
            joinedload(models.PullRequest.reviewers).joinedload(
                models.PullRequestReviewer.reviewer
            ),
        )
        .filter(models.PullRequest.id == pr.id)
        .one()
    )

    return {"pr": pr_to_schema(pr)}


@app.post(
    "/pullRequest/merge",
    response_model=PullRequestResponse,
    tags=["PullRequests"],
)
def merge_pull_request(
    body: PullRequestMergeRequest,
    db: Session = Depends(get_db),
):
    pr = (
        db.query(models.PullRequest)
        .options(
            joinedload(models.PullRequest.author),
            joinedload(models.PullRequest.reviewers).joinedload(
                models.PullRequestReviewer.reviewer
            ),
        )
        .filter(models.PullRequest.pr_id == body.pull_request_id)
        .first()
    )

    if not pr:
        return error_json(
            status=404,
            code=ErrorCode.NOT_FOUND,
            message="PR not found",
        )

    if pr.status != "MERGED":
        pr.status = "MERGED"
        pr.merged_at = datetime.now(timezone.utc)
        db.flush()

    return {"pr": pr_to_schema(pr)}


@app.post(
    "/pullRequest/reassign",
    response_model=PullRequestReassignResponse,
    tags=["PullRequests"],
)
def reassign_reviewer(
    body: PullRequestReassignRequest,
    db: Session = Depends(get_db),
):
    pr = (
        db.query(models.PullRequest)
        .options(
            joinedload(models.PullRequest.author),
            joinedload(models.PullRequest.reviewers).joinedload(
                models.PullRequestReviewer.reviewer
            ),
        )
        .filter(models.PullRequest.pr_id == body.pull_request_id)
        .first()
    )

    if not pr:
        return error_json(
            status=404,
            code=ErrorCode.NOT_FOUND,
            message="PR not found",
        )

    if pr.status == "MERGED":
        return error_json(
            status=409,
            code=ErrorCode.PR_MERGED,
            message="cannot reassign on merged PR",
        )

    old_user = (
        db.query(models.User).filter(models.User.user_id == body.old_user_id).first()
    )
    if not old_user:
        return error_json(
            status=404,
            code=ErrorCode.NOT_FOUND,
            message="user not found",
        )

    assignment = None
    for r in pr.reviewers:
        if r.reviewer_id == old_user.id:
            assignment = r
            break

    if assignment is None:
        return error_json(
            status=409,
            code=ErrorCode.NOT_ASSIGNED,
            message="reviewer is not assigned to this PR",
        )

    existing_reviewer_ids = {r.reviewer_id for r in pr.reviewers}
    author_id = pr.author_id

    candidates = (
        db.query(models.User)
        .filter(
            models.User.team_id == old_user.team_id,
            models.User.is_active.is_(True),
            models.User.id != old_user.id,
            models.User.id != author_id,
            ~models.User.id.in_(existing_reviewer_ids),
        )
        .all()
    )

    if not candidates:
        return error_json(
            status=409,
            code=ErrorCode.NO_CANDIDATE,
            message="no active replacement candidate in team",
        )

    new_reviewer = random.choice(candidates)
    assignment.reviewer = new_reviewer
    db.flush()

    pr = (
        db.query(models.PullRequest)
        .options(
            joinedload(models.PullRequest.author),
            joinedload(models.PullRequest.reviewers).joinedload(
                models.PullRequestReviewer.reviewer
            ),
        )
        .filter(models.PullRequest.id == pr.id)
        .one()
    )

    return PullRequestReassignResponse(
        pr=pr_to_schema(pr),
        replaced_by=new_reviewer.user_id,
    )


@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok"}
